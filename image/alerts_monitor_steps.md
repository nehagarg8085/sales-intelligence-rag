                   YOUR MAC
┌────────────────────────────────────────┐
│ FastAPI                                │
│                                        │
│ POST /ask                              │
│    │                                   │
│    ├── semantic_search()               │
│    │      retrieval_ms                 │
│    │                                   │
│    ├── Azure OpenAI                    │
│    │      llm_ms                       │
│    │      input_tokens                 │
│    │      output_tokens                │
│    │                                   │
│    └── response                        │
│           total_ms                     │
│           citation_count               │
│                                        │
│ logger.info(JSON)                      │
└──────────────────┬─────────────────────┘
                   │
             test locally
                   │
                   ▼
             Terminal stdout


                 DEPLOY
                   │
             git push main
                   ▼
┌────────────────────────────────────────┐
│ GitHub Actions                         │
│                                        │
│ Build → Test → Evaluate → ACR → Deploy │
└──────────────────┬─────────────────────┘
                   │
                   ▼

                 AZURE
┌────────────────────────────────────────┐
│ Container App                          │
│ sales-rag-staging                      │
│                                        │
│ logger.info(JSON)                      │
│        │                               │
│        ▼                               │
│ container stdout                       │
└────────┬───────────────────────────────┘
         │
         ▼
┌─────────────────────┐
│ LOG ANALYTICS       │
│                     │
│ Stores logs         │
│                     │
│ KQL                  │
│ ├── p95 latency     │
│ ├── retrieval       │
│ ├── LLM latency     │
│ ├── tokens          │
│ └── errors          │
└───────┬─────────────┘
        │
        ├─────────────────────┐
        ▼                     ▼
┌────────────────┐    ┌────────────────┐
│ WORKBOOK       │    │ ALERT RULE     │
│                │    │                │
│ Dashboard      │    │ p95 > 5 sec?   │
│                │    │       │        │
│ Human looks    │    │      YES       │
│ at system      │    │       │        │
└────────────────┘    └───────┬────────┘
                              ▼
                       ┌───────────────┐
                       │ ACTION GROUP  │
                       │               │
                       │ Email 📧      │
                       └───────────────┘


--------------------------------------------------------------------------------------------------------
                 YOUR APPLICATION
                        │
                 logger.info(JSON)
                        │
                        ▼
              Azure Container App
                        │
                  stdout logs
                        │
                        ▼
          ┌────────────────────────┐
          │ LOG ANALYTICS WORKSPACE│
          │                        │
          │ Stores the logs        │
          │                        │
          │ ContainerAppConsole... │
          └───────────┬────────────┘
                      │
                     KQL
                      │
          ┌───────────┼───────────┐
          │           │           │
          ▼           ▼           ▼
       LOGS        WORKBOOK      ALERT
          │           │           │
    investigate    visualize    monitor
          │           │        condition
          │           │           │
          │           │           ▼
          │           │      Action Group
          │           │           │
          │           │           ▼
          │           │         Email
          │           │
          └───────────┴───────────┘

       All surfaced through
           AZURE MONITOR

--------------------------------------------------
Analogy
Azure Monitor = hospital

Log Analytics = laboratory
    stores/analyzes samples

Workbook = doctor's dashboard
    shows results visually

Alert = alarm
    warns when something is wrong

-----------------------------------------------
Interview question:
For interviews, remember just this
If asked:
What's the difference between Azure Monitor, Log Analytics and Workbooks?

Say:
Azure Monitor is the overall observability platform. Log Analytics stores and queries log data using KQL. Workbooks visualize that monitoring data as interactive dashboards. Azure Monitor Alerts evaluate conditions on monitoring data and notify through Action Groups.