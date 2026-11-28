"""Run and replay the P7 Kanboard cases using the project environment in WSL."""

import argparse
import fcntl
import json
from dataclasses import fields
from datetime import UTC, datetime
from pathlib import Path
from subprocess import SubprocessError
from time import monotonic
from uuid import uuid4

import httpx
from evaluate_p6 import BatchBudget, MeteredModel
from p7_kanboard import (
    CASES,
    SEEDS,
    KanboardError,
    KanboardRun,
    kanboard_browser,
    read_tasks,
    staged_kanboard,
    verify_image,
)
from playwright.sync_api import Error as BrowserError
from playwright.sync_api import sync_playwright

from acceptance_fixture.agent import AgentLimits, AgentRun
from acceptance_fixture.case_files import load_json, save_json, save_manifest
from acceptance_fixture.checker import Insufficient, Judgment, require, step_ref
from acceptance_fixture.evidence import (
    ARCHIVE_VERSION,
    EvidenceError,
    file_record,
    reference,
    verified_bytes,
)
from acceptance_fixture.model import ModelConfig
from acceptance_fixture.reporting import LABELS, render_report
from acceptance_fixture.trace import record_trace

FILES = {"contract.json", "before.json", "after.json", "steps.json", "execution.json", "result.json"}
ADDITIONAL_FILES = ("page.png", "trace.zip", "agent.json")


def now():
    return datetime.now(UTC).isoformat()


def readback(contract, rows):
    return {"run_id": contract.run_id, "status": "ok" if rows is not None else "unavailable", "rows": rows}


def indexed(data, contract):
    require(isinstance(data, dict) and data.get("run_id") == contract.run_id and data.get("status") == "ok",
            "未取得本次运行独立读取的数据")
    rows = data.get("rows")
    require(isinstance(rows, list) and all(isinstance(row, dict) and type(row.get("id")) is int for row in rows),
            "独立读取的任务记录格式不符")
    by_id = {row["id"]: row for row in rows}
    require(len(by_id) == len(rows), "独立读取的任务编号有重复")
    return by_id


def task_fields(row):
    if row is None:
        return None
    # The Kanboard edit form treats an empty estimate or elapsed time as zero.
    # Keep the raw values in the saved before and after readbacks.
    return {**row, "time_estimated": 0 if row["time_estimated"] is None else row["time_estimated"],
            "time_spent": 0 if row["time_spent"] is None else row["time_spent"]}


