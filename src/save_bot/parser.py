from __future__ import annotations

import re
from urllib.parse import urlparse

from .models import ParsedInput

URL_RE = re.compile(r"https?://[^\s]+", re.IGNORECASE)
EPISODE_RE = re.compile(r"\b(?:завтракаст|zavtracast)\s*#?\s*(\d{1,5})\b", re.IGNORECASE)

TYPE_ALIASES: dict[str, str] = {
    "аниме": "аниме",
    "anime": "аниме",
    "аниме полнометражка": "аниме (полнометражка)",
    "аниме фильм": "аниме (полнометражка)",
    "anime movie": "аниме (полнометражка)",
    "фильм": "фильм",
    "movie": "фильм",
    "сериал": "сериал",
    "series": "сериал",
    "книга": "книга",
    "book": "книга",
    "игра": "игра",
    "game": "игра",
}

PRIORITY_ALIASES: dict[str, str] = {
    "must": "must",
    "high": "high",
    "medium": "medium",
    "low": "low",
    "someday": "someday",
}

SOURCE_ALIASES: dict[str, str] = {
    "завтракаст": "Завтракаст",
    "zavtracast": "Завтракаст",
}


def parse_message(text: str) -> ParsedInput:
    original = text.strip()
    url = _first_url(original)
    source_episode = _source_episode(original)
    notes: list[str] = []
    if source_episode is not None:
        notes.append(f"Завтракаст выпуск {source_episode}")

    parts = [part.strip() for part in re.split(r"\s*/\s*", original) if part.strip()]
    explicit_parts = parts[1:] if parts else []

    type_label = _match_explicit(explicit_parts, TYPE_ALIASES)
    priority_label = _match_explicit(explicit_parts, PRIORITY_ALIASES) or "medium"
    source_label = _match_explicit(parts, SOURCE_ALIASES) or _match_free_text(original, SOURCE_ALIASES)

    title = _title_from_parts(parts, url)
    if not title and url:
        title = url
    elif not title:
        title = original

    return ParsedInput(
        original=original,
        title=title,
        url=url,
        type_label=type_label,
        priority_label=priority_label,
        source_label=source_label,
        source_episode=source_episode,
        notes=notes,
    )


def _first_url(text: str) -> str | None:
    match = URL_RE.search(text)
    return match.group(0).rstrip(".,)") if match else None


def _source_episode(text: str) -> int | None:
    match = EPISODE_RE.search(text)
    return int(match.group(1)) if match else None


def _normalize_token(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().casefold())


def _match_explicit(parts: list[str], aliases: dict[str, str]) -> str | None:
    for part in parts:
        normalized = _normalize_token(part)
        if normalized in aliases:
            return aliases[normalized]
    return None


def _match_free_text(text: str, aliases: dict[str, str]) -> str | None:
    normalized = f" {_normalize_token(text)} "
    for token, value in aliases.items():
        if f" {token} " in normalized:
            return value
    return None


def _title_from_parts(parts: list[str], url: str | None) -> str:
    if not parts:
        return ""

    title = parts[0].strip()
    if url and _normalize_token(title) == _normalize_token(url):
        return ""

    title = URL_RE.sub("", title).strip(" -:\t")
    title = EPISODE_RE.sub("", title).strip(" -:\t")
    for source in SOURCE_ALIASES:
        title = re.sub(rf"\b{re.escape(source)}\b", "", title, flags=re.IGNORECASE).strip(" -:\t")

    return title


def is_url_only(parsed: ParsedInput) -> bool:
    return parsed.url is not None and parsed.original == parsed.url


def hostname(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    return parsed.netloc or None
