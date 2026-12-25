"""Run production code offline. Replace only clocks, credentials and remote I/O."""

import json
import os
from datetime import UTC, datetime, timedelta
from unittest import TestCase
from unittest.mock import MagicMock, patch

from azure.core import MatchConditions
from azure.core.exceptions import ResourceModifiedError, ResourceNotFoundError
from fastapi.testclient import TestClient

from sales_forecasting import agent, api, model_store, snowflake_source, train_job
from sales_forecasting.sample_data import FIRST_DAY, demo
from sales_forecasting.server import app
from sales_forecasting.training import train

HEADPHONES = "Studio Headphones"
PAIRS = {("Direct", HEADPHONES), ("Marketplace", HEADPHONES)}
NOW = datetime(2026, 12, 17, 23, 45, tzinfo=UTC)  # Already Friday in Stockholm.
KEY = "a" * 32
CONFIG = {
    "SALES_MODE": "azure",
    "SALES_API_KEY": KEY,
    "SALES_MAX_WAPE_PCT": "25",
    "SALES_CATALOG": json.dumps({"Direct": [HEADPHONES], "Marketplace": [HEADPHONES]}),
}


@patch.dict(os.environ, CONFIG)
class PipelineTests(TestCase):
    def setUp(self):
        self.rows = [r for r in demo() if r[:2] in PAIRS]
        self.active = MagicMock()
        self.active.get_blob_properties.return_value.etag = "version-1"
        self.archive = MagicMock()
        self.container = MagicMock()
        self.container.get_blob_client.side_effect = self.get_blob
        self.start_patch(model_store, "container", return_value=self.container)
        self.start_patch(train_job, "utc_now", return_value=NOW)
        self.clock = self.start_patch(api, "utc_now", return_value=NOW)
        connection = self.start_patch(snowflake_source, "connect")
        self.cursor = connection.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
        self.cursor.__iter__.return_value = self.rows
        self.client = TestClient(app)
        self.auth = {"X-API-Key": KEY}

    def start_patch(self, module, name, **options):
        mocker = patch.object(module, name, **options)
        self.addCleanup(mocker.stop)
        return mocker.start()

    def get_blob(self, name):
        return self.active if name == "sales.json" else self.archive

    def run_and_serve(self):
        train_job.run()
        raw = self.active.upload_blob.call_args.args[0]
        self.active.download_blob.return_value.readall.return_value = raw
        return json.loads(raw)

    def test_train_publish_then_compare_over_http(self):
        content = self.run_and_serve()
        self.assertEqual(content["source_rows"], 294)
        self.assertEqual(content["models"][0]["first"], "2026-12-18")
        self.assertEqual(self.client.get("/ready").status_code, 200)
        self.assertEqual(
            self.active.upload_blob.call_args.kwargs["match_condition"],
            MatchConditions.IfNotModified,
        )
        data = {"sku": HEADPHONES, "retailers": ["Direct", "Marketplace"]}
        for scenario, expected in [("planned", 3775), ("no_promotions", 3456)]:
            data["scenario"] = scenario
            response = self.client.post("/sales/compare", json=data, headers=self.auth)
            self.assertEqual(response.status_code, 200)
            self.assertFalse(response.json()["simulated"])
            self.assertIn(content["run_id"], response.json()["rows"][0]["source_id"])
            self.assertEqual(response.json()["forecast_units"], expected)
        self.cursor.execute.assert_called_once()

    def test_no_credentials_no_blob_read(self):
        for path in ("/sales/catalog", "/grocery/portfolio"):
            self.assertEqual(self.client.get(path).status_code, 401)
        self.active.download_blob.assert_not_called()

    def test_dry_run_trains_without_writes(self):
        train_job.run(dry_run=True)
        self.cursor.execute.assert_called_once()
        self.archive.upload_blob.assert_not_called()
        self.active.upload_blob.assert_not_called()

    def test_first_publish_cannot_overwrite(self):
        self.active.get_blob_properties.side_effect = ResourceNotFoundError()
        self.run_and_serve()
        self.assertFalse(self.active.upload_blob.call_args.kwargs["overwrite"])

    def test_newer_active_model_wins_a_race(self):
        self.active.upload_blob.side_effect = ResourceModifiedError("changed")
        with self.assertRaises(ResourceModifiedError):
            train_job.run()
        self.archive.upload_blob.assert_called_once()
        self.active.upload_blob.assert_called_once()

    def test_missing_retailer_never_published(self):
        self.cursor.__iter__.return_value = [r for r in self.rows if r[0] == "Direct"]
        with self.assertRaisesRegex(ValueError, "entire"):
            train_job.run()
        self.active.upload_blob.assert_not_called()
        self.archive.upload_blob.assert_not_called()

    def test_extra_rows_rejected_at_connector(self):
        self.cursor.__iter__.return_value = self.rows + self.rows[:1]
        with self.assertRaisesRegex(ValueError, "More Snowflake"):
            train_job.run()
        self.active.upload_blob.assert_not_called()

    def test_threshold_stops_publishing(self):
        with patch.dict(os.environ, SALES_MAX_WAPE_PCT="0.01"):
            with self.assertRaisesRegex(ValueError, "Holdout"):
                train_job.run()
        self.active.upload_blob.assert_not_called()

    def test_no_sales_does_not_fabricate_accuracy(self):
        for row in train(self.rows, FIRST_DAY):
            row["holdout"]["wape_pct"] = None
            with self.assertRaises(ValueError):
                train_job.check_quality([row], 25)

    def test_wrong_day_rejected_even_if_younger_than_24_hours(self):
        self.run_and_serve()
        self.clock.return_value = NOW + timedelta(hours=23, minutes=30)
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/ready").status_code, 503)
        self.assertEqual(
            self.client.get("/sales/portfolio", headers=self.auth).status_code, 503
        )

    def test_no_fallback_if_blob_unavailable(self):
        self.active.download_blob.side_effect = TimeoutError("private detail")
        response = self.client.get("/sales/portfolio", headers=self.auth)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private detail", response.text)

    def test_bad_shapes_or_wrong_catalog_rejected(self):
        payload = self.run_and_serve()

        def check():
            model_store.validate_snapshot(json.dumps(payload).encode(), NOW, PAIRS)

        payload["models"][0]["plan"][1] = 2
        with self.assertRaises(ValueError):
            check()
        payload["models"][0]["plan"][1] = 1
        payload["models"][0]["sku"] = "unknown"
        with self.assertRaises(ValueError):
            check()

    def test_invalid_past_rows(self):
        store, sku, day, units, promo, price = self.rows[0]
        for values in [
            (None, promo, price),
            (0, 2, price),
            (-1, promo, price),
            (2.5, promo, price),
            (units, promo, float("nan")),
        ]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                train([(store, sku, day, *values)] + self.rows[1:], FIRST_DAY, PAIRS)

    def test_unknown_mode_is_closed(self):
        with patch.dict(os.environ, SALES_MODE="other"):
            self.assertEqual(self.client.get("/ready").status_code, 503)
            self.assertEqual(
                self.client.get("/sales/catalog", headers=self.auth).status_code, 401
            )


@patch.dict(os.environ, SALES_MODE="demo", SALES_USE_GENAI="0", SALES_COMPACT_CONTEXT="1")
class PlannerTests(TestCase):
    def test_exactly_one_outcome_per_attempt_and_compact_history(self):
        result = agent.investigate(
            "Direct and Marketplace studio headphones without promotions",
            api.demo_models(),
            "demo",
        )
        trace = result["metrics"]
        self.assertEqual(trace["tool_call_count"], 3)
        self.assertEqual(len(trace["tool_results"]), 3)
        self.assertEqual(trace["successful_tool_calls"], 3)
        self.assertEqual(trace["failed_tool_calls"], 0)
        item = result["evidence"][0]
        self.assertNotIn("source_id", agent.model_output(item))
        self.assertIn("source_id", item["data"]["rows"][0])

    def test_busy_rejects_before_loading(self):
        with (
            patch("sales_forecasting.admission.capacity.acquire", return_value=False),
            patch.object(api, "load_models") as load,
        ):
            response = TestClient(app).post(
                "/sales/ask", json={"question": "Direct studio headphones"}
            )
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.headers["Retry-After"], "5")
            load.assert_not_called()
