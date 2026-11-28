"""Durable task dispatch, ownership and cancellation in the existing acceptance database."""

import json
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .records import TERMINAL, RecordError, RunCancelled, encode, run_row

ACTIVE = ("running", "verifying", "cancel_requested")


class TaskNotFound(RecordError):
    pass


class WorkerLost(RuntimeError):
    pass


def task_id(value):
    if not isinstance(value, str) or len(value) != 36:
        raise TaskNotFound("任务不存在")
    try:
        identifier = UUID(value)
    except ValueError:
        raise TaskNotFound("任务不存在") from None
    if identifier.version != 4 or str(identifier) != value:
        raise TaskNotFound("任务不存在")
    return value


def job_row(conn, run_id, port):
    row = conn.execute(text("SELECT * FROM task_jobs WHERE run_id=:id AND broker_port=:port"),
                       {"id": run_id, "port": port}).mappings().one_or_none()
    if row is None:
        raise TaskNotFound("任务不存在")
    return {**row, "settings": json.loads(row["settings"])}


class TaskJobs:
    def __init__(self, records, port):
        self.records = records
        self.engine = records.engine
        self.port = port

    def enqueue(self, contract, folder, settings, *, parent=None):
        with self.engine.begin() as conn:
            self.records.register(contract, folder, settings["variant"],
                                  "agent" if settings["executor"] == "agent" else "full", parent,
                                  settings.get("rag_snapshot"), connection=conn)
            conn.execute(text("INSERT INTO task_jobs (run_id,broker_port,settings) VALUES (:id,:port,:settings)"),
                         {"id": contract.run_id, "port": self.port, "settings": encode(settings)})

    def get(self, run_id):
        with self.engine.begin() as conn:
            job = job_row(conn, run_id, self.port)
            return run_row(conn, run_id), job

    def progress(self, run_id):
        with self.engine.begin() as conn:
            job = job_row(conn, run_id, self.port)
            run = run_row(conn, run_id)
            steps = conn.execute(text("""
                SELECT step_no, action, status FROM run_steps WHERE run_id=:id ORDER BY step_no
            """), {"id": run_id}).mappings().all()
            latest = dict(steps[-1]) if steps else None
            pending = None
            if run["state"] in ("running", "cancel_requested"):
                row = conn.execute(text("""
                    SELECT step_no, action FROM action_intents
                    WHERE run_id=:id AND step_no>:latest ORDER BY step_no LIMIT 1
                """), {"id": run_id, "latest": latest["step_no"] if latest else 0}).mappings().one_or_none()
                pending = dict(row) if row is not None else None
        return run, job, {"recorded_steps": len(steps), "latest_step": latest, "pending_step": pending}

    def history(self, *, limit, before=None):
        params = {"port": self.port, "limit": limit}
        boundary = ""
        with self.engine.begin() as conn:
            if before is not None:
                job_row(conn, before, self.port)
                params.update(before_id=before, before_time=run_row(conn, before)["started_at"])
                boundary = "AND (r.started_at < :before_time OR (r.started_at = :before_time AND r.run_id < :before_id))"
            rows = conn.execute(text(f"""
                SELECT r.*, j.settings, j.claimed_at, j.cancel_requested_at, j.delivery_attempts,
                    j.delivered_at, j.delivery_error
                FROM task_jobs j JOIN acceptance_runs r ON r.run_id=j.run_id
                WHERE j.broker_port=:port {boundary}
                ORDER BY r.started_at DESC, r.run_id DESC LIMIT :limit
            """), params).mappings().all()
        return [(row, {**row, "settings": json.loads(row["settings"])}) for row in rows]

    def due(self):
        with self.engine.connect() as conn:
            return conn.execute(text("""
                SELECT j.run_id FROM task_jobs j JOIN acceptance_runs r ON r.run_id=j.run_id
                WHERE j.broker_port=:port AND j.next_delivery_at <= UTC_TIMESTAMP(6) AND r.state='queued'
                ORDER BY j.next_delivery_at, j.run_id LIMIT 16
            """), {"port": self.port}).scalars().all()

    def reserve_delivery(self, run_id, resend_seconds):
        params = {"id": run_id, "port": self.port, "seconds": resend_seconds}
        with self.engine.begin() as conn:
            if run_row(conn, run_id, lock=True)["state"] != "queued":
                return None
            updated = conn.execute(text("""
                UPDATE task_jobs SET delivery_attempts=delivery_attempts+1,
                    next_delivery_at=TIMESTAMPADD(SECOND, :seconds, UTC_TIMESTAMP(6))
                WHERE run_id=:id AND broker_port=:port AND next_delivery_at <= UTC_TIMESTAMP(6)
            """), params)
            if updated.rowcount:
                return conn.execute(text("SELECT delivery_attempts FROM task_jobs WHERE run_id=:id"),
                                    params).scalar_one()

    def delivery_outcome(self, run_id, attempt, sent):
        with self.engine.begin() as conn:
            conn.execute(text("""
                UPDATE task_jobs SET delivered_at=IF(:sent, UTC_TIMESTAMP(6), delivered_at),
                    delivery_error=IF(:sent, NULL, 'broker_unavailable'),
                    next_delivery_at=IF(:sent, next_delivery_at, TIMESTAMPADD(SECOND, 2, UTC_TIMESTAMP(6)))
                WHERE run_id=:id AND broker_port=:port AND delivery_attempts=:attempt
            """), {"id": run_id, "port": self.port, "attempt": attempt, "sent": sent})

    def claim(self, run_id):
        params = {"id": run_id, "port": self.port}
        with self.engine.begin() as conn:
            try:
                run = run_row(conn, run_id, lock=True)
            except RecordError:
                return None
            if run["state"] != "queued":
                return None
            claimed = conn.execute(text("""
                UPDATE task_jobs SET claimed_at=UTC_TIMESTAMP(6)
                WHERE run_id=:id AND broker_port=:port AND claimed_at IS NULL
            """), params)
            if not claimed.rowcount:
                return None
            conn.execute(text("UPDATE acceptance_runs SET state='running' WHERE run_id=:id"), params)
            return {**run, "state": "running"}, job_row(conn, run_id, self.port)

    def request_cancel(self, run_id):
        params = {"id": run_id}
        with self.engine.begin() as conn:
            job_row(conn, run_id, self.port)
            current = run_row(conn, run_id, lock=True)["state"]
            if current in TERMINAL:
                return "already_ended"
            if current == "cancel_requested":
                return "already_requested"
            conn.execute(text("UPDATE task_jobs SET cancel_requested_at=UTC_TIMESTAMP(6) WHERE run_id=:id"), params)
            if current == "queued":
                conn.execute(text("""
                    UPDATE acceptance_runs SET state='cancelled', reason='cancelled', finished_at=UTC_TIMESTAMP(6),
                        summary='任务在执行前取消，尚未操作网站。' WHERE run_id=:id
                """), params)
                return "cancelled"
            conn.execute(text("UPDATE acceptance_runs SET state='cancel_requested' WHERE run_id=:id"), params)
            return "requested"

    def authorize_action(self, guard, run_id, step):
        with self.engine.begin() as conn:
            state = run_row(conn, run_id, lock=True)["state"]
            guard.check(conn)
            if state == "cancel_requested":
                raise RunCancelled()
            if state != "running":
                raise WorkerLost("任务已经结束")
            conn.execute(text("""
                INSERT INTO action_intents (run_id,step_no,action,target) VALUES (:id,:no,:action,:target)
            """), {"id": run_id, "no": step["step_id"], "action": step["action"], "target": step["target"]})

    def intents(self, run_id):
        with self.engine.connect() as conn:
            rows = conn.execute(text("""
                SELECT i.step_no,i.action,i.target,i.authorized_at,s.status AS step_status
                FROM action_intents i LEFT JOIN run_steps s USING (run_id,step_no)
                WHERE i.run_id=:id ORDER BY i.step_no
            """), {"id": run_id}).mappings()
            return [dict(row) for row in rows]

    def active_ids(self):
        with self.engine.connect() as conn:
            return conn.execute(text("""
                SELECT j.run_id FROM task_jobs j JOIN acceptance_runs r ON r.run_id=j.run_id
                WHERE j.broker_port=:port AND r.state IN ('running','verifying','cancel_requested')
                    AND j.claimed_at IS NOT NULL
                ORDER BY j.claimed_at
            """), {"port": self.port}).scalars().all()

    @contextmanager
    def ownership(self, run_id):
        # The session holds no open transaction. MySQL releases its lock if the process/connection disappears.
        with self.engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            lock = "acceptance-p5:" + run_id
            row = conn.execute(text("SELECT GET_LOCK(:name, 0), CONNECTION_ID()"), {"name": lock}).one()
            if row[0] != 1:
                yield None
                return
            try:
                yield Ownership(conn, lock, row[1])
            finally:
                try:
                    conn.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": lock})
                except SQLAlchemyError:
                    conn.invalidate()


class Ownership:
    def __init__(self, connection, name, owner):
        self.connection = connection
        self.name = name
        self.owner = owner

    def check(self, connection=None):
        conn = self.connection if connection is None else connection
        try:
            held = conn.execute(text("SELECT IS_USED_LOCK(:name)"), {"name": self.name}).scalar_one()
        except SQLAlchemyError as error:
            raise WorkerLost("执行连接已断开") from error
        if held != self.owner:
            raise WorkerLost("执行权已失效")
