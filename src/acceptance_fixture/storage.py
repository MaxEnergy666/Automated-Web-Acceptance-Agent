import hashlib
import json
from dataclasses import dataclass, field

from sqlalchemy import Connection, Engine, text

from .conditions import Fault

PAGE_SIZE = 2
FIRST_NEW_ITEM = 109
ITEM_COLUMNS = "item_no, title, project, status, priority"


class SessionExpired(Exception):
    """The run was replaced after the browser session was initially resolved."""


class SubmissionConflict(Exception):
    """An already-used form was submitted with different business fields."""


@dataclass(frozen=True)
class RunScope:
    run_id: str
    token_hash: str = field(repr=False)
    fault: Fault
    observe_pair: bool


def digest_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def submission_digest(values: dict[str, str]) -> str:
    body = json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return digest_token(body)


class FixtureStore:
    def __init__(self, engine: Engine):
        self.engine = engine

    def healthcheck(self) -> None:
        with self.engine.connect() as connection:
            connection.execute(text("SELECT next_item_no,fault,observe_pair FROM runs LIMIT 1")).first()
            connection.execute(text("SELECT item_no,submission_id,submission_hash FROM items LIMIT 1")).first()

    def resolve_run(self, cookie: str) -> RunScope | None:
        if len(cookie) != 43 or not cookie.isascii():
            return None
        token_hash = digest_token(cookie)
        with self.engine.connect() as connection:
            row = connection.execute(
                text("SELECT run_id,fault,observe_pair FROM runs WHERE token_hash=:token_hash"),
                {"token_hash": token_hash},
            ).one_or_none()
        if row is None:
            return None
        return RunScope(row.run_id, token_hash, Fault(row.fault), bool(row.observe_pair))

    @staticmethod
    def _current_run(connection: Connection, scope: RunScope, *, lock: bool = False) -> int:
        query = "SELECT next_item_no FROM runs WHERE run_id=:run_id AND token_hash=:token_hash"
        if lock:
            query += " FOR UPDATE"
        next_item_no = connection.execute(
            text(query), {"run_id": scope.run_id, "token_hash": scope.token_hash}
        ).scalar_one_or_none()
        if next_item_no is None:
            raise SessionExpired
        return next_item_no

    def list_items(
        self, scope: RunScope, *, title: str, project: str, status: str, priority: str, page: int
    ) -> tuple[list[dict], int]:
        clauses = ["run_id=:run_id"]
        parameters = {"run_id": scope.run_id}
        if title and not (project and scope.fault == Fault.PROJECT_IGNORES_TITLE):
            escaped = title.replace("!", "!!").replace("%", "!%").replace("_", "!_")
            clauses.append("title LIKE :title ESCAPE '!'")
            parameters["title"] = f"%{title if scope.fault == Fault.TITLE_WILDCARD else escaped}%"
        selected_status = "" if scope.fault == Fault.IGNORE_STATUS else status
        for column, value in (("project", project), ("status", selected_status), ("priority", priority)):
            if value:
                clauses.append(f"{column}=:{column}")
                parameters[column] = value
        where = " AND ".join(clauses)
        offset = (page - 1) * PAGE_SIZE
        if scope.fault == Fault.REPEAT_PAGE_ITEM and offset:
            offset -= 1
        with self.engine.begin() as connection:
            self._current_run(connection, scope)
            total = connection.execute(
                text(f"SELECT COUNT(*) FROM items WHERE {where}"), parameters
            ).scalar_one()
            rows = connection.execute(
                text(
                    f"SELECT {ITEM_COLUMNS} FROM items WHERE {where}"
                    " ORDER BY item_no LIMIT :limit OFFSET :offset"
                ),
                {**parameters, "limit": PAGE_SIZE, "offset": offset},
            ).mappings().all()
        return [dict(row) for row in rows], total

    def get_item(self, scope: RunScope, item_no: int) -> dict | None:
        with self.engine.begin() as connection:
            self._current_run(connection, scope)
            row = connection.execute(
                text(f"SELECT {ITEM_COLUMNS} FROM items WHERE run_id=:run_id AND item_no=:item_no"),
                {"run_id": scope.run_id, "item_no": item_no},
            ).mappings().one_or_none()
        return dict(row) if row is not None else None

    def create_item(
        self, scope: RunScope, *, submission_id: str, payload_digest: str,
        title: str, project: str, status: str, priority: str,
    ) -> int | None:
        with self.engine.begin() as connection:
            item_no = self._current_run(connection, scope, lock=True)
            if scope.fault == Fault.CREATE_NOT_SAVED:
                return None
            if scope.fault == Fault.REUSE_SAME_TITLE:
                matching_title = connection.execute(text("""
                    SELECT item_no FROM items WHERE run_id=:run_id AND title=:title ORDER BY item_no LIMIT 1
                """), {"run_id": scope.run_id, "title": title}).scalar_one_or_none()
                if matching_title is not None:
                    return matching_title
            if scope.fault != Fault.DOUBLE_CREATE:
                previous = connection.execute(
                    text(
                        "SELECT item_no,submission_hash FROM items"
                        " WHERE run_id=:run_id AND submission_id=:submission_id"
                        " ORDER BY item_no LIMIT 1"
                    ),
                    {"run_id": scope.run_id, "submission_id": submission_id},
                ).one_or_none()
                if previous is not None:
                    if previous.submission_hash != payload_digest:
                        raise SubmissionConflict
                    return previous.item_no
            connection.execute(
                text(
                    "INSERT INTO items (run_id,item_no,title,project,status,priority,submission_id,submission_hash)"
                    " VALUES (:run_id,:item_no,:title,:project,:status,:priority,:submission_id,:payload_digest)"
                ),
                {
                    "run_id": scope.run_id, "item_no": item_no,
                    "title": title[:-1] if scope.fault == Fault.TRUNCATE_TITLE else title,
                    "project": project, "status": status,
                    "priority": "高" if scope.fault == Fault.CREATE_WRONG_PRIORITY else priority,
                    "submission_id": submission_id, "payload_digest": payload_digest,
                },
            )
            connection.execute(
                text("UPDATE runs SET next_item_no=:next_item_no WHERE run_id=:run_id"),
                {"run_id": scope.run_id, "next_item_no": item_no + 1},
            )
        return item_no

    def update_item(
        self, scope: RunScope, item_no: int, *, title: str, project: str, status: str, priority: str
    ) -> bool:
        with self.engine.begin() as connection:
            self._current_run(connection, scope, lock=True)
            if scope.fault == Fault.EDIT_NOT_SAVED:
                return True
            if scope.fault == Fault.EDIT_WRONG_ITEM and item_no == 101:
                redirected = connection.execute(
                    text("UPDATE items SET status=:status WHERE run_id=:run_id AND item_no=105"),
                    {"run_id": scope.run_id, "status": status},
                )
                return redirected.rowcount == 1
            result = connection.execute(
                text(
                    "UPDATE items SET title=:title, project=:project, status=:status, priority=:priority"
                    " WHERE run_id=:run_id AND item_no=:item_no"
                ),
                {
                    "run_id": scope.run_id, "item_no": item_no, "title": title,
                    "project": project,
                    "status": "待办" if scope.fault == Fault.PRIORITY_RESETS_STATUS else status,
                    "priority": priority,
                },
            )
        return result.rowcount == 1
