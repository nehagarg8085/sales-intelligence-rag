"""Build a standalone, synthetic-only demo. No credentials, APIs or tracking scripts."""

import json
import sys
from pathlib import Path

from sales_forecasting.model import forecast
from sales_forecasting.sample_data import FIRST_DAY, PRODUCTS, STORES, demo
from sales_forecasting.scenarios import ScenarioRequest, ScenarioService
from sales_forecasting.training import train

SOURCE = Path(__file__).resolve().parents[1] / "sales_forecasting"


def build():
    models = train(demo(), FIRST_DAY)
    service = ScenarioService(forecast)
    pricing = {
        "regular_price": "100",
        "promotion_price": "85",
        "unit_cost": "55",
        "campaign_cost": "1000",
    }
    products = []
    for model in models:
        products.append(
            {"channel": model["store"], "sku": model["sku"], "eligible": model["scenario_ok"]}
        )
    data = {
        "pricing": pricing,
        "catalog": {
            "products": products,
            "simulated": True,
            "currency": "SEK",
            "run_id": "demo",
            "first": str(FIRST_DAY),
        },
        "results": {},
    }
    for sku, _, _ in PRODUCTS:
        by_channel = {}
        for channel in ["", *STORES]:
            by_channel[channel] = {}
            for campaign in service.policies:
                request = ScenarioRequest(
                    sku=sku,
                    channels=[channel] if channel else [],
                    campaign=campaign,
                    pricing=pricing,
                )
                by_channel[channel][campaign] = service.compare(models, request)
        data["results"][sku] = by_channel
    page = (SOURCE / "index.html").read_text()
    page = page.replace(
        "script-src 'self'; style-src 'self'; connect-src 'self'",
        "script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'",
    )
    css = (SOURCE / "planner.css").read_text()
    js = (SOURCE / "dashboard.js").read_text()
    page = page.replace(
        '<link rel="stylesheet" href="./planner.css">', "<style>" + css + "</style>"
    )
    page = page.replace(
        '<script src="./dashboard.js"></script>', "<script>" + js + "</script>"
    )
    content = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    return page.replace(
        'type="application/json">null</script>',
        'type="application/json">' + content + "</script>",
    )


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(build(), encoding="utf-8")
