                     DEVELOPER
                         │
                      git push
                         │
                         ▼
┌──────────────────────────────────────────────────────────┐
│                    GITHUB ACTIONS                        │
│                                                          │
│  1. Checkout                                             │
│       │                                                  │
│       ▼                                                  │
│  2. docker build                                         │
│       │                                                  │
│       ▼                                                  │
│  3. Python/dependency checks                             │
│       │                                                  │
│       ▼                                                  │
│  4. Unit tests                                           │
│       │                                                  │
│       ▼                                                  │
│  5. Start rag-api container                              │
│       │                                                  │
│       ▼                                                  │
│  6. /ready                                               │
│       │                                                  │
│       ▼                                                  │
│  7. RAG evaluation                                       │
│       │                                                  │
│       ├──────── FAIL ───────────► STOP ❌                │
│       │                                                  │
│       ▼ PASS                                             │
│                                                          │
│  8. Azure Login                                          │
│       │                                                  │
└───────┼──────────────────────────────────────────────────┘
        │
        │ GitHub OIDC token
        ▼
┌───────────────────────────┐
│ Microsoft Entra ID        │
│                           │
│ Federated Credential      │
│                           │
│ repo ✓                    │
│ branch ✓                  │
│ issuer ✓                  │
└────────────┬──────────────┘
             │
        authenticated
             │
             ▼
┌───────────────────────────┐
│ Azure RBAC                │
│                           │
│ sales-rag-github          │
│       │                   │
│       └── AcrPush         │
└────────────┬──────────────┘
             │
        authorized
             │
             ▼
┌───────────────────────────┐
│ Azure Container Registry  │
│                           │
│ Docker image              │
│ sales-intelligence-rag    │
│                           │
│ sha256:ABC...             │
└────────────┬──────────────┘
             │
             │ exact tested image
             ▼
       FUTURE DEPLOYMENT
             │
             ▼
┌───────────────────────────┐
│ Azure Container Apps      │
│                           │
│ FastAPI                   │
│      +                    │
│ RAG                       │
│      +                    │
│ Azure OpenAI              │
└───────────────────────────┘