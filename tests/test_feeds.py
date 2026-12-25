"""Two input adapters and production orchestration, exercised without external services."""

import csv
import json
import os
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zoneinfo import ZoneInfo

from sales_forecasting import feed, model_store, snowflake_source
from sales_forecasting.model import forecast
from sales_forecasting.pipeline import Market, TrainingPipeline
from sales_forecasting.training import train

ROOT = Path(__file__).resolve().parents[1]
FIRST = date(2026, 12, 18)
NOW = datetime(2026, 12, 18, 7, tzinfo=UTC)


class MemoryPublisher:
    def __init__(self):
        self.content = None
        self.path = None

    def current_version(self):
        return "original"

    def promote(self, path, content, previous_version):
        if previous_version != "original":
            raise ValueError("Stale version")
        self.content = content
        self.path = path


@patch.dict(
    os.environ,
    SALES_CURRENCY="SEK",
    SALES_TIMEZONE="Europe/Stockholm",
    SALES_DATA_KIND="synthetic",
)
class SourceTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "calendar.csv"
        feed.generate(self.path, FIRST)
        self.roster = feed.example_catalog()
        self.source = feed.CsvSales(self.path, "SEK", "synthetic")

    def test_contract_for_csv_and_connector(self):
        expected = self.source(FIRST, self.roster)
        with patch.object(snowflake_source, "connect") as conn:
            cursor = conn.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
            cursor.__iter__.return_value = expected
            for source in [self.source, snowflake_source.read_sales]:
                with self.subTest(source=source):
                    rows = source(FIRST, self.roster)
                    self.assertEqual(len(rows), 588)
                    self.assertEqual(rows, expected)
                    self.assertEqual(len(train(rows, FIRST, self.roster)), 4)
            self.assertEqual(cursor.execute.call_args.args[1][-2:], ("SEK", "synthetic"))

    def test_generated_csv_through_actual_sandbox_view(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript((ROOT / "db/sandbox.sql").read_text())
        with self.path.open() as stream:
            records = csv.reader(stream)
            next(records)
            for row in records:
                if row[3] == "":
                    row[3] = None
                db.execute("INSERT INTO DEMO_DAILY_SALES VALUES(?,?,?,?,?,?,?,?)", row)
        self.assertEqual(
            db.execute("SELECT COUNT(*),COUNT(units) FROM SALES_FORECAST_V").fetchone(),
            (588, 560),
        )
        rows = []
        for record in db.execute("SELECT * FROM SALES_FORECAST_V"):
            channel, sku, day, n, flag, price, code, kind = record
            self.assertEqual((code, kind), ("SEK", "synthetic"))
            rows.append((channel, sku, date.fromisoformat(day), n, flag, price))
        self.assertEqual(
            train(rows, FIRST, self.roster),
            train(self.source(FIRST, self.roster), FIRST, self.roster),
        )

    def test_missing_channel(self):
        with self.assertRaisesRegex(ValueError, "entire"):
            feed.validate(
                self.path, FIRST, self.roster | {("Direct", "Missing")}, "synthetic", 25
            )

    def test_currency_or_source_mismatch(self):
        for code, kind in [("USD", "synthetic"), ("SEK", "observed")]:
            with self.assertRaisesRegex(ValueError, "line 2"):
                feed.CsvSales(self.path, code, kind)(FIRST, self.roster)

    def test_unchanged_existing_file(self):
        with self.assertRaises(FileExistsError):
            feed.generate(self.path, FIRST)

    def test_actual_pipeline_with_csv_and_no_cloud_dependencies(self):
        market = Market("SEK", ZoneInfo("Europe/Stockholm"), "synthetic")
        pipeline = TrainingPipeline(
            self.source, train, forecast, model_store.validate_snapshot, lambda: NOW, market
        )
        sink = MemoryPublisher()
        report = pipeline.run(self.roster, 25, sink)
        self.assertEqual(report["archive"], sink.path)
        self.assertEqual(report["rows"], 588)
        models = model_store.validate_snapshot(sink.content, NOW, self.roster)
        self.assertTrue(all(row["simulated"] for row in models))
        self.assertEqual(json.loads(sink.content)["format_version"], 2)
        for var in [
            {"SALES_DATA_KIND": "observed"},
            {"SALES_CURRENCY": "USD"},
            {"SALES_TIMEZONE": "UTC"},
        ]:
            with patch.dict(os.environ, var), self.assertRaisesRegex(ValueError, "market"):
                model_store.validate_snapshot(sink.content, NOW, self.roster)

    def test_quality_failure_has_no_side_effect(self):
        pipeline = TrainingPipeline(
            self.source,
            train,
            forecast,
            model_store.validate_snapshot,
            lambda: NOW,
            Market("SEK", ZoneInfo("Europe/Stockholm"), "synthetic"),
        )
        sink = MemoryPublisher()
        with self.assertRaises(ValueError):
            pipeline.run(self.roster, 0.001, sink)
        self.assertIsNone(sink.content)

    def test_csv_incorrect_header(self):
        self.path.write_text("sku,price\nDrill,10\n")
        with self.assertRaisesRegex(ValueError, "header"):
            self.source(FIRST, self.roster)
