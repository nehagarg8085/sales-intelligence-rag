┌───────────────────────────────────────────────────────────────────────┐
│                         GITHUB                                       │
│                                                                       │
│  Your source code                                                     │
│  sales-intelligence-rag                                               │
│         │                                                             │
│         ▼                                                             │
│  GitHub Actions                                                       │
│  "Sales RAG CI"                                                       │
│         │                                                             │
│         ├── 1. docker build                                           │
│         │                                                             │
│         ▼                                                             │
│  Temporary CI image                                                   │
│  sales-rag-ci:<git-sha>                                               │
│         │                                                             │
│         ├── Python syntax/dependency check                            │
│         ├── Unit tests                                                │
│         ├── Start temporary rag-api container                         │
│         ├── /ready check                                              │
│         └── RAG evaluation                                            │
│                                                                       │
│                         CI PASSES ✅                                   │
└──────────────────────────────┬────────────────────────────────────────┘
                               │
                               │ OIDC authentication
                               ▼
┌───────────────────────────────────────────────────────────────────────┐
│                         MICROSOFT ENTRA ID                            │
│                                                                       │
│              id-sales-rag-publish                                    │
│              User Assigned Managed Identity                          │
│                         │                                             │
│                         │ RBAC                                        │
│                         ├── AcrPush                                   │
│                         └── Reader                                    │
└──────────────────────────────┬────────────────────────────────────────┘
                               │
                               │ Push tested image
                               ▼
┌───────────────────────────────────────────────────────────────────────┐
│                  AZURE CONTAINER REGISTRY                            │
│                                                                       │
│  ACR resource:                                                        │
│      salesintellrag2026                                               │
│                                                                       │
│  Login server:                                                        │
│      salesintellrag2026.azurecr.io                                    │
│                                                                       │
│  Repository:                                                          │
│      sales-intelligence-rag                                          │
│                                                                       │
│  Tag:                                                                 │
│      abb6d3...-37288762188-5                                         │
│                                                                       │
│  Immutable digest:                                                    │
│      sha256:951420412d11...                                           │
│                                                                       │
└──────────────────────────────┬────────────────────────────────────────┘
                               │
                               │ AcrPull
                               ▼
┌───────────────────────────────────────────────────────────────────────┐
│               USER ASSIGNED MANAGED IDENTITY                         │
│                                                                       │
│                   id-sales-rag-pull                                  │
│                                                                       │
│              "Container App can pull image"                           │
└──────────────────────────────┬────────────────────────────────────────┘
                               │
                               ▼
┌───────────────────────────────────────────────────────────────────────┐
│                AZURE CONTAINER APPS ENVIRONMENT                      │
│                                                                       │
│                  cae-sales-rag-staging                               │
│                                                                       │
│       Shared Azure runtime environment / boundary                     │
│                                                                       │
│                         │                                             │
│                         ▼                                             │
│                  sales-rag-staging                                   │
│                  Container App                                       │
│                         │                                             │
│                         ▼                                             │
│                      rag-api                                          │
│                    Container                                         │
│                         │                                             │
│               Exact tested image                                     │
│        salesintellrag2026.azurecr.io/...                              │
│             @sha256:951420...                                         │
│                         │                                             │
│                         ├── CPU: 0.5                                  │
│                         ├── Memory: 1 GiB                             │
│                         ├── Port: 8000                                │
│                         └── Scale: 0 → 1                              │
│                                                                       │
└──────────────────────────────┬────────────────────────────────────────┘
                               │
                               │ HTTPS
                               ▼
                         User / Client
                               │
                               ▼
                       POST /ask etc.

------------------------------------------------------------------------------------------------------
GitHub Actions
       │
       │ OIDC token
       ▼
Microsoft Entra ID
       │
       ▼
id-sales-rag-publish
       │
       ├── Reader
       └── AcrPush

GitHub identity
       │
       │ trusted using OIDC
       ▼
Azure identity
id-sales-rag-publish

------------------------------------------------------------------------------------------------------
Azure Container Registry (ACR).
Docker Hub
    ↓
Public/private image registry

Azure Container Registry
    

ACR resource name:
salesintellrag2026
Login server:
salesintellrag2026.azurecr.io

Inside it we have a repository:
sales-intelligence-rag

So,
salesintellrag2026
│
└── sales-intelligence-rag
      │
      └── image versions


------------------------------------------------------------------------------------------------------
CI pushes the tested image to ACR

GitHub Runner

sales-rag-ci:abb6...
       │
       │ docker push
       ▼
Azure Container Registry

salesintellrag2026.azurecr.io/
sales-intelligence-rag:
abb6d3...-37288762188-5


------------------------------------------------------------------------------------------------------
id-sales-rag-pull

