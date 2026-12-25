# Verification and remaining release checks

This is the proposed tree for `feature/grocery-sales-agent` at `1e5cce66c0422dce70983fefab3a4c3caf173db5`. The GitHub repository was read only.

| Local check | What was exercised |
|---|---|
| Clean Python 3.12 installs | Sales-only and full dependencies, `pip check` |
| Unit and integration suite | 63 passing tests, including the migrated branch tests |
| Source SQL | Executed the view with SQLite fixtures. Confirmed aggregation, cancellation, genuine zero, unclosed data and a full daily calendar through training |
| Model | Reproduced seeded coffee forecasts and tested all 128 seven-day promotion calendars for the ICA fixture |
| Job and API | Replaced external calls and clock, executed the real Python job, verified saved bytes and served a protected comparison through FastAPI |
| Failure paths | Tested stale snapshot, missing retailer, invalid history, quality rejection, concurrent publication, API authentication and planner capacity |
| Agent | Tested the SDK with mock HTTP transport, citation checks, limits, tool accounting and input token growth |
| Browser | Started the service locally, opened the dashboard in Chromium, checked totals, toggled offers, submitted a question and exported 28 daily rows plus a header |
| Delivery | Generated ARM JSON, checked resource separation and simulated successful and failed deployment flows with a local Azure CLI stub |

## Reproduce

```bash
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -s tests -v
python -m unittest tests.test_production.PipelineTests.test_train_publish_then_compare_over_http -v
python scripts/build_diagrams.py --check
```

The failure tests intentionally emit a few error events. Use the final `OK` from unittest to assess the suite. All recorded training events in these local tests use simulated connectors.

## Before live use

Docker, Azure CLI and real cloud credentials were unavailable in the build environment. Run the image check, ARM validation, real Snowflake preflight, dry run and authenticated smoke checks described in [AZURE.md](AZURE.md). Verify the user access boundary, data entitlement, infrastructure costs, model limits, forecast accuracy, expected nightly gap, monitoring alerts and restore procedure with the service owner. Run a load test against the intended catalog size. No actual retailer sales, paid jobs or live Azure OpenAI responses were used.
