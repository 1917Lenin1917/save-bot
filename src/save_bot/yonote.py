from __future__ import annotations

import uuid
from dataclasses import dataclass
import logging
from typing import Any

import httpx

from .models import SaveRecord

YONOTE_BASE_URL = "https://app.yonote.ru"
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Property:
    id: str
    title: str
    type: str | None = None
    options: list[dict[str, Any]] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.options is None:
            object.__setattr__(self, "options", [])


@dataclass(frozen=True)
class DatabaseMeta:
    id: str
    collection_id: str | None
    properties: dict[str, Property]

    def property_by_name(self, name: str) -> Property | None:
        wanted = _norm(name)
        for prop in self.properties.values():
            if _norm(prop.title) == wanted:
                return prop
        return None

    def option_id(self, property_name: str, label: str) -> str | None:
        prop = self.property_by_name(property_name)
        if not prop:
            return None
        wanted = _norm(label)
        for option in prop.options:
            if _norm(option.get("label")) == wanted or _norm(option.get("value")) == wanted:
                return str(option.get("id"))
        return None

    def option_label_exists(self, property_name: str, label: str) -> bool:
        return self.option_id(property_name, label) is not None

    def property_names(self) -> list[str]:
        return [prop.title for prop in self.properties.values()]


class YonoteClient:
    def __init__(
        self,
        api_key: str,
        database_id: str,
        *,
        client: httpx.AsyncClient | None = None,
        base_url: str = YONOTE_BASE_URL,
    ) -> None:
        self.database_id = database_id
        self.base_url = _normalize_origin(base_url)
        self.rpc_url = f"{self.base_url}/api"
        self.v2_url = f"{self.base_url}/api/v2"
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "x-editor-version": "12.0.0",
        }
        self._external_client = client
        self._client = client or httpx.AsyncClient(
            timeout=30,
            headers=self.headers,
        )

    async def aclose(self) -> None:
        if self._external_client is None:
            await self._client.aclose()

    async def fetch_database_meta(self) -> DatabaseMeta:
        data = await self._post("documents.info", {"id": self.database_id})
        document = data.get("data") or data
        meta = parse_database_meta(self.database_id, document)
        logger.info(
            "Loaded Yonote database metadata: properties=%s",
            ", ".join(meta.property_names()) or "<none>",
        )
        return meta

    async def create_row(self, meta: DatabaseMeta, record: SaveRecord) -> str:
        row_id = str(uuid.uuid4())
        values = build_values(meta, record)
        row = {
            "_isNew": True,
            "id": row_id,
            "type": "row",
            "title": record.title,
            "properties": {},
            "values": values,
            "parentDocumentId": self.database_id,
            "collectionId": meta.collection_id,
        }
        operations: list[dict[str, Any]] = [
            {"path": f"rows.{row_id}", "op": "add", "val": row},
            {"path": f"rows.{row_id}.title", "op": "update", "val": record.title},
        ]
        for property_id, value in values.items():
            operations.append({"path": f"rows.{row_id}.values.{property_id}", "op": "update", "val": value})
        logger.info(
            "Creating Yonote row title=%r values=%s",
            record.title,
            _describe_values(meta, values),
        )
        await self._post_v2("database/transaction", {self.database_id: operations})
        logger.info("Created Yonote row row_id=%s title=%r", row_id, record.title)
        return row_id

    async def create_child_document(self, meta: DatabaseMeta, title: str, body: str) -> str:
        if not meta.collection_id:
            raise RuntimeError("Yonote document metadata did not include collectionId for fallback creation")
        data = await self._post(
            "documents.create",
            {
                "title": title,
                "text": body,
                "collectionId": meta.collection_id,
                "parentDocumentId": self.database_id,
                "publish": True,
            },
        )
        document = data.get("data") or {}
        return str(document.get("id") or document.get("urlId") or "")

    async def update_document_body(self, row_id: str, title: str, body: str) -> None:
        await self._post("documents.update", {"id": row_id, "title": title, "text": body, "publish": True})
        logger.info("Updated Yonote row body row_id=%s", row_id)

    async def _post(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._post_to(f"{self.rpc_url}/{method}", method, payload)

    async def _post_v2(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._post_to(f"{self.v2_url}/{method}", method, payload)

    async def _post_to(self, url: str, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        response = await self._client.post(url, json=payload, headers=self.headers)
        if response.status_code == 404:
            try:
                error = response.json()
            except ValueError:
                error = {}
            if error.get("error") == "not_found":
                raise YonoteEndpointNotFound(error.get("message") or f"Yonote endpoint not found: {method}")
        response.raise_for_status()
        data = response.json()
        if data.get("ok") is False:
            raise RuntimeError(data.get("error") or f"Yonote {method} failed")
        return data


class YonoteEndpointNotFound(RuntimeError):
    pass


def parse_database_meta(database_id: str, document: dict[str, Any]) -> DatabaseMeta:
    raw_properties = (
        document.get("properties")
        or document.get("database", {}).get("properties")
        or document.get("data", {}).get("properties")
        or {}
    )
    properties: dict[str, Property] = {}
    if isinstance(raw_properties, dict):
        iterable = raw_properties.values()
    elif isinstance(raw_properties, list):
        iterable = raw_properties
    else:
        iterable = []

    for raw in iterable:
        if not isinstance(raw, dict):
            continue
        prop_id = str(raw.get("id") or "")
        title = str(raw.get("title") or raw.get("name") or "")
        if not prop_id or not title:
            continue
        properties[prop_id] = Property(
            id=prop_id,
            title=title,
            type=raw.get("type"),
            options=list(raw.get("options") or raw.get("config", {}).get("options") or []),
        )

    return DatabaseMeta(
        id=database_id,
        collection_id=document.get("collectionId") or document.get("collection_id"),
        properties=properties,
    )


def build_values(meta: DatabaseMeta, record: SaveRecord) -> dict[str, Any]:
    values: dict[str, Any] = {}
    _set_option(values, meta, "Статус", record.status_label)
    _set_option(values, meta, "Приоритет", _priority_label(meta, record.priority_label))
    if record.type_label:
        _set_option(values, meta, "Тип", record.type_label)
    if record.source_label:
        _set_option(values, meta, "Источник", record.source_label)
    if record.episode is not None:
        prop = meta.property_by_name("Эпизод")
        if prop:
            values[prop.id] = record.episode
    return values


def _set_option(values: dict[str, Any], meta: DatabaseMeta, property_name: str, label: str) -> None:
    prop = meta.property_by_name(property_name)
    option_id = meta.option_id(property_name, label)
    if prop and option_id:
        values[prop.id] = [option_id]
        return
    if not prop:
        logger.warning(
            "Yonote property %r was not found. Available properties: %s",
            property_name,
            ", ".join(meta.property_names()) or "<none>",
        )
    else:
        logger.warning(
            "Yonote option %r was not found for property %r. Available options: %s",
            label,
            property_name,
            ", ".join(_option_labels(prop)) or "<none>",
        )


def _priority_label(meta: DatabaseMeta, label: str) -> str:
    if _norm(label) == "high" and not meta.option_label_exists("Приоритет", "high"):
        return "must"
    return label


def _norm(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().casefold()


def _option_labels(prop: Property) -> list[str]:
    labels = []
    for option in prop.options:
        label = option.get("label") or option.get("value")
        if label:
            labels.append(str(label))
    return labels


def _describe_values(meta: DatabaseMeta, values: dict[str, Any]) -> str:
    if not values:
        return "<none>"
    names_by_id = {prop.id: prop.title for prop in meta.properties.values()}
    return ", ".join(f"{names_by_id.get(prop_id, prop_id)}={value}" for prop_id, value in values.items())


def _normalize_origin(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/api/v2"):
        return base[: -len("/api/v2")]
    if base.endswith("/api"):
        return base[: -len("/api")]
    return base
