# Share a one-minute walkthrough

## Start with the decision

Ask whether a promotion should run when units are expected to rise but contribution falls. Show **Studio Headphones** across all four channels. Switch between **Full week** and **Weekend**. Point out that the baseline stays at 7,087. The full-week campaign needs 10,664 units to match baseline contribution at the sample offer price. The two scenarios use the same model and dates.

In the running app, change the offer price from 85 to 90 and apply it. The unit forecast stays put. Explain why this model needs a different feature and enough historical discount variation before it could estimate price sensitivity. Ask the analyst what to verify, then open its evidence.

## What to share

Use the simulated preview in the README and the standalone demo. Build the latter in a configured sales environment with the command below.

```bash
python -m scripts.build_showcase Promotion-Scenario-Planner.html
```

Open the resulting HTML locally. It embeds 90 precomputed Python comparisons across six products, four individual channels plus the aggregate, and three schedules. The offline version uses fixed example prices. Editable schedules, custom economics and the analyst run in the full service.

The standalone page has no backend or cloud credentials. Keep raw data, environment settings, the internal API, private code review and deployment details out of a public post. Review any hosted artifact and repository permissions separately.

## Suggested post

> Would you approve a promotion that sold 29% more units?
>
> I built a Promotion Scenario Planner to explore that question. In one simulated headphones campaign, the model projected 2,087 more units over seven days. With the sample discount and costs, contribution fell by SEK 44,695.
>
> I wanted the decision to be easy to inspect. Python calculates both forecasts for the same product, dates and channels. A LangGraph analyst can explain the result using approved evidence. The production design separates the Snowflake data feed, Azure training job and read-only API.
>
> The most useful part of the exercise was learning where the model should decline a comparison. A product that has always been discounted on the same weekday gives us very little evidence about what drove sales.
>
> These are simulated scenarios. What checks would you want before approving a real campaign?
