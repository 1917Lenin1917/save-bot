from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from .markdown import build_body
from .mistral_client import Enricher
from .models import Enrichment, SaveRecord, SaveResult
from .parser import parse_message
from .yonote import YonoteClient, YonoteEndpointNotFound

logger = logging.getLogger(__name__)

TYPE_ALIASES = {
    "tv series": "сериал",
    "series": "сериал",
    "show": "сериал",
    "телесериал": "сериал",
    "сериал": "сериал",
    "фильм": "фильм",
    "movie": "фильм",
    "anime": "аниме",
    "аниме": "аниме",
}


class SaveService:
    def __init__(self, yonote: YonoteClient, enricher: Enricher) -> None:
        self.yonote = yonote
        self.enricher = enricher

    async def save_message(self, text: str, progress: Callable[[str], Awaitable[None]] | None = None) -> SaveResult:
        parsed = parse_message(text)
        await _progress(progress, "Разбираю сообщение")
        logger.info(
            "Handling save request title=%r explicit_type=%r priority=%r source=%r url=%r",
            parsed.title,
            parsed.type_label,
            parsed.priority_label,
            parsed.source_label,
            parsed.url,
        )
        await _progress(progress, "Загружаю структуру Yonote")
        meta = await self.yonote.fetch_database_meta()

        enrichment: Enrichment | None = None
        type_label = parsed.type_label
        title = parsed.title

        if not type_label:
            try:
                await _progress(progress, "Ищу тип через Mistral")
                enrichment = await self.enricher.enrich(parsed)
                if enrichment.suggested_title:
                    title = enrichment.suggested_title
                enriched_type = _normalize_type(enrichment.type_label)
                if (
                    enriched_type
                    and enrichment.is_high_confidence
                    and meta.option_label_exists("Тип", enriched_type)
                ):
                    type_label = enriched_type
                elif enrichment.type_label:
                    logger.info(
                        "Skipped Mistral type %r with confidence %r; matching Yonote option was not found or confidence was not high",
                        enrichment.type_label,
                        enrichment.confidence,
                    )
            except Exception as exc:  # Mistral failure must not block inbox capture.
                logger.warning("Mistral enrichment failed for title=%r: %s", parsed.title, exc)
                enrichment = Enrichment(failure=str(exc))
                await _progress(progress, "Mistral не ответил корректно, сохраняю без AI-типа")
        else:
            await _progress(progress, "Тип указан явно")

        record = SaveRecord(
            title=title,
            priority_label=parsed.priority_label,
            type_label=type_label,
            source_label=parsed.source_label,
            episode=None,
        )
        body = build_body(parsed, enrichment)
        logger.info(
            "Resolved save record title=%r type=%r status=%r priority=%r",
            record.title,
            record.type_label,
            record.status_label,
            record.priority_label,
        )
        try:
            await _progress(progress, "Создаю запись в Yonote")
            row_id = await self.yonote.create_row(meta, record)
            if body.strip():
                await _progress(progress, "Добавляю описание и источники")
                await self.yonote.update_document_body(row_id, title, body)
            return SaveResult(row_id=row_id, record=record, enrichment=enrichment)
        except YonoteEndpointNotFound:
            await _progress(progress, "Основной endpoint недоступен, сохраняю запасным способом")
            fallback_body = _with_fallback_note(body, record)
            row_id = await self.yonote.create_child_document(meta, title, fallback_body)
            return SaveResult(row_id=row_id, record=record, enrichment=enrichment, fallback_document=True)


def _with_fallback_note(body: str, record: SaveRecord) -> str:
    fields = [
        "",
        "## Yonote database fallback",
        "- Database transaction endpoint returned 404, so this was saved as a child document.",
        f"- Intended status: {record.status_label}",
        f"- Intended priority: {record.priority_label}",
    ]
    if record.type_label:
        fields.append(f"- Intended type: {record.type_label}")
    if record.source_label:
        fields.append(f"- Intended source: {record.source_label}")
    return body.rstrip() + "\n" + "\n".join(fields) + "\n"


def _normalize_type(type_label: str | None) -> str | None:
    if not type_label:
        return None
    normalized = type_label.strip().casefold()
    return TYPE_ALIASES.get(normalized, type_label.strip())


async def _progress(callback: Callable[[str], Awaitable[None]] | None, message: str) -> None:
    if callback:
        await callback(message)
