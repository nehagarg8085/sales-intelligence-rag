from fastapi import FastAPI

app = FastAPI(
    title="Sales Intelligence RAG",
    description="Business analytics and evidence-based sales insights.",
    version="0.1.0",
)


@app.get("/")
def root() -> dict[str, str]:
    return {
        "service": "sales-intelligence-rag",
        "message": "The API is running. new change, why not reflecting",
    }

@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
    }