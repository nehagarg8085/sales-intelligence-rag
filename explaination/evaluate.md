# 1. Collect filenames that RAG actually retrieved.
retrieved_files = {
    source["filename"]
    for source in response["retrieved_sources"]
}

# 2. Run the three Python checks.
checks = {
    "retrieval": expected_files.issubset(retrieved_files),
    "answered": response["status"] == "answered",
    "citations": citations_are_valid(response, chunks_by_id),
    "grounded": False,
    "complete": False,
}

# 3. Ask the judge only when an answer has valid citations.
if checks["answered"] and checks["citations"]:
    review = judge_answer(case, response)
    checks["grounded"] = review["grounded"]
    checks["complete"] = review["complete"]

# 4. Every check must pass.
passed = all(checks.values())


# 5. For our answerable cases, expected_files.issubset(retrieved_files) means the same thing as recall == 1.0: every expected file was found.

{
    "question": case["question"],
    "answer": response["answer"],
    "sources": response["sources"],
    "expected_points": case["expected_points"],
}