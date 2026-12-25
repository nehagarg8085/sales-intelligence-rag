"""Pair comparable forecasts on the same seven dates and the same model release."""

from collections.abc import Callable
from datetime import date, timedelta
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from .economics import Pricing, contributions
from .ports import Models, Predictor
from .selection import promotion_calendar, select_models
from .settings import FORECAST_DAYS, MAX_SERIES

type Label = Annotated[str, Field(min_length=1, max_length=128)]
type Flag = Annotated[StrictInt, Field(ge=0, le=1)]
type CalendarPolicy = Callable[[dict], list[int]]


class ScenarioRequest(BaseModel):
    """Empty channels means every approved channel carrying this SKU."""

    model_config = ConfigDict(extra="forbid")
    sku: Label
    channels: list[Label] = Field(default_factory=list, max_length=MAX_SERIES)
    campaign: str = Field(default="all_days", min_length=1, max_length=40)
    calendar: list[Flag] | None = Field(
        default=None, min_length=FORECAST_DAYS, max_length=FORECAST_DAYS
    )
    pricing: Pricing | None = None
    expected_run_id: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def check_calendar(self):
        if (self.campaign == "custom") != (self.calendar is not None):
            raise ValueError("Only a custom campaign requires a seven-day calendar")
        if self.calendar is not None and not any(self.calendar):
            raise ValueError("Choose at least one promotional day")
        return self


class ChangedRelease(Exception):
    """The dashboard was loaded from an older model."""


def all_days(model):
    return [1] * FORECAST_DAYS


def planned(model):
    return list(model["plan"])


def weekend(model):
    return promotion_calendar(date.fromisoformat(model["first"]), "weekend_only")


DEFAULT_POLICIES = {"all_days": all_days, "planned": planned, "weekend_only": weekend}


def difference(with_offer: int, without: int) -> dict:
    change = with_offer - without
    percent = None
    if without > 0:
        percent = round(100 * change / without, 2)
    return {
        "with_promotion": with_offer,
        "without_promotion": without,
        "incremental_units": change,
        "change_pct": percent,
    }


# Diagram 29 | Estimate promotion and no promotion as a pair
# flowchart TD
#   A["One SKU, date range and model version"] --> B{"Every selected channel eligible?"}
#   B -->|No| C["Decline partial comparisons"]
#   B -->|Yes| D["Predict selected offer days"]
#   B -->|Yes| E["Predict identical dates with offers off"]
#   D --> F["Add units across channels"]
#   E --> F
#   F --> G["Compute one difference and percentage"]
# End diagram
class ScenarioService:
    def __init__(self, predict: Predictor, policies: dict[str, CalendarPolicy] | None = None):
        self.predict = predict
        self.policies = dict(DEFAULT_POLICIES if policies is None else policies)

    def _calendar(self, request: ScenarioRequest, model: dict) -> list[int]:
        if request.calendar is not None:
            return list(request.calendar)
        policy = self.policies.get(request.campaign)
        if policy is None:
            raise ValueError("Unknown campaign type")
        return policy(model)

    def _channel_forecasts(self, item: dict, request: ScenarioRequest):
        if not item["scenario_ok"]:
            raise ValueError(
                "The selected channels lack enough promotion evidence for this comparison"
            )
        flags = self._calendar(request, item)
        if len(flags) != FORECAST_DAYS or any(
            type(flag) is not int or flag not in (0, 1) for flag in flags
        ):
            raise ValueError("Invalid promotion policy")
        with_offer = self.predict(item, flags)
        without = self.predict(item, [0] * FORECAST_DAYS)
        for result in (with_offer, without):
            quantities = [row["units"] for row in result["daily"]]
            if (
                len(quantities) != FORECAST_DAYS
                or any(type(q) is not int or q < 0 for q in quantities)
                or sum(quantities) != result["units"]
            ):
                raise ValueError("Inconsistent daily forecast")
        return flags, with_offer, without

    def compare(self, models: Models, request: ScenarioRequest) -> dict:
        selected = select_models(models, request.sku, request.channels)
        reference = selected[0]
        run = reference.get("run_id") or "demo"
        code = reference.get("currency", "SEK")
        simulated = reference.get("simulated", run == "demo")
        if request.expected_run_id is not None and request.expected_run_id != run:
            raise ChangedRelease()
        first = date.fromisoformat(reference["first"])
        daily_on = [0] * FORECAST_DAYS
        daily_off = [0] * FORECAST_DAYS
        offer_volume = 0
        active = [0] * FORECAST_DAYS
        rows = []
        for item in selected:
            if (
                (item.get("run_id") or "demo") != run
                or item.get("currency", "SEK") != code
                or item.get("simulated", run == "demo") != simulated
            ):
                raise ValueError("Cannot combine different releases or markets")
            flags, with_offer, without = self._channel_forecasts(item, request)
            for i, flag in enumerate(flags):
                quantity = with_offer["daily"][i]["units"]
                daily_on[i] += quantity
                daily_off[i] += without["daily"][i]["units"]
                if flag:
                    active[i] += 1
                    offer_volume += quantity
            row = difference(with_offer["units"], without["units"])
            row.update(
                channel=item["store"],
                calendar=flags,
                source_id=f"{run}/{first}/{item['store']}/{request.sku}",
                method=item["method"],
                mae=item["holdout"]["mae"],
                wape_pct=item["holdout"]["wape_pct"],
                baseline_mae=item["baseline"]["mae"],
            )
            rows.append(row)
        if not any(active):
            raise ValueError(
                "The selected plan has no promotion days. Choose another campaign."
            )
        daily = []
        for index in range(FORECAST_DAYS):
            point = difference(daily_on[index], daily_off[index])
            point["day"] = (first + timedelta(days=index)).isoformat()
            point["channels_on_offer"] = active[index]
            daily.append(point)
        # Compute the aggregate percentage from quantities, never by averaging channel percentages.
        totals = difference(sum(daily_on), sum(daily_off))
        money = None
        if request.pricing is not None:
            money = contributions(
                request.pricing, sum(daily_off), offer_volume, sum(daily_on) - offer_volume
            )
        return {
            "sku": request.sku,
            "campaign": request.campaign,
            "currency": code,
            "first": str(first),
            "last": daily[-1]["day"],
            "run_id": run,
            "simulated": simulated,
            "totals": totals,
            "daily": daily,
            "rows": rows,
            "contribution": money,
            "interpretation": "Modeled difference for the same dates. Causal impact and price elasticity are not established.",
        }
