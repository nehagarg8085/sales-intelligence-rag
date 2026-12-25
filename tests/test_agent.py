import json
import os
from datetime import date
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from sales_forecasting.agent import investigate
from sales_forecasting.api import app
from sales_forecasting.sample_data import demo
from sales_forecasting.training import train


def call(name="compare_sales", **args):
    return (
        [
            SimpleNamespace(
                type="function_call", name=name, arguments=json.dumps(args), call_id="c"
            )
        ],
        "",
    )


def compare(scenario="planned", store="Direct"):
    return call(sku="Studio Headphones", retailers=[store], scenario=scenario)


class AgentTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ms = train(demo(), date(2026, 12, 18))

    def run_script(self, *items):
        it = iter(items)
        return investigate("Compare studio headphones", self.ms, "demo", lambda h, m: next(it))

    def test_explanation(self):
        a = self.run_script(
            compare(),
            call("read_guidance", topic="limitations"),
            ([], "Check stockouts [E1] [E2]."),
        )
        self.assertEqual(a["status"], "ok")
        self.assertIn("Check stockouts", a["answer"])
        self.assertEqual(a["trace"], ["compare_sales", "read_guidance"])

    def test_unknown_citation(self):
        a = self.run_script(compare(), ([], "This is made up [E91]"))
        self.assertEqual(a["status"], "evidence_only")
        self.assertNotIn("made up", a["answer"])

    def test_extra_number(self):
        a = self.run_script(compare(), ([], "Expect 300000 units [E1]"))
        self.assertNotIn("300000", a["answer"])

    def test_replay(self):
        self.assertEqual(self.run_script(compare(), compare())["status"], "invalid_tool")

    def test_unapproved(self):
        self.assertEqual(self.run_script(call("update_price"))["status"], "invalid_tool")

    def test_timeout(self):
        self.assertEqual(self.run_script(compare())["status"], "model_unavailable")

    def test_budget(self):
        a = self.run_script(
            *[compare(store=s) for s in ("Direct", "Marketplace", "Wholesale", "Retail")],
            compare("no_promotions"),
            compare("weekend_only"),
        )
        self.assertEqual(a["status"], "budget")
        self.assertEqual(len(a["trace"]), 5)

    @patch.dict(os.environ, SALES_MODE="demo", SALES_USE_GENAI="0")
    def test_endpoint(self):
        with TestClient(app) as client:
            a = client.post(
                "/ask", json={"question": "Studio Headphones without promotions?"}
            ).json()
            self.assertEqual(a["evidence"][1]["data"]["change_vs_plan"], -597)
            self.assertEqual(a["engine"], "offline_rules")
            self.assertEqual(
                client.post("/ask", json={"question": "Sales next month?"}).json()["status"],
                "clarify",
            )

    @patch.dict(os.environ, SALES_MODE="azure")
    def test_auth(self):
        self.assertEqual(
            TestClient(app).post("/ask", json={"question": "Studio Headphones?"}).status_code,
            401,
        )

    def test_sdk_transport(self):
        import httpx
        from openai import OpenAI

        from sales_forecasting.agent import ask_ai

        calls = []

        def transport(req):
            body = json.loads(req.content)
            calls.append(body)
            if len(calls) == 1:
                out = dict(
                    type="function_call",
                    name="compare_sales",
                    id="fc_1",
                    call_id="call_a",
                    arguments=json.dumps(
                        dict(sku="Studio Headphones", retailers=["Direct"], scenario="planned")
                    ),
                )
            else:
                out = dict(
                    type="message",
                    role="assistant",
                    status="completed",
                    id="msg_2",
                    content=[
                        dict(
                            type="output_text",
                            text="Review the weekly plan [E1].",
                            annotations=[],
                        )
                    ],
                )
            return httpx.Response(
                200,
                json=dict(
                    id="resp_1",
                    object="response",
                    status="completed",
                    output=[out],
                    model="test",
                    created_at=1,
                ),
            )

        def local():
            return OpenAI(
                api_key="fake",
                http_client=httpx.Client(transport=httpx.MockTransport(transport)),
            )

        with (
            patch("sales_forecasting.agent.client", side_effect=local),
            patch.dict(os.environ, AZURE_OPENAI_DEPLOYMENT="test"),
        ):
            result = investigate("Direct studio headphones", self.ms, "demo", ask_ai)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(calls[1]["input"][-1]["call_id"], "call_a")
        self.assertIn("Review the weekly plan", result["answer"])
