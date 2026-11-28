#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
source scripts/environment.sh
stage="${1:?Usage: bash scripts/run-p6.sh validate|freeze|run artifacts/p6/<batch>}"
out="${2:?Provide a batch directory}"
port="${P6_FIXTURE_PORT:-8078}"
mkdir -p -- "$out"
python="$UV_PROJECT_ENVIRONMENT/bin/python"
case "$stage" in validate|freeze|run) ;; *) exit 2 ;; esac

uv run --locked --offline acceptance-fixture serve --port "$port" \
    --observations "$out/fixture-observations.ndjson" >"$out/fixture.$stage.log" 2>&1 &
fixture_pid=$!
trap 'kill -TERM "$fixture_pid" 2>/dev/null || true; wait "$fixture_pid" || true' EXIT
for ((retry=0; retry<60; retry++)); do
    kill -0 "$fixture_pid" || exit 1
    if "$python" -c 'import sys, urllib.request; urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/healthz", timeout=1)' "$port" 2>/dev/null; then
        break
    fi
    sleep 0.25
done
uv run --locked --offline python scripts/evaluate_p6.py "$stage" --port "$port" --root "$out" | tee "$out/$stage.log"
