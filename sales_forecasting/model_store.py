"""Validate, version and promote a complete forecast as one JSON document."""

import json
import os
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Literal

from azure.core import MatchConditions
from azure.core.exceptions import ResourceNotFoundError
from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from .settings import (
    FORECAST_DAYS,
    HISTORY_DAYS,
    MAX_MODEL_BYTES,
    MAX_SERIES,
    business_zone,
    currency,
    data_kind,
    required,
)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)


class Scores(Record):
    mae: float = Field(ge=0)
    wape_pct: float | None = Field(ge=0)


class Series(Record):
    store: str = Field(min_length=1, max_length=128)
    sku: str = Field(min_length=1, max_length=128)
    first: str
    method: Literal["linear", "last_week"]
    coefficients: list[float] = Field(min_length=9, max_length=9)
    last_week: list[StrictInt] = Field(min_length=7, max_length=7)
    prices: list[float] = Field(min_length=7, max_length=7)
    plan: list[StrictInt] = Field(min_length=7, max_length=7)
    scenario_ok: bool
    holdout: Scores
    baseline: Scores

    @model_validator(mode="after")
    def check_series(self):
        if min(self.last_week) < 0 or min(self.prices) <= 0:
            raise ValueError("Invalid sales or price")
        if not set(self.plan).issubset({0, 1}):
            raise ValueError("Invalid promotion calendar")
        if self.method == "last_week" and self.scenario_ok:
            raise ValueError("Baseline cannot model promotion effects")
        return self


class Snapshot(Record):
    format_version: Literal[2]
    currency: str
    time_zone: str
    data_kind: Literal["synthetic", "observed"]
    run_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    created: str
    source_rows: int = Field(gt=0)
    models: list[Series] = Field(min_length=1, max_length=MAX_SERIES)


def expected_catalog():
    """Keep an independent roster so losing an entire store cannot look successful."""

    def unique_keys(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate channel in SALES_CATALOG")
            result[key] = value
        return result

    catalog = json.loads(required("CATALOG"), object_pairs_hook=unique_keys)
    if not isinstance(catalog, dict) or not catalog:
        raise ValueError("SALES_CATALOG must map each channel to a list of SKUs")
    pairs = set()
    for store, products in catalog.items():
        if not store.strip() or not isinstance(products, list) or not products:
            raise ValueError("A channel must have at least one SKU")
        for product in products:
            if (
                not isinstance(product, str)
                or not product.strip()
                or (store, product) in pairs
            ):
                raise ValueError("Duplicate or empty product in SALES_CATALOG")
            pairs.add((store, product))
    if len(pairs) > MAX_SERIES:
        raise ValueError("Catalog exceeds the configured capacity")
    return pairs


@lru_cache(maxsize=1)
def container():
    from azure.identity import ManagedIdentityCredential
    from azure.storage.blob import ContainerClient

    return ContainerClient(
        account_url=required("BLOB_URL"),
        container_name=required("CONTAINER"),
        credential=ManagedIdentityCredential(client_id=os.environ["AZURE_CLIENT_ID"]),
        connection_timeout=5,
        read_timeout=15,
        retry_total=2,
    )


def blob():
    return container().get_blob_client("sales.json")


def current_version(store):
    try:
        return store.get_blob_properties().etag
    except ResourceNotFoundError:
        return None


# Diagram 09 | Verify the exact snapshot before publishing and before serving it
# flowchart TD
#   A["Decode a bounded JSON file"] --> B{"Age under 24 hours and correct date?"}
#   B -->|No| C["Stop and report unavailable"]
#   B -->|Yes| D{"Catalog and models complete?"}
#   D -->|No| C
#   D -->|Yes| E["Return verified models"]
# End diagram
def validate_snapshot(raw, now, pairs):
    if len(raw) > MAX_MODEL_BYTES:
        raise ValueError("Snapshot too large")
    document = Snapshot.model_validate_json(raw)
    created = datetime.fromisoformat(document.created)
    if created.tzinfo is None or not timedelta(0) <= now - created < timedelta(hours=24):
        raise ValueError("Stale or future timestamp")
    if (
        document.currency != currency()
        or document.time_zone != business_zone().key
        or document.data_kind != data_kind()
    ):
        raise ValueError("Model was trained for a different market or data source")
    today = now.astimezone(business_zone()).date().isoformat()
    seen = set()
    models = []
    for entry in document.models:
        key = (entry.store, entry.sku)
        if key in seen or entry.first != today:
            raise ValueError("Duplicate or wrong-day forecast")
        seen.add(key)
        model = entry.model_dump()
        # Link any number shown to the exact run, even after a same-day retraining.
        model["run_id"] = document.run_id
        model["currency"] = document.currency
        model["simulated"] = document.data_kind == "synthetic"
        models.append(model)
    if seen != pairs or document.source_rows != len(pairs) * (HISTORY_DAYS + FORECAST_DAYS):
        raise ValueError("Wrong product roster or incomplete snapshot")
    return models


def read_snapshot(store, now, pairs):
    # Limit bytes even if an unexpectedly large blob is published by mistake.
    data = store.download_blob(offset=0, length=MAX_MODEL_BYTES + 1).readall()
    return validate_snapshot(data, now, pairs)


# Diagram 10 | Keep each successful training candidate and avoid stale overwrites
# flowchart LR
#   A["Verified candidate"] --> B["Create a unique run file"]
#   B --> C{"Active version unchanged?"}
#   C -->|Yes| D["Publish sales.json"]
#   C -->|No| E["Leave newer publication alone"]
# End diagram
def publish(store, archive, raw, previous_version):
    archive.upload_blob(raw, overwrite=False)
    if previous_version is None:
        store.upload_blob(raw, overwrite=False)
    else:
        store.upload_blob(
            raw,
            overwrite=True,
            etag=previous_version,
            match_condition=MatchConditions.IfNotModified,
        )


class AzurePublisher:
    """Only the training job constructs this write-capable storage adapter."""

    def __init__(self):
        self.active = blob()

    def current_version(self) -> str | None:
        return current_version(self.active)

    def promote(self, path: str, content: bytes, previous_version: str | None) -> None:
        archive = container().get_blob_client(path)
        publish(self.active, archive, content, previous_version)
