
# evals/agent_eval.py

import json
from pathlib import Path

from sales_forecasting.feedback_agent import investigate


CASES_PATH = Path("evals/agent_cases.json")


def evaluate_case(case):
    result = investigate(
        case["question"],
        return_trace=True,
    )

    answer = result["answer"]
    trace = result["trace"]

    actual_tools = set(trace["tool_calls"])
    expected_tools = set(case["expected_tools"])

    tools_passed = expected_tools.issubset(actual_tools)

    facts_passed = True

    if case.get("check_facts", False):
        facts_passed = all(
            fact.lower() in answer.lower()
            for fact in case["expected_facts"]
        )

    passed = tools_passed and facts_passed

    return {
        "id": case["id"],
        "passed": passed,
        "tools_passed": tools_passed,
        "facts_passed": facts_passed,
        "actual_tools": trace["tool_calls"],
        "latency_ms": trace["latency_ms"],
        "answer": answer,
    }


def main():
    cases = json.loads(CASES_PATH.read_text())
    results = []

    for case in cases:
        print(f"Evaluating: {case['id']}")
        results.append(evaluate_case(case))

    total = len(results)
    passed = sum(item["passed"] for item in results)

    print(f"\nPassed: {passed}/{total}")

    for result in results:
        print(
            result["id"],
            "PASS" if result["passed"] else "FAIL",
            result["actual_tools"],
        )

    Path("evals/agent_results.json").write_text(
        json.dumps(results, indent=2)
    )


if __name__ == "__main__":
    main()
