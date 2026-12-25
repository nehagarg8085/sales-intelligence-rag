"""Configuration shared by the read-only service and the training job."""

import os
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

STOCKHOLM = ZoneInfo("Europe/Stockholm")
HISTORY_DAYS = 140
FORECAST_DAYS = 7
MAX_SERIES = 500
MAX_MODEL_BYTES = 8 * 1024 * 1024


def setting(name, default=None):
    """New settings win. Keep the existing deployment working during migration."""
    value = os.getenv("SALES_" + name)
    if value is None:
        value = os.getenv("GROCERY_" + name, default)
    return value


def required(name):
    value = setting(name)
    if not value or not value.strip():
        raise RuntimeError("Missing SALES_" + name)
    return value


def mode():
    current_mode = required("MODE")
    if current_mode not in ("demo", "azure"):
        raise RuntimeError("SALES_MODE must be demo or azure")
    return current_mode


def utc_now():
    return datetime.now(UTC)
