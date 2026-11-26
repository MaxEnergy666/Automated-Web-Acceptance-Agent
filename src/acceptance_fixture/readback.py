"""Only committed business records, accessed with the project's read-only account."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .config import connect
from .observations import form_reference
from .storage import ITEM_COLUMNS


def snapshot(run_id: str, *, with_forms: bool = False) -> list[dict]:
    identifier = str(UUID(run_id))
    columns = ITEM_COLUMNS + (", submission_id" if with_forms else "")
    engine = connect("fixture_check")
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text(f"SELECT {columns} FROM items WHERE run_id=:run_id ORDER BY item_no"),
                {"run_id": identifier},
            ).mappings()
            result = [dict(row) for row in rows]
        if with_forms:
            for row in result:
                form_id = row.pop("submission_id")
                row["form_ref"] = form_reference(form_id) if form_id else None
        return result
    finally:
        engine.dispose()


def read_facts(run_id: str, *, with_forms: bool = False) -> dict:
    try:
        rows = snapshot(run_id, with_forms=with_forms)
    except (OSError, RuntimeError, SQLAlchemyError):
        return {"run_id": run_id, "status": "unavailable"}
    return {"run_id": run_id, "status": "ok", "rows": rows}
