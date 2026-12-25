"""Display exact tool results even when the optional AI explanation fails."""

import re


def has_valid_references(text, evidence, forecasts):
    cited = set(re.findall(r"\[(E\d+)\]", text))
    allowed = {item["id"] for item in evidence}
    sales_ids = {item["id"] for item in forecasts}
    if not cited.issubset(allowed) or not cited.intersection(sales_ids):
        return False
    remaining = re.sub(r"\[E\d+\]", "", text)
    return re.search(r"[\d\[\]]", remaining) is None


def forecast_lines(entry, show_accuracy):
    data = entry["data"]
    reference = "[" + entry["id"] + "] "
    if entry["tool"] == "compare_promotions":
        totals = data["totals"]
        lines = [
            reference + f"{data['sku']} · {totals['with_promotion']:,} with promotion vs "
            f"{totals['without_promotion']:,} without ({totals['incremental_units']:+,} units)."
        ]
        if data["contribution"] is not None:
            money = data["contribution"]
            lines.append(
                reference
                + f"Estimated contribution difference under your assumptions · {data['currency']} {money['difference']}"
            )
        if show_accuracy:
            for row in data["rows"][:5]:
                lines.append(
                    reference
                    + f"{row['channel']} · daily MAE {row['mae']} vs {row['baseline_mae']} for repeating last week."
                )
        return lines
    stores = []
    accuracy = []
    for row in data["rows"]:
        store = row["retailer"]
        stores.append(f"{store} {row['forecast_units']:,}")
        accuracy.append(f"{store} {row['mae']} vs {row['baseline_mae']}")
    scenario = data["scenario"].replace("_", " ")
    title = f"{data['sku']} / {scenario} · {data['forecast_units']:,} units"
    change = f" ({data['change_vs_plan']:+,} vs plan)"
    lines = [reference + title + change, reference + " · ".join(stores)]
    if show_accuracy:
        lines.append(
            reference
            + "MAE in units/day (model vs repeating last week) · "
            + " · ".join(accuracy)
        )
    return lines


# Diagram 18 | Decide which parts of the answer can be shown
# flowchart TD
#   A["Tool results"] --> B{"Any forecast?"}
#   B -->|No| C["Clarify or report unavailable"]
#   B -->|Yes| D["Print numbers from Python"]
#   D --> E{"AI text passes citation and digit checks?"}
#   E -->|Yes| F["Include qualitative explanation"]
#   E -->|No| G["Show evidence only"]
# End diagram
def format_answer(state, mode, used_ai):
    status = state.get("status", "ok")
    forecasts = []
    guidance = []
    show_accuracy = False
    for item in state["evidence"]:
        if item["tool"] in ("compare_sales", "compare_promotions"):
            forecasts.append(item)
        else:
            if item["data"]["topic"] == "accuracy":
                show_accuracy = True
            guidance.append(f"[{item['id']}] {item['data']['excerpt']}")
    if not forecasts:
        if status == "ok":
            return "clarify", "Choose one catalog product and an available seven-day scenario."
        return status, "No verified forecast available."

    dates = forecasts[0]["data"]
    label = "Simulated" if mode == "demo" or dates.get("simulated") else "Forecast"
    lines = [f"{label} · {dates['first']} to {dates['last']}"]
    for item in forecasts:
        lines.extend(forecast_lines(item, show_accuracy))
    if used_ai and status == "ok":
        text = state.get("text", "").strip()
        if has_valid_references(text, state["evidence"], forecasts):
            lines.append(text)
        else:
            status = "evidence_only"
    if status not in ("ok", "evidence_only"):
        lines.append("Partial result. The planner could not complete all requested steps.")
    lines.extend(guidance)
    return status, "\n".join(lines)
