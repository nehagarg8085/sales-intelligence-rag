"""Both FastAPI and the agent use this same read-only comparison."""

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .model import forecast


class Comparison(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str = Field(min_length=1, max_length=128)
    retailers: list[str] = Field(default_factory=list, max_length=500)
    scenario: Literal["planned", "no_promotions", "weekend_only"] = "planned"


def select_models(models, sku, retailers):
    if not isinstance(retailers, list):
        raise ValueError("Retailers must be a list of strings")
    for retailer in retailers:
        if not isinstance(retailer, str):
            raise ValueError("Invalid retailer")
    wanted = set(retailers)
    if len(wanted) != len(retailers):
        raise ValueError("Duplicate retailer")
    selected = []
    seen = set()
    for item in models:
        store = item["store"]
        if item["sku"] != sku or (wanted and store not in wanted):
            continue
        if store in seen or (selected and item["first"] != selected[0]["first"]):
            raise ValueError("Cannot combine duplicate or misaligned forecasts")
        seen.add(store)
        selected.append(item)
    if not selected or (wanted and seen != wanted):
        raise ValueError("Unknown retailer or SKU. Use the authorized catalog.")
    return selected


def promotion_calendar(first, scenario):
    if scenario == "planned":
        return None
    if scenario == "no_promotions":
        return [0] * 7
    if scenario == "weekend_only":
        flags = []
        for index in range(7):
            day = first + timedelta(days=index)
            flags.append(int(day.weekday() >= 5))
        return flags
    raise ValueError("Unsupported scenario")


# Diagram 14 | Compare the same product across the same seven dates
# flowchart TD
#   A["SKU and selected retailers"] --> B{"Complete matching week?"}
#   B -->|No| C["Reject partial totals"]
#   B -->|Yes| D["Compute each original forecast"]
#   D --> E["Apply the requested offer calendar"]
#   E --> F["Sum units and subtract the plan"]
#   E -->|Unsupported| C
# End diagram
def compare_sales(models, *, sku, retailers, scenario, mode):
    if mode not in ("demo", "azure"):
        raise ValueError("Unsupported data mode")
    selected = select_models(models, sku, retailers)
    first = date.fromisoformat(selected[0]["first"])
    plan = promotion_calendar(first, scenario)
    rows = []
    total_units = 0
    total_change = 0
    for item in selected:
        original = forecast(item)
        units = original["units"]
        if plan is not None and plan != item["plan"]:
            units = forecast(item, plan)["units"]
        change = units - original["units"]
        total_units += units
        total_change += change
        source = f"{mode}/{first}/{item['store']}/{sku}"
        if mode == "azure" and "run_id" in item:
            source += "/" + item["run_id"]
        rows.append(
            {
                "retailer": item["store"],
                "mae": item["holdout"]["mae"],
                "baseline_mae": item["baseline"]["mae"],
                "forecast_units": units,
                "change_vs_plan": change,
                "last_week_units": original["last_week"],
                "original_revenue_sek": original["planned_sales_sek"],
                "source_id": source,
            }
        )
    rows.sort(key=lambda row: (-row["forecast_units"], row["retailer"]))
    return {
        "simulated": mode == "demo",
        "first": first.isoformat(),
        "last": (first + timedelta(days=6)).isoformat(),
        "sku": sku,
        "scenario": scenario,
        "forecast_units": total_units,
        "change_vs_plan": total_change,
        "rows": rows,
    }


def tool_schema(models):
    return {
        "type": "function",
        "name": "compare_sales",
        "description": "Forecast a product for the published seven days. Use exact catalog labels. Empty retailers selects all. Report the simulation flag and dates. Revenue applies only to original plans.",
        "parameters": {
            "type": "object",
            "properties": {
                "sku": {"type": "string", "enum": sorted({m["sku"] for m in models})},
                "retailers": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": sorted({m["store"] for m in models}),
                    },
                },
                "scenario": {
                    "type": "string",
                    "enum": ["planned", "no_promotions", "weekend_only"],
                },
            },
            "required": ["sku", "retailers", "scenario"],
            "additionalProperties": False,
        },
        "strict": True,
    }
