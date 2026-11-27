USE harness_p2;

-- Append states for existing rows and keep the original PASS/FAIL guard.
SET @p5_ddl = (
    SELECT IF(LOCATE('cancel_requested', COLUMN_TYPE) > 0, 'DO 0', CONCAT(
        'ALTER TABLE acceptance_runs ',
        'DROP CHECK acceptance_runs_chk_1, ',
        "MODIFY state ENUM('queued','running','verifying','finished','interrupted','failed',",
        "'cancel_requested','cancelled') NOT NULL DEFAULT 'queued', ",
        'ADD CONSTRAINT acceptance_run_evaluated_in_terminal ',
        "CHECK (state IN ('finished','interrupted','cancelled') OR verdict = 'NOT_EVALUATED')"
    )) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME='acceptance_runs' AND COLUMN_NAME='state'
);
PREPARE p5_migration FROM @p5_ddl;
EXECUTE p5_migration;
DEALLOCATE PREPARE p5_migration;

CREATE TABLE IF NOT EXISTS task_jobs (
    run_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
    broker_port SMALLINT UNSIGNED NOT NULL,
    settings JSON NOT NULL,
    next_delivery_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    delivery_attempts INT UNSIGNED NOT NULL DEFAULT 0,
    delivered_at DATETIME(6) NULL,
    delivery_error VARCHAR(48) NULL,
    claimed_at DATETIME(6) NULL,
    cancel_requested_at DATETIME(6) NULL,
    FOREIGN KEY (run_id) REFERENCES acceptance_runs (run_id),
    KEY task_delivery_due (broker_port, next_delivery_at, run_id),
    KEY task_claim_order (broker_port, claimed_at, run_id)
) ENGINE=InnoDB;

SET @p5_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()
        AND TABLE_NAME='task_jobs' AND COLUMN_NAME='broker_port'
), 'DO 0', CONCAT(
    'ALTER TABLE task_jobs ADD broker_port SMALLINT UNSIGNED NOT NULL DEFAULT 6382, ',
    'DROP KEY task_delivery_due, DROP KEY task_claim_order, ',
    'ADD KEY task_delivery_due (broker_port,next_delivery_at,run_id), ',
    'ADD KEY task_claim_order (broker_port,claimed_at,run_id)'
));
PREPARE p5_migration FROM @p5_ddl;
EXECUTE p5_migration;
DEALLOCATE PREPARE p5_migration;

CREATE TABLE IF NOT EXISTS action_intents (
    run_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    step_no SMALLINT UNSIGNED NOT NULL,
    action VARCHAR(24) NOT NULL,
    target VARCHAR(160) NOT NULL,
    authorized_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (run_id, step_no),
    FOREIGN KEY (run_id) REFERENCES task_jobs (run_id),
    CHECK (step_no BETWEEN 1 AND 20)
) ENGINE=InnoDB;

GRANT SELECT, INSERT, UPDATE ON harness_p2.task_jobs TO 'harness_record'@'%';
GRANT SELECT, INSERT ON harness_p2.action_intents TO 'harness_record'@'%';
