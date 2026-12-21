import os, json, sqlite3
from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from . import cloud
from .server import app
from .model import demo, train
from .retrieval import retrieve


@patch.dict(os.environ, GROCERY_MODE="demo", GROCERY_USE_GENAI="0")
class DeliveryTests(TestCase):
    def test_guidance(self):
        self.assertEqual(retrieve("Christmas holiday", "limitations")["id"], "risk-02")
        self.assertEqual(retrieve("shelf stockouts", "limitations")["id"], "risk-01")
        self.assertEqual(retrieve("WAPE", "accuracy")["id"], "error-02")

    def test_accuracy(self):
        with TestClient(app) as c:
            a = c.post(
                "/grocery/ask", json={"question": "How reliable is ICA coffee?"}
            ).json()
            self.assertIn("8.64 vs 43.64", a["answer"])
            self.assertEqual(a["evidence"][-1]["data"]["topic"], "accuracy")

    def test_view(self):
        db = sqlite3.connect(":memory:")
        db.executescript("""CREATE TABLE SALES_CALENDAR(store_id,sku,sales_day,finalized,promo_flag,planned_net_price_sek,in_forecast_cohort);
        CREATE TABLE POS_SALES_LINES(store_id,sku,sales_day,units_sold,status);
        INSERT INTO SALES_CALENDAR VALUES('ICA','Coffee',1,1,0,79,1),('ICA','Coffee',2,1,0,79,1),('ICA','Coffee',3,0,1,60,1);
        INSERT INTO POS_SALES_LINES VALUES('ICA','Coffee',1,3,'COMPLETED'),('ICA','Coffee',1,2,'COMPLETED'),('ICA','Coffee',1,50,'CANCELLED');""")
        db.executescript(Path(__file__).with_name("view.sql").read_text())
        self.assertEqual(
            db.execute(
                "SELECT units FROM SALES_FORECAST_V ORDER BY sales_day"
            ).fetchall(),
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
            self.assertEqual(len(cloud.read(date(2026, 12, 18))), 24)
            cur.execute.assert_called_once_with(
                cloud.SQL, (date(2026, 7, 31), date(2026, 12, 25)), timeout=90
            )

    def test_publication(self):
        store = MagicMock()
        models = train(demo(), date(2026, 12, 18))
        with (
            patch.object(cloud, "blob", return_value=store),
            patch.object(cloud, "read", return_value=models),
        ):
            cloud.run()
            self.assertEqual(
                len(json.loads(store.upload_blob.call_args.args[0])["models"]), 24
            )
            self.assertIn("etag", store.upload_blob.call_args.kwargs)

    def test_bad_refresh(self):
        store = MagicMock()
        with (
            patch.object(cloud, "blob", return_value=store),
            patch.object(cloud, "read", side_effect=ValueError()),
            self.assertRaises(ValueError),
        ):
            cloud.run()
        store.upload_blob.assert_not_called()
