"""Per-investigation usage. Never retain prompt text, keys or tool arguments."""

from math import isfinite
from time import perf_counter

from sales_forecasting.telemetry import meter

from .settings import setting

calls = meter.create_counter("sales.llm.calls")
duration = meter.create_histogram("sales.llm.duration", unit="ms")
tokens = meter.create_counter("sales.llm.tokens", unit="{token}")


# Diagram 20 | Count actual model usage and estimate cost only with configured rates
# flowchart TD
#   A["Model round"] --> B["Record input, cached and output tokens"]
#   B --> C{"Usage and applicable prices known?"}
#   C -->|No| D["Leave cost unknown"]
#   C -->|Yes| E["Deduct cached tokens from regular input"]
#   E --> F["Price each group and add once"]
# End diagram
def estimate(input_tokens, output_tokens, cached_tokens):
    """Optional flat per-million USD prices for one configured deployment."""
    try:
        amounts = {
            "INPUT": input_tokens - cached_tokens,
            "OUTPUT": output_tokens,
            "CACHED": cached_tokens,
        }
        cost = 0.0
        for key, n in amounts.items():
            if n:
                raw_price = setting(key + "_USD_PER_MILLION")
                if not raw_price:
                    return None
                price = float(raw_price)
                if price < 0 or not isfinite(price):
                    return None
                cost += price * n / 1_000_000
        return round(cost, 9) if isfinite(cost) else None
    except (TypeError, ValueError):
        return None


class Usage:
    def __init__(self):
        self.rounds = []

    def create(self, create_response, **kwargs):
        started = perf_counter()
        response = None
        try:
            response = create_response(**kwargs)
            return response
        finally:
            elapsed = round((perf_counter() - started) * 1000, 2)
            status = getattr(response, "status", None) or "error"
            u = getattr(response, "usage", None)
            details = getattr(u, "input_tokens_details", None)
            row = dict(
                status=status,
                latency_ms=elapsed,
                input_tokens=getattr(u, "input_tokens", None),
                output_tokens=getattr(u, "output_tokens", None),
                cached_tokens=getattr(details, "cached_tokens", None),
            )
            self.rounds.append(row)
            try:
                calls.add(1, {"status": status})
                duration.record(elapsed, {"status": status})
                for kind in ("input_tokens", "output_tokens"):
                    if row[kind] is not None:
                        tokens.add(row[kind], {"kind": kind})
            except Exception:
                # A metrics exporter failure must not change the model result.
                pass

    def summary(self):
        inputs = 0
        outputs = 0
        cached = 0
        failures = 0
        context_growth = []
        usage_complete = True
        cache_known = True
        for row in self.rounds:
            if row["status"] != "completed":
                failures += 1
            if row["input_tokens"] is None or row["output_tokens"] is None:
                usage_complete = False
            if row["cached_tokens"] is None:
                cache_known = False
            inputs += row["input_tokens"] or 0
            outputs += row["output_tokens"] or 0
            cached += row["cached_tokens"] or 0
            context_growth.append(row["input_tokens"])
        cost = None
        if self.rounds and usage_complete and cache_known:
            cost = estimate(inputs, outputs, cached)
        return {
            "llm_calls": len(self.rounds),
            "failed_llm_calls": failures,
            "usage_complete": usage_complete,
            "input_tokens": inputs,
            "output_tokens": outputs,
            "total_tokens": inputs + outputs,
            "cached_tokens": cached if cache_known else None,
            "context_growth": context_growth,
            "estimated_cost_usd": cost,
            "llm_rounds": self.rounds,
        }
