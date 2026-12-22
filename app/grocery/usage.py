"""Per-investigation usage. Never retain prompt text, keys or tool arguments."""

import os
from math import isfinite
from time import perf_counter
from app.telemetry import meter

calls = meter.create_counter("grocery.llm.calls")
duration = meter.create_histogram("grocery.llm.duration", unit="ms")
tokens = meter.create_counter("grocery.llm.tokens", unit="{token}")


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
                price = float(os.environ[f"GROCERY_{key}_USD_PER_MILLION"])
                if price < 0 or not isfinite(price):
                    return None
                cost += price * n / 1_000_000
        return round(cost, 9) if isfinite(cost) else None
    except (KeyError, ValueError):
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
        rows = self.rounds

        def total(key):
            return sum(row[key] or 0 for row in rows)

        inputs, outputs = total("input_tokens"), total("output_tokens")
        cached = total("cached_tokens")
        complete = all(
            r["input_tokens"] is not None and r["output_tokens"] is not None
            for r in rows
        )
        cache_known = all(r["cached_tokens"] is not None for r in rows)
        return dict(
            llm_calls=len(rows),
            failed_llm_calls=sum(r["status"] != "completed" for r in rows),
            usage_complete=complete,
            input_tokens=inputs,
            output_tokens=outputs,
            total_tokens=inputs + outputs,
            cached_tokens=cached if cache_known else None,
            context_growth=[r["input_tokens"] for r in rows],
            estimated_cost_usd=estimate(inputs, outputs, cached)
            if rows and complete and cache_known
            else None,
            llm_rounds=rows,
        )