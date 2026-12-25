from datetime import date
from unittest import TestCase

from sales_forecasting.sample_data import demo
from sales_forecasting.tools import compare_sales, tool_schema
from sales_forecasting.training import train


class CompareTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ms = train(demo(), date(2026, 12, 18))

    def run_case(self, scenario="planned", retailers=None):
        return compare_sales(
            self.ms,
            sku="Studio Headphones",
            retailers=retailers or [],
            scenario=scenario,
            mode="demo",
        )

    def test_all(self):
        result = self.run_case()
        self.assertTrue(result["simulated"])
        self.assertEqual(result["forecast_units"], 7684)
        self.assertEqual(result["rows"][0]["retailer"], "Retail")

    def test_scenario(self):
        self.assertEqual(self.run_case("no_promotions")["change_vs_plan"], -597)

    def test_scope(self):
        self.assertEqual(
            self.run_case(retailers=["Direct", "Marketplace"])["forecast_units"], 3775
        )
        with self.assertRaises(ValueError):
            self.run_case(retailers=["Direct", "Unknown"])

    def test_schema(self):
        self.assertEqual(
            len(tool_schema(self.ms)["parameters"]["properties"]["sku"]["enum"]), 6
        )

    def test_bad_plan(self):
        with self.assertRaises(ValueError):
            self.run_case("unknown")

    def test_compare_endpoint(self):
        import os
        from unittest.mock import patch

        from fastapi.testclient import TestClient

        from sales_forecasting.api import app

        with patch.dict(os.environ, SALES_MODE="demo"):
            response = TestClient(app).post(
                "/compare", json={"sku": "Studio Headphones", "scenario": "no_promotions"}
            )
            self.assertEqual(response.json()["forecast_units"], 7087)
