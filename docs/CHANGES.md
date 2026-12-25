# Pull request review · Consolidate sales forecasting and production training

Base [feature/grocery-sales-agent · 1e5cce6](https://github.com/nehagarg8085/sales-intelligence-rag/tree/1e5cce66c0422dce70983fefab3a4c3caf173db5). This project is a proposed working tree. No remote branch, pull request, database or Azure resource was changed.

## File map

| Previous branch | New file under `sales_forecasting/` unless indicated | Reason |
|---|---|---|
| `app/grocery/cloud.py` | `snowflake_source.py`, `train_job.py` and `model_store.py` | Separate warehouse access, training and conditional publication |
| `app/grocery/model.py` | `sample_data.py`, `training.py` and `model.py` | Keep fictional data away from production. Separate learning from prediction |
| `app/grocery/view.sql` | `view.sql` | Combine closed checkout lines and the offer calendar. Detect invalid lines |
| `app/grocery/api.py` and `server.py` | `api.py` and `server.py` | Serve `/sales`, preserve the old alias and require credentials in Azure |
| `app/grocery/agent.py` | `agent.py` and `answers.py` | Split planner, executor and answer checks. Remove the duplicate trace call |
| `app/grocery/tools.py` | `tools.py` | Validate retailer, product, dates and scenarios. Link evidence to a training run |
| `app/grocery/retrieval.py` and `guidance.json` | `retrieval.py` and `guidance.json` | Rank reviewed sales guidance by topic and word matches |
| `app/grocery/index.html` | `index.html` | Preserve charts and CSV. Only table checkboxes edit promotions |
| `app/admission.py`, `agent_trace.py`, `telemetry.py` and `tool_result.py` | Same filenames | Shared request limits, results and telemetry |
| `app/agent.py`, `agent_tools.py` and `cloud.py` | `feedback_agent.py`, `feedback_tools.py` and `feedback_server.py` | Keep earlier customer feedback features under distinct names |
| Other `app/*.py` | Same filenames | Update imports without a second package |
| `app/grocery/test_*.py` | Repository `tests/` | One test command, plus pipeline, SQL and deployment checks |
| `infra/grocery/` | Repository `infra/azure/` | Separate identities, manual check, scheduled training, internal API and smoke checks |
| `Dockerfile.grocery`, `requirements-grocery.txt`, `run-grocery.sh` | Repository `Dockerfile.sales`, `requirements-sales.txt`, `run-sales.sh` | Run the forecast independently of the older vector index |
| `.github/workflows/grocery.yml` | `.github/workflows/sales.yml` | Image check and manual staging or production action from master |

## Apply on your machine

Pick the ZIP **or** the patch. The ZIP is a complete tree with no Git metadata. Extract it into a new folder to try it without affecting your checkout. For a branch comparison save your current work first. From the repository root, check that `git status --short` is empty and the branch matches the base above. Use the patch path where you saved the download.

```bash
git status --short
git rev-parse HEAD
git switch -c review/sales-forecasting
git apply --check ~/Downloads/Sales-Forecasting.patch
git apply --index ~/Downloads/Sales-Forecasting.patch
git diff --cached --stat
git diff --cached --find-renames=45%
```

`--index` stages the proposed edits, including additions and deletions. It does not commit or push. If the check fails, keep your local changes and review the files individually. The offline HTML supports source copy and shows the original branch content. When working manually, copy the new package, new files and modified root configuration first. Inspect any private changes in old files before removing the superseded paths. Avoid overlaying an extracted ZIP on the old checkout, which would leave removed files in place.

```diff
- python -m uvicorn app.grocery.server:app
+ python -m uvicorn sales_forecasting.server:app

- python -m app.grocery.cloud
+ python -m sales_forecasting.train_job --dry-run
+ python -m sales_forecasting.train_job
```

The training commands require the configured Azure job environment. The second publishes. Use a new private Blob container for the first migration. The new schema requires a run ID, format version and row count. The API rejects an old-format `sales.json`.

## Optional earlier examples

The separate document workflow can still be run with `python -m sales_forecasting.chunker`, `python -m sales_forecasting.vector_store index` and `python -m uvicorn sales_forecasting.feedback_server:app` using full dependencies. Index creation can download the embedding model. The original feedback assistant is `python -m sales_forecasting.feedback_agent`. It reads local sample documents and a fictional SQLite database. Historical images and benchmark reports in this repository describe that older app. They do not measure forecast quality. No live Medallia import is part of the sales forecast or training inputs.
