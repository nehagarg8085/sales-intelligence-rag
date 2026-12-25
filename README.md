# Sales forecasting for Swedish retailers

A supplier has seven days to plan coffee deliveries. How many packs might ICA, Coop, Lidl and Willys sell with the agreed promotions? What changes if the retailer cancels an offer? The dashboard, API and agent use the same Python forecast.

**Start locally with Python 3.12** on macOS or Linux from this folder.

```bash
bash run-sales.sh
```

Open [the planner](http://127.0.0.1:8000/sales/) or [the API docs](http://127.0.0.1:8000/sales/docs). Enter “Compare coffee at ICA and Coop with and without promotions.” The first run installs the sales dependencies into `.venv-sales`. Stop with Ctrl+C. The default demo uses fictional data and a local rule-based planner. It needs no cloud credentials. Keep demo mode on localhost.

| Coffee · 450 g, 18–24 Dec 2026 | Planned packs | No offers | Difference |
|---|---:|---:|---:|
| ICA | 1,982 | 1,830 | −152 |
| Coop | 1,793 | 1,626 | −167 |
| Total | 3,775 | 3,456 | −319 |

These are simulated results. The difference helps a supplier review stock allocation. It cannot establish that promotions caused sales or increased profit. Only the original plan has prices, so edited plans forecast units only. The model omits holidays, stockouts and substitution.

## Application design

```mermaid
flowchart TD
  A["Snowflake checkout lines"] --> C["Daily sales view"]
  B["Offer and price calendar"] --> C
  C --> D["Azure Container Apps training job"]
  D --> E{"Complete data and acceptable error?"}
  E -->|No| F["Log failure and retain active model"]
  E -->|Yes| G["Archive and publish in private Blob Storage"]
  G --> H["Internal Python API"]
  H --> I["Dashboard and comparisons"]
  H --> J["LangGraph planner"]
  J --> K["Read-only comparison and guidance tools"]
  K --> J
  J --> L["Cited interpretation with verified totals"]
```

Azure runs the model fitting inside a scheduled Container Apps Job. The job reads a bounded window of rows into memory, fits one model per retailer and product and saves a versioned JSON file. It never gives the language model database access. The web app loads a verified file and uses Azure OpenAI to choose tools and explain results. The local demo runs the same graph with a scripted planner. The API serves the current Stockholm day only.

## Read the project like a pull request

| Start here | What to look for |
|---|---|
| [Change map](docs/CHANGES.md) | How the two former code locations became one package, paths to copy and changed behaviour |
| [Data and model walkthrough](docs/SALES.md) | Receipt lines, daily totals, features, training, MAE, WAPE and the two coffee forecasts |
| [Business diagrams](docs/BUSINESS_LOGIC.md) | Rendered Mermaid from the comment blocks in Python, SQL and the dashboard |
| [Azure and Snowflake setup](docs/AZURE.md) | Source contract, identities, secrets, dry run, release, monitoring and recovery |
| [Local checks](docs/VERIFICATION.md) | Checks performed and tests still required in your environment |

## Run and debug

In VS Code select `.venv-sales/bin/python` as the interpreter. Press F5 with **Sales forecast · offline**. Use **Sales forecast · debug training offline** to step through a simulated Azure job. The latter runs one test and exits. Place a breakpoint in `train_job.run` or `training.train_one` for training and `agent.investigate` for a question. The demo caches trained models, so restart the process to hit the training breakpoint again.

Using a normal virtual environment on any platform also works. Windows users can activate `.venv-sales\Scripts\Activate.ps1` and set `$env:SALES_MODE="demo"` and `$env:SALES_USE_GENAI="0"` in PowerShell.

```bash
python3.12 -m venv .venv-sales
source .venv-sales/bin/activate
python -m pip install -r requirements-sales.txt
SALES_MODE=demo SALES_USE_GENAI=0 python -m uvicorn sales_forecasting.server:app --reload --host 127.0.0.1
```

For a container demo run `docker compose -f compose.sales.yaml up --build`. The independent sales image uses `Dockerfile.sales`. The original `Dockerfile` and `compose.yaml` remain for the optional document service.

To use Azure OpenAI with simulated data, supply `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_DEPLOYMENT` and `AZURE_OPENAI_API_KEY` privately, then run `SALES_USE_GENAI=1 bash run-sales.sh`. This sends questions, catalog labels and evidence to the configured deployment and may incur charges. Check `engine`, `status` and `metrics` under **Sources and tool calls**. Demo mode otherwise makes zero model calls.

```bash
curl -fsS http://127.0.0.1:8000/sales/compare \
  -H 'Content-Type: application/json' \
  -d '{"sku":"Coffee · 450 g","retailers":["ICA","Coop"],"scenario":"no_promotions"}'
```

| Endpoint | Purpose |
|---|---|
| `GET /health` | Process liveness |
| `GET /ready` | Check configuration and a current model, no sales returned |
| `GET /sales/catalog` and `GET /sales/portfolio` | Approved products and per-day dashboard data |
| `POST /sales/forecast` | One store and SKU with an optional seven-element 0/1 offer plan starting on the first forecast date |
| `POST /sales/compare` | Same week and SKU, with `planned`, `no_promotions` or `weekend_only` |
| `POST /sales/ask` | One question with evidence, trace, model usage and result status |

## Test the whole repository

Use a Python 3.12 environment. The full requirements include ChromaDB for the archived document workflow.

```bash
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -s tests -v
python scripts/build_diagrams.py --check
```

The old `/grocery/` URL remains a compatibility alias. Python imports now start with `sales_forecasting`. No remote deployment is triggered by running the demo. See [the rollout guide](docs/AZURE.md) before connecting real data.
