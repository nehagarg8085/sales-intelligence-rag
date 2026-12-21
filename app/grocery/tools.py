"""Read-only forecast tools. The caller supplies authorized models and the data mode."""

from datetime import date, timedelta
from .model import forecast


def compare_sales(models, *, sku, retailers, scenario, mode):
    """Evaluate one product over a common week. An empty retailer list means all."""
    if mode not in ("demo", "azure") or scenario not in (
        "planned",
        "no_promotions",
        "weekend_only",
    ):
        raise ValueError("Unsupported data mode or scenario")
    if not isinstance(retailers, list) or not all(
        isinstance(x, str) for x in retailers
    ):
        raise ValueError("Retailers must be a list of strings")
    selected = [
        m
        for m in models
        if m["sku"] == sku and (not retailers or m["store"] in retailers)
    ]
    stores = {m["store"] for m in selected}
    if not selected or (retailers and stores != set(retailers)):
        raise ValueError("Unknown retailer or SKU. Use the authorized catalog.")
    if len(selected) != len(stores) or len({m["first"] for m in selected}) != 1:
        raise ValueError("Cannot combine duplicate or misaligned forecasts")
    first = date.fromisoformat(selected[0]["first"])
    plan = {
        "planned": None,
        "no_promotions": [0] * 7,
        "weekend_only": [
            int((first + timedelta(days=i)).weekday() >= 5) for i in range(7)
        ],
    }[scenario]
    rows = []
    for m in selected:
        original = forecast(m)
        planned = original if plan is None or plan == m["plan"] else forecast(m, plan)
        rows.append(
            {
                "retailer": m["store"],
                "mae": m["holdout"]["mae"],
                "baseline_mae": m["baseline"]["mae"],
                "forecast_units": planned["units"],
                "change_vs_plan": planned["units"] - original["units"],
                "last_week_units": original["last_week"],
                "original_revenue_sek": original["planned_sales_sek"],
                "source_id": f"{mode}/{first}/{m['store']}/{sku}",
            }
        )
    return {
        "simulated": mode == "demo",
        "first": first.isoformat(),
        "last": (first + timedelta(days=6)).isoformat(),
        "sku": sku,
        "scenario": scenario,
        "forecast_units": sum(r["forecast_units"] for r in rows),
        "change_vs_plan": sum(r["change_vs_plan"] for r in rows),
        "rows": sorted(rows, key=lambda r: (-r["forecast_units"], r["retailer"])),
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
