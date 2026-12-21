import os, json, secrets
from datetime import datetime, UTC
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ConfigDict
from .model import train, demo, forecast, date
from .cloud import blob

app = FastAPI(title="Weekly sales forecast")


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid")
    store: str
    sku: str
    plan: list[Literal[0, 1]] | None = Field(default=None, min_length=7, max_length=7)


def models(x_api_key: str = Header(default="")):
    mode = os.getenv("GROCERY_MODE")
    if mode == "demo":
        return train(demo(), date(2026, 12, 18))
    key = os.getenv("GROCERY_API_KEY", "")
    if (
        mode != "azure"
        or len(key) < 32
        or not secrets.compare_digest(key.encode(), x_api_key.encode())
    ):
        raise HTTPException(401, "Invalid access")
    try:
        data = json.loads(blob().download_blob().readall())
        now = datetime.now(UTC)
        if (
            not 0
            <= (now - datetime.fromisoformat(data["created"])).total_seconds()
            < 86400
            or not data["models"]
            or any(
                m["first"]
                != now.astimezone(ZoneInfo("Europe/Stockholm")).date().isoformat()
                for m in data["models"]
            )
        ):
            raise ValueError()
        return data["models"]
    except Exception:
        raise HTTPException(503, "Current sales forecast unavailable") from None


@app.get("/")
def home():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/health")
def health():
    return {"mode": os.getenv("GROCERY_MODE", "unconfigured")}


@app.get("/catalog")
def catalog(ms=Depends(models)):
    return [[m["store"], m["sku"]] for m in ms]


@app.post("/forecast")
def query(q: Query, ms=Depends(models)):
    for m in ms:
        if (m["store"], m["sku"]) == (q.store, q.sku):
            try:
                return forecast(m, q.plan)
            except ValueError as e:
                raise HTTPException(422, str(e)) from None
    raise HTTPException(404, "Unknown store / SKU")


@app.get("/portfolio")
def get_portfolio(ms=Depends(models)):
    from .model import portfolio

    return portfolio(ms)


class Comparison(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str
    retailers: list[str] = Field(default_factory=list)
    scenario: Literal["planned", "no_promotions", "weekend_only"] = "planned"


@app.post("/compare")
def compare(q: Comparison, ms=Depends(models)):
    from .tools import compare_sales

    try:
        return compare_sales(ms, mode=os.environ["GROCERY_MODE"], **q.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=3, max_length=600)


@app.post("/ask")
def ask(q: Ask, ms=Depends(models)):
    from .agent import investigate

    from app.admission import admission_slot, ServerBusyError
    from app.telemetry import tracer

    try:
        with (
            admission_slot(),
            tracer.start_as_current_span("grocery.investigate") as span,
        ):
            result = investigate(q.question, ms, os.environ["GROCERY_MODE"])
            span.set_attribute("grocery.status", result["status"])
            span.set_attribute("grocery.tools", result["metrics"]["tool_call_count"])
            return result
    except ServerBusyError:
        raise HTTPException(
            503, "Planner is busy", headers={"Retry-After": "5"}
        ) from None
