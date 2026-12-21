"""Generate Azure Resource Manager JSON using non-secret deployment settings."""

import json
import sys


def render(c, image):
    resources = []
    for kind in ("job", "api"):
        job = kind == "job"
        ident = c[kind + "Identity"]
        vault = {"SF_KEY": "sf-key"} if job else {"GROCERY_API_KEY": "sales-api-key"}
        env = {**c["common"], **c[kind]}
        if set(env) & set(vault) or "GROCERY_MODE" in env:
            raise ValueError("Secrets and mode cannot be set in plain configuration")
        container = dict(
            name="sales",
            image=image,
            resources={"cpu": 0.5, "memory": "1Gi"},
            env=[
                dict(name=k, value=v if isinstance(v, str) else json.dumps(v))
                for k, v in env.items()
            ]
            + [dict(name=k, secretRef=v) for k, v in vault.items()],
        )
        config = dict(
            registries=[dict(server=image.split("/")[0], identity=ident)],
            secrets=[
                dict(
                    name=v,
                    identity=ident,
                    keyVaultUrl=c["vault"].rstrip("/") + "/secrets/" + v,
                )
                for v in vault.values()
            ],
        )
        template = dict(containers=[container])
        props = dict(configuration=config, template=template)
        if job:
            props["environmentId"] = c["environmentId"]
            config.update(
                triggerType="Schedule",
                replicaTimeout=1800,
                replicaRetryLimit=1,
                scheduleTriggerConfig=dict(
                    cronExpression="30 2 * * *", parallelism=1, replicaCompletionCount=1
                ),
            )
            container.update(command=["python"], args=["-m", "app.grocery.cloud"])
        else:
            props["managedEnvironmentId"] = c["environmentId"]
            config.update(
                activeRevisionsMode="Single",
                ingress=dict(
                    external=False,
                    targetPort=8000,
                    transport="auto",
                    allowInsecure=False,
                ),
            )
            template["scale"] = dict(minReplicas=1, maxReplicas=3)
        resources.append(
            dict(
                type="Microsoft.App/" + ("jobs" if job else "containerApps"),
                apiVersion="2024-03-01",
                name="grocery-refresh" if job else "grocery-forecast",
                location=c["location"],
                identity=dict(type="UserAssigned", userAssignedIdentities={ident: {}}),
                properties=props,
            )
        )
    return {
        "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentTemplate.json#",
        "contentVersion": "1.0.0.0",
        "resources": resources,
    }


if __name__ == "__main__":
    with open(sys.argv[1]) as fp:
        print(json.dumps(render(json.load(fp), sys.argv[2]), indent=2))
