"""One model per sales channel and SKU, based on local business dates."""

from collections import defaultdict
from datetime import date, timedelta
from math import isfinite

import numpy as np

from .settings import FORECAST_DAYS, HISTORY_DAYS, MAX_SERIES

WEEK = FORECAST_DAYS
SELECTION_WEEKS = 4
TEST_WEEKS = 2
TOTAL_DAYS = HISTORY_DAYS + WEEK


# Diagram 02 | Reject missing days and prevent future sales from leaking into training
# flowchart TD
#   A["Daily sales row"] --> B{"Date in history?"}
#   B -->|Yes| C["Require whole units at least zero"]
#   B -->|No| D["Require NULL actuals"]
#   C --> E{"Exactly one row per date?"}
#   D --> E
#   E -->|Yes| F["Train the channel and SKU"]
#   E -->|No| G["Stop this refresh"]
# End diagram
def group_sales(rows, first_day, expected_pairs=None):
    grouped = defaultdict(dict)
    for store, sku, day, units, offer, price in rows:
        for label in (store, sku):
            if (
                not isinstance(label, str)
                or not label.strip()
                or label != label.strip()
                or not label.isprintable()
                or len(label) > 128
            ):
                raise ValueError("Missing or overly long store or SKU")
        key = (store, sku)
        if expected_pairs is not None and key not in expected_pairs:
            raise ValueError("Unexpected channel or SKU in the source")
        if type(day) is not date:
            raise ValueError("sales_day must be a DATE")
        if day in grouped[key]:
            raise ValueError("Duplicate calendar day")
        if len(grouped) > MAX_SERIES or len(grouped[key]) >= TOTAL_DAYS:
            raise ValueError("Unexpected sales volume or calendar range")
        if (
            offer not in (0, 1)
            or price is None
            or not isfinite(float(price))
            or price <= 0
            or price > 1_000_000_000
        ):
            raise ValueError("Offer must be 0 or 1 and price must be positive")
        if day < first_day:
            if (
                units is None
                or not isfinite(float(units))
                or units < 0
                or int(units) != units
                or units > 1_000_000_000
            ):
                raise ValueError("A past day needs confirmed whole units")
        elif units is not None:
            raise ValueError("Future sales cannot be known at training time")
        grouped[key][day] = (units, int(offer), float(price))

    if not grouped:
        raise ValueError("No rows in the sales feed")
    if expected_pairs is not None and set(grouped) != expected_pairs:
        raise ValueError("An entire channel or SKU is missing")

    start = first_day - timedelta(days=HISTORY_DAYS)
    for records in grouped.values():
        for index in range(TOTAL_DAYS):
            if start + timedelta(days=index) not in records:
                raise ValueError("Incomplete history or future calendar")
    return grouped


# Diagram 03 | Convert each day into clues for a linear forecast
# flowchart LR
#   A["Calendar date"] --> B["Elapsed time and weekday"]
#   C["Promotion flag"] --> D["One input row"]
#   B --> D
#   D --> E["Fit using earlier sales"]
# End diagram
def features(days, offers, start_index=0):
    feature_rows = []
    for index, day in enumerate(days):
        # Monday is the reference day. Six switches cover Tuesday through Sunday.
        row = [1.0, (start_index + index) / 100]
        for weekday in range(1, 7):
            row.append(int(day.weekday() == weekday))
        row.append(offers[index])
        feature_rows.append(row)
    return np.asarray(feature_rows, dtype=float)


def fit(inputs, actual):
    coefficients, _, _, _ = np.linalg.lstsq(inputs, actual, rcond=None)
    return coefficients


def predict(inputs, coefficients):
    estimates = np.dot(inputs, coefficients)
    if not np.isfinite(estimates).all() or np.max(estimates) > 10_000_000_000:
        raise ValueError("Forecast outside supported range")
    rounded = np.rint(estimates)
    return np.maximum(0, rounded).astype(int)


def absolute_error(actual, prediction):
    return float(np.abs(actual - prediction).sum())


