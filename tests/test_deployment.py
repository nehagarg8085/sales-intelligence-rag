"""Inspect generated deployment resources without an Azure subscription."""

import json
from pathlib import Path
from unittest import TestCase

from infra.azure.render import render

IMAGE = "example.azurecr.io/sales-forecasting@sha256:" + "1" * 64


class TemplateTests(TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[1] / "infra/azure/settings.example.json"
        self.settings = json.loads(source.read_text())

    def test_roles_and_commands(self):
        check, job, api = render(self.settings, IMAGE)["resources"]
        self.assertEqual(check["properties"]["configuration"]["triggerType"], "Manual")
        self.assertIn("--dry-run", check["properties"]["template"]["containers"][0]["args"])
        self.assertEqual(job["properties"]["configuration"]["triggerType"], "Schedule")
        trainer = job["properties"]["template"]["containers"][0]
        self.assertEqual(trainer["args"], ["-m", "sales_forecasting.train_job"])
        self.assertIn("sf-key", json.dumps(job))
        self.assertNotIn("sales-api-key", json.dumps(job))
        self.assertNotIn("SF_", json.dumps(api))
        self.assertIn("sales-api-key", json.dumps(api))
        self.assertFalse(api["properties"]["configuration"]["ingress"]["external"])
        self.assertEqual(
            api["properties"]["template"]["containers"][0]["image"], trainer["image"]
        )

    def test_no_plaintext_key_in_configuration(self):
        self.settings["job"]["SF_KEY"] = "oops"
        with self.assertRaises(ValueError):
            render(self.settings, IMAGE)

    def test_reject_floating_image_or_shared_identity(self):
        with self.assertRaises(ValueError):
            render(self.settings, "example.azurecr.io/sales-forecasting:latest")
        self.settings["apiIdentity"] = self.settings["jobIdentity"]
        with self.assertRaises(ValueError):
            render(self.settings, IMAGE)
