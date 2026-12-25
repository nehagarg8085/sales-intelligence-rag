"""Configuration shared by the read-only service and the training job."""

import os
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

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


def business_zone():
    """A business day is defined by the selling market, never by the host clock."""
    return ZoneInfo(setting("TIMEZONE", "Europe/Stockholm"))


def currency():
    code = setting("CURRENCY", "SEK")
    if len(code) != 3 or not code.isascii() or not code.isalpha() or not code.isupper():
        raise ValueError("SALES_CURRENCY must be a three-letter uppercase currency code")
    return code


def data_kind():
    value = setting("DATA_KIND", "observed")
    if value not in ("synthetic", "observed"):
        raise ValueError("SALES_DATA_KIND must be synthetic or observed")
    return value
