from fastapi import FastAPI, HTTPException

from app.document_loader import load_documents
from pydantic import BaseModel, Field
from openai import APITimeoutError, OpenAIError, RateLimitError

from app.rag import answer_question, AnswerGenerationError


app = FastAPI(
    title="Sales Intelligence RAG",
    description=(
        "Insights from customer complaints, "
        "UX research and interviews."
    ),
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


@app.post("/ask")
def ask(request: AskRequest):
    try:
        return answer_question(
            question=request.question,
            top_k=request.top_k,
        )

    except AnswerGenerationError as error:
        raise HTTPException(
            status_code=502,
            detail=str(error),
        ) from error

    except APITimeoutError as error:
        raise HTTPException(
            status_code=504,
            detail="The AI service timed out. Try again.",
        ) from error

    except RateLimitError as error:
        raise HTTPException(
            status_code=503,
            detail="The AI service is temporarily at capacity. Try again.",
        ) from error

    except OpenAIError as error:
        raise HTTPException(
            status_code=502,
            detail="The Azure OpenAI request failed. Check its configuration.",
        ) from error

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    except RuntimeError as error:
        raise HTTPException(
            status_code=503,
            detail="Check that the index and Azure configuration are ready.",
        ) from error