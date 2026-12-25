# Review and apply the changes

Based on [feature/production-sales-forecasting at 8f3e074](https://github.com/nehagarg8085/sales-intelligence-rag/tree/8f3e0743802c59de5d1066801dd77098889608e4). The suggested project name is **Promotion Scenario Planner**. The Python package stays `sales_forecasting` so existing import paths continue to work.

## In VS Code

Open the existing repository and choose **Terminal → New Terminal**. Save your work. Start with a clean working tree and verify the commit before applying the patch. These commands assume macOS or Linux and a download in your Downloads folder.

```bash
git status --short
git switch feature/production-sales-forecasting
git rev-parse HEAD
```

The expected commit is `8f3e0743802c59de5d1066801dd77098889608e4`. If you have later changes, review their overlap in a separate worktree before continuing.

```bash
git switch -c feature/promotion-scenarios
git apply --check "$HOME/Downloads/Promotion-Planner.patch"
git apply --index "$HOME/Downloads/Promotion-Planner.patch"
git diff --cached --stat
bash run-sales.sh
```

Run each command after the previous one has succeeded. **Source Control → Staged Changes** shows the complete diff. No commit or push is part of this process. The ZIP contains the complete proposed tree for an independent local run. Use one installation method per directory.

## Read in this order

| Path | Previous behavior | Proposed behavior |
|---|---|---|
| [scenarios.py](../sales_forecasting/scenarios.py) | An analyst could request scenarios in separate calls | One request returns two forecasts for the same model, dates, channels and SKU |
| [economics.py](../sales_forecasting/economics.py) | Revenue on the original plan | Optional contribution under explicit pricing, with the campaign expense applied once |
| [feed.py](../sales_forecasting/feed.py) | Cloud setup needed to exercise the input shape | Generate a CSV, validate a real file or run a local comparison |
| [pipeline.py](../sales_forecasting/pipeline.py) | One job assembled and executed the workflow | Dependencies are supplied by the job. A dry run needs no storage client |
| [agent.py](../sales_forecasting/agent.py) | Questions used a free-form comparison tool | The dashboard passes its selection and the API recomputes the evidence |
| [dashboard.js](../sales_forecasting/dashboard.js) | Product-specific retail dashboard | Configurable channels, calendars, explicit prices, CSV and explanations |
| [Azure template](../infra/azure/render.py) | One market and old snapshots | Market and data type configuration, version checks and a production release guard |

## SOLID through a Kotlin lens

| Principle | What to look for | Kotlin analogy |
|---|---|---|
| Single responsibility | `contributions` only computes money. `ScenarioService` only coordinates the comparison. `api.py` handles HTTP. | Separate use cases and controller |
| Open/closed | Pass a new named calendar policy to the service. The aggregation and price formulas stay unchanged. | Strategy registry |
| Liskov substitution | `CsvSales` and `read_sales` satisfy the same callable contract. Both supply rows to the same date, quantity and roster checks. | Interchangeable repository implementations |
| Interface segregation | A reader can fetch models without a publish method. The publisher only needs version lookup and promotion. | Focused interfaces |
| Dependency inversion | `TrainingPipeline` accepts source, trainer, prediction function, validator, clock and optional publisher. `train_job.py` wires cloud adapters. | Constructor injection without a DI framework |

Read [ports.py](../sales_forecasting/ports.py) as a set of Kotlin interfaces. A Python `Protocol` is satisfied by matching methods. A function can satisfy a protocol with `__call__`. Here is an extension in a Python session at the project root.

```python
from sales_forecasting.model import forecast
from sales_forecasting.scenarios import DEFAULT_POLICIES, ScenarioService

def opening_days(model):
    return [1, 1, 0, 0, 0, 0, 0]

policies = dict(DEFAULT_POLICIES)
policies["opening_days"] = opening_days
service = ScenarioService(forecast, policies)
```

Wire the new service in `api.scenario_service` to enable the named option in HTTP. The existing custom calendar already supports these exact seven flags. A new button requires a UI change.

## Migration checklist

1. Use `SALES_CATALOG` with channel keys and arrays of exact product IDs. Keep `SALES_CURRENCY`, `SALES_TIMEZONE` and `SALES_DATA_KIND` consistent across the job and API. Demo data stays marked synthetic.
2. Create a separate schema for the new view. Rename the old price projection to `net_price` and include `currency` and `data_kind`. The original `store_id` column now represents a channel. Review [source mapping](SNOWFLAKE.md).
3. Use a fresh private Blob container for version 2. Keep the previous release and its container intact during staging. Version 1 snapshots fail validation.
4. Direct clients to `/sales/v1/scenarios` using `channels`. The earlier `/sales/compare` still accepts `retailers`. The old URL alias, configuration fallbacks and document assistant remain for existing callers. The dedicated forecast entry point only mounts the sales application.
5. Confirm at least one channel supports promotion comparisons. Test preflight, smoke tests, access controls and rollback before switching traffic. See [Azure rollout](AZURE.md).
