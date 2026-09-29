import json
from pathlib import Path
from typing import Any, Dict, List

from app.document_loader import load_documents

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHUNKS_PATH = PROJECT_ROOT / "data" / "processed" / "chunks.jsonl"


def chunk_documents(
    documents: List[Dict[str, Any]],
    chunk_size: int = 120,
    overlap: int = 30,
) -> List[Dict[str, Any]]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "overlap must be at least zero and smaller than chunk_size."
        )

    chunks = []
    step = chunk_size - overlap

    for document in documents:
        words = document["content"].split()

        if not words:
            raise ValueError(
                f"{document['filename']} contains no text."
            )

        for chunk_index, start in enumerate(
            range(0, len(words), step)
        ):
            end = min(start + chunk_size, len(words))

            chunks.append(
                {
                    "id": (
                        f"{document['id']}::chunk-{chunk_index:04d}"
                    ),
                    "document_id": document["id"],
                    "filename": document["filename"],
                    "chunk_index": chunk_index,
                    "content": " ".join(words[start:end]),
                    "word_count": end - start,
                }
            )

            if end == len(words):
                break

    return chunks


def save_chunks(
    chunks: List[Dict[str, Any]],
    output_path: Path = CHUNKS_PATH,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as output_file:
        for chunk in chunks:
            output_file.write(
                json.dumps(chunk, ensure_ascii=False) + "\n"
            )


if __name__ == "__main__":
    documents = load_documents()
    chunks = chunk_documents(documents)
    save_chunks(chunks)

    print(f"Loaded {len(documents)} documents.")
    print(f"Created {len(chunks)} chunks.")
    print(f"Saved chunks to: {CHUNKS_PATH}")

    for chunk in chunks:
        print(
            f"- {chunk['id']}: {chunk['word_count']} words"
        )