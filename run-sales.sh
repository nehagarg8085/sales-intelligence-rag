#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv-sales/bin/python ]; then
  python3.12 -m venv .venv-sales
fi
.venv-sales/bin/python -m pip install -q -r requirements-sales.txt
.venv-sales/bin/python -m pip check
export SALES_MODE=demo
export SALES_USE_GENAI="${SALES_USE_GENAI:-0}"
exec .venv-sales/bin/python -m uvicorn sales_forecasting.server:app --host 127.0.0.1 --port 8000
