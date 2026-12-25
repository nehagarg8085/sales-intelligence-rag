# Snowflake to Azure rollout

**Intended use** is an internal morning planning service for one trusted audience. Start in a separate staging resource group. Azure training uses Python and NumPy in a scheduled Azure Container Apps Job. A manual verification job runs the same code with `--dry-run`. There is no Azure Machine Learning workspace dependency. Live services can incur charges. The default demo runs locally without provisioning anything.

## Migration from 8f3e074

Use the [Snowflake walkthrough](SNOWFLAKE.md) to prepare a new schema. The daily view must now return net_price, currency and data_kind. The new snapshot version 2 is incompatible with old snapshots. Use a new private container, verify a successful publication there and keep the old release in its own environment for rollback. App and job names are fixed in the templates. Use separate resource groups to avoid replacing a live service during a trial.

## 1. Agree the source and refresh contract

The SQL owner maps `POS_SALES_LINES` and `SALES_CALENDAR` to your real tables. Inspect [the sample shapes](../db/sales_sources.example.sql) in a sandbox and adapt [the view](../sales_forecasting/view.sql). Use the correct database and schema. The included `CREATE VIEW` intentionally fails if a view already exists. Use your existing migration process for updates.

- One row per sales channel, exact SKU and market trading date. Normalize dates and units upstream. Use deduplicated completed positive or zero checkout quantities. Establish a returns and cancellation policy with the business. The template ignores non-completed lines and flags negative, fractional or missing completed units as invalid.
- Each product needs 140 consecutive closed days and seven plan days including today. Source calendar rows must remain present even when zero units sold. Set `finalized` only after reconciliation. Reject historical nulls, future actuals, invalid offers, invalid prices, duplicates and missing days.
- Maintain the exact approved pairs independently in `common.SALES_CATALOG`. The example contains just four headphone pairs. Replace them with your labels or adjust the view cohort. A missing entire channel must fail the job. The current limits are 500 pairs, 73,500 rows, 128 characters per label and 8 MiB per model snapshot. Use a smaller catalog if API payloads, agent tool schemas, cloud configuration limits or performance require it.
- Confirm that historical promotions are recorded as known when a prediction would have been made. Retrospectively corrected plans can make the historical test too optimistic. No future sales are used as input features.
- Run [the read-only check](../db/check_sales_feed.sql) as the reader. Inspect counts for each pair and reconcile with the approved roster. The runtime query is fixed and binds the start, exclusive end date, currency and source type. It reads only the daily view. No raw transaction dump is persisted in Azure.

The Snowflake administrator provisions a service user with a registered public key, a warehouse with cost controls and a role permitted to use that warehouse, database and schema and select only `SALES_FORECAST_V`. Use an existing organizational process for key generation, storage and rotation. The connector reads the base64 encoding of the entire unencrypted PKCS#8 PEM from the job secret `SF_KEY`. Store the encoded value in Key Vault, with no newlines. Base64 is reversible. Keep the secret and the underlying private key out of source control, tickets, logs and shell history.

## 2. Provision or reuse environment resources

Provide an existing Azure resource group with a Container Apps environment, Azure Container Registry, Key Vault, a private Blob container, two user-assigned managed identities and a tool-calling Azure OpenAI deployment that supports the Responses API. The template deploys the jobs and app into that environment. It does not create the shared infrastructure, grant roles, populate source tables or issue credentials.

| Principal | Required access | Excluded from runtime |
|---|---|---|
| Training and check jobs | ACR pull, Blob read and write in the dedicated forecast container, read Key Vault secret `sf-key` | API service key and OpenAI |
| Forecast API | ACR pull, Blob reader, Azure OpenAI inference, read secret `sales-api-key`, optional `sales-insights` | Snowflake credentials and model writes |
| Deployment workflow | Registry push, deploy and validate ARM in the target group, assign the two identities, start and read the jobs and read the revision | Retrieval of runtime secret values |

