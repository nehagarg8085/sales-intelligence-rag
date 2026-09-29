from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS_DIR = PROJECT_ROOT / "data" / "documents"


def load_documents() -> list[dict]:
    if not DOCUMENTS_DIR.is_dir():
        raise FileNotFoundError(
            f"Documents folder not found: {DOCUMENTS_DIR}"
        )

    file_paths = sorted(DOCUMENTS_DIR.glob("*.txt"))

    if not file_paths:
        raise ValueError(
            f"No .txt files found in {DOCUMENTS_DIR}"
        )

    documents = []

    for file_path in file_paths:
        content = file_path.read_text(encoding="utf-8").strip()

        if not content:
            raise ValueError(f"{file_path.name} is empty.")

        documents.append({
            "id": file_path.stem,
            "filename": file_path.name,
            "content": content,
            "character_count": len(content),
        })

    return documents


if __name__ == "__main__":
    documents = load_documents()
    print(f"Loaded {len(documents)} documents:")

    for document in documents:
        print(f"- {document['filename']}")