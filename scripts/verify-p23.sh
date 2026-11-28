#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
source ./scripts/environment.sh
uv lock --check
uv sync --locked
python="$UV_PROJECT_ENVIRONMENT/bin/python"
uv pip check --python "$python"
"$UV_PROJECT_ENVIRONMENT/bin/ruff" check src tests

umask 077
stage=p23
case "${1:-}" in
    "") ;;
    --with-create) stage=p24; export P24_E2E=1 ;;
    --with-checker) stage=p25; export P24_E2E=1 P25_E2E=1 ;;
    --with-reports) stage=p26; export P24_E2E=1 P25_E2E=1 P26_E2E=1 ;;
    --with-agent) stage=p3; export P24_E2E=1 P25_E2E=1 P26_E2E=1 P3_E2E=1 ;;
    --with-rag) stage=p4; export P24_E2E=1 P25_E2E=1 P26_E2E=1 P3_E2E=1 P4_E2E=1 ;;
    --with-tasks) stage=p5; export P24_E2E=1 P25_E2E=1 P26_E2E=1 P3_E2E=1 P4_E2E=1 P5_E2E=1 ;;
    *) echo "Usage: bash scripts/verify-p23.sh [--with-create|--with-checker|--with-reports|--with-agent|--with-rag|--with-tasks] [pytest args]" >&2; exit 2 ;;
esac
if (( $# )); then shift; fi
evidence_root="${P23_EVIDENCE_ROOT:-$PWD/artifacts/$stage}"
mkdir -p "$evidence_root"
P23_EVIDENCE_DIR="$(mktemp -d "$evidence_root/run.XXXXXXXX")"
if [[ "$stage" != p23 ]]; then
    export P24_EVIDENCE_DIR="$P23_EVIDENCE_DIR"
fi
if [[ "$stage" == p25 || "$stage" == p26 || "$stage" == p3 || "$stage" == p4 || "$stage" == p5 ]]; then
    export P25_EVIDENCE_DIR="$P23_EVIDENCE_DIR/acceptance"
    mkdir -p "$P25_EVIDENCE_DIR"
fi
if [[ "$stage" == p3 || "$stage" == p4 || "$stage" == p5 ]]; then
    export P3_EVIDENCE_DIR="$P23_EVIDENCE_DIR/agent"
fi
if [[ "$stage" == p5 ]]; then
    export P5_EVIDENCE_DIR="$P23_EVIDENCE_DIR/tasks"
    export P5_OBSERVATIONS="$P23_EVIDENCE_DIR/submissions.ndjson"
fi
port="${P2_FIXTURE_PORT:-8072}"
export P23_EVIDENCE_DIR P23_E2E=1 P2_E2E=1
export P2_FIXTURE_URL="http://127.0.0.1:$port"
"$UV_PROJECT_ENVIRONMENT/bin/acceptance-fixture" serve --port "$port" \
    --observations "$P23_EVIDENCE_DIR/submissions.ndjson" >"$P23_EVIDENCE_DIR/fixture.log" 2>&1 &
server_pid=$!
stop_fixture() {
    kill -TERM "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
    printf 'Fixture stopped. Evidence: %s\n' "$P23_EVIDENCE_DIR"
}
trap stop_fixture EXIT

if ! "$python" - <<'PY'
import json
import os
import time
import urllib.error
import urllib.request

url = os.environ["P2_FIXTURE_URL"] + "/healthz"
for _ in range(40):
    try:
        with urllib.request.urlopen(url, timeout=1) as response:
            assert json.load(response) == {"status": "ok"}
            print("Local fixture and its MySQL schema are ready")
            break
    except (OSError, urllib.error.URLError):
        time.sleep(0.25)
else:
    raise SystemExit("Fixture not ready; run scripts/start-db.sh and inspect fixture.log")
PY
then
    tail -n 25 "$P23_EVIDENCE_DIR/fixture.log"
    exit 1
fi
if ! kill -0 "$server_pid" 2>/dev/null; then
    tail -n 25 "$P23_EVIDENCE_DIR/fixture.log"
    exit 1
fi

"$python" -m pytest -q -rA "$@"
