from save_bot.bot import _yonote_modal_url
from save_bot.config import Config


def test_yonote_modal_url_includes_database_doc_row_and_modal_params() -> None:
    config = Config(
        telegram_bot_token="telegram",
        telegram_allowed_user_id=1,
        yonote_api_key="yonote",
        yonote_database_id="be7d42d1-ddb4-4c55-8ea9-2cf88d3a943d",
        yonote_page_id="media-backlog-5kysH4Y6qd",
        yonote_base_url="https://1917lenin1917.yonote.ru/api/v2",
        yonote_view_id="41138a94-d43f-4819-9ea0-92a4debec462",
        mistral_api_key="mistral",
        mistral_agent_id="agent",
    )

    assert (
        _yonote_modal_url(config, "876e2acb-26ae-40e2-9e1b-cb851fa28b91")
        == "https://1917lenin1917.yonote.ru/doc/media-backlog-5kysH4Y6qd"
        "?v=41138a94-d43f-4819-9ea0-92a4debec462"
        "&d=876e2acb-26ae-40e2-9e1b-cb851fa28b91&dm=m"
    )
