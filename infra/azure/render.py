"""Create ARM templates for an existing Container Apps environment and private registry."""

import argparse
import json
import re
from pathlib import Path

REQUIRED = {
    "common": {
        "SALES_BLOB_URL",
        "SALES_CONTAINER",
        "SALES_CATALOG",
        "SALES_CURRENCY",
        "SALES_TIMEZONE",
        "SALES_DATA_KIND",
    },
    "api": {"AZURE_CLIENT_ID", "AZURE_OPENAI_DEPLOYMENT", "AZURE_OPENAI_ENDPOINT"},
    "job": {
        "AZURE_CLIENT_ID",
        "SF_ACCOUNT",
        "SF_WAREHOUSE",
        "SF_DATABASE",
        "SF_SCHEMA",
        "SF_ROLE",
        "SF_USER",
        "SALES_MAX_WAPE_PCT",
    },
}


def validate(config, image):
    if not re.fullmatch(r"[a-z0-9.-]+/sales-forecasting@sha256:[0-9a-f]{64}", image):
        raise ValueError("Use the tested sales-forecasting image by digest")
    for group, keys in REQUIRED.items():
        if set(config[group]) != keys:
            raise ValueError("Only the documented non-secret fields are permitted in " + group)
        if not all(config[group].values()):
            raise ValueError("Missing value in " + group)
    if (
        config["apiIdentity"] == config["jobIdentity"]
        or config["api"]["AZURE_CLIENT_ID"] == config["job"]["AZURE_CLIENT_ID"]
    ):
        raise ValueError("Use independent managed identities for training and prediction")
    for url in [
        config["vault"],
        config["common"]["SALES_BLOB_URL"],
        config["api"]["AZURE_OPENAI_ENDPOINT"],
    ]:
        if not re.fullmatch(r"https://[A-Za-z0-9.-]+/?", url):
            raise ValueError("Expected an HTTPS service endpoint without path or tokens")
    if config["common"]["SALES_DATA_KIND"] not in ("synthetic", "observed"):
        raise ValueError("Data kind must be explicit")
    if not re.fullmatch("[A-Z]{3}", config["common"]["SALES_CURRENCY"]):
        raise ValueError("Expected three capital letters for the currency code")
    if not isinstance(config["common"]["SALES_CATALOG"], dict):
        raise ValueError("Supply the approved product list as a JSON object")


def probe(kind, path, period):
    return {
        "type": kind,
        "httpGet": {"path": path, "port": 8000, "scheme": "HTTP"},
        "periodSeconds": period,
        "timeoutSeconds": 10,
        "failureThreshold": 4,
    }


def resource(config, image, kind):
    job = kind in ("job", "check")
    role = "job" if job else "api"
    identity = config[role + "Identity"]
    variables = {"SALES_MODE": "azure"}
    variables.update(config["common"])
    variables.update(config[role])
    env = []
    for name, value in variables.items():
        if not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        env.append({"name": name, "value": value})

    secret_name = "sf-key" if job else "sales-api-key"
    secret_var = "SF_KEY" if job else "SALES_API_KEY"
    env.append({"name": secret_var, "secretRef": secret_name})
    vault = config["vault"].rstrip("/")
    settings = {
        "registries": [{"server": image.split("/")[0], "identity": identity}],
        "secrets": [
            {
                "name": secret_name,
                "identity": identity,
                "keyVaultUrl": vault + "/secrets/" + secret_name,
            }
        ],
    }
    if not job and config.get("enableInsights", False):
        settings["secrets"].append(
            {
                "name": "sales-insights",
                "identity": identity,
                "keyVaultUrl": vault + "/secrets/sales-insights",
            }
        )
        env.append(
            {"name": "APPLICATIONINSIGHTS_CONNECTION_STRING", "secretRef": "sales-insights"}
        )
    container = {
        "name": "sales",
        "image": image,
        "env": env,
        "resources": {"cpu": 0.5, "memory": "1Gi"},
    }
    template = {"containers": [container]}
    properties = {"configuration": settings, "template": template}

    if job:
        properties["environmentId"] = config["environmentId"]
        settings.update(replicaTimeout=1800, replicaRetryLimit=1)
        container["command"] = ["python"]
        container["args"] = ["-m", "sales_forecasting.train_job"]
        if kind == "check":
            name = "sales-forecast-check"
            settings["triggerType"] = "Manual"
            settings["manualTriggerConfig"] = {"parallelism": 1, "replicaCompletionCount": 1}
            container["args"].append("--dry-run")
        else:
            name = "sales-training"
            settings["triggerType"] = "Schedule"
            settings["scheduleTriggerConfig"] = {
                "cronExpression": config["scheduleUtc"],
                "parallelism": 1,
                "replicaCompletionCount": 1,
            }
    else:
        name = "sales-forecast-api"
        properties["managedEnvironmentId"] = config["environmentId"]
        settings["activeRevisionsMode"] = "Single"
        settings["ingress"] = {
            "external": False,
            "targetPort": 8000,
            "transport": "auto",
            "allowInsecure": False,
        }
        template["scale"] = {"minReplicas": 1, "maxReplicas": 3}
        container["probes"] = [
            probe("Liveness", "/health", 30),
            probe("Readiness", "/ready", 60),
        ]
    return {
        "type": "Microsoft.App/jobs" if job else "Microsoft.App/containerApps",
        "apiVersion": "2024-03-01",
        "name": name,
        "location": config["location"],
        "identity": {"type": "UserAssigned", "userAssignedIdentities": {identity: {}}},
        "properties": properties,
    }


def render(config, image, part="all"):
    validate(config, image)
    kinds = ["check", "job", "api"] if part == "all" else [part]
    return {
        "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentTemplate.json#",
        "contentVersion": "1.0.0.0",
        "resources": [resource(config, image, kind) for kind in kinds],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    parser.add_argument("image")
    parser.add_argument("--part", choices=["check", "job", "api", "all"], default="all")
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    print(json.dumps(render(config, args.image, args.part), indent=2))
