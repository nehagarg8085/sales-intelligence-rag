"""HTTP boundary. Authentication comes before storage reads and expensive work."""

import logging
import secrets
from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from .admission import ServerBusyError, admission_slot
from .model import forecast, portfolio
from .model_store import blob, expected_catalog, read_snapshot
from .settings import mode, setting, utc_now
from .telemetry import tracer
from .tools import Comparison, compare_sales

app = FastAPI(title="Weekly sales forecast")
log = logging.getLogger("sales_rag")


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid")
    store: str = Field(min_length=1, max_length=128)
    sku: str = Field(min_length=1, max_length=128)
    plan: list[StrictInt] | None = Field(default=None, min_length=7, max_length=7)


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=3, max_length=600)


@lru_cache(maxsize=1)
def demo_models():
    from .sample_data import FIRST_DAY, demo
    from .training import train

    return train(demo(), FIRST_DAY)


# Diagram 13 | Authenticate before reading sales data
# flowchart TD
#   A["Request"] --> B{"Explicit demo mode?"}
#   B -->|Yes| C["Use simulated sales"]
#   B -->|No| D{"Azure mode and valid key?"}
#   D -->|No| E["Reject access"]
#   D -->|Yes| F{"Current complete snapshot?"}
#   F -->|No| G["Report unavailable"]
#   F -->|Yes| H["Serve only that snapshot"]
# End diagram
def authorize(x_api_key: str = Header(default="")):
    if setting("MODE") == "demo":
        return "demo"
    key = setting("API_KEY", "")
    if setting("MODE") == "azure" and len(key) >= 32:
        if secrets.compare_digest(key.encode(), x_api_key.encode()):
            return "azure"
    raise HTTPException(401, "Invalid access")


def load_models(data_mode):
    if data_mode == "demo":
        return demo_models()
    try:
        return read_snapshot(blob(), utc_now(), expected_catalog())
    except Exception as error:
        log.warning("snapshot_unavailable error=%s", type(error).__name__)
        raise HTTPException(503, "Current sales forecast unavailable") from None


def models(data_mode=Depends(authorize)):
    return load_models(data_mode)


@app.get("/")
def home():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/health")
def health():
    return {"mode": setting("MODE", "unconfigured")}


@app.get("/catalog")
def catalog(items=Depends(models)):
    result = []
    for item in items:
        result.append([item["store"], item["sku"]])
    return result


@app.post("/forecast")
def query(q: Query, items=Depends(models)):
    for item in items:
        if item["store"] == q.store and item["sku"] == q.sku:
            try:
                return forecast(item, q.plan)
            except ValueError as error:
                raise HTTPException(422, str(error)) from None
    raise HTTPException(404, "Unknown store / SKU")


@app.get("/portfolio")
def get_portfolio(items=Depends(models)):
    return portfolio(items)


@app.post("/compare")
def compare(q: Comparison, items=Depends(models)):
    try:
        return compare_sales(
            items, sku=q.sku, retailers=q.retailers, scenario=q.scenario, mode=mode()
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


@app.post("/ask")
def ask(q: Ask, data_mode=Depends(authorize)):
    from .agent import investigate

    try:
        with admission_slot(), tracer.start_as_current_span("sales.ask") as span:
            items = load_models(data_mode)
            result = investigate(q.question, items, data_mode)
            span.set_attribute("sales.status", result["status"])
            span.set_attribute("sales.tools", result["metrics"]["tool_call_count"])
            return result
    except ServerBusyError:
        raise HTTPException(503, "Planner is busy", headers={"Retry-After": "5"}) from None
