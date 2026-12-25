"""A full calendar fixture checks the SQL and Python boundary in one test."""

import sqlite3
from datetime import date
from pathlib import Path
from unittest import TestCase

from sales_forecasting.model import forecast
from sales_forecasting.sample_data import FIRST_DAY, demo
from sales_forecasting.training import train

ROOT = Path(__file__).resolve().parents[1]


class SalesViewTests(TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript((ROOT / "db/sales_sources.example.sql").read_text())
        self.db.executescript((ROOT / "sales_forecasting/view.sql").read_text())
        self.key = ("Direct", "Studio Headphones")
        for store, sku, day, units, offer, price in demo():
            if (store, sku) != self.key:
                continue
            self.db.execute(
                "INSERT INTO SALES_CALENDAR VALUES (?,?,?,?,?,?,?)",
                (store, sku, str(day), units is not None, offer, price, True),
            )
            if units is not None:
                self.db.execute(
                    "INSERT INTO POS_SALES_LINES VALUES (?,?,?,?,?)",
                    (store, sku, str(day), units, "COMPLETED"),
                )

    def read(self):
        rows = []
        for store, sku, day, units, flag, price in self.db.execute(
            "SELECT store_id,sku,sales_day,units,promo,net_price FROM SALES_FORECAST_V"
        ):
            rows.append((store, sku, date.fromisoformat(day), units, flag, price))
        return rows

    def test_calendar_and_receipts_reproduce_demo_forecast(self):
        rows = self.read()
        self.assertEqual(len(rows), 147)
        models = train(rows, FIRST_DAY, {self.key})
        self.assertEqual(forecast(models[0])["units"], 1982)

    def test_incomplete_feed_must_not_be_interpreted_as_zero_demand(self):
        self.db.execute("UPDATE SALES_CALENDAR SET finalized=0 WHERE sales_day='2026-12-17'")
        with self.assertRaisesRegex(ValueError, "confirmed whole units"):
            train(self.read(), FIRST_DAY, {self.key})

    def test_invalid_checkout_line_is_not_erased_by_aggregation(self):
        self.db.execute(
            "INSERT INTO POS_SALES_LINES VALUES ('Direct','Studio Headphones','2026-12-17',-2,'COMPLETED')"
        )
        with self.assertRaisesRegex(ValueError, "confirmed whole units"):
            train(self.read(), FIRST_DAY, {self.key})