def judge(contract, before, after, steps, execution):
    verdict = Judgment(contract)
    try:
        require(execution.get("run_id") == contract.run_id and execution.get("step_count") == len(steps)
                and all(step.get("run_id") == contract.run_id and step.get("step_id") == i
                        for i, step in enumerate(steps, 1)), "运行编号或步骤顺序不符")
        verdict.record("本次运行和步骤顺序一致")
        verdict.stage_as("initial", "Backlog 中两条已登记的未关闭任务", ["before.json"])
        initial = indexed(before, contract)
        expected = {contract.task_id: SEEDS[0], contract.control_id: SEEDS[1]}
        require(initial.keys() == expected.keys() and all(
            all(initial[task_id].get(field) == value for field, value in seed.items())
            and initial[task_id].get("project_id") == contract.project_id
            and initial[task_id].get("column_id") == contract.column_id
            and initial[task_id].get("column_name") == "Backlog"
            and initial[task_id].get("is_active") == 1 for task_id, seed in expected.items()),
            "起始任务与人工核实的测试数据不符")
        verdict.record(list(initial.values()))

        verdict.stage_as("trigger", "正确的表单提交一次、取得响应并刷新后交验", ["execution.json", "steps.json"])
        submitted = [step for step in steps if step["action"] == "submit"]
        require(len(submitted) == 1, "未见到本次任务所需的单次保存", "agent_action_error")
        submit = submitted[0]
        requests = submit.get("requests", [])
        form_steps = [step for step in steps[:submit["step_id"] - 1]
                      if step["action"] == "click" and step["status"] == "ok"
                      and step.get("navigation") == {"path": contract.form, "status": 200}]
        request = requests[0] if len(requests) == 1 else {}
        response = request.get("response_status")
        require(submit["status"] == "ok" and form_steps and request.get("method") == "POST"
                and request.get("url") == contract.submit_url and request.get("fields") == {"title": contract.title}
                and (response in (302, 303) or (response == 200 and request.get("ajax_reload") is True)),
                "保存请求、实际目标或响应证据不完整", "agent_action_error")
        refreshed = [step for step in steps[submit["step_id"]:] if step["action"] == "refresh"
                     and step["status"] == "ok" and step.get("http_status") == 200
                     and step.get("page", {}).get("path") in contract.result_paths]
        require(refreshed and execution.get("agent_stop") == "handed_off" and execution.get("state") == "finished",
                "保存后缺少刷新观察或交验", "agent_action_error")
        refresh = refreshed[-1]
        verdict.refs = ["execution.json", step_ref(form_steps[-1]), step_ref(submit), step_ref(refresh)]
        verdict.record({"method": "POST", "response": response,
                        "refreshed": refresh["page"]["path"]})

        verdict.stage_as("readback", "能独立读取保存后的任务", ["after.json"])
        actual = indexed(after, contract)
        verdict.record(f"读取到 {len(actual)} 条任务")
        page = refresh["page"]
        if contract.editing:
            expected_task = {**initial[contract.task_id], "title": contract.title}
            saved_task = actual.get(contract.task_id)
            if contract.checker_version == "p7-kanboard-2":
                expected_task = task_fields(expected_task)
                saved_task = task_fields(saved_task)
            verdict.compare("saved_fields", expected_task, saved_task, ["before.json", "after.json"])
            verdict.compare("other_items", [row for key, row in initial.items() if key != contract.task_id],
                            [row for key, row in actual.items() if key != contract.task_id], ["before.json", "after.json"])
            observed = (contract.title in page["headings"] if page["path"] == contract.detail else
                        {"id": contract.task_id, "title": contract.title} in page["rows"])
            verdict.compare("refreshed_target", True, observed, [step_ref(refresh)])
        else:
            added = [row for key, row in actual.items() if key not in initial]
            verdict.compare("saved_count", 1, len(added), ["before.json", "after.json"])
            expected_task = {"title": contract.title, "project_id": contract.project_id, "column_id": contract.column_id,
                             "column_name": "Backlog", "swimlane_id": contract.swimlane_id, "is_active": 1,
                             "description": "", "priority": 0, "owner_id": 0}
            verdict.compare("saved_fields", [expected_task],
                            [{field: row.get(field) for field in expected_task} for row in added], ["after.json"])
            verdict.compare("other_items", list(initial.values()),
                            [row for key, row in actual.items() if key in initial], ["before.json", "after.json"])
            visible = [row for row in page["rows"] if row["title"] == contract.title]
            verdict.compare("visible_count", 1, len(visible), [step_ref(refresh)])
            verdict.compare("refreshed_matches_database", [{"id": row["id"], "title": row["title"]} for row in added],
                            visible, ["after.json", step_ref(refresh)])
    except Insufficient as error:
        detail = str(error) if contract.checker_version == "p7-kanboard-1" else error.detail
        verdict.record(detail, "INCONCLUSIVE", error.reason)
        verdict.stage_as("business", "独立核对保存及刷新结果", [])
        verdict.record("缺少前置证据", "NOT_EVALUATED")
    return verdict.finish()


def evaluate(folder):
    manifest = load_json(folder / "contract.json")
    contract = KanboardRun(**{field.name: manifest[field.name] for field in fields(KanboardRun)})
    if manifest != contract.manifest() or contract.run_id != folder.name:
        raise EvidenceError("验收要求与运行目录不一致")
    before, after, steps, execution = [
        load_json(folder / name) for name in ("before.json", "after.json", "steps.json", "execution.json")
    ]
    return judge(contract, before, after, steps, execution)


def check_archive(folder):
    try:
        manifest = load_json(folder / "manifest.json")
        if (manifest["run_id"] != folder.name or manifest["version"] != ARCHIVE_VERSION
            or manifest["purpose"] != "p7-kanboard"):
            raise EvidenceError("证据清单不属于本次 Kanboard 运行")
        names = set()
        for entry in manifest["files"]:
            name = entry["evidence_id"]
            if name in names or entry["run_id"] != folder.name:
                raise EvidenceError("证据清单条目重复或归属错误")
            verified_bytes(folder, entry)
            names.add(name)
        if not FILES <= names:
            raise EvidenceError("缺少本次运行所需的证据文件")
        result = evaluate(folder)
        if result != load_json(folder / "result.json"):
            raise EvidenceError("离线复核与原始结论不同")
        return result
    except (EvidenceError, OSError, TypeError, KeyError, ValueError, AttributeError) as error:
        return {"verdict": "INCONCLUSIVE", "reason": "missing_evidence",
                "summary": str(error) if isinstance(error, EvidenceError) else "运行证据无法读取"}