Use separate resources for staging and production. Scope the secret permissions or use separate vaults for isolation. `sales-api-key` must be a randomly generated service secret of at least 32 characters. `sales-insights` is the Application Insights connection string if `enableInsights` is true. Use the API identity’s client ID with `AZURE_CLIENT_ID` in the API section. Use the job identity’s client ID in the job section. Resource IDs and client IDs are different fields.

Check registry pull, private DNS, network policies, Snowflake egress and any allowed source IPs. The template sets internal ingress, HTTPS and port 8000. For individual users put a trusted authentication gateway in front of the app, issue user-specific entitlements there and keep the service key at the gateway. The current service key grants the whole configured catalog. Do not expose this service directly to the public internet. If using a gateway with injected keys, adapt the internal dashboard key prompt or provide a gateway client.

## 3. Configure the catalog and quality gate

Copy `infra/azure/settings.example.json` to the ignored `infra/azure/settings.json` and replace every `REPLACE` value. Do not put secrets there. Check the two identity pairs, the Blob account root URL and container name, the root Azure OpenAI endpoint, and these Snowflake connector values.

| Setting | Meaning |
|---|---|
| `SALES_CATALOG` | Exact channel names mapped to arrays of approved product IDs |
| `SALES_CURRENCY`, `SALES_TIMEZONE` | Single reporting market and business time zone. Example values are SEK and Europe/Stockholm |
| `SALES_DATA_KIND` | Use `synthetic` for the practice schema and `observed` for approved real data. The production workflow requires observed data |
| `SF_ACCOUNT`, `SF_USER` | Connector account identifier and service user |
| `SF_ROLE`, `SF_WAREHOUSE` | Restricted reader role and compute warehouse |
| `SF_DATABASE`, `SF_SCHEMA` | Namespace containing the daily view |
| `SALES_MAX_WAPE_PCT` | Maximum accepted percentage on the last two test weeks per pair. The example value 25 is an initial setting to review |
| `scheduleUtc` | Sample cron `30 2 * * *` runs at 02:30 UTC. Align this with the upstream close and your morning planning deadline |

**Important availability decision.** A model is valid only on the forecast start date in the configured time zone and for less than 24 hours. At local midnight, the previous model stops qualifying. Before the new job finishes, `/ready` and forecast routes return 503 at the application level. Ingress may have no ready replicas during that period. The example therefore includes a nightly gap. If the business needs continuous service, agree on a rollover policy and a source that can supply the next horizon in advance before enabling that SLA. An old forecast never silently becomes today's plan.

## 4. Check before releasing

### GitHub Actions

Use protected `staging` and `production` environments with required approvals and separate credentials. Configure a federated Azure login for each environment. Set environment variables `AZURE_CLIENT_ID` (deployment principal), `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`, `RG`, `ACR` and `SALES_SETTINGS` (the complete non-secret JSON). Protect changes to workflow files and disable deployments from untrusted branches.

[The sales workflow](../.github/workflows/sales.yml) checks pushes and pull requests. Its deploy job runs only from a manual dispatch on `master`. The older `ci.yml` is for the previous RAG service. Verify its separate `main` triggers before merging into a differently named default branch.

1. Run `staging / check`. The workflow tests the project and actual sales image, pushes the tested image and deploys the manual check job. The check reads Snowflake, trains and validates the complete model without connecting to Blob. Validate Blob permissions independently. It still creates or updates the Azure check job and stores a registry image.
2. Review the job logs. Compare selected SKUs and scores against an approved baseline. Confirm the daily close time and agree on an acceptable error threshold.
3. Run `staging / release` on the reviewed commit. It repeats the dry run, installs the scheduled job, starts an immediate refresh and waits for success before deploying the API. The app checks the latest ready revision. Both components reference the same image digest for that release.
4. Verify from a trusted network with the smoke test below. Repeat the check and release process in the protected production environment only after staging acceptance. Separate workflow runs build independently. To promote one previously reviewed digest unchanged, use the CLI path below with that digest and the production settings.

### Azure CLI alternative

