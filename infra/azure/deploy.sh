#!/usr/bin/env bash
# Only publish a forecast when the operator explicitly requests a release.
set -euo pipefail
: "${RG:?Resource group required}" "${CONFIG:?Settings path required}" "${IMAGE_REF:?Use a digest}"
cd "$(dirname "$0")/../.."
action="${1:-check}"
case "$action" in check|release) ;; *) echo "Expected check or release"; exit 2 ;; esac
if grep -q REPLACE "$CONFIG"; then echo "Fill in your Azure and Snowflake settings"; exit 2; fi
if [[ "${DEPLOY_TARGET:-staging}" == production ]]; then
  python - "$CONFIG" <<'PYTHON'
import json
import sys
with open(sys.argv[1]) as stream:
    if json.load(stream)["common"]["SALES_DATA_KIND"] != "observed":
        raise SystemExit("Production requires observed data")
PYTHON
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
prepare_template() {
  python infra/azure/render.py "$CONFIG" "$IMAGE_REF" --part "$1" >"$tmp/$1.json"
  az deployment group validate -g "$RG" --template-file "$tmp/$1.json" -o none
}
deploy_component() {
  az deployment group create -g "$RG" --name "sales-$1" --template-file "$tmp/$1.json" -o none
}
start_and_check_job() {
  local job="$1" execution state
  execution=$(az containerapp job start -g "$RG" -n "$job" --query name -o tsv)
  test -n "$execution"
  echo "Waiting for $execution"
  for attempt in {1..250}; do
    state=$(az containerapp job execution show -g "$RG" -n "$job" \
      --job-execution-name "$execution" --query properties.status -o tsv)
    case "$state" in
      Succeeded) echo "$execution passed"; return 0 ;;
      Failed|Stopped|Canceled|Cancelled) echo "$execution failed"; return 1 ;;
    esac
    sleep 15
  done
  echo "Timed out waiting for $execution"; return 1
}
prepare_template check
if [[ "$action" == release ]]; then
  prepare_template job
  prepare_template api
fi
deploy_component check
start_and_check_job sales-forecast-check
if [[ "$action" == check ]]; then
  echo "Training dry run passed. No model was published."
  exit 0
fi
deploy_component job
start_and_check_job sales-training
deploy_component api
for attempt in {1..45}; do
  latest=$(az containerapp show -g "$RG" -n sales-forecast-api --query properties.latestRevisionName -o tsv)
  ready=$(az containerapp show -g "$RG" -n sales-forecast-api --query properties.latestReadyRevisionName -o tsv)
  if [[ -n "$latest" && "$latest" == "$ready" ]]; then
    echo "Ready revision $ready. Run the authenticated internal smoke check."
    exit 0
  fi
  sleep 10
done
echo "The latest API revision did not become ready"; exit 1
