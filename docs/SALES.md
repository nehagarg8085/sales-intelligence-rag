# Would you approve the offer?

A category manager has limited campaign budget. The question is whether selling more headphones would compensate for receiving less money per unit. Start with the simulated week of 18–24 December 2026. The dates are fixed so you can reproduce all the figures.

## 1. Read a row

A SKU identifies the exact product. A channel tells you where it was sold. One row describes a single date. These three rows come from [the example CSV](../examples/promotion-example.csv). A blank quantity means the day is still ahead.

| Channel | SKU | Day | Units | Promo | Net price in SEK |
|---|---|---|---:|---:|---:|
| Direct | Studio Headphones | 17 Dec | 245 | 0 | 74.90 |
| Direct | Studio Headphones | 18 Dec | unknown | 1 | 63.67 |
| Direct | Studio Headphones | 19 Dec | unknown | 1 | 63.67 |

The first row records a fact about the simulation. The other two contain a plan. Price belongs to the original calendar. The separate contribution calculator lets a planner test new price assumptions. The two sets of prices serve different questions.

## 2. Learn from earlier weeks

For each channel and SKU, start with 98 days. Predict the next seven using only earlier observations. Repeat this exercise four times, moving forward a week each time. Compare two methods.

- **Repeat last week** uses the previous Friday to predict Friday and so on.
- **Linear regression** estimates typical daily units, trend, weekday patterns and a change associated with a promotion flag. Negative predictions are clipped to zero and predictions are rounded to whole units.

Choose the method with the smaller sum of absolute mistakes. A tie selects regression. Use the final two weeks to measure error after the choice, then refit for the coming week using all 140 closed days.

| Measure | Example with actual units of 10 and 20 and forecasts of 12 and 17 |
|---|---|
| Absolute mistakes | 2 units on the first day and 3 on the second |
| MAE, average absolute mistake per day | (2 + 3) / 2 = 2.5 units |
| WAPE, total absolute mistakes relative to actual demand | (2 + 3) / (10 + 20) = 16.67% |

Undefined WAPE or a score above the approved ceiling stops publication. A good forecast error does not validate a causal campaign effect. If repeating last week won, promotion variation was scarce, or the promotion always coincided with the same weekday pattern, the app may provide a plan forecast while declining a promotion comparison. The minimum is seven historical days of each type and independent model inputs.

## 3. Run two forecasts together

Both sides use identical dates, SKU, channel selection and model version. For **all_days** the first forecast switches every offer on. **weekend_only** covers Saturday and Sunday. **planned** takes each channel's calendar. **custom** accepts seven switches starting at the first forecast date. The second forecast always switches every offer off. A comparison requires at least one offer day overall.

| Headphones across four channels | With the selected schedule | No offers | Difference |
|---|---:|---:|---:|
| Full week | 9,174 | 7,087 | +2,087 |
| Weekend | 7,683 | 7,087 | +596 |
| Planned | 7,684 | 7,087 | +597 |

For the full week, 2,087 divided by 7,087 gives **29.45%**. Add the selected units first. Averaging percentages gives small channels the same weight as large ones. If the baseline is zero, percentage change is undefined.

## 4. Check the money

Assume 100 SEK at regular price, 85 on offer, 55 variable cost per unit and 1,000 for the campaign. These illustrative figures apply equally to all selected channels.

| Scenario | Calculation | Contribution in SEK |
|---|---|---:|
| No offers | 7,087 × (100 − 55) | 318,915 |
| Full week | 9,174 × (85 − 55) − 1,000 | 274,220 |
| Difference | 274,220 − 318,915 | −44,695 |

The full campaign would need at least **10,664 units** at the offer price to match the baseline contribution. Check supplier funding and the campaign budget before approving. For a mixed calendar the app applies the offer price only to units sold on promoted channel-days. The campaign spend is deducted once. The volume target keeps regular-day units fixed and rounds up to a whole promoted unit. When the offer earns zero or less per unit, the planner leaves the volume target undefined.

This is a planning estimate. The model has a binary offer switch. Changing 85 to 90 changes contribution while the forecast quantity stays fixed. It does not estimate price elasticity. Stockouts, holidays, competitor prices, cannibalization, returns, taxes and overhead are outside this model. Use a controlled experiment to estimate causality.

## 5. Reproduce the request

```bash
curl -fsS http://127.0.0.1:8000/sales/v1/scenarios \
  -H 'Content-Type: application/json' \
  -d '{"sku":"Studio Headphones","campaign":"all_days","pricing":{"regular_price":"100","promotion_price":"85","unit_cost":"55","campaign_cost":"1000"}}'
```

Omitting `channels` selects every approved channel for this SKU. Use `"channels":["Direct","Marketplace"]` to restrict the scope. For a custom campaign supply `"campaign":"custom","calendar":[1,1,0,0,0,0,0]`. Include `expected_run_id` from `GET /sales/v1/catalog` when reproducing a specific release. A 409 means reload after a new publication. A 422 means the inputs or the selected comparison are unsupported.

## 6. Ask the analyst

```bash
curl -fsS http://127.0.0.1:8000/sales/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"What should I check before approving?","scenario":{"sku":"Studio Headphones","campaign":"all_days","expected_run_id":"demo"}}'
```

The server rebuilds the paired result as evidence `E1`. In the dashboard flow, the model receives the question, product, dates, campaign label, channel count, simulation flag, totals and interpretation warning. Structured prices, costs and source identifiers stay out of that prompt. Avoid typing sensitive data into the question. A model may ask for approved guidance. Only the executor can run the allowed tool. References and digits are checked before generated prose is shown. These checks cannot prove the explanation is true.

Local mode uses a scripted analyst by default. For a paid, cloud-backed test, export `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_DEPLOYMENT` and `AZURE_OPENAI_API_KEY` securely in your shell. Restart with `SALES_USE_GENAI=1 bash run-sales.sh`. The local **data** remains synthetic. Use a deployment supporting function tools via the Responses API. Compare the tool trace, token counts, model rounds and evidence in the answer. Do not send private business data without approval.

For older free-form questions without a scenario, the agent can choose `compare_sales` and `read_guidance` under a bounded LangGraph loop. The retrieval source is a small reviewed forecasting guide. The agent has no database command or campaign execution tool. An optional, separate document assistant remains outside the production sales entry point.
