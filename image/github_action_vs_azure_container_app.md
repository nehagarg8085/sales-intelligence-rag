GitHub Actions                    Azure Container App
      │                                  │
      ▼                                  ▼
id-sales-rag-publish              id-sales-rag-pull
      │                                  │
      │ AcrPush                          │ AcrPull
      ▼                                  ▼
              salesintellrag2026
                     ACR



For PULL_ID, we want id-sales-rag-pull, not id-sales-rag-publish.



containerapp-staging.yaml
          │
          ▼
Azure Container Apps
          │
          ├── Create sales-rag-staging
          │
          ├── Attach id-sales-rag-pull
          │
          ├── Connect to existing environment
          │      cae-sales-rag-staging
          │
          ├── Authenticate to ACR
          │
          │      ↓
          │    AcrPull
          │
          ├── Pull exact image
          │      ↓
          │    @sha256:9514204...
          │
          └── Start rag-api
                 │
                 └── port 8000