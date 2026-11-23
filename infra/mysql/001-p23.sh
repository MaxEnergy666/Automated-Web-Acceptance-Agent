#!/usr/bin/env bash
set +x
set -euo pipefail

root_password="$(</run/secrets/mysql_root)"
if [[ ! "$root_password" =~ ^[0-9a-f]{64}$ ]]; then
    printf 'Project migration needs the initialized local database secret.\n' >&2
    exit 1
fi

db() {
    mysql --defaults-extra-file=<(printf '[client]\nuser=root\npassword=%s\n' "$root_password") \
        --protocol=socket --host=localhost --database=fixture_p2 \
        --batch --skip-column-names "$@"
}

run_columns="$(db -e "SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA='fixture_p2' AND TABLE_NAME='runs'
      AND COLUMN_NAME IN ('fault','observe_pair')")"
case "$run_columns" in
    0)
        db <<'SQL'
ALTER TABLE runs
    ADD COLUMN fault VARCHAR(8) CHARACTER SET ascii COLLATE ascii_bin NOT NULL DEFAULT 'normal',
    ADD COLUMN observe_pair BOOLEAN NOT NULL DEFAULT FALSE,
    ADD CONSTRAINT ck_runs_fault
        CHECK (fault IN ('normal','BUG-01','BUG-02','BUG-03','BUG-04','BUG-05','BUG-06')),
    ADD CONSTRAINT ck_runs_pair
        CHECK ((observe_pair = 0 AND fault <> 'BUG-02')
            OR (observe_pair = 1 AND fault IN ('normal','BUG-02')));
SQL
        ;;
    2) ;;
    *) printf 'Incomplete run schema; refusing to modify it automatically.\n' >&2; exit 1 ;;
esac

item_columns="$(db -e "SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA='fixture_p2' AND TABLE_NAME='items'
      AND COLUMN_NAME IN ('submission_id','submission_hash')")"
case "$item_columns" in
    0)
        db <<'SQL'
ALTER TABLE items
    ADD COLUMN submission_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NULL,
    ADD COLUMN submission_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
    ADD INDEX ix_items_submission (run_id, submission_id),
    ADD CONSTRAINT ck_items_submission
        CHECK ((submission_id IS NULL AND submission_hash IS NULL)
            OR (submission_id IS NOT NULL AND submission_hash IS NOT NULL));
SQL
        ;;
    2) ;;
    *) printf 'Incomplete item schema; refusing to modify it automatically.\n' >&2; exit 1 ;;
esac

printf 'Project schema 001-p23 ready.\n'
