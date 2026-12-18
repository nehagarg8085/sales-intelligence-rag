
# app/agent_tools.py

# app/agent_tools.py

from typing import Any

from app.vector_store import semantic_search


def search_feedback(query: str) -> list[dict[str, Any]]:
    """
    Retrieve customer feedback evidence without
    generating another LLM response.
    """

    query = query.strip()

    if len(query) < 3:
        raise ValueError("Search query is too short")

    matches = semantic_search(
        query=query,
        top_k=3,
    )

    return [
        {
            "source_id": match["chunk_id"],
            "document_id": match["metadata"].get(
                "document_id"
            ),
            "filename": match["metadata"]["filename"],
            "content": match["content"],
        }
        for match in matches
    ]
