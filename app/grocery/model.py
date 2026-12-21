"""Seven-day sales forecasts. The input window ends before day one."""

from datetime import date, timedelta
from random import Random
from collections import defaultdict
import numpy as np

DAY = timedelta(days=1)
N = 140


def demo():
    rng = Random(17)
    start = date(2026, 12, 18) - N * DAY
    # Synthetic supplier sell-through in four equally sized sample store groups.
    for j, store in enumerate(("ICA", "Coop", "Lidl", "Willys")):
        for k, (sku, base, price) in enumerate(
            [
                ("Coffee · 450 g", 220, 74.90),
                ("Oat drink · 1 L", 360, 23.90),
                ("Crispbread · 500 g", 180, 34.90),
                ("Milk · 1 L", 590, 16.90),
                ("Butter · 500 g", 280, 59.90),
                ("Yoghurt · 1 kg", 210, 32.90),
            ]
        ):
            scale = [1.05, 0.92, 1.13, 0.96][(j + k) % 4]
            lift = [0.32, 0.41, 0.23, 0.37][(j + 2 * k) % 4]
            for i in range(N + 7):
                d = start + i * DAY
                promo = (
                    int((i + 5 * j + 7 * k) % 21 < 4)
                    if i < N
                    else int(i - N in ((j + k) % 6, (j + k) % 6 + 1))
                )
                units = round(
                    scale
                    * base
                    * (1 + 0.00065 * i + 0.16 * (d.weekday() >= 5) + lift * promo)
                    + rng.gauss(0, base * 0.05)
                )
                yield (
                    store,
                    sku,
                    d,
                    units if i < N else None,
                    promo,
                    round(price * (1 - 0.15 * promo), 2),
                )


def portfolio(models):
    result = []
    for m in models:
        base = forecast(m)
        for flag in (0, 1):
            alternative = forecast(m, [flag] * 7) if m["scenario_ok"] else base
            base["on" if flag else "off"] = [d["units"] for d in alternative["daily"]]
        result.append(base)
    return result


def features(days, promo):
    return np.array(
        [
            [
                1,
                (d - days[0]).days / 100,
                *[int(d.weekday() == j) for j in range(1, 7)],
                p,
            ]
            for d, p in zip(days, promo)
        ],
        dtype=float,
    )


def fit(x, y):
    return np.linalg.lstsq(x, y, rcond=None)[0]


def predict(x, w):
    return np.maximum(0, np.rint(x @ w)).astype(int)


def score(errors, actual):
    return dict(
        mae=round(errors / len(actual), 2),
        wape_pct=round(100 * errors / sum(actual), 2) if sum(actual) else None,
    )


def train(rows, first):
    groups = defaultdict(list)
    for store, sku, d, n, p, price in rows:
        if (
            not store
            or not sku
            or p not in (0, 1)
            or price is None
            or not np.isfinite(float(price))
            or price <= 0
        ):
            raise ValueError("Invalid product or plan")
        if d < first:
            if n is None or n < 0 or int(n) != n:
                raise ValueError("Invalid actual")
        elif n is not None:
            raise ValueError("Future actuals rejected")
        groups[(store, sku)].append((d, n, int(p), float(price)))
    if not groups:
        raise ValueError("Empty sales feed")
    models = []
    for (store, sku), records in sorted(groups.items()):
        days, units, promo, prices = zip(*sorted(records, key=lambda r: r[0]))
        if list(days) != [first + (i - N) * DAY for i in range(N + 7)]:
            raise ValueError("Require complete unique daily series")
        x = features(days, promo)
        y = np.asarray(units[:N], dtype=float)
        # Four weekly validation windows for selection. Last two weeks reserved for evaluation.
        losses = []
        for t in range(N - 42, N, 7):
            pred = predict(x[t : t + 7], fit(x[:t], y[:t]))
            losses.append(
                [float(np.abs(y[t : t + 7] - v).sum()) for v in (pred, y[t - 7 : t])]
            )
        choice = int(np.argmin(np.sum(losses[:4], axis=0)))
        errors = np.sum(losses[4:], axis=0)
        models.append(
            dict(
                store=store,
                sku=sku,
                method=["linear", "last_week"][choice],
                coefficients=fit(x[:N], y).tolist(),
                last_week=y[-7:].astype(int).tolist(),
                plan=list(promo[N:]),
                prices=list(prices[N:]),
                first=first.isoformat(),
                scenario_ok=not choice
                and np.linalg.matrix_rank(x[:N]) == x.shape[1]
                and 7 <= sum(promo[:N]) <= N - 7,
                holdout=score(float(errors[choice]), y[-14:].tolist()),
                baseline=score(float(errors[1]), y[-14:].tolist()),
            )
        )
    return models


def forecast(model, override=None):
    if override is not None and not model["scenario_ok"]:
        raise ValueError("Insufficient promotion history or baseline selected")
    plan = model["plan"] if override is None else override
    days = [date.fromisoformat(model["first"]) + i * DAY for i in range(7)]
    x = features(days, plan)
    x[:, 1] += N / 100
    units = (
        predict(x, model["coefficients"]).tolist()
        if model["method"] == "linear"
        else model["last_week"]
    )
    daily = [
        dict(day=d.isoformat(), units=u, promo=p) for d, u, p in zip(days, units, plan)
    ]
    return dict(
        store=model["store"],
        sku=model["sku"],
        daily=daily,
        units=sum(units),
        planned_sales_sek=round(sum(n * p for n, p in zip(units, model["prices"])), 2)
        if override is None
        else None,
        method=model["method"],
        last_week=sum(model["last_week"]),
        scenario_ok=model["scenario_ok"],
        holdout=model["holdout"],
        baseline=model["baseline"],
    )
