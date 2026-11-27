"""Execute a claimed task in a fresh browser and reconcile only within the documented limits."""

import hashlib
import logging
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic

import httpx

from .case_files import load_json, save_json
from .config import state_dir
from .contracts import CHECKER_VERSION, FIELDS, FILTERS, Contract, seed_rows
from .evidence import EvidenceError
from .readback import read_facts
from .records import TERMINAL, RecordError, RunCancelled, encode, record_store, run_row
from .reporting import build_report
from .task_store import ACTIVE, TaskJobs, TaskNotFound, WorkerLost, task_id

LOG = logging.getLogger(__name__)


def model_binding(config):
    values = [config.model, config.endpoint, config.disable_thinking, str(config.max_call_cny)]
    return hashlib.sha256(encode(values).encode()).hexdigest()


def rag_store(config, *, query_cache=None):
    from .rag import RagStore

    return RagStore(config.rag_root or state_dir() / "rag", query_cache=query_cache)


def fixture_matches(contract):
    try:
        response = httpx.get(contract.origin + "/healthz", timeout=2, trust_env=False)
    except httpx.HTTPError:
        return False
    return response.status_code == 200 and response.headers.get("X-Fixture-Version") == contract.site


def capture_effects(jobs, folder, run_id, *, phase, write_step=None):
    intents = [row for row in jobs.intents(run_id) if row["action"] in ("submit", "pair")]
    if not intents:
        return None
    facts = read_facts(run_id, with_forms=True)
    data = {**facts, "phase": phase, "observed_at": datetime.now(UTC).isoformat(),
            "write_steps": [row["step_no"] for row in intents],
            "unrecorded_steps": [row["step_no"] for row in intents if row["step_status"] is None]}
    if facts["status"] == "ok":
        original = {row["item_no"]: row for row in seed_rows()}
        actual = {row["item_no"]: row for row in facts["rows"]}
        data.update(added=[row for no, row in actual.items() if no not in original],
                    removed=[no for no in original if no not in actual],
                    changed=[row for no, row in actual.items() if no in original and any(
                        row[k] != original[no][k] for k in FIELDS)])
    if write_step is not None:
        data["recovery"] = {"write_step": write_step, "decision": "stop", "followup_steps": []}
    save_json(folder / "write-observation.json", data)
    return data


def mark_stopped(records, jobs, guard, run_id, folder, state, reason, summary):
    guard.check()
    if folder.is_dir() and not folder.is_symlink():
        try:
            for name in ("result.json", "manifest.json"):
                if (folder / name).is_file():
                    (folder / name).replace(folder / f"unpublished-{name}")
            execution = load_json(folder / "execution.json")
            if isinstance(execution, dict):
                steps = records.details(run_id)["steps"]
                save_json(folder / "steps.json", steps)
                save_json(folder / "execution.json", {**execution, "state": state, "step_count": len(steps)})
            # An orphan may have committed one more action after the last evidence file was saved.
            if not (folder / "write-observation.json").exists() or reason == "worker_lost":
                capture_effects(jobs, folder, run_id, phase=reason)
        except OSError as error:
            LOG.warning("Unable to prepare partial files for %s: %s", run_id, type(error).__name__)
            folder = None
            summary += "部分证据文件无法保存，可查询数据库中的执行记录。"
    else:
        folder = None
    records.stop(run_id, state, reason, summary, folder, check_owner=guard.check,
                 cancel_on_request=reason != "worker_lost")


class TaskExecution:
    def __init__(self, jobs, guard, contract, folder):
        self.jobs = jobs
        self.guard = guard
        self.contract = contract
        self.folder = folder

    def checkpoint(self):
        self.guard.check()
        state = run_row(self.guard.connection, self.contract.run_id)["state"]
        if state == "cancel_requested":
            raise RunCancelled()
        if state != "running":
            raise WorkerLost("运行已离开执行阶段")

    def before_action(self, step):
        self.jobs.authorize_action(self.guard, self.contract.run_id, step)

    def capture_effects(self):
        if not (self.folder / "write-observation.json").exists():
            capture_effects(self.jobs, self.folder, self.contract.run_id, phase="after_actions")

    def continue_readonly(self, browser, page, actions, step, agent):
        if (self.contract.case_id != "DEV-01" or step["action"] != "submit"
            or step.get("reason") != "matching_response_missing"):
            return
        self.checkpoint()
        facts = capture_effects(self.jobs, self.folder, self.contract.run_id,
                                phase="response_lost", write_step=step["step_id"])
        requests = step.get("requests", [])
        expected = {"title": self.contract.title, **FILTERS}
        committed = (facts["status"] == "ok" and len(facts["added"]) == 1 and not facts["removed"]
                     and not facts["changed"] and len(requests) == 1 and requests[0].get("form_ref")
                     and requests[0].get("fields") == expected
                     and facts["added"][0]["form_ref"] == requests[0]["form_ref"]
                     and {key: facts["added"][0][key] for key in FIELDS} == expected)
        decision = facts["recovery"]
        if not committed:
            decision["reason"] = "unconfirmed"
        elif (not browser.is_connected() or page.is_closed() or not fixture_matches(self.contract)
              or (agent and agent.knowledge and not agent.knowledge.allowed())):
            decision["reason"] = "context_unavailable"
        else:
            decision.update(decision="read_only", reason="same_form_committed")
        path = self.folder / "write-observation.json"
        save_json(path, facts)
        if decision["decision"] != "read_only":
            return
        for action, target in (("open", "/"), ("refresh", "")):
            self.checkpoint()
            if agent:
                if (agent.actions >= agent.limits.actions or monotonic() >= agent.deadline
                    or (agent.knowledge and not agent.knowledge.allowed())):
                    return
                agent.actions += 1
            observation = actions.act(action, target, deadline=agent.deadline if agent else None)
            observation["source"] = "read_only_recovery"
            decision["followup_steps"].append({"step_id": observation["step_id"], "status": observation["status"]})
            if agent:
                agent.save()
            yield observation
            save_json(path, facts)
            if observation["status"] != "ok":
                return


