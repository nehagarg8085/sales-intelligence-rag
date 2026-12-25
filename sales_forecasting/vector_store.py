import argparse
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

import chromadb
from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHUNKS_PATH = PROJECT_ROOT / "data" / "processed" / "chunks.jsonl"
CHROMA_PATH = PROJECT_ROOT / "data" / "chroma"

COLLECTION_NAME = "sales_feedback_minilm_l6_v2"
BATCH_SIZE = 64
REQUIRED_FIELDS = {
    "id",
    "document_id",
    "filename",
    "chunk_index",
    "word_count",
    "content",
}


@lru_cache(maxsize=1)
def get_embedding_function() -> ONNXMiniLM_L6_V2:
    embedding_function = ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])

    # Load the model before checking chunk lengths.
    embedding_function(["Load the local embedding model."])

    # Keep long text from being silently cut off by the tokenizer.
    embedding_function.tokenizer.no_truncation()

    return embedding_function


@lru_cache(maxsize=1)
def get_client():
    CHROMA_PATH.mkdir(parents=True, exist_ok=True)

    return chromadb.PersistentClient(path=str(CHROMA_PATH))


@lru_cache(maxsize=1)
def get_collection():
    return get_client().get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=get_embedding_function(),
        configuration={"hnsw": {"space": "cosine"}},
    )


def load_chunks() -> List[Dict[str, Any]]:
    if not CHUNKS_PATH.is_file():
        raise FileNotFoundError(
            f"Could not find {CHUNKS_PATH}. Run: python -m sales_forecasting.chunker"
        )

    chunks = []

    with CHUNKS_PATH.open("r", encoding="utf-8") as chunk_file:
        for line_number, line in enumerate(chunk_file, start=1):
            if not line.strip():
                continue

            try:
                chunk = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Invalid JSON on line {line_number} of {CHUNKS_PATH}"
                ) from error

            if not isinstance(chunk, dict):
                raise ValueError(f"Line {line_number} must contain a JSON object.")

            missing_fields = REQUIRED_FIELDS - set(chunk)

            if missing_fields:
                raise ValueError(
                    f"Chunk on line {line_number} is missing fields: {sorted(missing_fields)}"
                )

            chunks.append(chunk)

    if not chunks:
        raise ValueError(f"No chunks found in {CHUNKS_PATH}. Run the chunking step first.")

    ids = [chunk["id"] for chunk in chunks]

    if len(ids) != len(set(ids)):
        raise ValueError("chunks.jsonl contains duplicate chunk IDs.")

    return chunks


def check_text_length(text: str, label: str) -> None:
    embedding_function = get_embedding_function()
    token_count = len(embedding_function.tokenizer.encode(text).ids)

    if token_count > embedding_function.max_tokens():
        raise ValueError(
            f"{label} has {token_count} tokens. "
            f"This model allows at most "
            f"{embedding_function.max_tokens()}. "
            "Reduce the chunk size in sales_forecasting/chunker.py, "
            "then regenerate the chunks."
        )


# Diagram 26 | Prepare the optional document index
# flowchart TD
#   A["Local document chunks"] --> B["Validate text and metadata"]
#   B --> C["Create embeddings"]
#   C --> D["Store vectors and source IDs"]
#   E["Search query"] --> F["Retrieve matching chunks"]
#   D --> F
# End diagram
def index_chunks() -> int:
    chunks = load_chunks()

    # Check every chunk before changing the index.
    for chunk in chunks:
        check_text_length(
            chunk["content"],
            label=chunk["filename"],
        )

    collection = get_collection()
    new_ids = {chunk["id"] for chunk in chunks}

    # Upsert adds new IDs and updates IDs that are already indexed.
    for start in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[start : start + BATCH_SIZE]

        batch_embeddings = get_embedding_function()([chunk["content"] for chunk in batch])

        embeddings_as_lists = [
            [float(value) for value in embedding] for embedding in batch_embeddings
        ]

        collection.upsert(
            ids=[chunk["id"] for chunk in batch],
            documents=[chunk["content"] for chunk in batch],
            embeddings=embeddings_as_lists,
            metadatas=[
                {
                    "document_id": chunk["document_id"],
                    "filename": chunk["filename"],
                    "chunk_index": chunk["chunk_index"],
                    "word_count": chunk["word_count"],
                }
                for chunk in batch
            ],
        )

    # Remove chunks whose source documents were removed.
    existing_ids = set(collection.get(include=[])["ids"])
    outdated_ids = list(existing_ids - new_ids)

    if outdated_ids:
        collection.delete(ids=outdated_ids)

    return collection.count()


def semantic_search(
    query: str,
    top_k: int = 3,
) -> List[Dict[str, Any]]:
    query = query.strip()

    if not query:
        raise ValueError("Search question cannot be empty.")

    if top_k < 1:
        raise ValueError("top_k must be at least 1.")

    check_text_length(query, label="Search question")

    collection = get_collection()

    if collection.count() == 0:
        raise RuntimeError(
            "The vector index is empty. Run: python -m sales_forecasting.vector_store index"
        )

    result_count = min(top_k, collection.count())

    results = collection.query(
        query_texts=[query],
        n_results=result_count,
        include=["documents", "metadatas", "distances"],
    )

    matches = []

    for index, chunk_id in enumerate(results["ids"][0]):
        distance = float(results["distances"][0][index])

        matches.append(
            {
                "chunk_id": chunk_id,
                "content": results["documents"][0][index],
                "metadata": results["metadatas"][0][index],
                "distance": distance,
                "similarity": 1.0 - distance,
            }
        )

    return matches


def main() -> None:
    parser = argparse.ArgumentParser(description="Index and search customer feedback.")
    subparsers = parser.add_subparsers(dest="action", required=True)

    subparsers.add_parser(
        "index",
        help="Create or update the local vector index.",
    )

    search_parser = subparsers.add_parser(
        "search",
        help="Find chunks related to a question.",
    )
    search_parser.add_argument("query")
    search_parser.add_argument("--top-k", type=int, default=3)

    arguments = parser.parse_args()

    if arguments.action == "index":
        print("Building the local vector index. First run downloads the model.")
        count = index_chunks()
        print(f"Indexed {count} chunks.")
        print(f"Database location: {CHROMA_PATH}")
        return

    matches = semantic_search(
        query=arguments.query,
        top_k=arguments.top_k,
    )

    print(f"\nQuestion: {arguments.query}")
    print(f"Retrieved {len(matches)} chunks.\n")

    for position, match in enumerate(matches, start=1):
        metadata = match["metadata"]

        print(f"Result {position}")
        print(f"Source: {metadata['filename']}")
        print(f"Chunk ID: {match['chunk_id']}")
        print(f"Similarity: {match['similarity']:.4f}")
        print(f"Text: {match['content']}\n")


if __name__ == "__main__":
    main()
