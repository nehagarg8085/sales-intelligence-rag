import os
from datetime import date
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch

from sales_forecasting.agent import ask_ai, investigate
from sales_forecasting.sample_data import demo
from sales_forecasting.training import train
from sales_forecasting.usage import Usage


def response(i, o, cached=0):
    return NS(
        status="completed",
        output=[],
        output_text="CLARIFY",
        usage=NS(
            input_tokens=i,
            output_tokens=o,
            input_tokens_details=NS(cached_tokens=cached),
        ),
    )


class UsageTests(TestCase):
    def test_debugger_samples(self):
        u = Usage()
        for i, o in [(424, 36), (739, 38), (1058, 20)]:
            u.create(response, i=i, o=o)
        m = u.summary()
        self.assertEqual(m["context_growth"], [424, 739, 1058])
        self.assertEqual(
            (m["llm_calls"], m["input_tokens"], m["output_tokens"], m["total_tokens"]),
            (3, 2221, 94, 2315),
        )

    @patch.dict(
        os.environ,
        GROCERY_INPUT_USD_PER_MILLION="2",
        GROCERY_CACHED_USD_PER_MILLION="1",
        GROCERY_OUTPUT_USD_PER_MILLION="5",
    )
    def test_cache_not_counted_twice(self):
        u = Usage()
        u.create(response, i=100, o=20, cached=50)
        self.assertEqual(u.summary()["estimated_cost_usd"], 0.00025)
        self.assertEqual(u.summary()["total_tokens"], 120)

    def test_error(self):
        u = Usage()
        with self.assertRaises(TimeoutError):
            u.create(TimeoutErrorRaiser)
        self.assertEqual(u.summary()["failed_llm_calls"], 1)
        self.assertFalse(u.summary()["usage_complete"])
        self.assertIsNone(u.summary()["estimated_cost_usd"])

    @patch.dict(os.environ, AZURE_OPENAI_DEPLOYMENT="test")
    def test_isolated_requests(self):
        ms = train(demo(), date(2026, 12, 18))
        with patch("sales_forecasting.agent.client") as client:
            client.return_value.__enter__.return_value.responses.create.return_value = (
                response(424, 36)
            )
            for _ in range(2):
                out = investigate("Studio Headphones", ms, "demo", ask_ai)
                self.assertEqual(out["metrics"]["total_tokens"], 460)
                self.assertEqual(out["metrics"]["llm_calls"], 1)


def TimeoutErrorRaiser():
    raise TimeoutError()
