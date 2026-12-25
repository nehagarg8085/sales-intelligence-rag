"""Reproducible fictional data. Never used as a fallback for a cloud failure."""

from datetime import date, timedelta
from random import Random

from .settings import FORECAST_DAYS, HISTORY_DAYS

FIRST_DAY = date(2026, 12, 18)
STORES = ["ICA", "Coop", "Lidl", "Willys"]
PRODUCTS = [
    ("Coffee · 450 g", 220, 74.90),
    ("Oat drink · 1 L", 360, 23.90),
    ("Crispbread · 500 g", 180, 34.90),
    ("Milk · 1 L", 590, 16.90),
    ("Butter · 500 g", 280, 59.90),
    ("Yoghurt · 1 kg", 210, 32.90),
]


# Diagram 01 | Separate historical sales from the next seven plan days
# flowchart LR
#   A["Retailer and SKU"] --> B{"Day before forecast?"}
#   B -->|Yes| C["Simulate units sold"]
#   B -->|No| D["Keep units unknown"]
#   C --> E["Daily row with price and offer"]
#   D --> E
# End diagram
def demo():
    """Use the same random sequence as the original teaching example."""
    random = Random(17)
    start = FIRST_DAY - timedelta(days=HISTORY_DAYS)
    for store_index, store in enumerate(STORES):
        for sku_index, product in enumerate(PRODUCTS):
            sku, usual_units, price = product
            size = [1.05, 0.92, 1.13, 0.96][(store_index + sku_index) % 4]
            promotion_effect = [0.32, 0.41, 0.23, 0.37][(store_index + 2 * sku_index) % 4]
            first_offer = (store_index + sku_index) % 6
            for index in range(HISTORY_DAYS + FORECAST_DAYS):
                day = start + timedelta(days=index)
                if index < HISTORY_DAYS:
                    cycle = (index + 5 * store_index + 7 * sku_index) % 21
                    offer = int(cycle < 4)
                else:
                    plan_index = index - HISTORY_DAYS
                    offer = int(plan_index in (first_offer, first_offer + 1))

                weekend = int(day.weekday() >= 5)
                change = 1 + 0.00065 * index + 0.16 * weekend + promotion_effect * offer
                # Consume the same random draw for each date to keep fixtures stable.
                units = round(
                    size * usual_units * change + random.gauss(0, usual_units * 0.05)
                )
                if index >= HISTORY_DAYS:
                    units = None
                net_price = round(price * (1 - 0.15 * offer), 2)
                yield store, sku, day, units, offer, net_price
