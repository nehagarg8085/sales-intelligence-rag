# Sales Intelligence RAG

A sales insights application combining:

- SQL-based business metrics
- Retrieval from reviews and business documents
- LLM-generated explanations with supporting evidence

## Local setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Run the API

```bash
python -m uvicorn app.main:app --reload
```

## Endpoints

- `/` — application information
- `/health` — basic process health
- `/docs` — interactive API documentation

## Current stage

Project foundation. Sales data, retrieval and LLM integration
will be added incrementally.