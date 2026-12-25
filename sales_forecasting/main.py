import json
import logging
import time
import uuid

from fastapi import FastAPI, HTTPException
from openai import APITimeoutError, OpenAIError, RateLimitError
from pydantic import BaseModel, Field

from sales_forecasting.admission import ServerBusyError, admission_slot
from sales_forecasting.api import app as forecast_api
from sales_forecasting.document_loader import load_documents
from sales_forecasting.rag import AnswerGenerationError, answer_question
from sales_forecasting.telemetry import (
    request_counter,
    request_duration,
    setup_telemetry,
    tracer,
)

setup_telemetry()
logger = logging.getLogger("sales_rag")
logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="Sales Intelligence RAG",
    description=("Insights from customer complaints, UX research and interviews."),
    version="0.2.0",
)


@app.get("/")
def root() -> dict[str, str]:
    return {
        "service": "sales-intelligence-rag",
        "message": "The API is running.",
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
    }


@app.get("/documents")
def get_documents() -> dict:
    try:
        documents = load_documents()
    except (OSError, UnicodeError, ValueError) as error:
        raise HTTPException(
            status_code=503,
            detail=f"Document loading failed: {error}",
        ) from error

    return {
        "document_count": len(documents),
        "documents": documents,
    }


class AskRequest(BaseModel):
    question: str = Field(
        min_length=3,
        max_length=1000,
    )
    top_k: int = Field(
        default=3,
        ge=1,
        le=5,
    )


def log_request_failure(
    request_id: str,
    request: AskRequest,
    start_time: float,
    error: Exception,
) -> None:
    total_ms = round(
        (time.perf_counter() - start_time) * 1000,
        2,
    )

    logger.error(
        json.dumps(
            {
                "event": "rag_request_failed",
                "request_id": request_id,
                "status": "failure",
                "total_ms": total_ms,
                "question_length": len(request.question),
                "top_k": request.top_k,
                "error_type": type(error).__name__,
            }
        )
    )


@app.post("/ask")
def ask(request: AskRequest):
    request_id = str(uuid.uuid4())
    start_time = time.perf_counter()

    try:
        with tracer.start_as_current_span("rag_request"):
            logger.info("RAG request started")

            with admission_slot():
                response = answer_question(
                    question=request.question,
                    top_k=request.top_k,
                )

            request_counter.add(1)

            total_ms = round(
                (time.perf_counter() - start_time) * 1000,
                2,
            )
            request_duration.record(total_ms)

            logger.info("RAG request completed")

        metrics = response.get("metrics", {})

        logger.info(
            json.dumps(
                {
                    "event": "rag_request_completed",
                    "request_id": request_id,
                    "status": "success",
                    "total_ms": total_ms,
                    "question_length": len(request.question),
                    "top_k": request.top_k,
                    "retrieval_ms": metrics.get("retrieval_ms"),
                    "chunks_retrieved": metrics.get("chunks_retrieved"),
                    "llm_ms": metrics.get("llm_ms"),
                    "input_tokens": metrics.get("input_tokens"),
                    "output_tokens": metrics.get("output_tokens"),
                    "citation_count": len(response.get("sources", [])),
                }
            )
        )
        return response

    except ServerBusyError as error:
        log_request_failure(request_id, request, start_time, error)
        raise HTTPException(
            status_code=503,
            detail="Server busy. Please retry later.",
            headers={"Retry-After": "5"},
        ) from error

    except AnswerGenerationError as error:
        log_request_failure(
            request_id,
            request,
            start_time,
            error,
        )
        raise HTTPException(
            status_code=502,
            detail=str(error),
        ) from error

    except APITimeoutError as error:
        log_request_failure(
            request_id,
            request,
            start_time,
            error,
        )
        raise HTTPException(
            status_code=504,
            detail="The AI service timed out. Try again.",
        ) from error

    except RateLimitError as error:
        log_request_failure(
            request_id,
            request,
            start_time,
            error,
        )
        raise HTTPException(
            status_code=503,
            detail="The AI service is temporarily at capacity. Try again.",
        ) from error

    except OpenAIError as error:
        log_request_failure(
            request_id,
            request,
            start_time,
            error,
        )
        raise HTTPException(
            status_code=502,
            detail="The Azure OpenAI request failed. Check its configuration.",
        ) from error

    except ValueError as error:
        log_request_failure(
            request_id,
            request,
            start_time,
            error,
        )
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    except RuntimeError as error:
        log_request_failure(
            request_id,
            request,
            start_time,
            error,
        )
        raise HTTPException(
            status_code=503,
            detail="Check that the index and Azure configuration are ready.",
        ) from error


app.mount("/sales", forecast_api)
app.mount("/grocery", forecast_api)  # Keep existing clients working.
