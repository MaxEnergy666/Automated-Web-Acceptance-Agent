USE fixture_p2;

SET @p6_ddl = (
    SELECT IF(LOCATE('P6-09', CHECK_CLAUSE) > 0, 'DO 0', CONCAT(
        'ALTER TABLE runs DROP CHECK ck_runs_fault, ADD CONSTRAINT ck_runs_fault CHECK (',
        'fault IN (''normal'',''BUG-01'',''BUG-02'',''BUG-03'',''BUG-04'',''BUG-05'',''BUG-06'',',
        '''P6-01'',''P6-02'',''P6-03'',''P6-04'',''P6-05'',''P6-06'',''P6-07'',''P6-08'',''P6-09''))'
    )) FROM information_schema.CHECK_CONSTRAINTS
    WHERE CONSTRAINT_SCHEMA=DATABASE() AND CONSTRAINT_NAME='ck_runs_fault'
);
PREPARE p6_migration FROM @p6_ddl;
EXECUTE p6_migration;
DEALLOCATE PREPARE p6_migration;
