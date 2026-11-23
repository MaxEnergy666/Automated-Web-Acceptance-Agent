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
mkdir -p "$PWD/artifacts/p23"
P23_EVIDENCE_DIR="$(mktemp -d "$PWD/artifacts/p23/run.XXXXXXXX")"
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

"$python" -m pytest -q -rA