def score(total_error, actual):
    """Measure absolute misses per day and as a fraction of observed sales."""
    units = float(actual.sum())
    wape = None
    if units > 0:
        wape = round(100 * total_error / units, 2)
    return {"mae": round(total_error / len(actual), 2), "wape_pct": wape}


# Diagram 04 | Choose a method before inspecting the two test weeks
# flowchart TD
#   A["140 past days"] --> B["Start with 98 known days"]
#   B --> C["Predict each of four later weeks using only earlier days"]
#   C --> D{"Linear error no higher than repeating last week?"}
#   D -->|Yes| E["Choose linear"]
#   D -->|No| F["Choose repeat last week"]
#   E --> G["Score two later weeks separately"]
#   F --> G
# End diagram
def select_method(inputs, sales):
    selection = {"linear": 0.0, "last_week": 0.0}
    testing = {"linear": 0.0, "last_week": 0.0}
    test_start = HISTORY_DAYS - TEST_WEEKS * WEEK
    first_window = test_start - SELECTION_WEEKS * WEEK
    for start in range(first_window, HISTORY_DAYS, WEEK):
        end = start + WEEK
        coefficients = fit(inputs[:start], sales[:start])
        linear_guess = predict(inputs[start:end], coefficients)
        last_week_guess = sales[start - WEEK : start]
        truth = sales[start:end]
        scores = selection if start < test_start else testing
        scores["linear"] += absolute_error(truth, linear_guess)
        scores["last_week"] += absolute_error(truth, last_week_guess)

    method = "linear"
    if selection["last_week"] < selection["linear"]:
        method = "last_week"
    held_out = sales[test_start:]
    chosen = score(testing[method], held_out)
    baseline = score(testing["last_week"], held_out)
    return method, chosen, baseline


# Diagram 05 | Decide whether a change to the offer calendar can be estimated
# flowchart LR
#   A{"Linear won?"} -->|No| D["Original plan only"]
#   A -->|Yes| B{"At least seven days of each kind?"}
#   B -->|No| D
#   B -->|Yes| C{"Independent calendar clues?"}
#   C -->|No| D
#   C -->|Yes| E["Allow offer comparisons"]
# End diagram
def supports_alternative(method, history, offers):
    if method != "linear":
        return False
    offer_days = sum(offers[:HISTORY_DAYS])
    if offer_days < WEEK or HISTORY_DAYS - offer_days < WEEK:
        return False
    # If every Friday is an offer and no other day is, the effects are confounded.
    return bool(np.linalg.matrix_rank(history) == history.shape[1])


# Diagram 23 | Refit the selected approach for the next seven days
# flowchart TD
#   A["Validated series"] --> B["Choose method using past weeks"]
#   B --> C["Report error on later weeks"]
#   C --> D["Fit coefficients on all 140 historical days"]
#   C --> E["Retain latest week for baseline"]
#   D --> F["Store parameters, scores and future plan"]
#   E --> F
# End diagram
def train_one(store, sku, records, first_day):
    days = sorted(records)
    offers, prices, actual_units = [], [], []
    for day in days:
        quantity, offer, price = records[day]
        offers.append(offer)
        prices.append(price)
        if day < first_day:
            actual_units.append(quantity)

    sales = np.asarray(actual_units, dtype=float)
    history = features(days[:HISTORY_DAYS], offers)
    method, holdout, baseline = select_method(history, sales)
    return {
        "store": store,
        "sku": sku,
        "first": first_day.isoformat(),
        "method": method,
        "coefficients": fit(history, sales).tolist(),
        "last_week": sales[-WEEK:].astype(int).tolist(),
        "plan": offers[HISTORY_DAYS:],
        "prices": prices[HISTORY_DAYS:],
        "scenario_ok": supports_alternative(method, history, offers),
        "holdout": holdout,
        "baseline": baseline,
    }


def train(rows, first_day, expected_pairs=None):
    groups = group_sales(rows, first_day, expected_pairs)
    models = []
    for store, sku in sorted(groups):
        model = train_one(store, sku, groups[(store, sku)], first_day)
        models.append(model)
    return models
