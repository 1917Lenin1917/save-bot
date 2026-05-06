from save_bot.mistral_client import _build_prompt, _extract_json, enrichment_from_text
from save_bot.models import ParsedInput


def test_build_prompt_includes_valid_output_example_and_schema_warning() -> None:
    prompt = _build_prompt(ParsedInput(original="во все тяжкие", title="во все тяжкие"))

    assert "Valid output example" in prompt
    assert '"suggested_title":"Во все тяжкие"' in prompt
    assert "Do not return raw search results" in prompt
    assert "Do not use a result array" in prompt


def test_extract_json_accepts_result_array_wrapper() -> None:
    data = _extract_json(
        '{"result": [{"suggested_title": "Pragmata", "type": "игра", '
        '"confidence": "high", "evidence_urls": ["https://example.test"]}]}'
    )

    assert data["suggested_title"] == "Pragmata"
    assert data["type"] == "игра"


def test_extract_json_repairs_missing_outer_closing_brace() -> None:
    data = _extract_json(
        '{"result": [{"suggested_title": "Pragmata", "type": "игра", '
        '"confidence": "high", "evidence_urls": ["https://example.test"]}]'
    )

    assert data["suggested_title"] == "Pragmata"
    assert data["confidence"] == "high"


def test_enrichment_falls_back_from_broken_search_result_blob() -> None:
    enrichment = enrichment_from_text(
        '{"10": {"url": "https://ru.wikipedia.org/wiki/x", "title": "Проект «Конец света» — Википедия", '
        '"11": {"url": "https://okko.tv/movie/project-hail-mary", '
        '"12": {"url": "https://kino.mail.ru/cinema/movies/project_hail_mary/"',
        fallback_title="project hail Mary фильм",
    )

    assert enrichment.suggested_title == "Проект «Конец света»"
    assert enrichment.type_label == "фильм"
    assert enrichment.confidence == "medium"
    assert enrichment.evidence_urls[:2] == [
        "https://ru.wikipedia.org/wiki/x",
        "https://okko.tv/movie/project-hail-mary",
    ]
