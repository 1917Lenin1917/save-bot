from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    telegram_bot_token: str
    telegram_allowed_user_id: int
    yonote_api_key: str
    yonote_database_id: str
    yonote_page_id: str | None
    yonote_base_url: str
    yonote_view_id: str | None
    mistral_api_key: str
    mistral_agent_id: str
    mistral_model: str = "mistral-small-latest"

    @classmethod
    def from_env(cls) -> "Config":
        load_dotenv()
        return cls(
            telegram_bot_token=_required("TELEGRAM_BOT_TOKEN"),
            telegram_allowed_user_id=int(_required("TELEGRAM_ALLOWED_USER_ID")),
            yonote_api_key=_required("YONOTE_API_KEY"),
            yonote_database_id=_required("YONOTE_DATABASE_ID"),
            yonote_page_id=os.getenv("YONOTE_PAGE_ID"),
            yonote_base_url=os.getenv("YONOTE_BASE_URL", os.getenv("YONOTE_API_BASE_URL", "https://app.yonote.ru")),
            yonote_view_id=os.getenv("YONOTE_VIEW_ID"),
            mistral_api_key=_required("MISTRAL_API_KEY"),
            mistral_agent_id=_required("MISTRAL_AGENT_ID"),
            mistral_model=os.getenv("MISTRAL_MODEL", "mistral-small-latest"),
        )


def _required(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def load_dotenv(path: str | Path = ".env") -> None:
    env_path = Path(path)
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
