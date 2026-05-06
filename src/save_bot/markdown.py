from __future__ import annotations

from .models import Enrichment, ParsedInput


def build_body(parsed: ParsedInput, enrichment: Enrichment | None) -> str:
    lines = [
        "## Source",
        f"- Original: {parsed.original}",
    ]
    if parsed.url:
        lines.append(f"- URL: {parsed.url}")
    if parsed.source_episode is not None:
        lines.append(f"- Context: Завтракаст выпуск {parsed.source_episode}")
    for note in parsed.notes:
        if note != f"Завтракаст выпуск {parsed.source_episode}":
            lines.append(f"- Note: {note}")

    if enrichment:
        lines.extend(["", "## Enrichment"])
        if enrichment.suggested_title:
            lines.append(f"- Found title: {enrichment.suggested_title}")
        if enrichment.type_label:
            lines.append(f"- Found type: {enrichment.type_label}")
        if enrichment.confidence:
            lines.append(f"- Confidence: {enrichment.confidence}")
        if enrichment.failure:
            lines.append(f"- AI failure: {enrichment.failure}")
        if enrichment.evidence_urls:
            lines.append("- Evidence:")
            lines.extend(f"  - {url}" for url in enrichment.evidence_urls[:3])

    return "\n".join(lines).strip() + "\n"
