"""Business examples, domain contracts and request safeguards."""

import json
import os
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from sales_forecasting import agent, api
from sales_forecasting.economics import Pricing, contributions
from sales_forecasting.http_boundary import MAX_REQUEST_BYTES
from sales_forecasting.model import forecast
from sales_forecasting.sample_data import FIRST_DAY, demo
from sales_forecasting.scenarios import ScenarioRequest, ScenarioService, difference
from sales_forecasting.server import app
from sales_forecasting.training import train

SKU = "Studio Headphones"
PRICES = {
    "regular_price": "100",
    "promotion_price": "85",
    "unit_cost": "55",
    "campaign_cost": "1000",
}


class ScenarioTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = train(demo(), FIRST_DAY)
        cls.service = ScenarioService(forecast)

    def run_case(self, **changes):
        return self.service.compare(self.models, ScenarioRequest(sku=SKU, **changes))

    def test_known_week_and_cost_tradeoff(self):
        data = self.run_case(pricing=PRICES)
        self.assertEqual(
            data["totals"],
            {
                "with_promotion": 9174,
                "without_promotion": 7087,
                "incremental_units": 2087,
                "change_pct": 29.45,
            },
        )
        self.assertEqual(data["contribution"]["difference"], "-44695.00")
        self.assertEqual(data["contribution"]["without_promotion"], "318915.00")
        self.assertEqual(sum(row["incremental_units"] for row in data["daily"]), 2087)

    def test_planned_week_uses_each_channels_schedule(self):
        data = self.run_case(campaign="planned", channels=["Direct", "Marketplace"])
        self.assertEqual(data["totals"], difference(3775, 3456))
        self.assertIsNone(data["contribution"])
        self.assertNotEqual(data["rows"][0]["calendar"], data["rows"][1]["calendar"])

    def test_weekend_uses_real_dates(self):
        data = self.run_case(campaign="weekend_only")
        self.assertEqual(
            [day["day"] for day in data["daily"] if day["channels_on_offer"]],
            ["2026-12-19", "2026-12-20"],
        )
        for day in data["daily"]:
            if not day["channels_on_offer"]:
                self.assertEqual(day["incremental_units"], 0)

    def test_cost_only_once_and_only_promoted_units_discounted(self):
        result = contributions(Pricing(**PRICES), 100, 60, 50)
        self.assertEqual(result["without_promotion"], "4500.00")
        self.assertEqual(result["with_promotion"], "3050.00")
        self.assertEqual(result["difference"], "-1450.00")

    def test_whole_offer_units_needed_to_match_baseline(self):
        full_week = self.run_case(pricing=PRICES)["contribution"]
        self.assertEqual(full_week["required_offer_units"], 10664)
        # 50 regular units already contribute 2250. The remaining gap is 3250.
        mixed = contributions(Pricing(**PRICES), 100, 60, 50)
        self.assertEqual(mixed["required_offer_units"], 109)

    def test_target_undefined_for_nonpositive_offer_margin(self):
        for offer in ["55", "40"]:
            prices = Pricing(**dict(PRICES, promotion_price=offer))
            self.assertIsNone(contributions(prices, 100, 60, 50)["required_offer_units"])

    def test_zero_target_when_regular_days_already_cover_baseline(self):
        money = contributions(Pricing(**PRICES), 10, 1, 100)
        self.assertEqual(money["required_offer_units"], 0)

    def test_price_changes_money_only(self):
        first = self.run_case(pricing=PRICES)
        second = self.run_case(pricing=dict(PRICES, promotion_price="99"))
        self.assertEqual(first["totals"], second["totals"])
        self.assertNotEqual(first["contribution"], second["contribution"])

    def test_zero_baseline_is_not_infinite_lift(self):
        self.assertIsNone(difference(400, 0)["change_pct"])
        self.assertEqual(difference(0, 10)["change_pct"], -100)

    def test_invalid_inputs(self):
        for change in [
            {"campaign": "custom", "calendar": [0] * 7},
            {"calendar": [1] * 7},
            {"campaign": "custom", "calendar": [1] * 6 + [True]},
            {"campaign": "custom", "calendar": [1] * 6 + [2]},
            {"campaign": "custom", "calendar": [1]},
            {"pricing": dict(PRICES, unit_cost="-0.01")},
            {"pricing": dict(PRICES, promotion_price="120")},
            {"pricing": dict(PRICES, unit_cost="NaN")},
            {"totals": {"incremental_units": 789}},
        ]:
            with self.subTest(change=change), self.assertRaises(ValidationError):
                self.run_case(**change)

    def test_unknown_and_repeated_channels_rejected(self):
        for names in [["Direct", "Direct"], ["Direct", "unknown"]]:
            with self.subTest(names=names), self.assertRaises(ValueError):
                self.run_case(channels=names)

    def test_ineligible_or_mixed_release_fails_entire_comparison(self):
        for field, new in [
            ("scenario_ok", False),
            ("run_id", "other"),
            ("currency", "EUR"),
            ("first", "2026-12-19"),
        ]:
            items = deepcopy(self.models)
            selected = next(x for x in items if x["sku"] == SKU)
            selected[field] = new
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.service.compare(items, ScenarioRequest(sku=SKU))

    def test_custom_policy_requires_no_change_to_the_comparison_loop(self):
        def launch_day(item):
            return [1, 0, 0, 0, 0, 0, 0]

        service = ScenarioService(forecast, {"launch": launch_day})
        data = service.compare(self.models, ScenarioRequest(sku=SKU, campaign="launch"))
        direct = self.run_case(campaign="custom", calendar=launch_day(None))
        self.assertEqual(data["totals"], direct["totals"])

    def test_new_industrial_sku_and_substitute_predictor(self):
        def predictor(item, override=None):
            daily = [{"units": 10 + flag} for flag in override]
            return {"daily": daily, "units": sum(row["units"] for row in daily)}

        row = dict(
            self.models[0], sku="Bearing 6204", store="B2B", currency="EUR", scenario_ok=True
        )
        data = ScenarioService(predictor).compare([row], ScenarioRequest(sku=row["sku"]))
        self.assertEqual(data["currency"], "EUR")
        self.assertEqual(data["totals"], difference(77, 70))

    def test_negative_effect_is_reported_without_clipping(self):
        row = dict(
            self.models[0], scenario_ok=True, coefficients=[100.0] + [0.0] * 7 + [-10.0]
        )
        result = self.service.compare([row], ScenarioRequest(sku=row["sku"]))
        self.assertEqual(result["totals"]["incremental_units"], -70)


