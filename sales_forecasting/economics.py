"""A separate optional calculation. Prices do not train or change the unit forecast."""

from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal, localcontext

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Pricing(BaseModel):
    """Per-unit amounts in one reporting currency, plus a one-off campaign cost."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    regular_price: Decimal = Field(gt=0, max_digits=12, decimal_places=4)
    promotion_price: Decimal = Field(gt=0, max_digits=12, decimal_places=4)
    unit_cost: Decimal = Field(ge=0, max_digits=12, decimal_places=4)
    campaign_cost: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=4)

    @model_validator(mode="after")
    def check_discount(self):
        if self.promotion_price > self.regular_price:
            raise ValueError("Promotion price must not exceed the regular price")
        return self


def amount(value: Decimal) -> str:
    # Serialize money as decimal strings, with two display places in this planner.
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# Diagram 28 | Check if extra units offset the discount
# flowchart TD
#   A["Regular price and cost"] --> B["No-offer contribution"]
#   C["Promoted days only"] --> D["Apply the offer price"]
#   E["Remaining days"] --> F["Keep the regular price"]
#   D --> G["Subtract unit costs and one campaign cost"]
#   F --> G
#   B --> H["Compare contribution"]
#   G --> H
# End diagram
def contributions(
    prices: Pricing, baseline_units: int, offer_units: int, regular_units: int
) -> dict:
    """Contribution excludes overhead, taxes, returns and unmodeled channel costs."""
    with localcontext() as context:
        # Preserve sub-cent precision even when hundreds of channels are combined.
        context.prec = 40
        regular_margin = prices.regular_price - prices.unit_cost
        offer_margin = prices.promotion_price - prices.unit_cost
        baseline = baseline_units * regular_margin
        regular_part = regular_units * regular_margin
        campaign = offer_units * offer_margin + regular_part - prices.campaign_cost
        difference = campaign - baseline

        # Hold regular-day volume fixed. Only whole promoted units can close the gap.
        required_offer_units = None
        if offer_margin > 0:
            gap = max(Decimal(0), baseline + prices.campaign_cost - regular_part)
            required_offer_units = int(
                (gap / offer_margin).to_integral_value(rounding=ROUND_CEILING)
            )
        return {
            "without_promotion": amount(baseline),
            "with_promotion": amount(campaign),
            "difference": amount(difference),
            "required_offer_units": required_offer_units,
            "units_at_offer_price": offer_units,
            "units_at_regular_price": regular_units,
            "price_response_modeled": False,
        }
