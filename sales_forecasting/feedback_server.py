import logging

from fastapi import HTTPException

from sales_forecasting.main import app
from sales_forecasting.vector_store import semantic_search

logger = logging.getLogger(__name__)


@app.get("/ready")
def readiness():
    try:
        matches = semantic_search(
            query="readiness check",
            top_k=1,
        )

        if not matches:
            raise RuntimeError("The retrieval index is empty")

    except Exception:
        logger.exception("Retrieval readiness check failed")

        raise HTTPException(
            status_code=503,
            detail="Retrieval is not ready",
        ) from None

    return {
        "status": "ready",
        "retrieval": "available",
    }
