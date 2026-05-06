from __future__ import annotations

import logging
from urllib.parse import urlencode

from telegram import Update
from telegram.error import TelegramError
from telegram.ext import Application, ContextTypes, MessageHandler, filters

from .config import Config
from .mistral_client import MistralEnricher
from .service import SaveService
from .yonote import YonoteClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


def main() -> None:
    config = Config.from_env()
    yonote = YonoteClient(config.yonote_api_key, config.yonote_database_id, base_url=config.yonote_base_url)
    service = SaveService(yonote, MistralEnricher(config.mistral_api_key, config.mistral_agent_id))

    app = Application.builder().token(config.telegram_bot_token).post_shutdown(_close_yonote(yonote)).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, _handle_message(config, service)))

    app.run_polling(allowed_updates=Update.ALL_TYPES)


def _handle_message(config: Config, service: SaveService):
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        del context
        user_id = update.effective_user.id if update.effective_user else None
        if user_id != config.telegram_allowed_user_id:
            logger.warning("Rejected Telegram message from user_id=%s", user_id)
            return

        text = update.effective_message.text if update.effective_message else ""
        if not text.strip():
            return
        status_message = await update.effective_message.reply_text("Разбираю сообщение")

        async def progress(step: str) -> None:
            await _edit_status(status_message, f"{step}...")

        try:
            result = await service.save_message(text, progress=progress)
            await _edit_status(status_message, _format_result(config, result))
        except Exception:
            logger.exception("Failed to save Telegram message")
            await _edit_status(status_message, "Не смог сохранить запись. Подробности в логах.")

    return handler


async def _edit_status(message, text: str) -> None:
    try:
        await message.edit_text(text, disable_web_page_preview=True)
    except TelegramError as exc:
        logger.warning("Failed to edit Telegram status message: %s", exc)


def _format_result(config: Config, result) -> str:
    record = result.record
    lines = [
        "Сохранил в inbox",
        "",
        f"Название: {record.title}",
        f"Статус: {record.status_label}",
        f"Приоритет: {record.priority_label}",
        f"Тип: {record.type_label or 'не определен'}",
    ]
    if record.source_label:
        lines.append(f"Источник: {record.source_label}")
    if result.enrichment and result.enrichment.evidence_urls:
        lines.append(f"Источник данных: {result.enrichment.evidence_urls[0]}")
    if result.fallback_document:
        lines.append("Режим: запасной документ")
    lines.extend(["", f"Yonote ID: {result.row_id}", _yonote_modal_url(config, result.row_id)])
    return "\n".join(lines)


def _yonote_modal_url(config: Config, row_id: str) -> str:
    query = {"d": row_id, "dm": "m"}
    if config.yonote_view_id:
        query = {"v": config.yonote_view_id, **query}
    page_id = config.yonote_page_id or config.yonote_database_id
    return f"{_yonote_origin(config.yonote_base_url)}/doc/{page_id}?{urlencode(query)}"


def _yonote_origin(base_url: str) -> str:
    return base_url.rstrip("/").removesuffix("/api/v2").removesuffix("/api")


def _close_yonote(yonote: YonoteClient):
    async def close(_: Application) -> None:
        await yonote.aclose()

    return close
