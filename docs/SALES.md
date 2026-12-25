# Follow one coffee pack through the application

Imagine you supply 450 g bags of coffee to Swedish retailers. A buyer wants a seven-day delivery estimate under the promotion calendar already agreed. The buyer also wants a comparison with a week without promotions.

## What Snowflake holds

**SKU** is the exact item or pack size. A 450 g coffee bag and a 1 kg coffee bag need separate codes. **Units** means packs sold. **SEK** means Swedish kronor. Choose one consistent level for `store_id`. The demo uses a retailer account such as ICA. A branch-level feed must be aggregated consistently if the question is about a retailer.

The example tables below illustrate the contract. The numbers are invented for this explanation. The seeded demo uses its own daily totals.

### POS_SALES_LINES · one checkout line

| store_id | sku | sales_day | units_sold | status |
|---|---|---|---:|---|
| ICA | Coffee · 450 g | 2026-12-16 | 3 | COMPLETED |
| ICA | Coffee · 450 g | 2026-12-16 | 2 | COMPLETED |
| ICA | Coffee · 450 g | 2026-12-16 | 50 | CANCELLED |

Only the first two rows count. A SQL `GROUP BY` puts rows for the same account, item and date together. `SUM` adds 3 and 2 to get 5.

### SALES_CALENDAR · one row per expected date, account and product

| sales_day | finalized | promo_flag | planned_net_price_sek | Meaning |
|---|---|---:|---:|---|
| 2026-12-16 | true | 0 | 74.90 | Sales are complete |
| 2026-12-17 | true | 0 | 74.90 | The feed is complete even though there were no receipts |
| 2026-12-18 | false | 1 | 63.67 | Future promotion with a known price |

Each row also contains `store_id`, `sku` and `in_forecast_cohort`. Only rows selected by this last flag are used. Mark the day finalized only after upstream reconciliation. If a failed checkout feed is falsely marked complete, the system cannot distinguish it from genuine zero sales.

### SALES_FORECAST_V · the job reads this result

| store_id | sku | sales_day | units | promo | net_price_sek |
|---|---|---|---:|---:|---:|
| ICA | Coffee · 450 g | 2026-12-16 | 5 | 0 | 74.90 |
| ICA | Coffee · 450 g | 2026-12-17 | 0 | 0 | 74.90 |
| ICA | Coffee · 450 g | 2026-12-18 | NULL | 1 | 63.67 |

A **left join** keeps calendar days with no matching receipts. A closed day with no lines becomes zero. `NULL` means unknown. A missing or unknown past day stops training. Positive prices are required even on days without a sale. Seven plan days have no known sales quantities. The service consumes **147 rows per product and retailer**, with 140 historical days and seven planned days. Six products at four retailers require 3,528 rows.

## Training and evaluation

Open `training.py`. A **series** means the daily numbers for one retailer and SKU, ordered by date. A **feature** is a clue available before the sale. The linear model uses time, weekday and the promotion flag. It learns weights from the past. The price is used for plan revenue only. The **baseline** answers “What if next week repeats last week?”

| Historical days | Question | What the program does |
|---|---|---|
| 1–98 | What pattern is visible so far? | Fit the first linear estimate |
| 99–126 | Which approach works better? | Predict four weeks in turn. Each week only sees earlier sales. Compare total absolute misses |
| 127–140 | How well does the selected method work on later dates? | Score two new weeks. Keep the chosen method fixed. Update available history between weeks |
| After scoring | What do we deliver? | Refit with all known history and store the latest week, parameters, prices, promotion flags and scores |

**MAE** means average absolute miss in packs per day. **WAPE** adds up absolute misses and divides by total actual packs. If actual sales were 100 and 120 while the predictions were 90 and 125, the misses were 10 and 5. MAE is 15 ÷ 2 = 7.5 packs. WAPE is 15 ÷ 220 × 100 = 6.82%. When actual sales total zero, WAPE is undefined. The cloud job rejects that batch and logs a failure. The example 25% ceiling needs calibration with your business. Once used for publication decisions, these recent weeks are a release check and do not provide an independent long-run estimate. Monitor future actuals separately.

In the seeded demo, ICA coffee averages 8.64 packs of daily error for the selected forecast and 43.64 when repeating last week. With an insufficient mix of offer days and regular days, the code declines edited plans. The same happens if weekend and offer effects cannot be separated or the baseline won. Alternative unit forecasts assume the learned historical relationship continues. Verify any large change against store closures, availability, price and seasonality before ordering.

## Why there is an agent

1. The planner reads the question and requests `compare_sales` for an exact product, accounts and scenario.
2. The executor validates the call and uses `forecast`. The tool supplies the total and its source. A second call can switch off offers.
3. `read_guidance` searches short approved paragraphs. The planner may request it to explain uncertainty. The server records each attempt once.
4. `model_output` gives the next round a smaller copy of those results and retains full source paths for the user. The history grows with each round. `usage.py` records actual provider token counts when the provider returns them.
5. `answers.py` prints numeric results from tool data. AI prose must reference existing evidence including at least one forecast and pass a digit check. This only checks the reference format and membership. Humans still need to check meaning. A failed model can leave a partial answer with a clear status.

| Kotlin idea | Python file | Example to inspect |
|---|---|---|
| Retrofit controller | `api.py` | `query` validates the incoming object |
| Repository | `snowflake_source.py` | `read_sales` owns the fixed read-only query |
| Use case | `train_job.py` | `run` calls validation, training and publication |
| Data class | `model_store.py` | `Series` checks the exact shape of one stored record |
| `when` branch | `model.py` | `if method == "linear"` and `elif` select the calculation |
| State machine | `agent.py` | `planner` proposes, `execute` runs, `finish` returns |
| JUnit test with fakes | `tests/test_production.py` | `test_train_publish_then_compare_over_http` steps through the complete Python path |

The production graph allows five tool attempts and one call per planning round. The per-process admission control permits two executing questions and at most two waiting up to five seconds. This protects CPU and model access locally. Use a gateway for tenant quotas or end-user authentication.
