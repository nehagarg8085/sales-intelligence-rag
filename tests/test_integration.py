import json
import os
from datetime import date
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from sales_forecasting.api import app
from sales_forecasting.model import forecast
from sales_forecasting.sample_data import demo
from sales_forecasting.training import train


class SalesTests(TestCase):
    def setUp(self):
        self.rows = list(demo())
        self.day = date(2026, 12, 18)
        self.m = next(
            m
            for m in train(self.rows, self.day)
            if m["sku"] == "Studio Headphones" and m["store"] == "Direct"
        )
        self.client = TestClient(app)

    def test_totals(self):
        f = forecast(self.m)
        self.assertEqual(f["units"], sum(r["units"] for r in f["daily"]))
        self.assertEqual(f["planned_sales_sek"], 140748.02)
        self.assertEqual(f["daily"][0]["day"], "2026-12-18")

    def test_plan(self):
        self.assertGreater(
            forecast(self.m, [1] * 7)["units"], forecast(self.m, [0] * 7)["units"]
        )
        self.assertIsNone(forecast(self.m, [1] * 7)["planned_sales_sek"])

    def test_missing(self):
        with self.assertRaises(ValueError):
            train(self.rows[1:], self.day)

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            train(self.rows + self.rows[:1], self.day)

    def test_leakage(self):
        s, k, d, _, p, v = self.rows[-1]
        self.rows[-1] = s, k, d, 15, p, v
        with self.assertRaises(ValueError):
            train(self.rows, self.day)

    def test_zero(self):
        rows = [
            (s, k, d, 0 if n is not None else None, 0, v) for s, k, d, n, p, v in self.rows
        ]
        m = train(rows, self.day)[0]
        self.assertEqual(forecast(m)["units"], 0)
        self.assertIsNone(m["holdout"]["wape_pct"])
        self.assertFalse(m["scenario_ok"])

    def test_holdout(self):
        self.assertEqual(self.m["holdout"]["mae"], 8.64)
        self.assertEqual(self.m["baseline"]["mae"], 43.64)

    @patch.dict(os.environ, SALES_MODE="demo")
    def test_api(self):
        self.assertEqual(len(self.client.get("/catalog").json()), 24)
        self.assertEqual(
            self.client.post(
                "/forecast", json={"store": "Direct", "sku": "Studio Headphones"}
            ).json()["units"],
            1982,
        )
        self.assertEqual(
            self.client.post(
                "/forecast", json={"store": "Direct", "sku": "Studio Headphones", "plan": [0]}
            ).status_code,
            422,
        )

    @patch.dict(os.environ, SALES_MODE="azure")
    def test_auth(self):
        self.assertEqual(self.client.get("/catalog").status_code, 401)

    @patch.dict(
        os.environ,
        SALES_MODE="azure",
        SALES_API_KEY="a" * 32,
        SALES_CATALOG=json.dumps({"Direct": ["Studio Headphones"]}),
    )
    def test_stale(self):
        with patch("sales_forecasting.api.blob") as b:
            b.return_value.download_blob.return_value.readall.return_value = (
                b'{"created":"2010-01-01T00:00:00+00:00"}'
            )
            self.assertEqual(
                self.client.get("/catalog", headers={"X-API-Key": "a" * 32}).status_code,
                503,
            )

    @patch.dict(os.environ, SALES_MODE="demo")
    def test_portfolio(self):
        data = self.client.get("/portfolio").json()
        self.assertEqual(len(data), 24)
        self.assertEqual(
            {r["store"] for r in data}, {"Direct", "Marketplace", "Retail", "Wholesale"}
        )
        for r in data:
            self.assertEqual(
                sum(
                    (r["on"] if d["promo"] else r["off"])[j] for j, d in enumerate(r["daily"])
                ),
                r["units"],
            )

    def test_calendar(self):
        from itertools import product

        from sales_forecasting.model import portfolio

        r = portfolio([self.m])[0]
        for plan in product([0, 1], repeat=7):
            self.assertEqual(
                sum((r["on"] if p else r["off"])[j] for j, p in enumerate(plan)),
                forecast(self.m, plan)["units"],
            )