@patch.dict(os.environ, SALES_MODE="demo", SALES_USE_GENAI="0")
class HttpTests(TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.url = "/sales/v1/scenarios"

    def test_headers_and_versioned_catalog(self):
        response = self.client.get("/sales/v1/catalog")
        self.assertTrue(response.json()["simulated"])
        self.assertEqual(len(response.json()["products"]), 24)
        self.assertIn("x-request-id", response.headers)
        self.assertEqual(response.headers["cache-control"], "no-store")
        for file in ["planner.css", "dashboard.js"]:
            self.assertEqual(self.client.get("/sales/" + file).status_code, 200)

    def test_bad_release_rejected(self):
        self.assertEqual(
            self.client.post(
                self.url, json={"sku": SKU, "expected_run_id": "earlier"}
            ).status_code,
            409,
        )

    def test_oversize_body_rejected_before_computation(self):
        with patch.object(api, "load_models") as read:
            response = self.client.post(self.url, json={"sku": "x" * MAX_REQUEST_BYTES})
            self.assertEqual(response.status_code, 413)
            read.assert_not_called()

    def test_anonymous_cloud_request_denied(self):
        with (
            patch.dict(os.environ, SALES_MODE="azure", SALES_API_KEY="x" * 32),
            patch.object(api, "azure_models") as storage,
        ):
            self.assertEqual(self.client.get("/sales/v1/catalog").status_code, 401)
            self.assertEqual(self.client.post(self.url, json={"sku": SKU}).status_code, 401)
            storage.assert_not_called()

    def test_input_values_are_not_echoed(self):
        response = self.client.post(
            self.url, json={"sku": SKU, "pricing": {"unit_cost": "private123"}}
        )
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("private123", response.text)

    def test_pinned_agent_uses_exact_scenario_and_records_attempts_once(self):
        request = {
            "sku": SKU,
            "campaign": "custom",
            "calendar": [1, 0, 0, 0, 1, 1, 1],
            "pricing": PRICES,
        }
        data = self.client.post(self.url, json=request).json()
        response = self.client.post(
            "/sales/ask", json={"question": "What is the risk?", "scenario": request}
        ).json()
        self.assertEqual(data, response["evidence"][0]["data"])
        self.assertEqual(response["trace"], ["compare_promotions", "read_guidance"])
        self.assertEqual(response["metrics"]["successful_tool_calls"], 2)
        self.assertEqual(response["metrics"]["tool_call_count"], 2)
        self.assertEqual(response["metrics"]["llm_calls"], 0)

    def test_agent_cannot_swap_products_when_scope_is_fixed(self):
        data = self.client.post(self.url, json={"sku": SKU, "pricing": PRICES}).json()

        def rogue(history, models):
            self.assertNotIn("unit_cost", str(history))
            self.assertNotIn("source_id", str(history))
            return [
                SimpleNamespace(
                    type="function_call", name="compare_sales", arguments="{}", call_id="bad"
                )
            ], ""

        result = agent.investigate(
            "Compare this", api.demo_models(), "demo", rogue, paired=data
        )
        self.assertEqual(result["status"], "invalid_tool")
        self.assertEqual(result["metrics"]["failed_tool_calls"], 1)
        self.assertEqual(len(result["evidence"]), 1)

    def test_scoped_azure_planner_receives_only_guidance_tool(self):
        with (
            patch.dict(os.environ, SALES_USE_GENAI="1", AZURE_OPENAI_DEPLOYMENT="test"),
            patch.object(agent, "client") as client,
        ):
            create = client.return_value.__enter__.return_value.responses.create
            create.return_value = SimpleNamespace(
                status="completed", output=[], output_text="Review capacity [E1]."
            )
            result = self.client.post(
                "/sales/ask",
                json={
                    "question": "Interpret this",
                    "scenario": {"sku": SKU, "pricing": PRICES},
                },
            ).json()
            self.assertEqual(result["status"], "ok")
            payload = create.call_args.kwargs
            self.assertEqual([t["name"] for t in payload["tools"]], ["read_guidance"])
            context = json.loads(payload["input"][0]["content"])
            self.assertNotIn("contribution", context["E1"])
            self.assertEqual(context["E1"]["totals"]["incremental_units"], 2087)


class ContractFailureTests(TestCase):
    def test_reject_invalid_predictions_from_new_adapter(self):
        def inconsistent(model, override=None):
            return {"units": 400, "daily": [{"units": 55}] * 7}

        service = ScenarioService(inconsistent)
        with self.assertRaisesRegex(ValueError, "Inconsistent"):
            service.compare(api.demo_models(), ScenarioRequest(sku=SKU))

    def test_reject_invalid_policy(self):
        service = ScenarioService(forecast, {"invalid": lambda model: [0, 1, 1]})
        with self.assertRaisesRegex(ValueError, "Invalid promotion policy"):
            service.compare(api.demo_models(), ScenarioRequest(sku=SKU, campaign="invalid"))

    def test_duplicate_keys_do_not_drop_a_sku(self):
        from sales_forecasting.model_store import expected_catalog

        with patch.dict(os.environ, SALES_CATALOG='{"North":["A"],"North":["B"]}'):
            with self.assertRaisesRegex(ValueError, "Duplicate channel"):
                expected_catalog()
