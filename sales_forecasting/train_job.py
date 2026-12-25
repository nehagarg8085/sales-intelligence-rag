"""Azure Container Apps Job entry point. The web API never trains on live data."""

import json
import logging
import math
from uuid import uuid4

from . import model_store
from .model import forecast
from .settings import STOCKHOLM, mode, required, utc_now
from .snowflake_source import read_sales
from .training import train

logger = logging.getLogger("sales.training")


# Diagram 11 | Gate each retailer and product before promoting the batch
# flowchart TD
#   A["Holdout results"] --> B{"WAPE defined and within approved limit?"}
#   B -->|No| C["Reject the entire run"]
#   B -->|Yes| D["Exercise original plan and supported alternatives"]
#   D --> E{"All forecasts valid?"}
#   E -->|No| C
#   E -->|Yes| F["Eligible to publish"]
# End diagram
def check_quality(models, max_wape):
    if not math.isfinite(max_wape) or max_wape <= 0:
        raise ValueError("Invalid WAPE limit")
    worst = 0.0
    for model in models:
        error = model["holdout"]["wape_pct"]
        if error is None or not math.isfinite(error) or error > max_wape:
            raise ValueError("Holdout error missing or above the approved limit")
        worst = max(error, worst)
        original = forecast(model)
        if not math.isfinite(original["planned_sales_sek"]):
            raise ValueError("Invalid original revenue")
        if model["scenario_ok"]:
            forecast(model, [0] * 7)
            forecast(model, [1] * 7)
    return worst


# Diagram 12 | Daily Azure training pipeline
# flowchart TD
#   A["Azure job starts"] --> B["Remember current Blob version"]
#   B --> C["Read 140 historical and 7 planned days"]
#   C --> D["Validate and train each series"]
#   D --> E["Verify quality and snapshot"]
#   E -->|Release| F["Archive and conditionally promote"]
#   E -->|Dry run| H["Log scores without writing"]
#   E -->|Failed checks| G["Exit with failure and keep last publication"]
# End diagram
def run(*, dry_run=False):
    if mode() != "azure":
        raise RuntimeError("Training publication requires SALES_MODE=azure")
    run_id = uuid4().hex
    stage = "configuration"
    try:
        start = utc_now()
        first_day = start.astimezone(STOCKHOLM).date()
        catalog = model_store.expected_catalog()
        ceiling = float(required("MAX_WAPE_PCT"))
        store = model_store.blob()
        version = model_store.current_version(store)
        stage = "snowflake"
        rows = read_sales(first_day, catalog)
        stage = "training"
        models = train(rows, first_day, catalog)
        stage = "validation"
        worst = check_quality(models, ceiling)
        candidate = {
            "format_version": 1,
            "run_id": run_id,
            "created": start.isoformat(),
            "source_rows": len(rows),
            "models": models,
        }
        raw = json.dumps(candidate, allow_nan=False, separators=(",", ":")).encode()
        # Re-check today's business date if training ran across midnight.
        model_store.validate_snapshot(raw, utc_now(), catalog)
        if dry_run:
            print(
                json.dumps(
                    {
                        "event": "forecast_validated",
                        "run_id": run_id,
                        "series": len(models),
                        "rows": len(rows),
                        "worst_wape_pct": worst,
                    }
                )
            )
            return None
        stage = "publication"
        archive_name = f"runs/{first_day}/{run_id}.json"
        archive = model_store.container().get_blob_client(archive_name)
        model_store.publish(store, archive, raw, version)
        print(
            json.dumps(
                {
                    "event": "forecast_published",
                    "run_id": run_id,
                    "first": str(first_day),
                    "series": len(models),
                    "rows": len(rows),
                    "worst_wape_pct": worst,
                }
            )
        )
        return archive_name
    except Exception as error:
        logger.error(
            "forecast_failed run_id=%s stage=%s error=%s", run_id, stage, type(error).__name__
        )
        raise


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Train and check the Snowflake sales feed")
    parser.add_argument(
        "--dry-run", action="store_true", help="Validate without publishing blobs"
    )
    options = parser.parse_args()
    try:
        run(dry_run=options.dry_run)
    except Exception:
        # Connector exceptions can contain sensitive operational details.
        raise SystemExit(1) from None
