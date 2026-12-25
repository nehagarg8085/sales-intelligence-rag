# Promotion Scenario Planner

**Would you run a promotion if it sold more units but earned less per order?** This app compares seven days of demand for one product with an offer and with the offer switched off. Planners can change the calendar, inspect each sales channel and estimate how much contribution remains after unit costs and campaign spend.

![Simulated headphones campaign. Volume rises by 2,087 units and contribution falls by 44,695 SEK.](assets/promotion-preview.svg)

## Run the demo

Use Python 3.12 and Bash from the repository root. The first run downloads dependencies into a dedicated virtual environment. Local mode uses simulated data and a rule-based analyst.

```bash
bash run-sales.sh
```

Open [the planner](http://127.0.0.1:8000/sales/). Start with **Studio Headphones → All channels → Full week**. Try **Weekend**, then **Custom**. Switch to a cordless drill or an office chair. You can also run `docker compose -f compose.sales.yaml up --build`.

For a shareable offline HTML demo, in a second terminal run the following after setup.

```bash
source .venv-sales/bin/activate
python -m scripts.build_showcase Promotion-Scenario-Planner.html
```

## How it works

```mermaid
flowchart TD
  A["Completed sales"] --> C["Snowflake daily view"]
  B["Campaign calendar"] --> C
  C --> D["Azure Container Apps training job"]
  D --> E{"Data and error checks pass?"}
  E -->|No| F["Stop publication"]
  E -->|Yes| G["Versioned model in private Blob storage"]
  G --> H["FastAPI scenario service"]
  H --> I["Dashboard and CSV"]
  H --> J["LangGraph analyst"]
  K["Approved guidance"] --> J
  J --> L["Cited explanation via Azure OpenAI"]
```

| Component | Decision it owns |
|---|---|
| [Daily feed](docs/SNOWFLAKE.md) | Which units and promotion flags are known for this product, channel and business date? |
| [Training](sales_forecasting/training.py) | Which performs better on earlier weeks, a linear model or repeating last week? |
| [Pipeline](sales_forecasting/pipeline.py) | Can the complete catalog be published with this error rate and date? |
| [Scenario service](sales_forecasting/scenarios.py) | What changes if the same SKU and dates are forecast twice with different promotion flags? |
| [Contribution](sales_forecasting/economics.py) | How much remains after applying the selected prices, costs and campaign spend? |
| [Agent](sales_forecasting/agent.py) | What can the approved evidence explain? Python owns the numbers. |

## Call the API

```bash
curl -fsS http://127.0.0.1:8000/sales/v1/scenarios \
  -H 'Content-Type: application/json' \
  -d '{"sku":"Studio Headphones","channels":["Direct","Marketplace"],"campaign":"weekend_only"}'
```

`GET /sales/v1/catalog` lists products, eligible channels and the forecast version. `POST /sales/ask` accepts a question with an optional scenario. The [worked example](docs/SALES.md) explains these requests, model limits and opt-in Azure OpenAI configuration.

## Use your own product

Use a stable identifier such as a part number. Each channel and SKU needs 140 complete historical days and seven planned dates. A single deployment uses one reporting currency and time zone. Start with the included CSV, then map your sales and promotion systems in [the Snowflake walkthrough](docs/SNOWFLAKE.md).

The forecast estimates an association with an offer being active. It cannot establish that a campaign caused extra sales. Discount depth does not change the unit prediction. The optional prices are independent planning assumptions. Check stock, campaign overlap and input quality before acting.

## Engineering guide

- [Git changes, SOLID design and migration](docs/CHANGES.md)
- [30 diagrams generated from source comments](docs/BUSINESS_LOGIC.md)
- [Tests, debug steps and deployment checks](docs/VERIFICATION.md)
- [Azure staging, monitoring and recovery](docs/AZURE.md)
- [Portfolio demo and post draft](docs/SHOWCASE.md)

The Azure configuration targets an internal planning service with a daily refresh. Live connector checks, image verification, workload testing and environment approval are release gates. The service rejects stale snapshots at business midnight. Expect a gap until fresh training finishes.