def build_agent(config, job, checkpoint, resources):
    if job["executor"] == "script":
        return None
    from .agent import AgentLimits, AgentRun
    from .model import ChatModel, ModelConfig
    from .rag_integration import KnowledgeRun

    model = ModelConfig.from_environment()
    if job["model_binding"] != model_binding(model):
        raise RecordError("模型配置与已登记任务不一致")
    knowledge = None
    if job["rag"] != "off":
        session = None
        if job["rag"] == "on":
            from .retrieval_cache import RedisQueryCache

            cache = RedisQueryCache(config.redis_port) if config.cache else None
            if cache:
                resources.callback(cache.close)
            session = resources.enter_context(rag_store(config, query_cache=cache).session(job["rag_snapshot"]))
        knowledge = KnowledgeRun(session, job["reference_question"])
    return AgentRun(ChatModel(model), AgentLimits(**job["limits"]), knowledge=knowledge, checkpoint=checkpoint)


def execute_task(config, run_id):
    from playwright.sync_api import sync_playwright

    from .case_runner import BrowserInterrupted, run_registered_case

    try:
        task_id(run_id)
    except TaskNotFound:
        return
    with record_store() as records:
        jobs = TaskJobs(records, config.redis_port)
        with jobs.ownership(run_id) as guard:
            claimed = jobs.claim(run_id) if guard else None
            if not claimed:
                return
            run, job = claimed
            folder = Path(run["directory"])
            try:
                folder.mkdir(parents=True, exist_ok=False)
                contract = Contract(run["case_id"], run_id, run["fixture_port"],
                                    run["case_version"], run["dataset"], run["site"])
                execution = TaskExecution(jobs, guard, contract, folder)
                execution.checkpoint()
                if run["checker_version"] != CHECKER_VERSION or not fixture_matches(contract):
                    raise RecordError("已登记的网站或验收版本不可用")
                with ExitStack() as resources:
                    agent = build_agent(config, job["settings"], execution.checkpoint, resources)
                    playwright = resources.enter_context(sync_playwright())
                    browser = playwright.chromium.launch(headless=True)
                    resources.callback(browser.close)
                    execution.checkpoint()
                    run_registered_case(records, folder, browser, contract, "full", config.observations,
                                        10_000, fault=run["variant"] == "fault", agent=agent, managed=execution)
            except WorkerLost:
                return  # The dispatcher will reconcile the orphan after ownership is released.
            except RunCancelled:
                mark_stopped(records, jobs, guard, run_id, folder, "cancelled", "cancelled",
                             "已按请求停止。已发生的网站变更不会自动撤销。")
            except BrowserInterrupted:
                mark_stopped(records, jobs, guard, run_id, folder, "interrupted", "environment_error",
                             "浏览器中断，已保留现场记录。可以使用新编号重跑。")
            except Exception as error:  # noqa: BLE001 - preserve the durable state even on unexpected executor errors
                LOG.warning("Task %s stopped: %s", run_id, type(error).__name__)
                if records.get(run_id)["state"] not in TERMINAL:
                    reason = "missing_evidence" if isinstance(error, EvidenceError) else "environment_error"
                    mark_stopped(records, jobs, guard, run_id, folder, "failed", reason,
                                 "任务执行失败。已保留完成的步骤与可核对的证据。")
            if folder.is_dir() and not folder.is_symlink():
                build_report(records, run_id)


def reconcile_orphans(jobs):
    records = jobs.records
    for run_id in jobs.active_ids():
        with jobs.ownership(run_id) as guard:
            if not guard:
                continue
            run = records.get(run_id)
            if run["state"] not in ACTIVE:
                continue
            folder = Path(run["directory"])
            mark_stopped(records, jobs, guard, run_id, folder, "interrupted", "worker_lost",
                         "执行进程已失联。已保留记录并只读核对可能发生的变更，可用新编号重跑。")
            if folder.is_dir() and not folder.is_symlink():
                build_report(records, run_id)