GitHub → ACR
ACR → Container App

                    ACR
                     │
            salesintellrag2026
                     │
                     │ AcrPull
                     ▼
             id-sales-rag-pull
                     │
                     ▼
               Container App

-----------------------------------------------------------------------------------------------------
Container Apps Environment- cae-sales-rag-staging

cae-sales-rag-staging
│
│  shared infrastructure boundary
│
├── networking
├── logging/observability integration
├── runtime infrastructure
│
├── Container App A
├── Container App B
└── Container App C

Today we only have one app.

Later with agents you could potentially have:
cae-sales-rag-staging
│
├── sales-rag-staging
│
├── research-agent
│
├── recommendation-agent
│
└── background-worker

------------------------------------------------------------------------------------------------------
Azure Container App
Azure Subscription
│
└── Resource Group
    rg-sales-rag-staging
       │
       ├── ACR
       │   salesintellrag2026
       │
       ├── Managed Identities
       │   ├── id-sales-rag-publish
       │   └── id-sales-rag-pull
       │
       └── Container Apps Environment
           cae-sales-rag-staging
                  │
                  └── Container App
                      sales-rag-staging

cae-sales-rag-staging
        │
        │ Container Apps ENVIRONMENT
        │
        └── sales-rag-staging
                │
                │ Container APP
                │
                └── rag-api
                        │
                        │ Docker CONTAINER
                        ▼
                    your code

There are three layers:
Environment
   ↓
Container App
   ↓
Container

------------------------------------------------------------------------------------------------------
rag-api

sales-rag-staging
we define:
containers:
  - name: rag-api

rag-api is the actual running container.
So:
cae-sales-rag-staging
Container Apps Environment
        │
        ▼
sales-rag-staging
Container App
        │
        ▼
rag-api
Container
        │
        ▼
Python / FastAPI / RAG

This is similar conceptually to:
Apartment complex
      ↓
Apartment
      ↓
Person living inside

Here:
Container Apps Environment
      ↓
Container App
      ↓
Container

Not technically identical, but useful for remembering the hierarchy.

------------------------------------------------------------------------------------------------------
Start to End

                         DEVELOPER
                             │
                             │ git push
                             ▼
                  GitHub: sales-intelligence-rag
                             │
                             ▼
                       GitHub Actions
                        "Sales RAG CI"
                             │
                             ▼
                       docker build
                             │
                             ▼
                  sales-rag-ci:<git-sha>
                             │
              ┌──────────────┼───────────────┐
              │              │               │
              ▼              ▼               ▼
          Unit Tests      /ready         RAG Evaluation
              │              │               │
              └──────────────┼───────────────┘
                             │
                          PASS ✅
                             │
                             ▼
                         GitHub OIDC
                             │
                             ▼
                      Microsoft Entra
                             │
                             ▼
                  id-sales-rag-publish
                             │
                  Reader + AcrPush
                             │
                             ▼
              ┌───────────────────────────┐
              │ Azure Container Registry │
              │                           │
              │ salesintellrag2026       │
              │                           │
              │ sales-intelligence-rag   │
              │                           │
              │ sha256:951420...          │
              └─────────────┬─────────────┘
                            │
                            │ AcrPull
                            ▼
                   id-sales-rag-pull
                            │
                            ▼
              ┌─────────────────────────────┐
              │ Container Apps Environment  │
              │                             │
              │ cae-sales-rag-staging       │
              │                             │
              │       ┌─────────────────┐   │
              │       │ Container App   │   │
              │       │                 │   │
              │       │ sales-rag-      │   │
              │       │ staging         │   │
              │       │                 │   │
              │       │   ┌─────────┐   │   │
              │       │   │ rag-api │   │   │
              │       │   │         │   │   │
              │       │   │ FastAPI │   │   │
              │       │   │ + RAG   │   │   │
              │       │   └────┬────┘   │   │
              │       │        │ :8000  │   │
              │       └────────┼────────┘   │
              └────────────────┼────────────┘
                               │
                          ACA Ingress
                               │
                           HTTPS URL
                               │
                               ▼
                         User / Client


| Name | What is it? | Purpose |
|---|---|---|
| `sales-intelligence-rag` | GitHub project / ACR repository | Your RAG application |
| `id-sales-rag-publish` | Managed Identity | GitHub → push image to ACR |
| `salesintellrag2026` | Azure Container Registry | Stores Docker images |
| `id-sales-rag-pull` | Managed Identity | Container App → pull image from ACR |
| `cae-sales-rag-staging` | Container Apps Environment | Runtime boundary hosting Container Apps |
| `sales-rag-staging` | Container App | Your deployed staging RAG backend |
| `rag-api` | Container | Actual FastAPI/RAG process |