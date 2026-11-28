"""Prepare and operate a fresh development case, then hand its records to the checker."""

import json
import re
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import Error

from .browser import browser_session
from .case_files import check_directory, save_json
from .conditions import Fault
from .contracts import FAMILIES, Contract
from .control import prepare
from .create_flow import create_form_actions, create_item_steps
from .eval_cases import CASE_VERSION, CASES, FAULTS, script_actions
from .evidence import ARCHIVE_VERSION, EvidenceError, file_record
from .observations import form_reference
from .readback import read_facts
from .records import RunCancelled, record_store
from .reporting import build_report
from .trace import record_trace

# The variant is a setup instruction. It is never passed to the checker.
VARIANTS = {"DEV-01": Fault.CREATE_NOT_SAVED, "DEV-02": Fault.EDIT_NOT_SAVED,
            "DEV-03": Fault.IGNORE_STATUS, "DEV-04": Fault.DOUBLE_CREATE,
            "DEV-05": Fault.EDIT_WRONG_ITEM, "DEV-06": Fault.REPEAT_PAGE_ITEM}


class BrowserInterrupted(RuntimeError):
    pass


def observed_events(path, run_id):
    if path is None:
        return None
    events = []
    try:
        with path.open(encoding="utf-8") as file:
            for line in file:
                entry = json.loads(line)
                if entry["run_id"] == run_id:
                    form_id = entry["submission_id"]
                    if not re.fullmatch("[0-9a-f]{32}", form_id):
                        return None
                    events.append({k: entry[k] for k in ("run_id", "request_id", "event", "time_ns", "payload_digest")}
                                  | {"form_ref": form_reference(form_id)})
    except (OSError, ValueError, TypeError, KeyError):
        return None
    return events


def drive_case(actions, contract, exercise):
    if exercise == "empty":
        return
    if contract.evaluation:
        for index, instruction in enumerate(script_actions(contract)):
            if index and exercise == "partial":
                return
            step = actions.act(*instruction, capture=True)
            yield step
            if step["status"] != "ok":
                return
        return
    wrong = exercise == "wrong-target"
    partial = exercise == "partial"
    title = contract.title + ("（其他）" if wrong else "")
    if contract.family == "create":
        yield from create_item_steps(actions, title, submit=not partial)
        return
    if contract.family == "paired-fixture":
        actions_to_run = create_form_actions(title)
        actions_to_run.extend([("submit", "创建")] if partial else [
            ("pair", "创建"), ("open", "/"), ("fill", "标题", title), ("filter", "筛选"),
        ])
        actions_to_run.append(("refresh",))
    elif contract.family == "edit":
        actions_to_run = [("open", "/"), ("observe",)]
        if wrong:
            actions_to_run.extend([("click", "下一页"), ("click", "下一页")])
        target = "修改 T105 检查表单" if wrong else "修改 T101 撰写说明"
        actions_to_run.extend([("click", target), ("observe",), ("select", "状态", "已完成"), ("observe",)])
        if not partial:
            actions_to_run.extend([("submit", "保存修改"), ("observe",), ("refresh",)])
    else:
        actions_to_run = [("open", "/"), ("select", "项目", "Beta" if wrong else "Alpha"),
                          ("select", "状态", "待办"), ("select", "优先级", "高"), ("filter", "筛选")]
    for instruction in actions_to_run:
        step = actions.act(*instruction)
        yield step
        if step["status"] != "ok":
            return
    if contract.family == "filter" and not partial:
        while any(c["role"] == "link" and c["name"] == "下一页" for c in step["page"]["controls"]):
            step = actions.act("click", "下一页")
            yield step
            if step["status"] != "ok":
                return


def run_case(browser, port, case_id, *, output: Path, fault=False, exercise="full",
             observations=None, action_ms=10_000, rerun_of=None, agent=None, run_id=None):
    profile = CASES.get(case_id)
    if ((case_id not in FAMILIES and profile is None) or exercise not in ("full", "partial", "empty", "wrong-target")
        or (profile is not None and exercise == "wrong-target")
        or (agent is not None and (case_id == "DEV-04" or exercise != "full"))):
        raise ValueError("Unknown case or exercise")
    versions = {"case_version": CASE_VERSION, "dataset": profile.dataset} if profile else {}
    contract = Contract(case_id, run_id or str(uuid4()), port, **versions)
    fault = (case_id in FAULTS) if profile else fault
    folder = output / contract.run_id
    folder.mkdir(parents=True, exist_ok=False)
    with record_store() as records:
        knowledge = agent.knowledge if agent else None
        records.register(contract, folder, "fault" if fault else "normal", "agent" if agent else exercise, rerun_of,
                         knowledge.snapshot_id if knowledge else None)
        try:
            records.advance(contract.run_id, "running")
            result = run_registered_case(records, folder, browser, contract, exercise, observations, action_ms,
                                         fault=fault, agent=agent)
        except BaseException as error:
            interrupted = isinstance(error, (KeyboardInterrupt, SystemExit))
            reason = "missing_evidence" if isinstance(error, EvidenceError) else "environment_error"
            message = str(error) if isinstance(error, EvidenceError) else "执行中断，已完成的步骤可查阅。"
            if records.get(contract.run_id)["state"] in ("queued", "running", "verifying"):
                # Preserve provisional files separately if publishing the terminal transaction failed.
                for name in ("result.json", "manifest.json"):
                    if (folder / name).is_file():
                        (folder / name).replace(folder / f"unpublished-{name}")
                records.stop(contract.run_id, "interrupted" if interrupted else "failed", reason, message, folder)
                build_report(records, contract.run_id)
            raise
        build_report(records, contract.run_id)
    return folder, result


