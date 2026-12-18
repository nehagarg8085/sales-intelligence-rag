
import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from app.vector_store import load_chunks
from app.evaluate import evaluate_case


PROJECT_ROOT = Path(__file__).resolve().parent.parent

CASES_PATH = PROJECT_ROOT / "evals" / "cases.json"
REPORT_PATH = PROJECT_ROOT / "reports" / "rag_benchmark.json"

K_VALUES = (5, 3, 1)


def average(values):
    """Average available numeric values."""
    valid = [
        value
        for value in values
        if isinstance(value, (int, float))
        and not isinstance(value, bool)
    ]
    return round(mean(valid), 2) if valid else None


def benchmark_case(case, k, chunks_by_id):
    # Keep the original evaluation case unchanged.
    test_case = {
        **case,
        "top_k": k,
    }

    # Reuse the existing end-to-end evaluator.
    result = evaluate_case(test_case, chunks_by_id)

    response = result.get("response") or {}
    metrics = response.get("metrics") or {}
    usage = response.get("usage") or {}
    checks = result.get("checks") or {}

    return {
        "id": case["id"],
        "answerable": case["answerable"],
        "top_k": k,

        # Existing quality checks
        "passed": result.get("passed", False),
        "checks": checks,
        "document_recall_at_k": result.get(
            "document_recall_at_k"
        ),

        # Actual RAG latency (excludes judge execution)
        "total_ms": metrics.get(
            "total_ms", response.get("latency_ms")
        ),
        "retrieval_ms": metrics.get("retrieval_ms"),
        "llm_ms": metrics.get("llm_ms"),

        # Generation tokens only (excludes judge tokens)
        "input_tokens": usage.get(
            "prompt_tokens",
            metrics.get("input_tokens"),
        ),
        "output_tokens": usage.get(
            "completion_tokens",
            metrics.get("output_tokens"),
        ),

        "status": response.get("status"),
        "error": result.get("error"),
    }


def summarize(results):
    summary = {}

    for k in K_VALUES:
        group = [
            row for row in results
            if row["top_k"] == k
        ]

        answerable = [
            row for row in group
            if row["answerable"]
        ]

        successful = [
            row for row in group
            if not row["error"]
            and row["total_ms"] is not None
        ]

        summary[f"top_k_{k}"] = {
            "total_cases": len(group),

            "pass_rate": round(
                sum(row["passed"] for row in group)
                / len(group),
                3,
            ) if group else None,

            "mean_document_recall": average([
                row["document_recall_at_k"]
                for row in answerable
            ]),

            "mean_total_ms": average([
                row["total_ms"]
                for row in successful
            ]),

            "mean_retrieval_ms": average([
                row["retrieval_ms"]
                for row in successful
            ]),

            "mean_llm_ms": average([
                row["llm_ms"]
                for row in successful
            ]),

            "mean_input_tokens": average([
                row["input_tokens"]
                for row in successful
            ]),

            "mean_output_tokens": average([
                row["output_tokens"]
                for row in successful
            ]),
        }

    return summary


def main():
    cases = json.loads(
        CASES_PATH.read_text(encoding="utf-8")
    )

    chunks_by_id = {
        chunk["id"]: chunk
        for chunk in load_chunks()
    }

    results = []

    for case in cases:
        for k in K_VALUES:
            print(f"Evaluating {case['id']} at top_k={k}")

            row = benchmark_case(
                case,
                k,
                chunks_by_id,
            )

            results.append(row)

    summary = summarize(results)

    report = {
        "run_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "summary": summary,
        "results": results,
    }

    REPORT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    REPORT_PATH.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("\nBENCHMARK SUMMARY")
    print(json.dumps(summary, indent=2))

    print(f"\nReport saved to {REPORT_PATH}")


if __name__ == "__main__":
    main()
