import os, json
from datetime import datetime, UTC
from .model import train, DAY, N

env = os.environ
SQL = """SELECT store_id,sku,sales_day,units,promo,net_price_sek
FROM SALES_FORECAST_V WHERE sales_day >= %s AND sales_day < %s"""


def blob():
    from azure.identity import ManagedIdentityCredential
    from azure.storage.blob import BlobClient

    return BlobClient(
        env["GROCERY_BLOB_URL"],
        env["GROCERY_CONTAINER"],
        "sales.json",
        credential=ManagedIdentityCredential(client_id=env["AZURE_CLIENT_ID"]),
    )


def read(first):
    from base64 import b64decode

    import snowflake.connector
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    config = {
        k: env["SF_" + k.upper()]
        for k in ("account", "user", "warehouse", "database", "schema", "role")
    }
    key = load_pem_private_key(b64decode(env["SF_KEY"]), password=None)
    with (
        snowflake.connector.connect(
            **config,
            private_key=key,
            login_timeout=15,
            network_timeout=60,
            session_parameters={"QUERY_TAG": "sales_training"},
        ) as conn,
        conn.cursor() as cur,
    ):
        cur.execute(SQL, (first - N * DAY, first + 7 * DAY), timeout=90)
        return train(cur, first)


def run():
    from azure.core import MatchConditions
    from azure.core.exceptions import ResourceNotFoundError
    from zoneinfo import ZoneInfo

    now = datetime.now(UTC)
    first = now.astimezone(ZoneInfo("Europe/Stockholm")).date()
    store = blob()
    try:
        etag = store.get_blob_properties().etag
        opts = dict(
            overwrite=True, etag=etag, match_condition=MatchConditions.IfNotModified
        )
    except ResourceNotFoundError:
        opts = dict(overwrite=False)
    models = read(first)
    store.upload_blob(
        json.dumps(
            dict(created=now.isoformat(), models=models), allow_nan=False
        ).encode(),
        **opts,
    )
    print(json.dumps({"event": "published", "series": len(models), "day": str(first)}))


if __name__ == "__main__":
    run()
