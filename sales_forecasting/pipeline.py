"""Training use case. Nothing here knows about SQL credentials or storage clients."""

import json
import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from .ports import ModelPublisher, Models, Pair, Predictor, SalesSource, Trainer
from .settings import FORECAST_DAYS

logger = logging.getLogger("sales.training")


@dataclass(frozen=True)
class Market:
    currency: str
    zone: ZoneInfo
    data_kind: str


# Diagram 11 | Qualify every model before promoting the batch
# flowchart TD
#   A["Recent test weeks"] --> B{"Error known and within limit?"}
#   B -->|No| C["Reject the entire run"]
#   B -->|Yes| D["Check price totals and supported scenarios"]
#   D --> E{"All values valid?"}
#   E -->|No| C
#   E -->|Yes| F["Eligible to publish"]
# End diagram
def qualify(models: Models, max_wape: float, predict: Predictor) -> float:
    if not models or not math.isfinite(max_wape) or max_wape <= 0:
        raise ValueError("Models and a positive WAPE limit are required")
    worst = 0.0
    for model in models:
        error = model["holdout"]["wape_pct"]
        if error is None or not math.isfinite(error) or error < 0 or error > max_wape:
            raise ValueError("Holdout error missing or above the approved limit")
        worst = max(error, worst)
        original = predict(model)
        if not math.isfinite(original["planned_revenue"]):
            raise ValueError("Invalid original revenue")
        if model["scenario_ok"]:
            predict(model, [0] * FORECAST_DAYS)
            predict(model, [1] * FORECAST_DAYS)
    return worst


# Diagram 12 | Training and publication are separate decisions
# flowchart TD
#   A["Read approved daily series"] --> B["Validate and fit each SKU"]
#   B --> C{"Scores and snapshot valid?"}
#   C -->|No| D["Keep current publication"]
#   C -->|Yes| E{"Publisher supplied?"}
#   E -->|No| F["Return validation report"]
#   E -->|Yes| G["Archive and conditionally replace active model"]
# End diagram
@dataclass(frozen=True)
class TrainingPipeline:
    source: SalesSource
    train: Trainer
    predict: Predictor
    validate: Callable[[bytes, datetime, set[Pair]], Models]
    clock: Callable[[], datetime]
    market: Market

    def run(
        self, catalog: set[Pair], limit: float, publisher: ModelPublisher | None = None
    ) -> dict:
        run_id = uuid4().hex
        stage = "configuration"
        try:
            start = self.clock()
            first = start.astimezone(self.market.zone).date()
            previous = None
            if publisher is not None:
                stage = "storage"
                previous = publisher.current_version()
            stage = "source"
            rows = self.source(first, catalog)
            stage = "training"
            models = self.train(rows, first, catalog)
            stage = "validation"
            worst = qualify(models, limit, self.predict)
            document = {
                "format_version": 2,
                "run_id": run_id,
                "currency": self.market.currency,
                "time_zone": self.market.zone.key,
                "data_kind": self.market.data_kind,
                "created": start.isoformat(),
                "source_rows": len(rows),
                "models": models,
            }
            raw = json.dumps(document, allow_nan=False, separators=(",", ":")).encode()
            # This second clock read catches refreshes that ran across midnight.
            self.validate(raw, self.clock(), catalog)
            report = {
                "event": "forecast_validated",
                "run_id": run_id,
                "first": first.isoformat(),
                "series": len(models),
                "rows": len(rows),
                "worst_wape_pct": worst,
                "data_kind": self.market.data_kind,
                "archive": None,
            }
            if publisher is not None:
                stage = "publication"
                path = f"runs/{first}/{run_id}.json"
                publisher.promote(path, raw, previous)
                report["archive"] = path
                report["event"] = "forecast_published"
            return report
        except Exception as error:
            logger.error(
                "forecast_failed run_id=%s stage=%s error=%s",
                run_id,
                stage,
                type(error).__name__,
            )
            raise
