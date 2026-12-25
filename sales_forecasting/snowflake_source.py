"""The scheduled job is the only component that connects to Snowflake."""

import os
from base64 import b64decode
from datetime import timedelta

from .settings import FORECAST_DAYS, HISTORY_DAYS, currency, data_kind

SQL = """
SELECT store_id, sku, sales_day, units, promo, net_price
FROM SALES_FORECAST_V
WHERE sales_day >= %s AND sales_day < %s
  AND currency = %s AND data_kind = %s
ORDER BY store_id, sku, sales_day
"""


def connect():
    import snowflake.connector
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    # The job gets a base64-encoded PKCS#8 PEM through its Key Vault reference.
    key_bytes = b64decode(os.environ["SF_KEY"], validate=True)
    private_key = load_pem_private_key(key_bytes, password=None)
    return snowflake.connector.connect(
        account=os.environ["SF_ACCOUNT"],
        user=os.environ["SF_USER"],
        warehouse=os.environ["SF_WAREHOUSE"],
        database=os.environ["SF_DATABASE"],
        schema=os.environ["SF_SCHEMA"],
        role=os.environ["SF_ROLE"],
        private_key=private_key,
        login_timeout=15,
        network_timeout=60,
        session_parameters={
            "QUERY_TAG": "sales_forecasting_training",
            "STATEMENT_TIMEOUT_IN_SECONDS": 90,
        },
    )


# Diagram 08 | Read a bounded calendar without granting the agent a SQL tool
# flowchart LR
#   A["Local business date"] --> B["Bind start and end dates"]
#   B --> C["Read the fixed Snowflake view"]
#   C --> D{"Expected row limit exceeded?"}
#   D -->|Yes| E["Abort refresh"]
#   D -->|No| F["Check each daily series"]
# End diagram
def read_sales(first_day, expected_pairs):
    earliest = first_day - timedelta(days=HISTORY_DAYS)
    end_exclusive = first_day + timedelta(days=FORECAST_DAYS)
    expected_count = len(expected_pairs) * (HISTORY_DAYS + FORECAST_DAYS)
    rows = []
    with connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute(SQL, (earliest, end_exclusive, currency(), data_kind()), timeout=90)
            for row in cursor:
                if len(rows) >= expected_count:
                    raise ValueError("More Snowflake rows than the approved calendar")
                rows.append(row)
    return rows
