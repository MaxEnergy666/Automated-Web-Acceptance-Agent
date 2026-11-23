#!/usr/bin/env bash

# The official image may execute or source .sh files depending on mount mode.
# A subshell keeps our options and secret variables out of the parent entrypoint.
(
  set +x
  set -euo pipefail

  read_secret() {
    local secret_name="$1" secret_value
    if [[ ! -r "/run/secrets/$secret_name" ]]; then
      printf 'Required initialization secret is unreadable: %s\n' "$secret_name" >&2
      return 1
    fi
    secret_value="$(<"/run/secrets/$secret_name")"
    if [[ ! "$secret_value" =~ ^[0-9a-f]{64}$ ]]; then
      printf 'Initialization secret has an invalid format: %s\n' "$secret_name" >&2
      return 1
    fi
    printf '%s' "$secret_value"
  }

  root_password="$(read_secret mysql_root)"
  fixture_app_password="$(read_secret fixture_app)"
  fixture_seed_password="$(read_secret fixture_seed)"
  fixture_check_password="$(read_secret fixture_check)"
  harness_record_password="$(read_secret harness_record)"

  {
    cat <<'SQL'
CREATE DATABASE fixture_p2 CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE harness_p2 CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE TABLE fixture_p2.runs (
  run_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  token_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  next_item_no INT UNSIGNED NOT NULL,
  PRIMARY KEY (run_id),
  UNIQUE KEY uq_runs_token_hash (token_hash)
) ENGINE=InnoDB;

CREATE TABLE fixture_p2.items (
  run_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  item_no INT UNSIGNED NOT NULL,
  title VARCHAR(120) NOT NULL,
  project VARCHAR(16) NOT NULL,
  status VARCHAR(16) NOT NULL,
  priority VARCHAR(8) NOT NULL,
  PRIMARY KEY (run_id, item_no),
  CONSTRAINT fk_items_run FOREIGN KEY (run_id) REFERENCES fixture_p2.runs (run_id)
) ENGINE=InnoDB;

CREATE TABLE harness_p2.run_registry (
  run_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (run_id)
) ENGINE=InnoDB;
SQL
    printf "CREATE USER 'fixture_app'@'%%' IDENTIFIED BY '%s';\n" "$fixture_app_password"
    printf "CREATE USER 'fixture_seed'@'%%' IDENTIFIED BY '%s';\n" "$fixture_seed_password"
    printf "CREATE USER 'fixture_check'@'%%' IDENTIFIED BY '%s';\n" "$fixture_check_password"
    printf "CREATE USER 'harness_record'@'%%' IDENTIFIED BY '%s';\n" "$harness_record_password"
    cat <<'SQL'
GRANT SELECT, UPDATE (next_item_no) ON fixture_p2.runs TO 'fixture_app'@'%';
GRANT SELECT, INSERT, UPDATE ON fixture_p2.items TO 'fixture_app'@'%';
GRANT SELECT, INSERT, UPDATE ON fixture_p2.runs TO 'fixture_seed'@'%';
GRANT SELECT, INSERT, DELETE ON fixture_p2.items TO 'fixture_seed'@'%';
GRANT SELECT ON fixture_p2.items TO 'fixture_check'@'%';
GRANT SELECT, INSERT, UPDATE ON harness_p2.run_registry TO 'harness_record'@'%';
SQL
  } | mysql \
    --defaults-extra-file=<(printf '[client]\nuser=root\npassword=%s\n' "$root_password") \
    --protocol=socket --host=localhost --default-character-set=utf8mb4 --batch

  printf 'Project schemas and restricted accounts initialized.\n'
)
