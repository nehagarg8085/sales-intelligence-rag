"""Shared selection rules used by the agent and the scenario service."""

from datetime import timedelta


def select_models(models, sku, channels):
    if not isinstance(channels, list):
        raise ValueError("Channels must be a list of strings")
    for channel in channels:
        if not isinstance(channel, str):
            raise ValueError("Invalid channel")
    wanted = set(channels)
    if len(wanted) != len(channels):
        raise ValueError("Duplicate channel")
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
        raise ValueError("Unknown channel or SKU. Use the authorized catalog.")
    return selected


def promotion_calendar(first, scenario):
    if scenario == "planned":
        return None
    if scenario == "all_days":
        return [1] * 7
    if scenario == "no_promotions":
        return [0] * 7
    if scenario == "weekend_only":
        flags = []
        for index in range(7):
            day = first + timedelta(days=index)
            flags.append(int(day.weekday() >= 5))
        return flags
    raise ValueError("Unsupported scenario")
