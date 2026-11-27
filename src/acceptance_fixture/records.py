"""The maintenance-side MySQL record of each execution. Transactions never span browser actions."""

import json
from collections import defaultdict
from contextlib import contextmanager, nullcontext
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import text

from .case_files import (
    cancelled_result,
    check_directory,
    load_json,
    save_json,
    save_manifest,
)
from .config import connect
from .contracts import CHECKER_VERSION
from .evidence import KINDS, EvidenceError, file_record, reference, verified_bytes

TERMINAL = {"finished", "interrupted", "failed", "cancelled"}


class RecordError(ValueError):
    pass


class RunCancelled(Exception):
    pass


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def run_row(conn, run_id, *, lock=False):
    query = "SELECT * FROM acceptance_runs WHERE run_id=:id" + (" FOR UPDATE" if lock else "")
    row = conn.execute(text(query), {"id": run_id}).mappings().one_or_none()
    if row is None:
        raise RecordError("验收库没有这个运行编号")
    return dict(row)


@contextmanager
def record_store():
    engine = connect("harness_record")
    try:
        yield Records(engine)
    finally:
        engine.dispose()


class Records:
    def __init__(self, engine):
        self.engine = engine

    def get(self, run_id):
        with self.engine.connect() as conn:
            return run_row(conn, run_id)

    def register(self, contract, folder, variant, exercise, rerun_of=None, rag_snapshot=None, *, connection=None):
        if folder.name != contract.run_id or folder.resolve().name != contract.run_id or folder.is_symlink():
            raise RecordError("运行目录与编号不符")
        params = {**contract.manifest(), "checker": CHECKER_VERSION, "directory": str(folder.resolve()),
                  "variant": variant, "exercise": exercise, "parent": rerun_of,
                  "rag_snapshot": rag_snapshot or "not_applicable"}
        with (nullcontext(connection) if connection is not None else self.engine.begin()) as conn:
            if rerun_of:
                parent = run_row(conn, rerun_of, lock=True)
                if (parent["state"] not in TERMINAL or parent["checker_version"] != CHECKER_VERSION
                    or any(parent[k] != params[k] for k in ("case_id", "site", "dataset", "case_version", "rag_snapshot"))):
                    raise RecordError("复跑需要同一冻结版本的已结束运行")
            conn.execute(text("""
                INSERT INTO acceptance_runs (run_id,case_id,case_version,site,dataset,fixture_port,
                    checker_version,directory,variant,exercise,rerun_of,rag_snapshot)
                VALUES (:run_id,:case_id,:case_version,:site,:dataset,:port,:checker,:directory,:variant,:exercise,:parent,:rag_snapshot)
            """), params)

    def advance(self, run_id, state):
        previous = {"running": "queued", "verifying": "running"}.get(state)
        if previous is None:
            raise RecordError("不能跳过步骤或重新打开已结束的运行")
        with self.engine.begin() as conn:
            updated = conn.execute(text("UPDATE acceptance_runs SET state=:state WHERE run_id=:id AND state=:old"),
                                   {"id": run_id, "state": state, "old": previous})
            if updated.rowcount != 1:
                if run_row(conn, run_id, lock=True)["state"] == "cancel_requested":
                    raise RunCancelled()
                raise RecordError("当前状态不允许这次转换")

    def stop(self, run_id, state, reason, summary, folder=None, *, check_owner=None, cancel_on_request=False):
        if state not in ("interrupted", "failed", "cancelled"):
            raise RecordError("停止运行需要中断、取消或执行失败状态")
        if folder is not None and folder.resolve() != Path(self.get(run_id)["directory"]):
            raise RecordError("中断记录与运行目录不符")
        partial = []
        if folder is not None:
            # These files describe completed actions only. An unsealed candidate verdict cannot be published.
            names = ["contract.json", "execution.json", "steps.json", "agent.json", "retrieval.json",
                     "write-observation.json", "after.json"]
            if reason != "missing_evidence":
                names.extend(["before.json", "page.png", "trace.zip"])
            for name in names:
                try:
                    partial.append(file_record(folder, run_id, name))
                except (EvidenceError, OSError):
                    continue
        with self.engine.begin() as conn:
            current = run_row(conn, run_id, lock=True)["state"]
            if check_owner:
                check_owner(conn)
            if cancel_on_request and current == "cancel_requested" and state != "cancelled":
                state, reason, summary = (
                    "cancelled", "cancelled", "取消已生效。已记录执行情况，网站上已发生的变更不会自动撤销。",
                )
            if current in TERMINAL or (state == "cancelled" and current != "cancel_requested"):
                raise RecordError("当前状态不允许停止运行")
            updated = conn.execute(text("""
                UPDATE acceptance_runs SET state=:state, reason=:reason, summary=:summary, finished_at=UTC_TIMESTAMP(6)
                WHERE run_id=:id AND state=:current
            """), {"id": run_id, "state": state, "reason": reason, "summary": summary, "current": current})
            if updated.rowcount != 1:
                raise RecordError("该运行已经结束")
            if partial:
                self._save_files(conn, partial)

    @staticmethod
    def _save_files(conn, files):
        conn.execute(text("""
            INSERT INTO run_evidence (run_id,evidence_id,relative_path,kind,step_no,byte_size,sha256)
            VALUES (:run_id,:evidence_id,:relative_path,:kind,:step_no,:byte_size,:sha256)
        """), files)

    def add_step(self, run_id, step):
        if step.get("run_id") != run_id:
            raise RecordError("步骤来自另一运行")
        def utc_value(key):
            return datetime.fromisoformat(step[key]).astimezone(UTC).replace(tzinfo=None)

        with self.engine.begin() as conn:
            if run_row(conn, run_id, lock=True)["state"] not in ("running", "cancel_requested"):
                raise RecordError("只在实际执行期间登记步骤")
            last = conn.execute(text("SELECT COALESCE(MAX(step_no),0) FROM run_steps WHERE run_id=:id"),
                                {"id": run_id}).scalar_one()
            if type(step["step_id"]) is not int or step["step_id"] != last + 1:
                raise RecordError("步骤重复或顺序不连续")
            conn.execute(text("""
                INSERT INTO run_steps (run_id,step_no,action,target,status,reason,started_at,finished_at,observation)
                VALUES (:id,:n,:action,:target,:status,:reason,:start,:end,:observation)
            """), {"id": run_id, "n": step["step_id"], "action": step["action"], "target": step["target"],
                   "status": step["status"], "reason": step.get("reason"), "start": utc_value("started_at"),
                   "end": utc_value("finished_at"), "observation": encode(step)})

    def finish(self, folder: Path, result, *, visual_files, interrupted=False, check_owner=None):
        run_id = folder.name
        run = self.get(run_id)
        if (run["state"] not in ("verifying", "cancel_requested") or Path(run["directory"]) != folder.resolve()
            or result.get("run_id") != run_id or result.get("checker_version") != run["checker_version"]
            or any(result.get(k) != run[k] for k in ("case_id", "case_version", "site", "dataset"))
            or result.get("port") != run["fixture_port"]):
            raise RecordError("验收结果与已登记的运行、版本或目录不符")
        if interrupted and result["verdict"] != "INCONCLUSIVE":
            raise RecordError("中断的操作不能产生通过或网站故障结论")

        steps = load_json(folder / "steps.json")
        checks = result["checks"]
        links = []
        required = {"contract.json", "before.json", "execution.json", "steps.json", *visual_files}
        if run["exercise"] == "agent":
            required.add("agent.json")
        if run["rag_snapshot"] != "not_applicable":
            required.add("retrieval.json")
        for i, check in enumerate(checks, 1):
            for pos, ref in enumerate(check["evidence"], 1):
                name, step = reference(ref)
                required.add(name)
                links.append({"id": run_id, "n": i, "pos": pos, "name": name, "step": step})
        files = []
        for name in KINDS:
            if name not in ("manifest.json", "result.json") and (name in required or (folder / name).exists()):
                step = len(steps) if name == "page.png" and steps else None
                item = file_record(folder, run_id, name, step)
                if name in visual_files and item["sha256"] != visual_files[name]:
                    raise EvidenceError(f"{name} 与本次浏览器生成的文件不一致")
                files.append(item)
        if result != check_directory(folder):
            raise EvidenceError("原始证据重算与本次验收不一致")
        with self.engine.connect() as conn:
            logged = conn.execute(text("SELECT observation FROM run_steps WHERE run_id=:id ORDER BY step_no"),
                                  {"id": run_id}).scalars()
            if [json.loads(row) for row in logged] != steps:
                raise EvidenceError("数据库中的步骤与证据文件不一致")
        for entry in files:
            verified_bytes(folder, entry)

        with self.engine.begin() as conn:
            current = run_row(conn, run_id, lock=True)["state"]
            if current not in ("verifying", "cancel_requested"):
                raise RecordError("运行已结束，无法改写结论")
            if check_owner:
                check_owner(conn)
            cancelled = current == "cancel_requested"
            if cancelled:
                result = cancelled_result(result)
            save_json(folder / "result.json", result)
            if load_json(folder / "result.json") != result:
                raise EvidenceError("逐项结论未完整保存")
            files.append(file_record(folder, run_id, "result.json"))
            save_manifest(folder, files, purpose="cancelled" if cancelled else "run")
            files.append(file_record(folder, run_id, "manifest.json"))
            self._save_files(conn, files)
            conn.execute(text("""
                INSERT INTO check_results (run_id,check_no,check_key,case_version,expected,actual,status,reason)
                VALUES (:id,:n,:key,:version,:expected,:actual,:status,:reason)
            """), [{"id": run_id, "n": n, "version": run["case_version"], **c,
                    "expected": encode(c["expected"]), "actual": encode(c["actual"])} for n, c in enumerate(checks, 1)])
            if links:
                conn.execute(text("""
                    INSERT INTO check_evidence (run_id,check_no,position_no,evidence_id,step_no)
                    VALUES (:id,:n,:pos,:name,:step)
                """), links)
            conn.execute(text("""
                UPDATE acceptance_runs SET state=:state, verdict=:verdict, reason=:reason,
                    summary=:summary, finished_at=UTC_TIMESTAMP(6) WHERE run_id=:run_id
            """), {**result, "state": "cancelled" if cancelled else "interrupted" if interrupted else "finished"})
        return result

    def details(self, run_id):
        with self.engine.begin() as conn:
            run = run_row(conn, run_id)
            params = {"id": run_id}
            steps = conn.execute(text("SELECT observation FROM run_steps WHERE run_id=:id ORDER BY step_no"), params)
            files = conn.execute(text("SELECT * FROM run_evidence WHERE run_id=:id ORDER BY evidence_id"), params)
            refs = defaultdict(list)
            for row in conn.execute(text("""
                SELECT check_no,evidence_id,step_no FROM check_evidence WHERE run_id=:id ORDER BY check_no,position_no
            """), params):
                refs[row.check_no].append({"name": row.evidence_id, "step": row.step_no})
            checks = []
            for row in conn.execute(text("SELECT * FROM check_results WHERE run_id=:id ORDER BY check_no"), params).mappings():
                checks.append({**row, "expected": json.loads(row["expected"]), "actual": json.loads(row["actual"]),
                               "refs": refs[row["check_no"]]})
            return {"run": run, "steps": [json.loads(row[0]) for row in steps],
                    "checks": checks, "files": [dict(row) for row in files.mappings()]}

    def report_failed(self, run_id, error):
        with self.engine.begin() as conn:
            conn.execute(text("""
                UPDATE acceptance_runs SET report_state='failed', report_error=:error
                WHERE run_id=:id
            """), {"id": run_id, "error": error})

    def publish_report(self, run_id, prepared, digest):
        with self.engine.begin() as conn:
            row = run_row(conn, run_id, lock=True)
            folder = Path(row["directory"])
            if prepared.parent.resolve() != folder:
                raise RecordError("报告不在本次运行的目录内")
            prepared.replace(folder / "report.html")
            conn.execute(text("""
                UPDATE acceptance_runs SET report_state='ready', report_sha256=:digest, report_error=NULL
                WHERE run_id=:id
            """), {"id": run_id, "digest": digest})
