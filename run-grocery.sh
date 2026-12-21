#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PYTHON=${PYTHON:-python3.12}
VENV="${GROCERY_VENV:-$HOME/.venvs/grocery-planner-312}"
if [[ ! -x "$VENV/bin/python" ]]; then "$PYTHON" -m venv "$VENV"; fi
source "$VENV/bin/activate"
python -m pip install --disable-pip-version-check -q -r requirements-grocery.txt
python -m pip check
export GROCERY_MODE=demo GROCERY_USE_GENAI="${GROCERY_USE_GENAI:-0}"
unset APPLICATIONINSIGHTS_CONNECTION_STRING
echo 'Open http://127.0.0.1:8000/grocery/'
exec python -m uvicorn app.grocery.server:app --host 127.0.0.1 --port 8000
