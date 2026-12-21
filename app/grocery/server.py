"""Run only the grocery API when deployed independently of the RAG service."""

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from app.telemetry import setup_telemetry
from .api import app as grocery

setup_telemetry()
app = FastAPI(title="Swedish Grocery Sales")


@app.get("/")
def home():
    return RedirectResponse("/grocery/")


@app.get("/health")
def health():
    return {"status": "ok"}


app.mount("/grocery", grocery)
