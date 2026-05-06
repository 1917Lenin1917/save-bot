from save_bot.parser import parse_message


def test_parser_explicit_fields() -> None:
    parsed = parse_message("Фрирен провожающая в последний путь / аниме / must / завтракаст")

    assert parsed.title == "Фрирен провожающая в последний путь"
    assert parsed.type_label == "аниме"
    assert parsed.priority_label == "must"
    assert parsed.source_label == "Завтракаст"
    assert parsed.source_episode is None


def test_parser_zavtracast_episode_stays_in_body_context_not_episode_field() -> None:
    parsed = parse_message("Фрирен завтракаст 378")

    assert parsed.title == "Фрирен"
    assert parsed.source_label == "Завтракаст"
    assert parsed.source_episode == 378
    assert "Завтракаст выпуск 378" in parsed.notes
