import secrets
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from sqlalchemy import text

from .conditions import Fault, validate_conditions
from .config import connect
from .storage import FIRST_NEW_ITEM, ITEM_COLUMNS, digest_token

SEED_ITEMS = (
    (101, "撰写说明", "Alpha", "待办", "高"),
    (102, "核对截图", "Alpha", "已完成", "高"),
    (103, "整理资料", "Beta", "待办", "高"),
    (104, "修订报告", "Alpha", "待办", "低"),
    (105, "检查表单", "Alpha", "待办", "高"),
    (106, "补充用例", "Alpha", "进行中", "高"),
    (107, "梳理流程", "Alpha", "待办", "高"),
    (108, "保存录屏", "Alpha", "待办", "高"),
)


@dataclass(frozen=True)
class Session:
    run_id: str
    token: str = field(repr=False)


def prepare(
    run_id: str | None = None,
    *,
    fault: Fault | None = None,
    observe_pair: bool | None = None,
) -> Session:
    """Atomically prepare a new run or reset only the explicitly selected run."""
    identifier = str(UUID(run_id)) if run_id is not None else str(uuid4())
    token = secrets.token_urlsafe(32)
    selected = Fault(fault) if fault is not None else None
    params = {"run_id": identifier, "token_hash": digest_token(token), "next_no": FIRST_NEW_ITEM}
    engine = connect("fixture_seed")
    try:
        with engine.begin() as connection:
            current = connection.execute(
                text("SELECT fault,observe_pair FROM runs WHERE run_id=:run_id FOR UPDATE"), params
            ).one_or_none()
            if current is None:
                selected = selected or Fault.NORMAL
                paired = (selected == Fault.DOUBLE_CREATE) if observe_pair is None else observe_pair
                validate_conditions(selected, paired)
                connection.execute(
                    text(
                        "INSERT INTO runs (run_id,token_hash,next_item_no,fault,observe_pair)"
                        " VALUES (:run_id,:token_hash,:next_no,:fault,:observe_pair)"
                    ),
                    {**params, "fault": selected.value, "observe_pair": paired},
                )
            else:
                if ((selected is not None and selected != Fault(current.fault))
                    or (observe_pair is not None and observe_pair != bool(current.observe_pair))):
                    raise ValueError("Run conditions are fixed; create a new run to change them")
                connection.execute(
                    text("UPDATE runs SET token_hash=:token_hash, next_item_no=:next_no WHERE run_id=:run_id"),
                    params,
                )
                connection.execute(text("DELETE FROM items WHERE run_id=:run_id"), params)
            items = [
                {
                    "run_id": identifier, "item_no": no, "title": title,
                    "project": project, "status": status, "priority": priority,
                }
                for no, title, project, status, priority in SEED_ITEMS
            ]
            connection.execute(
                text(
                    "INSERT INTO items (run_id,item_no,title,project,status,priority)"
                    " VALUES (:run_id,:item_no,:title,:project,:status,:priority)"
                ),
                items,
            )
    finally:
        engine.dispose()
    return Session(identifier, token)


def snapshot(run_id: str) -> list[dict]:
    """Read committed fixture facts using the separate read-only account."""
    identifier = str(UUID(run_id))
    engine = connect("fixture_check")
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text(f"SELECT {ITEM_COLUMNS} FROM items WHERE run_id=:run_id ORDER BY item_no"),
                {"run_id": identifier},
            ).mappings().all()
            return [dict(row) for row in rows]
    finally:
        engine.dispose()
