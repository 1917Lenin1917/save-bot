from __future__ import annotations

import json

import httpx

from save_bot.models import SaveRecord
from save_bot.yonote import DatabaseMeta, Property, YonoteClient, build_values


def test_build_values_resolves_option_labels_and_high_priority_falls_back_to_must() -> None:
    meta = DatabaseMeta(
        id="db",
        collection_id="collection",
        properties={
            "type": Property("type", "Тип", "select", [{"id": "anime-id", "label": "аниме"}]),
            "status": Property("status", "Статус", "status", [{"id": "inbox-id", "label": "inbox"}]),
            "priority": Property("priority", "Приоритет", "status", [{"id": "must-id", "label": "must"}]),
            "source": Property("source", "Источник", "select", [{"id": "z-id", "label": "Завтракаст"}]),
        },
    )

    values = build_values(
        meta,
        SaveRecord(
            title="Фрирен",
            type_label="аниме",
            priority_label="high",
            source_label="Завтракаст",
        ),
    )

    assert values == {
        "status": ["inbox-id"],
        "priority": ["must-id"],
        "type": ["anime-id"],
        "source": ["z-id"],
    }


async def test_create_row_sends_database_transaction_payload() -> None:
    requests = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, base_url="https://example.test") as client:
        yonote = YonoteClient("key", "db", client=client, base_url="https://example.test/api")
        meta = DatabaseMeta(
            id="db",
            collection_id="collection",
            properties={
                "status": Property("status", "Статус", "status", [{"id": "inbox-id", "label": "inbox"}]),
                "priority": Property("priority", "Приоритет", "status", [{"id": "medium-id", "label": "medium"}]),
            },
        )

        row_id = await yonote.create_row(meta, SaveRecord(title="Фрирен"))

    payload = json.loads(requests[0].read())
    operations = payload["db"]
    assert requests[0].url.path == "/api/v2/database/transaction"
    assert operations[0]["val"]["id"] == row_id
    assert operations[0]["val"]["title"] == "Фрирен"
    assert requests[0].headers["x-editor-version"] == "12.0.0"
    assert operations[0]["val"]["values"]["status"] == ["inbox-id"]
    assert operations[2] == {"path": f"rows.{row_id}.values.status", "op": "update", "val": ["inbox-id"]}


async def test_documents_info_uses_rpc_api_while_database_transaction_uses_v2() -> None:
    paths = []

    async def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == "/api/documents.info":
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "data": {
                        "id": "db",
                        "collectionId": "collection",
                        "properties": {
                            "status": {
                                "id": "status",
                                "title": "Статус",
                                "type": "status",
                                "options": [{"id": "inbox-id", "label": "inbox"}],
                            },
                            "priority": {
                                "id": "priority",
                                "title": "Приоритет",
                                "type": "status",
                                "options": [{"id": "medium-id", "label": "medium"}],
                            },
                        },
                    },
                },
            )
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        yonote = YonoteClient("key", "db", client=client, base_url="https://tenant.yonote.ru/api/v2")
        meta = await yonote.fetch_database_meta()
        await yonote.create_row(meta, SaveRecord(title="Фрирен"))

    assert paths == ["/api/documents.info", "/api/v2/database/transaction"]
