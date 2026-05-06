from __future__ import annotations

import json
import logging
import re
from typing import Any, Protocol

try:
    from mistralai import Mistral
except ImportError:  # mistralai >=2 exposes the SDK class from this module.
    from mistralai.client.sdk import Mistral

from .models import Enrichment, ParsedInput

logger = logging.getLogger(__name__)


class Enricher(Protocol):
    async def enrich(self, parsed: ParsedInput) -> Enrichment:
        ...


class MistralEnricher:
    def __init__(self, api_key: str, agent_id: str) -> None:
        self.agent_id = agent_id
        self.client = Mistral(api_key=api_key)

    async def enrich(self, parsed: ParsedInput) -> Enrichment:
        prompt = _build_prompt(parsed)
        response = await self.client.beta.conversations.start_async(
            agent_id=self.agent_id,
            inputs=prompt,
        )
        text, refs = _response_text_and_refs(response)
        logger.info("Mistral enrichment response text=%r evidence_refs=%s", _trim(text), refs[:3])
        return enrichment_from_text(text, refs=refs, fallback_title=parsed.title)


def enrichment_from_text(text: str, *, refs: list[str] | None = None, fallback_title: str | None = None) -> Enrichment:
    refs = refs or []
    try:
        data = _extract_json(text)
    except (ValueError, json.JSONDecodeError) as exc:
        logger.warning("Mistral response did not match schema, using heuristic fallback: %s", exc)
        return _fallback_enrichment_from_text(text, refs=refs, fallback_title=fallback_title)
    if not any(key in data for key in ("suggested_title", "type", "confidence", "evidence_urls")):
        logger.warning("Mistral response JSON lacked enrichment schema, using heuristic fallback")
        return _fallback_enrichment_from_text(text, refs=refs, fallback_title=fallback_title)

    evidence = _string_list(data.get("evidence_urls")) or _extract_urls(text) or refs
    return Enrichment(
        suggested_title=_string_or_none(data.get("suggested_title")) or fallback_title,
        type_label=_string_or_none(data.get("type")),
        confidence=_string_or_none(data.get("confidence")),
        evidence_urls=evidence[:3],
    )


def _build_prompt(parsed: ParsedInput) -> str:
    subject = parsed.url or parsed.title
    return (
        "Identify the media item type for saving into a personal inbox. "
        "Use web_search when needed, especially for URLs. "
        "Return exactly one JSON object with keys: suggested_title, type, confidence, evidence_urls. "
        "confidence must be one of high, medium, low. "
        "type must be a concise Russian label, EXACTLY one of these: "
        "аниме, аниме (полнометражка), фильм, сериал, игра, книга, подкаст, статья, видео, другое. "
        "Do not return raw search results. Do not use a result array. "
        "Do not wrap the JSON in markdown. Do not add commentary before or after JSON.\n"
        "Valid output example:\n"
        '{"suggested_title":"Во все тяжкие","type":"сериал","confidence":"high",'
        '"evidence_urls":["https://www.kinopoisk.ru/series/404900/",'
        '"https://ru.wikipedia.org/wiki/Во_все_тяжкие"]}\n'
        f"User input: {parsed.original}\nSubject: {subject}"
    )


def _response_text_and_refs(response: Any) -> tuple[str, list[str]]:
    chunks: list[str] = []
    refs: list[str] = []
    outputs = getattr(response, "outputs", None) or getattr(response, "data", None) or []
    if not outputs and isinstance(response, dict):
        outputs = response.get("outputs") or response.get("data") or []

    for entry in outputs:
        entry_type = _get(entry, "type")
        if entry_type != "message.output":
            continue
        content = _get(entry, "content")
        if isinstance(content, str):
            chunks.append(content)
            continue
        for chunk in content or []:
            chunk_type = _get(chunk, "type")
            if chunk_type == "text":
                chunks.append(str(_get(chunk, "text") or ""))
            elif chunk_type == "tool_reference":
                url = _get(chunk, "url")
                if url:
                    refs.append(str(url))

    if not chunks:
        direct = getattr(response, "output_text", None)
        if direct:
            chunks.append(str(direct))
    if not chunks and hasattr(response, "model_dump"):
        dumped = response.model_dump(mode="json")
        text = _find_text(dumped)
        if text:
            chunks.append(text)
    return "\n".join(chunks), refs


def _extract_json(text: str) -> dict[str, Any]:
    data = _loads_json_lenient(text)
    if isinstance(data, dict) and isinstance(data.get("result"), list) and data["result"]:
        data = data["result"][0]
    if not isinstance(data, dict):
        raise ValueError("Mistral response JSON must be an object")
    return data


def _loads_json_lenient(text: str) -> Any:
    candidates = [text.strip()]
    match = re.search(r"\{.*", text, re.DOTALL)
    if match:
        candidates.append(match.group(0).strip())

    last_error: json.JSONDecodeError | None = None
    for candidate in candidates:
        if not candidate:
            continue
        repaired = _balance_json(candidate)
        try:
            return json.loads(repaired)
        except json.JSONDecodeError as exc:
            last_error = exc

    if last_error:
        raise last_error
    raise ValueError("Mistral response did not contain JSON")


def _balance_json(text: str) -> str:
    opened_curly = text.count("{") - text.count("}")
    opened_square = text.count("[") - text.count("]")
    if opened_square > 0:
        text += "]" * opened_square
    if opened_curly > 0:
        text += "}" * opened_curly
    return text


def _string_or_none(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _fallback_enrichment_from_text(text: str, *, refs: list[str], fallback_title: str | None) -> Enrichment:
    urls = _extract_urls(text) or refs
    return Enrichment(
        suggested_title=_extract_title(text) or fallback_title,
        type_label=_infer_type(text),
        confidence="medium",
        evidence_urls=urls[:3],
    )


def _extract_urls(text: str) -> list[str]:
    urls: list[str] = []
    for url in re.findall(r"https?://[^\s\"'<>}\]]+", text):
        cleaned = url.rstrip(".,)")
        if cleaned not in urls:
            urls.append(cleaned)
    return urls


def _extract_title(text: str) -> str | None:
    title_match = re.search(r'"title"\s*:\s*"([^"]+)"', text)
    if not title_match:
        return None
    title = title_match.group(1)
    title = re.sub(r"\s+[—-]\s+(Википедия|Wikipedia|Кинопоиск|Okko|YouTube|Rutube).*$", "", title, flags=re.IGNORECASE)
    return title.strip() or None


def _infer_type(text: str) -> str | None:
    lowered = text.casefold()
    if any(token in lowered for token in ("movie", "фильм", "kinopoisk.ru/film", "okko.tv/movie")):
        return "фильм"
    if any(token in lowered for token in ("series", "сериал", "kinopoisk.ru/series", "okko.tv/serial")):
        return "сериал"
    if any(token in lowered for token in ("steam", "capcom-games", "game", "игра")):
        return "игра"
    if any(token in lowered for token in ("wikipedia.org/wiki", "статья", "article")):
        return "статья"
    return None


def _get(value: Any, key: str) -> Any:
    if isinstance(value, dict):
        return value.get(key)
    return getattr(value, key, None)


def _find_text(value: Any) -> str | None:
    if isinstance(value, str) and value.strip().startswith("{"):
        return value
    if isinstance(value, dict):
        for key in ("text", "content", "output_text"):
            found = _find_text(value.get(key))
            if found:
                return found
        for nested in value.values():
            found = _find_text(nested)
            if found:
                return found
    if isinstance(value, list):
        for item in value:
            found = _find_text(item)
            if found:
                return found
    return None


def _trim(text: str, limit: int = 500) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "...<trimmed>"
