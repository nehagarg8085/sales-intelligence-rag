"""HTTP boundary. Authentication comes before storage reads and expensive work."""

import logging
import secrets
from functools import lru_cache
from pathlib import Path
from time import perf_counter

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from .admission import ServerBusyError, admission_slot
from .http_boundary import RequestBoundary
from .model import forecast, portfolio
from .model_store import blob, expected_catalog, read_snapshot
from .ports import ModelReader
from .scenarios import ChangedRelease, ScenarioRequest, ScenarioService
from .settings import currency, mode, setting, utc_now
from .telemetry import tracer
from .tools import Comparison, compare_sales

app = FastAPI(title="Promotion Scenario Planner", version="2.0.0")
app.add_middleware(RequestBoundary)
log = logging.getLogger("sales_rag")


@app.exception_handler(RequestValidationError)
async def invalid_payload(request, error):
    # Do not echo rejected input values, pricing or prompts back to the caller.
    issues = []
    for item in error.errors()[:8]:
        issues.append({"loc": item["loc"], "type": item["type"]})
    return JSONResponse(status_code=422, content={"detail": issues})


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid")
    store: str = Field(min_length=1, max_length=128)
    sku: str = Field(min_length=1, max_length=128)
    plan: list[StrictInt] | None = Field(default=None, min_length=7, max_length=7)


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    scenario: ScenarioRequest | None = None
    question: str = Field(min_length=3, max_length=600)


@lru_cache(maxsize=1)
def demo_models():
    from .sample_data import FIRST_DAY, demo
    from .training import train

    models = train(demo(), FIRST_DAY)
    for item in models:
        item["currency"] = currency()
        item["simulated"] = True
    return models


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


def azure_models():
    return read_snapshot(blob(), utc_now(), expected_catalog())


def reader_for(data_mode: str) -> ModelReader:
    if data_mode == "demo":
        return demo_models
    if data_mode == "azure":
        return azure_models
    raise HTTPException(503, "Service not configured")


def load_models(data_mode):
    try:
        read = reader_for(data_mode)
        return read()
    except Exception as error:
        log.warning("snapshot_unavailable error=%s", type(error).__name__)
        raise HTTPException(503, "Current sales forecast unavailable") from None


def models(data_mode=Depends(authorize)):
    return load_models(data_mode)


@app.get("/")
def home():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/planner.css", include_in_schema=False)
def styles():
    return FileResponse(Path(__file__).with_name("planner.css"), media_type="text/css")


@app.get("/dashboard.js", include_in_schema=False)
def dashboard():
    return FileResponse(Path(__file__).with_name("dashboard.js"), media_type="text/javascript")


@app.get("/health")
def health():
    return {
        "mode": setting("MODE", "unconfigured"),
        "ai": setting("MODE") == "azure" or setting("USE_GENAI") == "1",
    }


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


def scenario_service():
    return ScenarioService(forecast)


def compare_request(service, items, request):
    try:
        return service.compare(items, request)
    except ChangedRelease:
        raise HTTPException(409, "A new forecast is available. Reload the planner.") from None
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


@app.get("/v1/catalog")
def scenario_catalog(items=Depends(models)):
    products = []
    for item in items:
        products.append(
            {"channel": item["store"], "sku": item["sku"], "eligible": item["scenario_ok"]}
        )
    first = items[0]
    return {
        "products": products,
        "run_id": first.get("run_id") or "demo",
        "currency": first["currency"],
        "simulated": first["simulated"],
        "first": first["first"],
    }


@app.post("/v1/scenarios")
def scenarios(q: ScenarioRequest, items=Depends(models), service=Depends(scenario_service)):
    return compare_request(service, items, q)


@app.post("/ask")
def ask(q: Ask, data_mode=Depends(authorize), service=Depends(scenario_service)):
    from .agent import investigate

    try:
        with admission_slot(), tracer.start_as_current_span("sales.ask") as span:
            items = load_models(data_mode)
            comparison_ms = 0.0
            paired = None
            if q.scenario is not None:
                # Recompute from the authorized snapshot. Client-supplied totals are never trusted.
                started = perf_counter()
                paired = compare_request(service, items, q.scenario)
                comparison_ms = round((perf_counter() - started) * 1000, 2)
            result = investigate(
                q.question, items, data_mode, paired=paired, comparison_ms=comparison_ms
            )
            span.set_attribute("sales.status", result["status"])
            span.set_attribute("sales.tools", result["metrics"]["tool_call_count"])
            return result
    except ServerBusyError:
        raise HTTPException(503, "Planner is busy", headers={"Retry-After": "5"}) from None
