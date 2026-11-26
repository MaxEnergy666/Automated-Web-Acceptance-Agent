USE harness_p2;

CREATE TABLE IF NOT EXISTS acceptance_runs (
    run_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
    rerun_of CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NULL,
    case_id VARCHAR(16) NOT NULL,
    case_version VARCHAR(32) NOT NULL,
    site VARCHAR(64) NOT NULL,
    dataset VARCHAR(64) NOT NULL,
    checker_version VARCHAR(32) NOT NULL,
    rag_snapshot VARCHAR(32) NOT NULL DEFAULT 'not_applicable',
    fixture_port SMALLINT UNSIGNED NOT NULL,
    variant VARCHAR(10) NOT NULL,
    exercise VARCHAR(24) NOT NULL,
    directory TEXT NOT NULL,
    state ENUM('queued','running','verifying','finished','interrupted','failed') NOT NULL DEFAULT 'queued',
    verdict ENUM('NOT_EVALUATED','PASS','FAIL','INCONCLUSIVE') NOT NULL DEFAULT 'NOT_EVALUATED',
    reason VARCHAR(48) NULL,
    summary TEXT NULL,
    started_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    finished_at DATETIME(6) NULL,
    report_state ENUM('pending','ready','failed') NOT NULL DEFAULT 'pending',
    report_error VARCHAR(120) NULL,
    report_sha256 CHAR(64) NULL,
    FOREIGN KEY (rerun_of) REFERENCES acceptance_runs (run_id),
    CHECK (state IN ('finished','interrupted') OR verdict = 'NOT_EVALUATED'),
    CHECK (state = 'finished' OR verdict NOT IN ('PASS','FAIL'))
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS run_steps (
    run_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    step_no SMALLINT UNSIGNED NOT NULL,
    action VARCHAR(24) NULL,
    target VARCHAR(160) NULL,
    status VARCHAR(24) NOT NULL,
    reason VARCHAR(64) NULL,
    started_at DATETIME(6) NOT NULL,
    finished_at DATETIME(6) NOT NULL,
    observation JSON NOT NULL,
    PRIMARY KEY (run_id, step_no),
    FOREIGN KEY (run_id) REFERENCES acceptance_runs (run_id),
    CHECK (step_no > 0 AND finished_at >= started_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS check_results (
    run_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    check_no SMALLINT UNSIGNED NOT NULL,
    check_key VARCHAR(64) NOT NULL,
    case_version VARCHAR(32) NOT NULL,
    expected JSON NOT NULL,
    actual JSON NOT NULL,
    status VARCHAR(24) NOT NULL,
    reason VARCHAR(64) NULL,
    PRIMARY KEY (run_id, check_no),
    UNIQUE (run_id, check_key),
    FOREIGN KEY (run_id) REFERENCES acceptance_runs (run_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS run_evidence (
    run_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    evidence_id VARCHAR(48) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    relative_path VARCHAR(96) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    kind VARCHAR(24) NOT NULL,
    step_no SMALLINT UNSIGNED NULL,
    byte_size BIGINT UNSIGNED NOT NULL,
    sha256 CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    recorded_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (run_id, evidence_id),
    UNIQUE (run_id, relative_path),
    FOREIGN KEY (run_id) REFERENCES acceptance_runs (run_id),
    FOREIGN KEY (run_id, step_no) REFERENCES run_steps (run_id, step_no)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS check_evidence (
    run_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    check_no SMALLINT UNSIGNED NOT NULL,
    position_no SMALLINT UNSIGNED NOT NULL,
    evidence_id VARCHAR(48) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    step_no SMALLINT UNSIGNED NULL,
    PRIMARY KEY (run_id, check_no, position_no),
    FOREIGN KEY (run_id, check_no) REFERENCES check_results (run_id, check_no),
    FOREIGN KEY (run_id, evidence_id) REFERENCES run_evidence (run_id, evidence_id),
    FOREIGN KEY (run_id, step_no) REFERENCES run_steps (run_id, step_no)
) ENGINE=InnoDB;

GRANT SELECT, INSERT, UPDATE ON harness_p2.acceptance_runs TO 'harness_record'@'%';
GRANT SELECT, INSERT ON harness_p2.run_steps TO 'harness_record'@'%';
GRANT SELECT, INSERT ON harness_p2.check_results TO 'harness_record'@'%';
GRANT SELECT, INSERT ON harness_p2.run_evidence TO 'harness_record'@'%';
GRANT SELECT, INSERT ON harness_p2.check_evidence TO 'harness_record'@'%';
