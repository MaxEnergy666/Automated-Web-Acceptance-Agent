import secrets
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from sqlalchemy import text

from .conditions import Fault, validate_conditions
from .config import connect
from .eval_cases import SEEDS
from .readback import snapshot
from .storage import FIRST_NEW_ITEM, digest_token

__all__ = ["SEED_ITEMS", "Session", "prepare", "snapshot"]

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
    fresh: bool = False,
    dataset: str = "SEED-DEV-01",
) -> Session:
    """Atomically prepare a new run or reset only the explicitly selected run."""
    identifier = str(UUID(run_id)) if run_id is not None else str(uuid4())
    token = secrets.token_urlsafe(32)
    selected = Fault(fault) if fault is not None else None
    if selected and selected != Fault.NORMAL and selected.value.startswith("P6-") != (dataset in SEEDS):
        raise ValueError("Fault is outside the selected dataset")
    seed = SEED_ITEMS if dataset == "SEED-DEV-01" else SEEDS[dataset]
    next_no = FIRST_NEW_ITEM if dataset == "SEED-DEV-01" else seed[-1][0] + 1
    params = {"run_id": identifier, "token_hash": digest_token(token), "next_no": next_no}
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
                if fresh:
                    raise ValueError("This task already has fixture data and cannot be started again")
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
                for no, title, project, status, priority in seed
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
