"""Calculate a seven-day forecast from a validated model."""

from datetime import date, timedelta

from .settings import FORECAST_DAYS, HISTORY_DAYS
from .training import features, predict


# Diagram 06 | Forecast units and keep original prices separate from an edited plan
# flowchart TD
#   A["Trained model"] --> B{"Offer override?"}
#   B -->|No| C["Published calendar and prices"]
#   B -->|Yes| D{"Enough promotion history?"}
#   D -->|No| E["Decline unsupported scenario"]
#   D -->|Yes| F["Edited calendar, units only"]
#   F --> G["Estimate seven daily quantities"]
#   C --> G
# End diagram
def forecast(model, override=None):
    plan = model["plan"]
    if override is not None:
        if not model["scenario_ok"]:
            raise ValueError("Insufficient promotion history or baseline selected")
        if len(override) != FORECAST_DAYS:
            raise ValueError("Expected seven promotion flags")
        for flag in override:
            if flag not in (0, 1):
                raise ValueError("Promotion flags must be 0 or 1")
        plan = override

    first = date.fromisoformat(model["first"])
    days = []
    for index in range(FORECAST_DAYS):
        days.append(first + timedelta(days=index))

    if model["method"] == "linear":
        inputs = features(days, plan, start_index=HISTORY_DAYS)
        units = predict(inputs, model["coefficients"]).tolist()
    elif model["method"] == "last_week":
        units = model["last_week"]
    else:
        raise ValueError("Unexpected forecast method")

    daily = []
    for i, day in enumerate(days):
        daily.append({"day": day.isoformat(), "units": units[i], "promo": plan[i]})

    revenue = None
    if override is None:
        total = 0.0
        for i, amount in enumerate(units):
            total += amount * model["prices"][i]
        revenue = round(total, 2)

    currency = model.get("currency", "SEK")
    return {
        "currency": currency,
        "planned_revenue": revenue,
        "run_id": model.get("run_id"),
        "store": model["store"],
        "sku": model["sku"],
        "daily": daily,
        "units": sum(units),
        "planned_sales_sek": revenue if currency == "SEK" else None,
        "method": model["method"],
        "last_week": sum(model["last_week"]),
        "scenario_ok": model["scenario_ok"],
        "holdout": model["holdout"],
        "baseline": model["baseline"],
    }


# Diagram 21 | Prepare the dashboard for interactive promotions
# flowchart TD
#   A["One channel and product"] --> B{"Supports edited plans?"}
#   B -->|No| C["Keep original units and disable edits"]
#   B -->|Yes| D["Predict each day with and without offers"]
#   C --> E["Return dashboard rows"]
#   D --> E
# End diagram
def portfolio(models):
    """Precompute both possible day values for instant dashboard checkbox changes."""
    result = []
    for model in models:
        original = forecast(model)
        for flag, label in [(0, "off"), (1, "on")]:
            values = original
            if model["scenario_ok"]:
                values = forecast(model, [flag] * FORECAST_DAYS)
            original[label] = []
            for day in values["daily"]:
                original[label].append(day["units"])
        result.append(original)
    return result
