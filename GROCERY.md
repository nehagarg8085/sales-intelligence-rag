# Swedish grocery sales planner

Use Python 3.12. The project runs independently, and the optional patch integrates it into nehagarg8085/sales-intelligence-rag at 7412b2322a951ea235617446f88300fe68e64610. The standalone folder only includes the current project's shared Python modules that the planner uses. Keep it separate from your Git checkout. No Git access or secrets are required for the demo.

## Start locally on macOS or Linux

From the extracted folder run `bash run-grocery.sh`. The first run installs Python dependencies into a dedicated virtual environment under ~/.venvs. Open http://127.0.0.1:8000/grocery/ and scroll to Ask the sales planner. Stop with Control-C.

Try “Compare coffee across all retailers without promotions.” The simulated forecast drops from 7,684 to 7,087 packs. “How reliable is ICA coffee?” shows mean absolute error against a weekly baseline. Try “Compare weekend promotions for butter at Coop and Willys.” The chart also allows arbitrary promotion days and CSV export. The assistant uses the original plan, independently of unsaved chart changes.

Demo uses synthetic histories and rule-based decisions through the same LangGraph workflow. All prices, promotions and quantities are invented. No real chain performance, market share or causal effect can be inferred. The model omits holidays and stockouts, a particularly important caveat for the December sample. One product per question. Check the scope printed with each answer.

## GenAI and retrieval

Set AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_DEPLOYMENT and AZURE_OPENAI_API_KEY securely in the environment. Use the root endpoint and a deployment supporting Responses tool calling. Then run `GROCERY_USE_GENAI=1 bash run-grocery.sh`. This sends the question, catalog and tool evidence to your Azure deployment and may incur charges. Do not serve demo mode publicly. Check engine, status and evidence under Sources and tool calls. A model failure returns model_unavailable, with any completed evidence retained.

The graph lets Azure OpenAI choose a read-only forecast or retrieve planning notes. It stops after five tool calls, rejects invalid calls and duplicate requests, and displays the numeric evidence directly. Citation checks verify ID membership, not semantic entailment. The small guidance.json corpus uses topic filtering and BM25 ranking. The original feedback index is isolated. The assistant cannot place orders. Each invocation is short-lived with no durable chat history.

## Optional integration into the original repository

Review the supplied patch, then run `git apply --check /path/to/Grocery.patch` from the target checkout. Apply manually with `git apply /path/to/Grocery.patch` only if desired. No commit or push is required. The patch adds app/grocery, grocery-specific dependencies and deployment files, a workflow, this guide and a local launcher. It appends a mount to app/main.py and preserves the existing routes. If you prefer copy/paste, copy only these new files and append the following lines to app/main.py.

```python
from app.grocery.api import app as grocery_app
app.mount("/grocery", grocery_app)
```

Install requirements-grocery.txt alone in a fresh Python 3.12 environment because of the original typing_extensions pin. To run the integrated API, activate that environment and use `GROCERY_MODE=demo GROCERY_USE_GENAI=0 python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`. The launcher runs only the independent grocery service. Check /grocery/docs for endpoints. Run `python -m unittest discover -s app/grocery -t . -v` for tests. Only the integrated checkout contains the original-route tests.

## Cloud operations

Use existing staging resources and a single trusted internal audience. Set up the Snowflake view from app/grocery/view.sql with one row per retailer, product and Stockholm business date, 140 complete historical days and seven plan days. Use stable product names, positive planned prices and binary promotion flags. Future units must be null. Validate the retailer and product roster externally. Daily training compares a trend, weekday and promotion regression with repeating last week. Four rolling validation weeks select the model and two subsequent weeks measure error. Historical promotion plans must reflect information available at forecast time.

Adapt infra/grocery/settings.example.json outside the repository. Provide existing Azure Container Apps environment, Key Vault, ACR, a private Blob container, and two user-assigned identities. The API needs blob read access, Azure OpenAI access and read access to the sales-api-key vault secret (at least 32 random characters). The job needs blob write access and read access to sf-key (base64 of the entire unencrypted RSA PEM). Both identities need image pull access. Register the public key with a read-only Snowflake service user. Never store credentials in settings JSON or Git. Use GROCERY_API_KEY via the X-API-Key header. Enforce per-user authorization before expanding beyond one trusted audience.

Dockerfile.grocery serves the standalone grocery app internally. The scheduled job runs python -m app.grocery.cloud at 02:30 UTC. It publishes a validated model snapshot with an ETag check. Failures preserve the previous blob. The API declines outdated snapshots, including between midnight Stockholm time and the successful daily refresh. Schedule according to the source close. Alert on failed executions and 503s. Use APPLICATIONINSIGHTS_CONNECTION_STRING via a secret reference if enabling telemetry. The included workflow runs checks and supports manual deployment on master with GitHub OIDC and staging variables AZURE_CLIENT_ID, AZURE_TENANT_ID, AZURE_SUBSCRIPTION_ID, RG, ACR and GROCERY_SETTINGS (non-secret JSON). The CLI alternative is to set RG, ACR, TAG and CONFIG (settings path), then run bash infra/grocery/deploy.sh from the project root using an authorized Azure CLI session. This creates billable staging resources. Validate job output and authenticated API behavior in your network before release.

No real cloud resources, secrets or customer data were used in testing. The test report describes the integration run. Tests simulate cloud transport. The bundle is a reference deployment, not a verified production release.
