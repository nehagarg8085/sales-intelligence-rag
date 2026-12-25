# Business logic

These diagrams come from the source comments. Select a filename to read the implementation.

## 01 · Separate historical sales from the next seven plan days

[sample_data.py](../sales_forecasting/sample_data.py#L20)

```mermaid
flowchart LR
  A["Channel and SKU"] --> B{"Day before forecast?"}
  B -->|Yes| C["Simulate units sold"]
  B -->|No| D["Keep units unknown"]
  C --> E["Daily row with price and offer"]
  D --> E
```

## 02 · Reject missing days and prevent future sales from leaking into training

[training.py](../sales_forecasting/training.py#L17)

```mermaid
flowchart TD
  A["Daily sales row"] --> B{"Date in history?"}
  B -->|Yes| C["Require whole units at least zero"]
  B -->|No| D["Require NULL actuals"]
  C --> E{"Exactly one row per date?"}
  D --> E
  E -->|Yes| F["Train the channel and SKU"]
  E -->|No| G["Stop this refresh"]
```

## 03 · Convert each day into clues for a linear forecast

[training.py](../sales_forecasting/training.py#L82)

```mermaid
flowchart LR
  A["Calendar date"] --> B["Elapsed time and weekday"]
  C["Promotion flag"] --> D["One input row"]
  B --> D
  D --> E["Fit using earlier sales"]
```

## 04 · Choose a method before inspecting the two test weeks

[training.py](../sales_forecasting/training.py#L127)

```mermaid
flowchart TD
  A["140 past days"] --> B["Start with 98 known days"]
  B --> C["Predict each of four later weeks using only earlier days"]
  C --> D{"Linear error no higher than repeating last week?"}
  D -->|Yes| E["Choose linear"]
  D -->|No| F["Choose repeat last week"]
  E --> G["Score two later weeks separately"]
  F --> G
```

## 05 · Decide whether a change to the offer calendar can be estimated

[training.py](../sales_forecasting/training.py#L161)

```mermaid
flowchart LR
  A{"Linear won?"} -->|No| D["Original plan only"]
  A -->|Yes| B{"At least seven days of each kind?"}
  B -->|No| D
  B -->|Yes| C{"Independent calendar clues?"}
  C -->|No| D
  C -->|Yes| E["Allow offer comparisons"]
```

## 06 · Forecast units and keep original prices separate from an edited plan

[model.py](../sales_forecasting/model.py#L9)

```mermaid
flowchart TD
  A["Trained model"] --> B{"Offer override?"}
  B -->|No| C["Published calendar and prices"]
  B -->|Yes| D{"Enough promotion history?"}
  D -->|No| E["Decline unsupported scenario"]
  D -->|Yes| F["Edited calendar, units only"]
  F --> G["Estimate seven daily quantities"]
  C --> G
```

## 07 · Combine checkout lines with every selected day in the sales calendar

[view.sql](../sales_forecasting/view.sql#L2)

```mermaid
flowchart LR
  A["Completed receipts"] --> B["Sum units by channel, SKU and date"]
  C["Calendar including days with no receipts"] --> D["Left join"]
  B --> D
  D --> E{"Day confirmed?"}
  E -->|No| F["Unknown units"]
  E -->|Yes| G["Confirmed sum or zero if no lines"]
```

## 08 · Read a bounded calendar without granting the agent a SQL tool

[snowflake_source.py](../sales_forecasting/snowflake_source.py#L42)

```mermaid
flowchart LR
  A["Local business date"] --> B["Bind start and end dates"]
  B --> C["Read the fixed Snowflake view"]
  C --> D{"Expected row limit exceeded?"}
  D -->|Yes| E["Abort refresh"]
  D -->|No| F["Check each daily series"]
```

## 09 · Verify the exact snapshot before publishing and before serving it

[model_store.py](../sales_forecasting/model_store.py#L126)

```mermaid
flowchart TD
  A["Decode a bounded JSON file"] --> B{"Age under 24 hours and correct date?"}
  B -->|No| C["Stop and report unavailable"]
  B -->|Yes| D{"Catalog and models complete?"}
  D -->|No| C
  D -->|Yes| E["Return verified models"]
```

## 10 · Keep each successful training candidate and avoid stale overwrites

[model_store.py](../sales_forecasting/model_store.py#L172)

```mermaid
flowchart LR
  A["Verified candidate"] --> B["Create a unique run file"]
  B --> C{"Active version unchanged?"}
  C -->|Yes| D["Publish sales.json"]
  C -->|No| E["Leave newer publication alone"]
```

## 11 · Qualify every model before promoting the batch

[pipeline.py](../sales_forecasting/pipeline.py#L25)

```mermaid
flowchart TD
  A["Recent test weeks"] --> B{"Error known and within limit?"}
  B -->|No| C["Reject the entire run"]
  B -->|Yes| D["Check price totals and supported scenarios"]
  D --> E{"All values valid?"}
  E -->|No| C
  E -->|Yes| F["Eligible to publish"]
```

## 12 · Training and publication are separate decisions

[pipeline.py](../sales_forecasting/pipeline.py#L52)

```mermaid
flowchart TD
  A["Read approved daily series"] --> B["Validate and fit each SKU"]
  B --> C{"Scores and snapshot valid?"}
  C -->|No| D["Keep current publication"]
  C -->|Yes| E{"Publisher supplied?"}
  E -->|No| F["Return validation report"]
  E -->|Yes| G["Archive and conditionally replace active model"]
```

## 13 · Authenticate before reading sales data

[api.py](../sales_forecasting/api.py#L63)

```mermaid
flowchart TD
  A["Request"] --> B{"Explicit demo mode?"}
  B -->|Yes| C["Use simulated sales"]
  B -->|No| D{"Azure mode and valid key?"}
  D -->|No| E["Reject access"]
  D -->|Yes| F{"Current complete snapshot?"}
  F -->|No| G["Report unavailable"]
  F -->|Yes| H["Serve only that snapshot"]
```

## 14 · Compare the same product across the same seven dates

[tools.py](../sales_forecasting/tools.py#L19)

```mermaid
flowchart TD
  A["SKU and selected channels"] --> B{"Complete matching week?"}
  B -->|No| C["Reject partial totals"]
  B -->|Yes| D["Compute each original forecast"]
  D --> E["Apply the requested offer calendar"]
  E --> F["Sum units and subtract the plan"]
  E -->|Unsupported| C
```

## 15 · Retrieve a relevant paragraph from the approved sales guide

[retrieval.py](../sales_forecasting/retrieval.py#L23)

```mermaid
flowchart LR
  A["Question words"] --> C["Score word matches"]
  B["Passages on this topic"] --> C
  C --> D["Prefer informative terms"]
  D --> E["Return text and source ID"]
```

## 16 · Retain complete evidence but send less text to the next model round

[agent.py](../sales_forecasting/agent.py#L146)

```mermaid
flowchart LR
  A["Evidence with IDs"] --> B["Keep original for user"]
  A --> C["Copy for the planner"]
  C --> D["Omit repeated forecast source paths"]
  D --> E["Compact JSON with evidence ID"]
```

## 17 · LangGraph chooses one read-only tool at a time

[agent.py](../sales_forecasting/agent.py#L215)

```mermaid
flowchart TD
  A["Question and approved catalog"] --> B{"Planner requests a tool?"}
  B -->|No| C["Check citations and display results"]
  B -->|Yes| D{"Allowed, new and within budget?"}
  D -->|No| C
  D -->|Yes| E["Run one tool and record its outcome"]
  E -->|Success| F["Add evidence to the request"]
  F --> B
  E -->|Failure| C
```

## 18 · Decide which parts of the answer can be shown

[answers.py](../sales_forecasting/answers.py#L57)

```mermaid
flowchart TD
  A["Tool results"] --> B{"Any forecast?"}
  B -->|No| C["Clarify or report unavailable"]
  B -->|Yes| D["Print numbers from Python"]
  D --> E{"AI text passes citation and digit checks?"}
  E -->|Yes| F["Include qualitative explanation"]
  E -->|No| G["Show evidence only"]
```

## 19 · Bound the number of agent requests per process

[admission.py](../sales_forecasting/admission.py#L19)

```mermaid
flowchart TD
  A["New question"] --> B{"Room for this request?"}
  B -->|No| C["Return 503 and retry delay"]
  B -->|Yes| D{"Execution slot within five seconds?"}
  D -->|No| C
  D -->|Yes| E["Run the planner"]
  E --> F["Release both slots even on failure"]
```

## 20 · Count actual model usage and estimate cost only with configured rates

[usage.py](../sales_forecasting/usage.py#L15)

```mermaid
flowchart TD
  A["Model round"] --> B["Record input, cached and output tokens"]
  B --> C{"Usage and applicable prices known?"}
  C -->|No| D["Leave cost unknown"]
  C -->|Yes| E["Deduct cached tokens from regular input"]
  E --> F["Price each group and add once"]
```

## 21 · Prepare the dashboard for interactive promotions

[model.py](../sales_forecasting/model.py#L73)

```mermaid
flowchart TD
  A["One channel and product"] --> B{"Supports edited plans?"}
  B -->|No| C["Keep original units and disable edits"]
  B -->|Yes| D["Predict each day with and without offers"]
  C --> E["Return dashboard rows"]
  D --> E
```

## 22 · Keep every chart and export tied to one response

[dashboard.js](../sales_forecasting/dashboard.js#L183)

```mermaid
flowchart TD
  A["Change SKU or campaign"] --> B["Build a request for this release"]
  B --> C{"Offline example?"}
  C -->|Yes| D["Read a precomputed Python result"]
  C -->|No| E["Ask the signed-in forecast service"]
  D --> F["Ignore responses for old selections"]
  E --> F
  F --> G["Render both series and export the same values"]
```

## 23 · Refit the selected approach for the next seven days

[training.py](../sales_forecasting/training.py#L180)

```mermaid
flowchart TD
  A["Validated series"] --> B["Choose method using past weeks"]
  B --> C["Report error on later weeks"]
  C --> D["Fit coefficients on all 140 historical days"]
  C --> E["Retain latest week for baseline"]
  D --> F["Store parameters, scores and future plan"]
  E --> F
```

## 24 · Keep the existing feedback assistant separate from sales predictions

[feedback_agent.py](../sales_forecasting/feedback_agent.py#L106)

```mermaid
flowchart TD
  A["Feedback question"] --> B{"Tool requested and allowed?"}
  B -->|No| C["Complete answer or stop"]
  B -->|Yes| D{"Which evidence?"}
  D -->|Text| E["Look up document excerpts"]
  D -->|Counts| F["Read grouped complaint records"]
  E --> G["Record result and return evidence"]
  F --> G
  G --> B
```

## 25 · Answer optional document questions from supplied evidence

[rag.py](../sales_forecasting/rag.py#L37)

```mermaid
flowchart TD
  A["Question"] --> B["Search the document index"]
  B --> C{"Any matching passages?"}
  C -->|No| D["Return insufficient evidence"]
  C -->|Yes| E["Assign source IDs and call the model"]
  E --> F["Check references and return the answer"]
```

## 26 · Prepare the optional document index

[vector_store.py](../sales_forecasting/vector_store.py#L112)

```mermaid
flowchart TD
  A["Local document chunks"] --> B["Validate text and metadata"]
  B --> C["Create embeddings"]
  C --> D["Store vectors and source IDs"]
  E["Search query"] --> F["Retrieve matching chunks"]
  D --> F
```

## 27 · Try the same input contract locally and in Snowflake

[feed.py](../sales_forecasting/feed.py#L31)

```mermaid
flowchart TD
  A["Normalized daily file"] --> B{"Approved fields and market?"}
  B -->|No| C["Report the bad line"]
  B -->|Yes| D["Validate the calendar and catalog"]
  D --> E["Train locally and check error"]
  D --> F["Load the same columns into a sandbox table"]
```

## 28 · Check if extra units offset the discount

[economics.py](../sales_forecasting/economics.py#L29)

```mermaid
flowchart TD
  A["Regular price and cost"] --> B["No-offer contribution"]
  C["Promoted days only"] --> D["Apply the offer price"]
  E["Remaining days"] --> F["Keep the regular price"]
  D --> G["Subtract unit costs and one campaign cost"]
  F --> G
  B --> H["Compare contribution"]
  G --> H
```

## 29 · Estimate promotion and no promotion as a pair

[scenarios.py](../sales_forecasting/scenarios.py#L73)

```mermaid
flowchart TD
  A["One SKU, date range and model version"] --> B{"Every selected channel eligible?"}
  B -->|No| C["Decline partial comparisons"]
  B -->|Yes| D["Predict selected offer days"]
  B -->|Yes| E["Predict identical dates with offers off"]
  D --> F["Add units across channels"]
  E --> F
  F --> G["Compute one difference and percentage"]
```

## 30 · Explain only the comparison recomputed by the server

[agent.py](../sales_forecasting/agent.py#L199)

```mermaid
flowchart TD
  A["Authorized product and campaign"] --> B["Calculate paired forecasts"]
  B --> C["Keep complete evidence for the user"]
  B --> D["Send only aggregate units and scope to the planner"]
  D --> E["Allow guidance lookup only"]
  E --> F["Check references against server evidence"]
```
