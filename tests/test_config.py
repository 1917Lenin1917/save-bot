from save_bot.config import load_dotenv


def test_load_dotenv_does_not_override_existing_env(tmp_path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("A=from-file\nB='quoted value'\n", encoding="utf-8")
    monkeypatch.setenv("A", "existing")

    load_dotenv(env_file)

    assert __import__("os").environ["A"] == "existing"
    assert __import__("os").environ["B"] == "quoted value"
