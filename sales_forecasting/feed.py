"""Generate and validate a normalized CSV using the same checks as the Azure job."""

import argparse
import csv
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .model import forecast
from .model_store import expected_catalog
from .pipeline import qualify
from .ports import DailySale, Pair
from .sample_data import demo
from .scenarios import ScenarioRequest, ScenarioService
from .settings import FORECAST_DAYS, HISTORY_DAYS, business_zone, currency, setting, utc_now
from .training import train

HEADER = [
    "channel",
    "sku",
    "sales_day",
    "units",
    "promo",
    "net_price",
    "currency",
    "data_kind",
]


# Diagram 27 | Try the same input contract locally and in Snowflake
# flowchart TD
#   A["Normalized daily file"] --> B{"Approved fields and market?"}
#   B -->|No| C["Report the bad line"]
#   B -->|Yes| D["Validate the calendar and catalog"]
#   D --> E["Train locally and check error"]
#   D --> F["Load the same columns into a sandbox table"]
# End diagram
class CsvSales:
    def __init__(self, path: Path, code: str, kind: str):
        self.path = path
        self.currency = code
        self.kind = kind

    def __call__(self, first_day: date, expected_pairs: set[Pair]) -> list[DailySale]:
        maximum = len(expected_pairs) * (HISTORY_DAYS + FORECAST_DAYS)
        rows = []
        with self.path.open(encoding="utf-8-sig", newline="") as stream:
            records = csv.reader(stream, strict=True)
            if next(records, None) != HEADER:
                raise ValueError("Use this exact header: " + ",".join(HEADER))
            for fields in records:
                if len(rows) >= maximum:
                    raise ValueError("Input larger than approved calendar")
                try:
                    channel, sku, day, count, offer, price, code, kind = fields
                    if code != self.currency or kind != self.kind or offer not in ("0", "1"):
                        raise ValueError("Market, data type or offer mismatch")
                    if count and not (count.isascii() and count.isdigit()):
                        raise ValueError("Expected whole units or a blank")
                    amount = Decimal(price)
                    if not amount.is_finite() or amount.as_tuple().exponent < -4:
                        raise ValueError(
                            "Expected a finite price with up to four decimal places"
                        )
                    units = int(count) if count else None
                    rows.append(
                        (channel, sku, date.fromisoformat(day), units, int(offer), amount)
                    )
                except (ValueError, InvalidOperation) as error:
                    raise ValueError(
                        f"Invalid sales CSV at line {records.line_num}"
                    ) from error
        return rows


def example_catalog():
    from .sample_data import PRODUCTS, STORES

    return {(name, PRODUCTS[0][0]) for name in STORES}


def generate(path: Path, first_day: date):
    pairs = example_catalog()
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(HEADER)
        for row in demo(first_day):
            if row[:2] in pairs:
                writer.writerow([*row, currency(), "synthetic"])


def validate(path: Path, first: date, pairs: set[Pair], kind: str, limit: float):
    source = CsvSales(path, currency(), kind)
    rows = source(first, pairs)
    models = train(rows, first, pairs)
    worst = qualify(models, limit, forecast)
    return {
        "data_kind": kind,
        "first": str(first),
        "currency": currency(),
        "rows": len(rows),
        "pairs": len(models),
        "worst_wape_pct": worst,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["generate", "check", "compare"])
    parser.add_argument("file", type=Path)
    parser.add_argument(
        "--first", type=date.fromisoformat, help="First planned date YYYY-MM-DD"
    )
    parser.add_argument(
        "--observed", action="store_true", help="Validate your own feed using SALES_CATALOG"
    )
    parser.add_argument("--sku", help="Exact product label for compare")
    parser.add_argument(
        "--channel", action="append", help="One selected channel, repeat if needed"
    )
    parser.add_argument(
        "--campaign", choices=["all_days", "weekend_only", "planned"], default="all_days"
    )
    options = parser.parse_args()
    first = options.first or utc_now().astimezone(business_zone()).date()
    if options.action == "generate":
        if options.observed:
            parser.error("Generated data must stay synthetic")
        generate(options.file, first)
    pairs = expected_catalog() if options.observed else example_catalog()
    kind = "observed" if options.observed else "synthetic"
    limit = float(setting("MAX_WAPE_PCT", "25"))
    if options.action == "compare":
        if not options.sku:
            parser.error("compare requires --sku")
        rows = CsvSales(options.file, currency(), kind)(first, pairs)
        models = train(rows, first, pairs)
        qualify(models, limit, forecast)
        for model in models:
            model.update(
                currency=currency(), simulated=kind == "synthetic", run_id="local-file"
            )
        request = ScenarioRequest(
            sku=options.sku, channels=options.channel or [], campaign=options.campaign
        )
        report = ScenarioService(forecast).compare(models, request)
    else:
        report = validate(options.file, first, pairs, kind, limit)
    print(json.dumps(report))


if __name__ == "__main__":
    main()
