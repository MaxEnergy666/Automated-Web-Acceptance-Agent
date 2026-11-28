#!/usr/bin/env bash
set +x
set -euo pipefail

die() {
  printf 'Database setup stopped: %s\n' "$*" >&2
  exit 1
}

[[ "$(uname -s)" == Linux ]] || die 'Run this script inside WSL/Linux.'
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_dir="$(cd -- "$script_dir/.." && pwd -P)"
export ACCEPTANCE_STATE_DIR="${ACCEPTANCE_STATE_DIR:-${HOME:?HOME is required}/.local/state/website-acceptance/p2}"
export ACCEPTANCE_MYSQL_PORT="${ACCEPTANCE_MYSQL_PORT:-3308}"
compose_project="${ACCEPTANCE_COMPOSE_PROJECT:-website-acceptance-p2}"

[[ "$ACCEPTANCE_STATE_DIR" == /* ]] || die 'ACCEPTANCE_STATE_DIR must be an absolute Linux path.'
[[ "$compose_project" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || die 'Invalid ACCEPTANCE_COMPOSE_PROJECT.'
[[ "$ACCEPTANCE_MYSQL_PORT" =~ ^[0-9]{1,5}$ ]] || die 'ACCEPTANCE_MYSQL_PORT must be a port number.'
port_number=$((10#$ACCEPTANCE_MYSQL_PORT))
(( port_number >= 1 && port_number <= 65535 )) || die 'ACCEPTANCE_MYSQL_PORT must be between 1 and 65535.'
export ACCEPTANCE_MYSQL_PORT="$port_number"

for required_command in docker flock od tr stat; do
  command -v "$required_command" >/dev/null || die "Missing required command: $required_command"
done
docker compose version >/dev/null || die 'Docker Compose v2 is unavailable.'
docker info >/dev/null || die 'The Docker daemon is unavailable.'

[[ ! -L "$ACCEPTANCE_STATE_DIR" ]] || die 'The state directory must not be a symlink.'
umask 077
mkdir -p -- "$ACCEPTANCE_STATE_DIR"
[[ -d "$ACCEPTANCE_STATE_DIR" && -O "$ACCEPTANCE_STATE_DIR" ]] || die 'The state directory must belong to the current user.'
chmod 700 -- "$ACCEPTANCE_STATE_DIR"
[[ "$(stat -c '%a' -- "$ACCEPTANCE_STATE_DIR")" == 700 ]] || die 'The state directory must support Linux mode 0700; use the Linux filesystem.'

[[ ! -L "$ACCEPTANCE_STATE_DIR/.bootstrap.lock" ]] || die 'The bootstrap lock must not be a symlink.'
exec 9>"$ACCEPTANCE_STATE_DIR/.bootstrap.lock"
flock --exclusive --timeout 30 9 || die 'Another project database setup is still running.'

secret_names=(mysql_root fixture_app fixture_seed fixture_check harness_record)
missing_secret_count=0
for secret_name in "${secret_names[@]}"; do
  secret_path="$ACCEPTANCE_STATE_DIR/$secret_name"
  [[ ! -L "$secret_path" ]] || die "Secret must not be a symlink: $secret_name"
  if [[ -e "$secret_path" ]]; then
    [[ -f "$secret_path" && -O "$secret_path" ]] || die "Secret must be a regular file owned by the current user: $secret_name"
    secret_value="$(<"$secret_path")"
    [[ "$secret_value" =~ ^[0-9a-f]{64}$ ]] || die "Secret has an invalid format: $secret_name"
    unset secret_value
  else
    missing_secret_count=$((missing_secret_count + 1))
  fi
done

# Never silently create new passwords for an already initialized project volume.
if (( missing_secret_count > 0 )) && docker volume inspect "${compose_project}_mysql_data" >/dev/null 2>&1; then
  die 'The project data volume already exists but secret files are missing. Restore the original files; no database data was changed.'
fi

for secret_name in "${secret_names[@]}"; do
  secret_path="$ACCEPTANCE_STATE_DIR/$secret_name"
  if [[ ! -e "$secret_path" ]]; then
    secret_value="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
    [[ "$secret_value" =~ ^[0-9a-f]{64}$ ]] || die 'Could not generate a strong random secret.'
    # Directory mode 0700 is the host boundary. Mode 0444 lets the image's
    # unprivileged mysql user read Docker's bind-mounted file secrets.
    (set -o noclobber; printf '%s\n' "$secret_value" >"$secret_path")
    unset secret_value
  fi
  chmod 444 -- "$secret_path"
done
compose=(docker compose --project-directory "$project_dir"
  --project-name "$compose_project" --file "$project_dir/compose.yaml")
"${compose[@]}" up --detach --wait --wait-timeout 240 mysql
"${compose[@]}" exec -T mysql bash -s <"$project_dir/infra/mysql/001-p23.sh"
for migration in 002-p26.sql 003-p5.sql 004-p6.sql; do
  "${compose[@]}" exec -T mysql bash -c '
    set +x
    exec mysql --defaults-extra-file=<(printf "[client]\nuser=root\npassword=%s\n" "$(</run/secrets/mysql_root)") \
      --protocol=socket --host=localhost --default-character-set=utf8mb4 --batch
  ' <"$project_dir/infra/mysql/$migration"
done
flock --unlock 9
exec 9>&-

printf 'Project database is healthy at 127.0.0.1:%s. Existing project data and secrets were preserved.\n' "$ACCEPTANCE_MYSQL_PORT"
