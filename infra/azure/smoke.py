"""Run from a trusted client inside the Container Apps network."""

import os
import sys
from urllib.parse import urlsplit

import httpx


def verify(endpoint):
    url = urlsplit(endpoint)
    if url.scheme != "https" or not url.hostname or url.path not in ("", "/") or url.query:
        raise ValueError("Provide the trusted internal HTTPS origin only")
    headers = {"X-API-Key": os.environ["SALES_API_KEY"]}
    with httpx.Client(base_url=endpoint, timeout=30, follow_redirects=False) as client:
        client.get("/ready").raise_for_status()
        if client.get("/sales/v1/catalog").status_code != 401:
            raise RuntimeError("Unexpected unauthenticated response")
        catalog = client.get("/sales/v1/catalog", headers=headers).raise_for_status().json()
        eligible = [item for item in catalog["products"] if item["eligible"]]
        if not eligible:
            raise RuntimeError("No channel supports a promotion comparison")
        first = eligible[0]
        scenario = {
            "sku": first["sku"],
            "channels": [first["channel"]],
            "expected_run_id": catalog["run_id"],
            "campaign": "all_days",
        }
        response = client.post("/sales/v1/scenarios", headers=headers, json=scenario)
        data = response.raise_for_status().json()
        totals = data["totals"]
        if (
            data["simulated"] != (os.getenv("SALES_DATA_KIND", "observed") == "synthetic")
            or len(data["daily"]) != 7
            or len(data["rows"]) != 1
            or data["run_id"] != catalog["run_id"]
            or totals["with_promotion"] - totals["without_promotion"]
            != totals["incremental_units"]
            or totals["with_promotion"] != sum(day["with_promotion"] for day in data["daily"])
        ):
            raise RuntimeError("Unexpected comparison")
        if os.getenv("CHECK_GENAI") == "1":
            question = "Explain one risk in the selected campaign."
            result = (
                client.post(
                    "/sales/ask",
                    headers=headers,
                    json={"question": question, "scenario": scenario},
                    timeout=210,
                )
                .raise_for_status()
                .json()
            )
            if (
                result["engine"] != "azure_openai"
                or result["status"] != "ok"
                or not result["evidence"]
                or result["evidence"][0]["data"]["totals"] != totals
            ):
                raise RuntimeError("Azure OpenAI planner did not complete the smoke check")
        print("Internal API checks passed")


if __name__ == "__main__":
    verify(sys.argv[1])