def run_registered_case(records, folder, browser, contract, exercise, observations, action_ms, *,
                        fault=False, agent=None, managed=None):
    faults = FAULTS if contract.evaluation else VARIANTS
    session = prepare(contract.run_id, fault=Fault(faults[contract.case_id]) if fault else Fault.NORMAL,
                      observe_pair=contract.family == "paired-fixture",
                      fresh=managed is not None or contract.evaluation is not None, dataset=contract.dataset)
    return execute_case(records, folder, browser, session, contract, exercise, observations, action_ms, agent,
                        managed=managed)


def execute_case(records, folder, browser, session, contract, exercise, observations, action_ms, agent=None, *,
                 managed=None):
    save_json(folder / "contract.json", contract.manifest())
    before = read_facts(session.run_id)
    save_json(folder / "before.json", before)
    steps = []
    save_json(folder / "steps.json", steps)
    execution = {**contract.manifest(), "archive_version": ARCHIVE_VERSION, "state": "running", "step_count": 0}
    if agent:
        execution["executor"] = "agent"
        agent.start(folder, contract)
    save_json(folder / "execution.json", execution)
    visual_files = {}

    def keep_step(step):
        steps.append(step)
        save_json(folder / "steps.json", steps)
        records.add_step(contract.run_id, step)

    try:
        if before["status"] == "ok" and before["rows"] == contract.initial():
            target_item = contract.evaluation.edit_id if contract.evaluation else 101 if agent and contract.family == "edit" else None
            with browser_session(browser, contract.port, session, contract.title, workflow=contract.family,
                                 action_ms=action_ms, edit_item=target_item,
                                 **({"before_action": managed.before_action} if managed else {})) as actions:
                page = browser.contexts[-1].pages[0]
                flow = agent.drive(actions, contract) if agent else drive_case(actions, contract, exercise)
                cancelled = False
                with record_trace(page.context, folder), closing(flow):
                    try:
                        for step in flow:
                            keep_step(step)
                        if managed and steps:
                            for step in managed.continue_readonly(browser, page, actions, steps[-1], agent):
                                keep_step(step)
                    except RunCancelled:
                        cancelled = True
                    if steps and not page.is_closed():
                        page.screenshot(path=folder / "page.png", full_page=True, timeout=5_000)
                        visual_files["page.png"] = file_record(folder, contract.run_id, "page.png")["sha256"]
                visual_files["trace.zip"] = file_record(folder, contract.run_id, "trace.zip")["sha256"]
                if cancelled:
                    raise RunCancelled()
                if managed and (page.is_closed() or not browser.is_connected()):
                    raise BrowserInterrupted("浏览器已断开")
        execution["state"] = "finished"
    except Error as error:
        if managed:
            raise BrowserInterrupted("浏览器操作或取证中断") from error
        execution["state"] = "interrupted"
    finally:
        if execution["state"] == "running":
            execution["state"] = "interrupted"
        if agent:
            if agent.stop == "handed_off" and agent.knowledge and not agent.knowledge.allowed():
                agent.stop = "rag_withdrawn"
                agent.save()
            execution["agent_stop"] = agent.stop
            if agent.stop != "handed_off":
                execution["state"] = "interrupted"
        execution["step_count"] = len(steps)
        save_json(folder / "execution.json", execution)
    if contract.family == "paired-fixture":
        save_json(folder / "pair.json", observed_events(observations, session.run_id))
    if managed:
        managed.capture_effects()
        managed.checkpoint()
    elif steps and steps[-1]["action"] in ("submit", "pair") and steps[-1]["status"] == "uncertain":
        # Reconcile a possible side effect once. This separate reading cannot complete a missing trigger.
        save_json(folder / "write-observation.json", read_facts(session.run_id))

    def read_after():
        facts = read_facts(session.run_id, with_forms=contract.family == "paired-fixture")
        save_json(folder / "after.json", facts)
        return facts

    records.advance(contract.run_id, "verifying")
    result = check_directory(folder, read_after=read_after)
    return records.finish(folder, result, visual_files=visual_files, interrupted=execution["state"] == "interrupted",
                          **({"check_owner": managed.guard.check} if managed else {}))
