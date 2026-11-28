#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")/.."
export ORBITALSHIELD_PORT=${ORBITALSHIELD_PORT:-18081}
export ORBITALSHIELD_BUILD_TARGET=p1-lab
export ORBITALSHIELD_LAB_MODE=pqc
project="orbitalshield-slice-$(date +%s)-$$"
compose=(docker compose -p "$project")
image="orbitalshield-p1-tests:local"

"${compose[@]}" config --quiet
docker build --target p1-tests -t "$image" .
docker run --rm --network none "$image"

cleanup() {
  rc=$?
  if (( rc != 0 )); then "${compose[@]}" logs --no-color backend >&2 || true; fi
  "${compose[@]}" down --volumes || true
}
trap cleanup EXIT
"${compose[@]}" up --build --detach --wait --wait-timeout 120
"${compose[@]}" exec -T backend python -m orchestration.demo --url http://127.0.0.1:8000
