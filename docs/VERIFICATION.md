# Verification and release criteria

## Local checks

The proposed tree passed 97 Python tests on Python 3.12. The suite includes the earlier document service. To reproduce from the root, use a clean shell without production settings.

```bash
python3.12 -m venv .venv-checks
source .venv-checks/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -s tests -v
python scripts/build_diagrams.py --check
python -m sales_forecasting.feed check examples/promotion-example.csv --first 2026-12-18
python -m scripts.build_showcase Promotion-Scenario-Planner.html
```

| Area | Checks performed |
|---|---|
| Data | Calendar continuity, duplicates, unknown future sales, bad prices, exact roster, source type and currency. SQLite executes the portable sandbox and daily views. The Snowflake cursor is simulated. |
| Forecast | Training with earlier dates only, previous-week comparison, held-out error, baseline fallback and unsupported offer scenarios |
| Scenario and economics | Exact paired totals, mixed offer days, zero denominators, inconsistent series, model version changes and one-time campaign spend |
| Publication | Dry runs, complete snapshots, stale models, version checks, concurrent writers and storage failures using simulated cloud I/O |
| API and analyst | Auth before data access, oversized requests, validation, bounded tools, evidence-only response, attribution and usage accounting. Model responses are simulated. |
| Web | Live local API and standalone demo checked in Chromium on desktop and a phone-sized viewport. Exercise channel changes, export, custom schedule, prices and local evidence. |
| Release | Template rendering and script control flow checked with a local Azure CLI stand-in. Production configuration rejects synthetic data when the production target is selected. |

## Debug in VS Code

After `bash run-sales.sh` has created the environment, stop the server with Ctrl+C. Choose **Python: Select Interpreter** and select `.venv-sales/bin/python`. Add this launch configuration to `.vscode/launch.json` or merge the object into your existing configurations.

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "Debug promotion planner",
      "type": "debugpy",
      "request": "launch",
      "module": "uvicorn",
      "args": ["sales_forecasting.server:app", "--host", "127.0.0.1", "--port", "8000"],
      "env": {"SALES_MODE": "demo", "SALES_USE_GENAI": "0"},
      "justMyCode": true
    }
  ]
}
```

Set breakpoints in `api.scenarios`, `ScenarioService.compare`, `forecast`, `contributions` and `agent.investigate`. Press F5 and open [the dashboard](http://127.0.0.1:8000/sales/). Switch schedules first and then ask the analyst. To see training on the first request, place a breakpoint in `training.train_one` before opening the dashboard. The demo caches fitted models for the life of the process.

## Still required before release

- Build and start the Docker image. Check readiness, unauthenticated access and a known response. The [sales workflow](../.github/workflows/sales.yml) includes the image test.
- Reconcile a real, approved sales extract with source totals. Test missing batches, price corrections, time-zone boundaries and late data. Backtest across seasonal peaks and review the acceptable error per channel.
- Validate Snowflake permissions and cost controls, Azure networking, secrets, managed identities, Blob access, deployment and same-day rollback in staging.
- Verify real Azure OpenAI tool calling, evidence quality, rate limits, cost and fallback behavior on reviewed questions. Review prompts and logs for sensitive information.
- Load-test the intended channel count, concurrent traffic and daily refresh deadline. Set alerts for missed publication, failure rate, model error and slow responses. Test authentication and per-user entitlements at the gateway.

No live cloud credentials, real business records or Docker daemon were used for this local verification. The synthetic results cannot establish real accuracy or a business benefit. See [Azure rollout](AZURE.md) for the environment-specific steps.
