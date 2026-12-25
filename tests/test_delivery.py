import json
import os
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from sales_forecasting import model_store, snowflake_source
from sales_forecasting import train_job as cloud
from sales_forecasting.retrieval import retrieve
from sales_forecasting.sample_data import demo
from sales_forecasting.server import app
from sales_forecasting.training import train


@patch.dict(os.environ, SALES_MODE="demo", SALES_USE_GENAI="0")
class DeliveryTests(TestCase):
    def test_guidance(self):
        self.assertEqual(retrieve("Christmas holiday", "limitations")["id"], "risk-02")
        self.assertEqual(retrieve("shelf stockouts", "limitations")["id"], "risk-01")
        self.assertEqual(retrieve("WAPE", "accuracy")["id"], "error-02")

    def test_accuracy(self):
        with TestClient(app) as c:
            a = c.post(
                "/grocery/ask", json={"question": "How reliable is Direct studio headphones?"}
            ).json()
            self.assertIn("8.64 vs 43.64", a["answer"])
            self.assertEqual(a["evidence"][-1]["data"]["topic"], "accuracy")

    def test_view(self):
        db = sqlite3.connect(":memory:")
        db.executescript("""CREATE TABLE SALES_CALENDAR(store_id,sku,sales_day,finalized,promo_flag,planned_net_price,in_forecast_cohort);
        CREATE TABLE POS_SALES_LINES(store_id,sku,sales_day,units_sold,status);
        INSERT INTO SALES_CALENDAR VALUES('Direct','Studio Headphones',1,1,0,79,1),('Direct','Studio Headphones',2,1,0,79,1),('Direct','Studio Headphones',3,0,1,60,1);
        INSERT INTO POS_SALES_LINES VALUES('Direct','Studio Headphones',1,3,'COMPLETED'),('Direct','Studio Headphones',1,2,'COMPLETED'),('Direct','Studio Headphones',1,50,'CANCELLED');""")
        db.executescript(
            Path(__file__)
            .resolve()
            .parents[1]
            .joinpath("sales_forecasting", "view.sql")
            .read_text()
        )
        self.assertEqual(
            db.execute("SELECT units FROM SALES_FORECAST_V ORDER BY sales_day").fetchall(),
            [(5,), (0,), (None,)],
        )

    def test_connector(self):
        with (
            patch.dict(
                os.environ,
                {
                    "SF_" + k: "QQ=="
                    for k in "USER WAREHOUSE SCHEMA ROLE DATABASE ACCOUNT KEY".split()
                },
            ),
            patch("snowflake.connector.connect") as connect,
            patch("cryptography.hazmat.primitives.serialization.load_pem_private_key"),
        ):
            cur = connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
            cur.__iter__.return_value = list(demo())
            pairs = {(r[0], r[1]) for r in demo()}
            rows = snowflake_source.read_sales(date(2026, 12, 18), pairs)
            self.assertEqual(len(train(rows, date(2026, 12, 18), pairs)), 24)
            cur.execute.assert_called_once_with(
                snowflake_source.SQL,
                (date(2026, 7, 31), date(2026, 12, 25), "SEK", "observed"),
                timeout=90,
            )

    def run_refresh(self, store, failure=None):
        roster = {}
        for store_name, sku, *_ in demo():
            roster.setdefault(store_name, set()).add(sku)
        catalog = {store_name: sorted(products) for store_name, products in roster.items()}
        with (
            patch.dict(
                os.environ,
                SALES_MODE="azure",
                SALES_MAX_WAPE_PCT="25",
                SALES_CATALOG=json.dumps(catalog),
            ),
            patch.object(cloud, "utc_now", return_value=datetime(2026, 12, 18, 6, tzinfo=UTC)),
            patch.object(model_store, "blob", return_value=store),
            patch.object(model_store, "container") as container,
            patch.object(cloud, "read_sales", side_effect=failure, return_value=list(demo())),
        ):
            name = cloud.run()
            self.assertTrue(name.startswith("runs/2026-12-18/"))
            container.return_value.get_blob_client.assert_called_with(name)
            archive = container.return_value.get_blob_client.return_value
            archive.upload_blob.assert_called_once_with(
                store.upload_blob.call_args.args[0], overwrite=False
            )

    def test_publication(self):
        store = MagicMock()
        store.get_blob_properties.return_value.etag = "previous"
        self.run_refresh(store)
        data = json.loads(store.upload_blob.call_args.args[0])
        self.assertEqual(len(data["models"]), 24)
        self.assertEqual(store.upload_blob.call_args.kwargs["etag"], "previous")

    def test_bad_refresh(self):
        store = MagicMock()
        with self.assertRaises(ValueError):
            self.run_refresh(store, ValueError("source unavailable"))
        store.upload_blob.assert_not_called()
