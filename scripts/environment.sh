# Source this file in WSL to select the project's isolated development tools.
export ACCEPTANCE_STATE_DIR="${ACCEPTANCE_STATE_DIR:-$HOME/.local/state/website-acceptance/p2}"
export UV_PYTHON_INSTALL_DIR="$ACCEPTANCE_STATE_DIR/python"
export UV_PROJECT_ENVIRONMENT="$ACCEPTANCE_STATE_DIR/venv"
export UV_CACHE_DIR="$ACCEPTANCE_STATE_DIR/uv-cache"
export PLAYWRIGHT_BROWSERS_PATH="$ACCEPTANCE_STATE_DIR/browsers"
export PATH="$ACCEPTANCE_STATE_DIR/tools:$PATH"
if [ -d "$ACCEPTANCE_STATE_DIR/browser-libs/usr/lib/x86_64-linux-gnu" ]; then
    export LD_LIBRARY_PATH="$ACCEPTANCE_STATE_DIR/browser-libs/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi
if [ -z "${FONTCONFIG_FILE:-}" ] && [ -r /mnt/c/Windows/Fonts/msyh.ttc ]; then
    fixture_project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
    export FONTCONFIG_FILE="$fixture_project_root/infra/fonts.conf"
    unset fixture_project_root
fi
