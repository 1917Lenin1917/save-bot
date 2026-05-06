from __future__ import annotations

from save_bot.models import Enrichment
from save_bot.service import SaveService
from save_bot.yonote import DatabaseMeta, Property, YonoteEndpointNotFound


class FakeEnricher:
    def __init__(self, enrichment: Enrichment) -> None:
        self.enrichment = enrichment
        self.calls = 0

    async def enrich(self, parsed):
        self.calls += 1
        return self.enrichment


class FailingEnricher:
    async def enrich(self, parsed):
        raise RuntimeError("web search unavailable")


class FakeYonote:
    def __init__(self) -> None:
        self.records = []
        self.bodies = []
        self.meta = DatabaseMeta(
            id="db",
            collection_id="collection",
            properties={
                "type": Property("type", "Тип", "select", [{"id": "anime", "label": "аниме"}]),
                "status": Property("status", "Статус", "status", [{"id": "inbox", "label": "inbox"}]),
                "priority": Property(
                    "priority",
                    "Приоритет",
                    "status",
                    [{"id": "medium", "label": "medium"}, {"id": "must", "label": "must"}],
                ),
            },
        )

    async def fetch_database_meta(self):
        return self.meta

    async def create_row(self, meta, record):
        self.records.append(record)
        return "row-id"

    async def update_document_body(self, row_id, title, body):
        self.bodies.append((row_id, title, body))

    async def create_child_document(self, meta, title, body):
        self.child_document = (meta, title, body)
        return "child-id"


class TransactionMissingYonote(FakeYonote):
    async def create_row(self, meta, record):
        self.records.append(record)
        raise YonoteEndpointNotFound("Endpoint not found")


async def test_missing_type_triggers_enrichment_but_low_confidence_leaves_type_empty() -> None:
    yonote = FakeYonote()
    enricher = FakeEnricher(Enrichment(type_label="аниме", confidence="low"))
    service = SaveService(yonote, enricher)

    await service.save_message("Фрирен")

    assert enricher.calls == 1
    assert yonote.records[0].type_label is None


async def test_mistral_failure_still_creates_minimal_inbox_row_and_body_note() -> None:
    yonote = FakeYonote()
    service = SaveService(yonote, FailingEnricher())

    await service.save_message("Фрирен")

    assert yonote.records[0].title == "Фрирен"
    assert yonote.records[0].status_label == "inbox"
    assert "AI failure: web search unavailable" in yonote.bodies[0][2]


async def test_transaction_404_falls_back_to_child_document() -> None:
    yonote = TransactionMissingYonote()
    service = SaveService(yonote, FakeEnricher(Enrichment(type_label="аниме", confidence="high")))

    result = await service.save_message("Фрирен")

    assert result.row_id == "child-id"
    assert result.fallback_document is True
    assert yonote.child_document[1] == "Фрирен"
    assert "Database transaction endpoint returned 404" in yonote.child_document[2]
    assert "Intended status: inbox" in yonote.child_document[2]


async def test_progress_callback_reports_major_steps() -> None:
    yonote = FakeYonote()
    service = SaveService(yonote, FakeEnricher(Enrichment(type_label="аниме", confidence="high")))
    steps = []

    async def progress(step: str) -> None:
        steps.append(step)

    result = await service.save_message("Фрирен", progress=progress)

    assert result.row_id == "row-id"
    assert "Разбираю сообщение" in steps
    assert "Ищу тип через Mistral" in steps
    assert "Создаю запись в Yonote" in steps


async def test_mistral_suggested_title_replaces_original_title() -> None:
    yonote = FakeYonote()
    service = SaveService(
        yonote,
        FakeEnricher(Enrichment(suggested_title="Во все тяжкие", type_label="аниме", confidence="low")),
    )

    result = await service.save_message("во все тяжкие")

    assert result.record.title == "Во все тяжкие"
    assert yonote.records[0].title == "Во все тяжкие"
