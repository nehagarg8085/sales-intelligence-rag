"""Composition root for the scheduled Azure job and its read-only validation run."""

import argparse
import json

from . import model_store
from .model import forecast
from .pipeline import Market, TrainingPipeline, qualify
from .settings import business_zone, currency, data_kind, mode, required, utc_now
from .snowflake_source import read_sales
from .training import train


def check_quality(models, max_wape):
    """Compatibility wrapper for callers of the original job."""
    return qualify(models, max_wape, forecast)


def run(*, dry_run=False):
    if mode() != "azure":
        raise RuntimeError("Training publication requires SALES_MODE=azure")
    roster = model_store.expected_catalog()
    limit = float(required("MAX_WAPE_PCT"))
    pipeline = TrainingPipeline(
        source=read_sales,
        train=train,
        predict=forecast,
        validate=model_store.validate_snapshot,
        clock=utc_now,
        market=Market(currency(), business_zone(), data_kind()),
    )
    publisher = None
    if not dry_run:
        publisher = model_store.AzurePublisher()
    report = pipeline.run(roster, limit, publisher)
    print(json.dumps(report))
    return report["archive"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train and check the Snowflake sales feed")
    parser.add_argument("--dry-run", action="store_true", help="No Blob access or publication")
    options = parser.parse_args()
    try:
        run(dry_run=options.dry_run)
    except Exception as error:
        # Do not expose credentials or connection details in container logs.
        print(json.dumps({"event": "training_aborted", "error": type(error).__name__}))
        raise SystemExit(1) from None
