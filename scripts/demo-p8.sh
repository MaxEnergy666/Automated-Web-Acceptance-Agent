#!/usr/bin/env bash
set -euo pipefail

usage() {
    printf 'Usage: bash scripts/demo-p8.sh [--with-checks|--with-tasks]\n'
}

case "${1:-}" in
    "") checks="" ;;
    --with-checks) checks=--with-agent ;;
    --with-tasks) checks=--with-tasks ;;
    --help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac
if (( $# > 1 )); then usage >&2; exit 2; fi

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
export ACCEPTANCE_STATE_DIR="${ACCEPTANCE_P8_STATE_DIR:-$HOME/.local/state/website-acceptance/p8}"
export ACCEPTANCE_MYSQL_PORT="${P8_MYSQL_PORT:-3318}"
export P2_FIXTURE_PORT="${P8_FIXTURE_PORT:-8088}"
source ./scripts/environment.sh

uv lock --check
uv sync --locked --python 3.12.16
python="$UV_PROJECT_ENVIRONMENT/bin/python"
uv pip check --python "$python"
"$UV_PROJECT_ENVIRONMENT/bin/ruff" check src tests scripts/run_p8_demo.py scripts/p7_kanboard.py scripts/run_p7.py
"$python" -m playwright install --only-shell chromium
if [[ "$checks" == --with-tasks ]]; then
    export ACCEPTANCE_EMBEDDING_CACHE="$ACCEPTANCE_STATE_DIR/models"
    export ACCEPTANCE_EMBEDDING_MODEL_DIR="$ACCEPTANCE_EMBEDDING_CACHE/bge-small-zh-v1.5"
    "$python" scripts/install_p4_model.py
fi

umask 077
mkdir -p "$PWD/artifacts/p8"
batch="$(mktemp -d "$PWD/artifacts/p8/run.XXXXXXXX")"
suffix="${batch##*.}"
export ACCEPTANCE_COMPOSE_PROJECT="website-acceptance-p8-${suffix,,}"
compose=(docker compose --project-name "$ACCEPTANCE_COMPOSE_PROJECT" --file "$PWD/compose.yaml")

cleanup() {
    local status="$?"
    if ! "${compose[@]}" down --volumes >>"$batch/environment.log" 2>&1; then
        printf 'Could not remove the disposable demo resources for %s.\n' "$ACCEPTANCE_COMPOSE_PROJECT" >&2
        status=1
    fi
    printf 'Evidence: %s\n' "$batch"
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

printf 'P8 evidence directory: %s\n' "$batch"
{
    printf 'Compose project: %s\n' "$ACCEPTANCE_COMPOSE_PROJECT"
    printf 'MySQL port: %s\nFixture port: %s\n' "$ACCEPTANCE_MYSQL_PORT" "$P2_FIXTURE_PORT"
    uv --version
    "$python" --version
    docker version --format '{{.Server.Version}}/{{.Server.Os}}/{{.Server.Arch}}'
    docker compose version
    printf 'Regression selection: %s\n' "${checks:-demo only}"
    bash scripts/start-db.sh
} >"$batch/environment.log" 2>&1 || { cat "$batch/environment.log" >&2; exit 1; }

"$python" -B scripts/run_p8_demo.py "$batch" --port "$P2_FIXTURE_PORT"
if [[ -n "$checks" ]]; then
    P23_EVIDENCE_ROOT="$batch/regression" bash scripts/verify-p23.sh "$checks" | tee "$batch/regression.log"
fi
