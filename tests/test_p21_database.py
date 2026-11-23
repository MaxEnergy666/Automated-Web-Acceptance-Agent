import hashlib
import os
from contextlib import ExitStack
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from acceptance_fixture.config import connect

pytestmark = pytest.mark.skipif(os.environ.get("P2_E2E") != "1", reason="Requires project MySQL")


def _db_error_code(error: DBAPIError) -> int:
    return error.orig.args[0]


def test_project_mysql_read_write_and_grants():
    run = str(uuid4())
    other_run = str(uuid4())
    item_data = {"run": run, "title": "数据库连通验证", "project": "Alpha", "status": "待办", "priority": "高"}
    with ExitStack() as cleanup:
        engines = {}
        for role in ("fixture_seed", "fixture_app", "fixture_check", "harness_record"):
            engines[role] = connect(role)
            cleanup.callback(engines[role].dispose)
        seed, app, checker, record = engines.values()
        with seed.begin() as connection:
            for identifier in (run, other_run):
                connection.execute(
                    text("INSERT INTO runs(run_id, token_hash, next_item_no) VALUES (:run, :hash, 110)"),
                    {"run": identifier, "hash": hashlib.sha256(uuid4().bytes).hexdigest()},
                )
        try:
            with app.begin() as connection:
                version = connection.execute(text("SELECT VERSION()")).scalar_one()
                assert version.startswith("8.4."), version
                connection.execute(
                    text(
                        "INSERT INTO items(run_id,item_no,title,project,status,priority)"
                        " VALUES (:run,109,:title,:project,:status,:priority)"
                    ),
                    item_data,
                )
            with app.begin() as connection:
                assert connection.execute(
                    text("UPDATE items SET status='已完成' WHERE run_id=:run AND item_no=109"),
                    {"run": run},
                ).rowcount == 1
            with checker.connect() as connection:
                result = connection.execute(
                    text("SELECT title,status FROM items WHERE run_id=:run"),
                    {"run": run},
                ).one()
                assert tuple(result) == ("数据库连通验证", "已完成")
                assert connection.execute(
                    text("SELECT COUNT(*) FROM items WHERE run_id=:run"),
                    {"run": other_run},
                ).scalar_one() == 0
                with pytest.raises(DBAPIError) as forbidden:
                    connection.execute(
                        text("UPDATE items SET title=title WHERE run_id=:run"), {"run": run}
                    )
                assert _db_error_code(forbidden.value) in (1044, 1142)
            with record.connect() as connection:
                transaction = connection.begin()
                connection.execute(text("INSERT INTO run_registry (run_id) VALUES (:run)"), {"run": run})
                assert connection.execute(
                    text("SELECT run_id FROM run_registry WHERE run_id=:run"), {"run": run}
                ).scalar_one() == run
                with pytest.raises(DBAPIError) as forbidden:
                    connection.execute(text("SELECT item_no FROM fixture_p2.items LIMIT 1"))
                assert _db_error_code(forbidden.value) in (1044, 1142)
                transaction.rollback()
        finally:
            with seed.begin() as connection:
                connection.execute(text("DELETE FROM items WHERE run_id=:run"), {"run": run})
