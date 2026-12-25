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
        if client.get("/sales/catalog").status_code != 401:
            raise RuntimeError("Unexpected unauthenticated response")
        catalog = client.get("/sales/catalog", headers=headers).raise_for_status().json()
        store, sku = catalog[0]
        response = client.post(
            "/sales/compare", headers=headers, json={"sku": sku, "retailers": [store]}
        )
        data = response.raise_for_status().json()
        if data["simulated"] or data["forecast_units"] != data["rows"][0]["forecast_units"]:
            raise RuntimeError("Unexpected comparison")
        if os.getenv("CHECK_GENAI") == "1":
            question = f"Give the planned forecast for {sku} at {store}."
            result = (
                client.post(
                    "/sales/ask", headers=headers, json={"question": question}, timeout=210
                )
                .raise_for_status()
                .json()
            )
            if (
                result["engine"] != "azure_openai"
                or result["status"] != "ok"
                or not result["evidence"]
            ):
                raise RuntimeError("Azure OpenAI planner did not complete the smoke check")
        print("Internal API checks passed")


if __name__ == "__main__":
    verify(sys.argv[1])
