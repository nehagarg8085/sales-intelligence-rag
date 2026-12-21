#!/usr/bin/env bash
set -euo pipefail
: "${RG:?}" "${ACR:?}" "${CONFIG:?}" "${TAG:?}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/build/app/grocery"
cp app/{__init__,admission,context_manager,agent_trace,telemetry}.py "$tmp/build/app/"
cp app/grocery/*.{py,html,json} "$tmp/build/app/grocery/"
cp Dockerfile.grocery requirements-grocery.txt "$tmp/build/"
login=$(az acr show -n "$ACR" --query loginServer -o tsv)
az acr build -r "$ACR" -f Dockerfile.grocery -t "grocery-forecast:$TAG" "$tmp/build"
digest=$(az acr repository show -n "$ACR" --image "grocery-forecast:$TAG" --query digest -o tsv)
[[ "$digest" == sha256:* ]]
python infra/grocery/render.py "$CONFIG" "$login/grocery-forecast@$digest" > "$tmp/arm.json"
az deployment group validate -g "$RG" --template-file "$tmp/arm.json" -o none
az deployment group create -g "$RG" --template-file "$tmp/arm.json" -o none
job=$(az containerapp job start -g "$RG" -n grocery-refresh --query name -o tsv)
for i in {1..125}; do
  state=$(az containerapp job execution show -g "$RG" -n grocery-refresh --job-execution-name "$job" --query properties.status -o tsv)
  case "$state" in
    Succeeded) echo "Forecast refreshed"; exit 0;;
    Failed|Stopped) echo "$state"; exit 1;;
  esac
  sleep 15
done
echo "Refresh timeout"; exit 1
