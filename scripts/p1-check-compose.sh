#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")/.."
export ORBITALSHIELD_PORT=${ORBITALSHIELD_PORT:-18080}
export ORBITALSHIELD_BUILD_TARGET=p1-base
export ORBITALSHIELD_LAB_MODE=disabled
[[ $ORBITALSHIELD_PORT =~ ^[0-9]{1,5}$ ]]
project="orbitalshield-p1-check-$(date +%s)-$$"
compose=(docker compose -p "$project")
base_url="http://127.0.0.1:$ORBITALSHIELD_PORT"

"${compose[@]}" config --quiet
cleanup() {
  rc=$?
  if (( rc != 0 )); then "${compose[@]}" logs --no-color backend >&2 || true; fi
  "${compose[@]}" down --volumes || true
}
trap cleanup EXIT

"${compose[@]}" up --build --detach --wait --wait-timeout 60
curl -fsS --max-time 5 "$base_url/health" | jq -e '.status == "ok"'
curl -fsS --max-time 5 "$base_url/openapi.json" |
  jq -e '.paths["/api/topology/import"].post and .paths["/api/runs/{run_id}"].get'

request='{"topology":{"topology_version":"compose-check","satellites":[],"gateways":[],"terminals":[],"clients":[],"routes":[],"failure_domains":[],"key_providers":[],"security_policies":[]}}'
run=$(curl -fsS --max-time 5 -H 'Content-Type: application/json' -d "$request" "$base_url/api/topology/import")
run_id=$(jq -er '.run_id | select(type == "string" and length > 0)' <<< "$run")
body=$(jq -c '{run_id, topology_version}' <<< "$run")
status=$(curl -sS --max-time 5 -o /dev/null -w '%{http_code}' \
  -H 'Content-Type: application/json' -d "$body" "$base_url/api/security/scan")
[[ $status == 503 ]]

"${compose[@]}" up --detach --force-recreate --wait --wait-timeout 60
curl -fsS --max-time 5 "$base_url/api/runs/$run_id" |
  jq -e '.topology_version == "compose-check" and .stage == "imported" and .status == "unavailable"'
curl -fsS --max-time 5 "$base_url/api/topology" | jq -e '.topology_version == "compose-check"'
printf 'Compose build, API startup, unavailable boundary and SQLite persistence passed.\n'