With Azure CLI authenticated to the correct environment and the tested image already in the allowed ACR, use an absolute configuration path. The script defaults to `check`. Only `release` publishes a forecast and deploys the scheduled job and internal service.

```bash
export DEPLOY_TARGET=staging  # Use production only with approved observed inputs.
export CONFIG="$PWD/infra/azure/settings.json"
export RG="your-staging-resource-group"
export IMAGE_REF="yourregistry.azurecr.io/sales-forecasting@sha256:REPLACE_WITH_TESTED_64_HEX_DIGEST"
bash infra/azure/deploy.sh check
# Review the score log and verify the resource group before continuing.
bash infra/azure/deploy.sh release
```

For production always set `DEPLOY_TARGET=production` and use a separate principal scoped to that resource group. The script runs ARM validation and uses incremental deployments. If training fails, the previous active Blob is untouched. An already deployed schedule may retry later. If publication succeeds but API rollout fails, that new Blob has already become active. Use a fresh container for incompatible catalog or schema changes and keep the old API pointed at the prior container until cutover.

## 5. Smoke test and observe

Use the Python environment with sales dependencies and a trusted internal HTTPS origin. Provide `SALES_API_KEY` privately through your approved secret mechanism. The optional second command sends a question to the real model.

```bash
export SALES_DATA_KIND=synthetic  # Use observed for a real feed.
python infra/azure/smoke.py https://YOUR-INTERNAL-FQDN
CHECK_GENAI=1 python infra/azure/smoke.py https://YOUR-INTERNAL-FQDN
```

Watch for `forecast_validated`, `forecast_published`, `forecast_failed` and `snapshot_unavailable` in Azure console logs. Each successful job reports a run ID, series count, source row count and worst holdout WAPE. Failure logs contain the stage and exception type. Monitor missed publication deadlines, unexpected 401 and 503 rates, tool failures, model latency, token usage, the share of baseline forecasts and forecast error after actual sales arrive. With Application Insights enabled the service emits `sales.ask` spans and `sales.llm.calls`, `sales.llm.duration` and `sales.llm.tokens` instruments. Create alerts in your monitoring environment. Do not log questions, tool arguments or full customer results.

## 6. Recover

| Symptom | What to check |
|---|---|
| `source` failure | Key pair, role and namespace, network, query history tagged `sales_forecasting_training`, warehouse timeout |
| `training` failure | Calendar completeness, duplicated dates, unexpected or missing catalog pairs and historical nulls |
| `validation` failure | WAPE, all-zero held-out demand or the business date crossing midnight. Investigate the data before changing the threshold |
| `publication` failure | Blob permissions and conflicting writers. Check the current file version and successful job before retrying |
| Stale snapshot | Reconcile the source feed and start a fresh training execution. No production fallback to demo data |
| Model endpoint unavailable | Check deployment name, identity and quota. Use `/sales/v1/scenarios` while investigating language-model issues |

The job archives an immutable-by-convention candidate at `runs/YYYY-MM-DD/<run_id>.json` before comparing the active ETag (a storage version identifier). A competing update prevents an older job from overwriting the new version. A candidate archive can therefore exist without having been active. Enable Blob versioning, retention and access controls according to your recovery policy. For rollback, restore the compatible image and settings, pause conflicting runs, and revalidate a previously successful same-day snapshot against the current catalog and quality threshold before a conditional restore. Rerun training for a new business date. Test this procedure in staging.

### Reference documentation

[Azure Container Apps jobs](https://learn.microsoft.com/en-us/azure/container-apps/jobs) · [Jobs template](https://learn.microsoft.com/en-us/azure/templates/microsoft.app/2024-03-01/jobs) · [Container Apps template](https://learn.microsoft.com/en-us/azure/templates/microsoft.app/2024-03-01/containerapps) · [Blob concurrency](https://learn.microsoft.com/en-us/azure/storage/blobs/concurrency-manage) · [Snowflake Python connector](https://docs.snowflake.com/en/developer-guide/python-connector/python-connector-connect)