def write_report(folder, result, evidence, execution):
    checks = []
    for check in result["checks"]:
        refs = [{"name": name, "step": step} for name, step in map(reference, check["evidence"])]
        checks.append({**check, "check_key": check["key"], "refs": refs, "differences": []})
    view = {"run": {**result, **execution}, "files": evidence, "checks": checks,
            "steps": load_json(folder / "steps.json"), "agent_usage": load_json(folder / "agent.json"),
            "display": LABELS[result["verdict"]], "recorded_display": LABELS[result["verdict"]],
            "title": "Kanboard · " + CASES[result["case_id"]][0], "live": False, "prefix": "", "errors": {},
            "generated": now(), "hashes": {file["relative_path"]: file["sha256"] for file in evidence}}
    (folder / "report.html").write_text(render_report(view), encoding="utf-8")


def execute(browser, folder, contract, container, password, before, agent):
    save_json(folder / "contract.json", contract.manifest())
    save_json(folder / "before.json", readback(contract, before))
    steps = []
    save_json(folder / "steps.json", steps)
    execution = {"run_id": contract.run_id, "state": "running", "step_count": 0, "started_at": now()}
    save_json(folder / "execution.json", execution)
    try:
        with kanboard_browser(browser, contract, password) as (actions, page):
            agent.start(folder, contract)
            with record_trace(page.context, folder):
                for step in agent.drive(actions, contract):
                    steps.append(step)
                    save_json(folder / "steps.json", steps)
                page.screenshot(path=folder / "page.png", full_page=True, timeout=5000)
        execution["state"] = "finished"
    except (BrowserError, KanboardError):
        execution["state"] = "interrupted"
        execution["reason"] = "adapter_error"
    finally:
        if execution["state"] == "running":
            execution["state"] = "interrupted"
        execution.update(agent_stop=agent.stop, step_count=len(steps), finished_at=now())
        save_json(folder / "execution.json", execution)
        try:
            after = read_tasks(container)
        except (KanboardError, OSError, SubprocessError, ValueError):
            after = None
        save_json(folder / "after.json", readback(contract, after))
    result = evaluate(folder)
    save_json(folder / "result.json", result)
    evidence = [file_record(folder, folder.name, name) for name in sorted(FILES)]
    evidence.extend(file_record(folder, folder.name, name) for name in ADDITIONAL_FILES if (folder / name).is_file())
    save_manifest(folder, evidence, purpose="p7-kanboard")
    write_report(folder, result, evidence, execution)
    if check_archive(folder) != result:
        raise EvidenceError("归档与原始结论不一致")
    return result


def run_cases(output, selected):
    verify_image()
    config = ModelConfig.from_environment()
    ceiling = config.peak_cost_ceiling
    if ceiling is None or config.max_call_cny is None or ceiling > config.max_call_cny:
        raise KanboardError("当前模型缺少已核实的调用费用上限")
    output.mkdir(parents=True, exist_ok=True)
    with (output / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        budget = BatchBudget(output / "cost.json")
        attempts = load_json(output / "attempts.json") or []
        return_code = 0
        with sync_playwright() as playwright, playwright.chromium.launch(headless=True) as browser:
            for case_id in selected:
                start = monotonic()
                folder = output / "runs" / str(uuid4())
                folder.mkdir(parents=True)
                attempt = {"case_id": case_id, "run_id": folder.name, "state": "preparing", "started_at": now()}
                attempts.append(attempt)
                save_json(output / "attempts.json", attempts)
                try:
                    with staged_kanboard(folder.name, case_id) as (contract, container, password, before):
                        agent = AgentRun(MeteredModel(config, budget, folder.name), AgentLimits())
                        result = execute(browser, folder, contract, container, password, before, agent)
                    attempt.update(state="finished", verdict=result["verdict"], reason=result["reason"],
                                   report=(folder / "report.html").relative_to(output).as_posix())
                except (KanboardError, EvidenceError, httpx.HTTPError, OSError, SubprocessError, ValueError) as error:
                    attempt.update(state="failed", verdict="INCONCLUSIVE", reason="environment_or_evidence_error",
                                   detail=str(error) if isinstance(error, (KanboardError, EvidenceError)) else type(error).__name__)
                except KeyboardInterrupt:
                    attempt.update(state="interrupted", verdict="INCONCLUSIVE", reason="interrupted")
                    raise
                finally:
                    attempt.update(finished_at=now(), elapsed_ms=round((monotonic() - start) * 1000))
                    save_json(output / "attempts.json", attempts)
                print(json.dumps(attempt, ensure_ascii=False), flush=True)
                if attempt["verdict"] != "PASS":
                    return_code = max(return_code, 1 if attempt["verdict"] == "FAIL" else 2)
        return return_code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--case", choices=CASES)
    check = commands.add_parser("check")
    check.add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.command == "run":
        return run_cases(args.output, (args.case,) if args.case else CASES)
    result = check_archive(args.folder)
    print(json.dumps(result, ensure_ascii=False))
    return {"PASS": 0, "FAIL": 1, "INCONCLUSIVE": 2}[result["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main())
