# Put your first product into Snowflake

Start with **one product and one channel** for your own data. A checkout system knows what people bought. A campaign calendar knows when the offer was available, even on a day with no transactions. Join those two facts on product, channel and business date. A complaint survey cannot tell you how many units were sold.

## Which data can I use?

| Source | What to take | What you still need |
|---|---|---|
| Included synthetic feed | The app generates 588 rows, covering one SKU in four channels. All dates, offers and prices are included. | Nothing for the sandbox. Generate a fresh file for a live training day. |
| Your point-of-sale system, ERP or [Shopify orders export](https://help.shopify.com/en/manual/fulfillment/managing-orders/exporting-orders) | Completed lines with a stable product ID, quantity, date, channel and a unique line ID upstream | A promotion calendar and regular and offer prices. Exclude customer names, addresses and payment details. |
| [UCI Online Retail](https://archive.ics.uci.edu/dataset/352/online%2Bretail) | Public invoice lines, product codes, quantities and prices for practicing aggregation | The data lacks a confirmed offer flag. Use it for data engineering practice. Do not infer campaigns from a low price. |
| [Favorita item-level dataset](https://www.kaggle.com/competitions/favorita-grocery-sales-forecasting/data) | Store, item, date, unit sales and promotion status for historical experiments | Match the dataset terms. Select whole-unit SKUs, reconcile returns, resolve unknown days and obtain a price calendar. Use a historical cutoff. |

No public dataset is required. The example app includes a fully simulated calendar. Public sources need mapping. Do not label reconstructed prices or invented promotions as observed.

## Route A · try a CSV today

Run `bash run-sales.sh` once to create your Python environment. From the repository root in a second terminal run the commands below. The generator uses the current business date and creates a new file. Choose another path if the filename already exists.

```bash
source .venv-sales/bin/activate
export SALES_TIMEZONE=Europe/Stockholm
export SALES_CURRENCY=SEK
python -m sales_forecasting.feed generate promotion_daily.csv
python -m sales_forecasting.feed check promotion_daily.csv
```

1. Use a fresh, empty sandbox schema and select a warehouse. In [db/sandbox.sql](../db/sandbox.sql), run only the first statement. This creates `DEMO_DAILY_SALES`.
2. In [Snowsight](https://docs.snowflake.com/en/user-guide/data-load-web-ui) open **Ingestion → Add Data → Load data into a Table**. Select the generated file and the existing table. Use CSV with comma delimiter, double-quote enclosure, one header row skipped, eight columns in the same order and empty fields interpreted as NULL. Inspect the preview before loading.
3. Run the view and summary statements in the same worksheet. Expect four rows, each with 147 records, 147 dates, 140 populated quantities and seven blanks. Do not append another full snapshot to that table.
4. Run [db/check_sales_feed.sql](../db/check_sales_feed.sql). Adjust the time zone if needed. Each channel should show `147, 147, 140, 0, 0, 0`. Check the channel list independently. A missing channel cannot appear in a grouped report.
5. For Azure staging, configure `SF_DATABASE`, `SF_SCHEMA` and the read role for this view. Use the four-channel sample roster, `SALES_DATA_KIND=synthetic` and a separate private Blob container. See [Azure staging](AZURE.md). This sample covers one training date. Refresh it in a fresh schema or supply a maintained daily feed before a later run.

For a command-line import use [db/load_stage.sql](../db/load_stage.sql) in place of step 2. It creates an internal stage, uses [PUT and COPY INTO](https://docs.snowflake.com/en/user-guide/data-load-local-file-system) and validates before loading. Change the absolute local path and file name. Run the PUT using a supported local Snowflake client. Check that validation returns no errors before running the final COPY.

For a fixed, reproducible offline run, use the checked-in example. Do not use its December 2026 dates as today's input.

```bash
python -m sales_forecasting.feed compare examples/promotion-example.csv \
  --first 2026-12-18 --sku "Studio Headphones" --campaign all_days
```

## Route B · connect a business

The daily view is the point of integration. The provided Azure job reads the view. Moving upstream source records into Snowflake is a separate responsibility. Use one of the following routes with your own accounts.

| How data arrives | Suggested route |
|---|---|
| Tables already exist in Snowflake | Map your provider's fields to the two inputs below. Keep the trainer read-only. |
| Scheduled exports from SQL, ERP or an approved API | Configure an [Azure Data Factory Snowflake V2 copy activity](https://learn.microsoft.com/en-us/azure/data-factory/connector-snowflake) to land raw records in Snowflake. |
| Files arrive in Azure Blob Storage | Configure an external stage and [Snowpipe with Azure Event Grid](https://docs.snowflake.com/en/user-guide/data-load-snowpipe-auto-azure). Reconcile arrivals before marking a day complete. |

The project includes the CSV loading SQL, business view, read connector and training job. Azure Data Factory pipelines and Snowpipe event subscriptions depend on source accounts and are setup options. Neither is provisioned by the release script.

1. Preserve stable transaction line IDs and update times in the landing area. Deduplicate replays, decide how to reconcile cancellations and returns, normalize timestamps to the selling market and filter the product roster. Check household and customer identifiers are excluded from the forecast view.
2. Map the two [source table examples](../db/sales_sources.example.sql). The sample DDL describes the final input types. Check for fractional quantities **before** casting to whole-unit columns. Keep a price calendar as known before the forecast date.
3. Adapt [view.sql](../sales_forecasting/view.sql) in a new schema. Replace the literal `SEK` only after ensuring every price uses the selected currency. The view adds up completed lines then keeps every calendar date using a left join. The API has no Snowflake credentials.
4. Set `SALES_DATA_KIND=observed`, the correct market, and your approved `SALES_CATALOG` in both services. Each admitted product-channel pair must have a complete calendar. Test with the read-only preflight and a dry run before scheduling.

| Source | Example columns | Meaning |
|---|---|---|
| `POS_SALES_LINES` | `store_id, sku, sales_day, units_sold, status` | Deduplicated completed sales. Three units plus two more gives five. |
| `SALES_CALENDAR` | `store_id, sku, sales_day, finalized, promo_flag, planned_net_price, in_forecast_cohort` | One row per eligible date, even with no receipts. Mark finalized only after reconciliation. |
| `SALES_FORECAST_V` | `store_id, sku, sales_day, units, promo, net_price, currency, data_kind` | The daily result read by the training job. `store_id` is the channel key. |

### What the calendar means

| Calendar state | Receipts | Units supplied | Why |
|---|---|---:|---|
| Past, finalized | 3 and 2 completed | 5 | Actual quantity |
| Past, finalized | None after reconciliation | 0 | Confirmed zero sales |
| Past, still loading | Unknown | NULL | Stop training until complete |
| Today and next six days | Not yet closed | NULL | The target is unknown. Any actual quantity here fails the training check. |

A product needs 140 historical days and seven plans. Set the offer flag to 0 or 1 for each date and supply a positive price, even on quiet days. Missing offers and missing receipts are different problems. Stockouts can hide demand even when the recorded number of sales is correct.

## Try your own CSV without the cloud

Use the following UTF-8 header exactly. It uses `channel` in place of the view's legacy `store_id`. Whole quantities are blank on future dates. Use an ISO date, a positive price with up to four decimal places, one three-letter uppercase currency and `observed` for confirmed real data.

```text
channel,sku,sales_day,units,promo,net_price,currency,data_kind
```

For example, if your first planned date is 2026-12-18, your file must contain exactly one row per pair per day from 2026-07-31 through 2026-12-24. In the example below, substitute your channel and SKU for the industrial part. Keep company files under the ignored `private-feeds/` directory.

```bash
export SALES_CATALOG='{"B2B":["Bearing 6204"]}'
export SALES_CURRENCY=EUR
export SALES_TIMEZONE=Europe/Berlin
python -m sales_forecasting.feed check private-feeds/sales.csv --observed --first 2026-12-18
python -m sales_forecasting.feed compare private-feeds/sales.csv --observed \
  --first 2026-12-18 --sku 'Bearing 6204' --campaign weekend_only
```

These commands run locally. They do not write to Snowflake or change the running dashboard. The live API loads a published Azure snapshot. Keep a daily close and error threshold agreed with the business. Faster file ingestion alone does not change the daily training cadence.
