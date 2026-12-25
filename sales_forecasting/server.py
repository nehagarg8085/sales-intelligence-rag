"""The production server exposes only the forecasting API and its dashboard."""

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse

from . import api
from .settings import setting
from .telemetry import setup_telemetry

setup_telemetry()
app = FastAPI(title="Promotion Scenario Planner")


@app.get("/")
def home():
    return RedirectResponse("/sales/")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    # Return only a status. Do not expose sales data to a health probe.
    current = setting("MODE")
    if current == "azure" and len(setting("API_KEY", "")) < 32:
        raise HTTPException(503, "Service not configured")
    if current not in ("demo", "azure"):
        raise HTTPException(503, "Service not configured")
    api.load_models(current)
    return {"status": "ready"}


app.mount("/sales", api.app)
app.mount("/grocery", api.app)  # Compatibility with existing bookmarks.
