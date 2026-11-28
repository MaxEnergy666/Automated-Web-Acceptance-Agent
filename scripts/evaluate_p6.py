"""Validate, freeze and execute the local P6 experiment. Run from the repository in WSL."""

import argparse
import fcntl
import hashlib
import platform
import random
import subprocess
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from time import monotonic
from uuid import uuid4

import httpx
from playwright.sync_api import sync_playwright

from acceptance_fixture.agent import AgentLimits, AgentRun
from acceptance_fixture.case_files import check_archive, load_json, save_json
from acceptance_fixture.case_runner import run_case
from acceptance_fixture.checker import Insufficient, evaluation_trigger
from acceptance_fixture.config import state_dir
from acceptance_fixture.contracts import SITE_VERSION, Contract
from acceptance_fixture.eval_cases import CASE_VERSION, CASES, FAULTS, SEEDS
from acceptance_fixture.model import (
    ChatModel,
    ModelConfig,
    ModelFailure,
    official_deepseek,
)
from acceptance_fixture.rag import RagStore
from acceptance_fixture.rag_integration import KnowledgeRun

BUDGET = Decimal(5)
SNAPSHOT = "rag-6c64b5bfd632a580126cea15"
ORDER_SEED = 20261127
GROUPS = ("A", "B", "C")
ROTATIONS = ("ABC", "BCA", "CAB")
GATES = {"completion": {"A": 22, "B": 18, "C": 18}, "valid_archives": 22,
         "false_pass": 0, "false_fail": 0}
ROOT = Path(__file__).resolve().parents[1]


def utc_now():
    return datetime.now(UTC).isoformat()


def versions():
    sources = [ROOT / name for name in ("uv.lock", "pyproject.toml", "scripts/evaluate_p6.py", "scripts/run-p6.sh")]
    for relative in ("src/acceptance_fixture", "infra/mysql", "rag_corpus"):
        sources.extend(path for path in (ROOT / relative).rglob("*")
                       if path.suffix in (".py", ".html", ".sql", ".sh", ".json", ".md"))
    return {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(sources)}


def plan_slots():
    schedule = []
    for repeat in (1, 2):
        cases = sorted(key for key in CASES if key.startswith("FIN-"))
        random.Random(ORDER_SEED + repeat).shuffle(cases)
        for case in cases:
            rotation = ROTATIONS[(int(case[-2:]) - 1) % len(ROTATIONS)]
            for group in rotation if repeat == 1 else rotation[::-1]:
                schedule.append({"slot": len(schedule) + 1, "run_id": str(uuid4()), "group": group,
                                 "repeat": repeat, "case_id": case, "expected": expected(case)})
    return schedule


def expected(case):
    return "FAIL" if case in FAULTS else "PASS"


class BatchBudget:
    """Reserve the full worst-case cost before dispatch; retain it when usage is unknown."""

    def __init__(self, path):
        self.path = path
        self.calls = read_required(path) if path.exists() else []
        self.debit = sum((Decimal(call["debit_cny"]) for call in self.calls), Decimal(0))

    def reserve(self, run_id, ceiling):
        if self.debit + ceiling > BUDGET:
            raise ModelFailure("model_cost_limit")
        receipt = {"run_id": run_id, "debit_cny": str(ceiling), "state": "reserved"}
        self.calls.append(receipt)
        self.debit += ceiling
        save_json(self.path, self.calls)
        return receipt

    def settle(self, receipt, usage, estimate):
        if estimate is None:
            return
        self.debit += estimate - Decimal(receipt["debit_cny"])
        receipt.update(state="usage_reported", debit_cny=str(estimate), usage=usage)
        save_json(self.path, self.calls)


class MeteredModel:
    def __init__(self, config, budget, run_id):
        self.config = config
        self.transport = ChatModel(config)
        self.budget = budget
        self.run_id = run_id

    async def complete(self, messages, tools, seconds):
        receipt = self.budget.reserve(self.run_id, self.config.peak_cost_ceiling)
        reply = await self.transport.complete(messages, tools, seconds)
        self.budget.settle(receipt, reply.usage, self.config.peak_cost(reply.usage))
        return reply


def read_required(path):
    data = load_json(path)
    if data is None:
        raise ValueError(f"Required experiment record is missing or unreadable: {path}")
    return data


def model_config():
    config = ModelConfig.from_environment()
    if (config.model != "deepseek-flash" or not official_deepseek(config.endpoint) or config.max_call_cny is None
        or config.max_call_cny > BUDGET or config.peak_cost_ceiling > config.max_call_cny):
        raise ValueError("Use the configured official DeepSeek Flash account with the local 5 CNY request cap")
    return config


def make_knowledge(group, profile, embedder):
    if group == "A":
        return None
    session = RagStore(state_dir() / "rag", embedder=embedder).session(SNAPSHOT) if group == "C" else None
    return KnowledgeRun(session, profile.question)


def profile_snapshot():
    store = RagStore(state_dir() / "rag")
    session = store.session(SNAPSHOT)
    manifest = read_required(store.snapshots / SNAPSHOT / "snapshot.json")
    documents = manifest["documents"]
    corpus_text = "\n".join(chunk["text"] for chunk in manifest["chunks"])
    private_terms = [seed[1] for group in SEEDS.values() for seed in group]
    private_terms.extend({profile.fixed_title for profile in CASES.values() if profile.fixed_title})
    if any(term in corpus_text for term in private_terms):
        raise ValueError("An evaluation title appears in the approved corpus")
    return store.embedder, {"id": session.snapshot_id, "document_count": len(documents),
                            "case_title_matches": 0, "index_version": manifest["index_version"],
                            "embedding_model": manifest["embedding_model"],
                            "snapshot_sha256": hashlib.sha256((store.snapshots / SNAPSHOT / "snapshot.json").read_bytes()).hexdigest()}


def run_slot(browser, args, slot, jobs, budget, config=None, embedder=None, *, exercise="full"):
    run_id = slot["run_id"]
    job = CASES[slot["case_id"]]
    group = slot["group"]
    started = monotonic()
    knowledge = make_knowledge(group, job, embedder)
    agent = AgentRun(MeteredModel(config, budget, run_id), AgentLimits(), knowledge=knowledge) if knowledge else None
    _, archived = run_case(browser, args.port, slot["case_id"], output=jobs, agent=agent, run_id=run_id, exercise=exercise)
    evidence = inspect_archive(jobs / run_id)
    if evidence["verdict"] != archived["verdict"] or not evidence["evidence_complete"]:
        raise RuntimeError("Archived experiment output does not match the returned verdict")
    return {**slot, "state": "completed", "elapsed_ms": round((monotonic() - started) * 1000), **evidence}


def inspect_archive(folder):
    result = check_archive(folder)
    saved = load_json(folder / "result.json")
    steps = load_json(folder / "steps.json") or []
    complete = result == saved and (folder / "report.html").is_file()
    trigger = False
    if complete:
        try:
            contract = Contract(**read_required(folder / "contract.json"))
            evaluation_trigger(contract, steps)
            trigger = True
        except (Insufficient, KeyError, TypeError, ValueError):
            pass
    agent = load_json(folder / "agent.json") or {}
    lookups = (load_json(folder / "retrieval.json") or {}).get("calls", [])
    failures = [{"key": check["key"], "status": check["status"], "reason": check["reason"]}
                for check in result["checks"] if check["status"] in ("FAIL", "INCONCLUSIVE")]
    return {"run_id": folder.name, "verdict": result["verdict"], "reason": result["reason"],
            "evidence_complete": complete, "triggered": trigger, "steps": len(steps),
            "actions_failed": sum(step["status"] != "ok" for step in steps),
            "read_retries": sum("retry_of" in step for step in steps),
            "write_attempts": sum(step["action"] in ("submit", "pair") for step in steps),
            "agent_stop": agent.get("stop"), "model": agent.get("model"),
            "actual_models": sorted({call["model"] for call in agent.get("calls", []) if call["model"]}),
            "model_calls": agent.get("call_count", 0), "reported_usage": agent.get("reported_usage"),
            "model_errors": dict(Counter(call["error"] for call in agent.get("calls", []) if call["error"])),
            "estimated_peak_cny": agent.get("cost", {}).get("estimated_total_peak_cny"),
            "lookup_status": dict(Counter(call["status"] for call in lookups)),
            "lookup_ms": sum(call["elapsed_ms"] for call in lookups),
            "lookup_memory_hits": sum(bool(call.get("cache_hit")) for call in lookups),
            "citations": sorted({ref for call in lookups for ref in call.get("delivered_citations", [])}),
            "failed_checks": failures}


def validate(args):
    output = args.root / "validation.json"
    if output.exists():
        raise ValueError("Validation output already exists; use a new batch for any amended experiment")
    evidence = []
    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        for case_id in (key for key in CASES if key.startswith("VAL-")):
            for exercise in ("full", "partial"):
                wanted = expected(case_id) if exercise == "full" else "INCONCLUSIVE"
                slot = {"run_id": str(uuid4()), "case_id": case_id, "group": "A", "expected": wanted}
                record = run_slot(browser, args, slot, args.root / "validation", None, exercise=exercise)
                evidence.append({**record, "exercise": exercise})
                print(case_id, exercise, record["verdict"], flush=True)
        # Both tool menus have the same actions, and use a case outside the final set.
        embedder, _ = profile_snapshot()
        config = model_config()
        for group in ("B", "C"):
            slot = {"run_id": str(uuid4()), "case_id": "VAL-01", "group": group, "expected": "PASS"}
            result = run_slot(browser, args, slot, args.root / "validation", BatchBudget(args.root / "validation-cost.json"),
                              config, embedder)
            evidence.append({**result, "exercise": "signal_check"})
            print(group, "validation", result["verdict"], result["agent_stop"], flush=True)
        browser.close()
    save_json(output, {"versions": versions(), "samples": evidence})


def freeze(args):
    target = args.root / "protocol.json"
    if target.exists():
        raise ValueError("This protocol is already frozen")
    validation = read_required(args.root / "validation.json")
    samples = validation["samples"]
    if (validation["versions"] != versions() or len(samples) != 14 or any(
        x["verdict"] != x["expected"] or not x["evidence_complete"] for x in samples if x["group"] == "A"
    ) or any(not x["actual_models"] or x["reason"] == "environment_error" for x in samples if x["group"] != "A")):
        raise ValueError("Validate the current implementation before freezing the final experiment")
    _, snapshot = profile_snapshot()
    config = model_config()
    schedule = plan_slots()
    if len(schedule) != 72 or len({item["run_id"] for item in schedule}) != 72:
        raise ValueError("Invalid final allocation")
    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        browser_version = browser.version
        browser.close()
    payload = {"frozen_at_utc": utc_now(), "base_commit": subprocess.check_output(
        ["git", "rev-parse", "HEAD"], text=True).strip(), "versions": versions(),
        "contract": CASE_VERSION, "site": SITE_VERSION, "checker": CASE_VERSION,
        "port": args.port, "python": platform.python_version(), "chromium": browser_version,
        "model": config.model, "published_model_revision": "DeepSeek-V4.1-Flash-1017",
        "price_reference": "https://api-docs.deepseek.com/zh-cn/quick_start/pricing/",
        "budget_cny": str(BUDGET), "max_call_cny": str(config.max_call_cny),
        "per_request_reserve_cny": str(config.peak_cost_ceiling), "agent_limits": vars(AgentLimits()),
        "snapshot": snapshot, "dataset_counts": {"development": 12, "validation": 6, "final": 12},
        "repeats_per_case_group": 2, "ordering_seed": ORDER_SEED, "shared_cache": "off",
        "gates": GATES, "schedule": schedule}
    save_json(target, payload)
    print(f"Frozen {len(schedule)} slots at {target}", flush=True)


def execute(args):
    protocol = read_required(args.root / "protocol.json")
    config = model_config()
    embedder, snapshot = profile_snapshot()
    if (protocol["versions"] != versions() or protocol["snapshot"] != snapshot or protocol["port"] != args.port
        or protocol["model"] != config.model or protocol["max_call_cny"] != str(config.max_call_cny)
        or protocol["python"] != platform.python_version()):
        raise ValueError("The runtime differs from the frozen experiment")
    attempts = args.root / "attempts"
    attempts.mkdir(exist_ok=True)
    prior = args.root / "validation-cost.json"
    journal = args.root / "cost.json"
    if not journal.exists():
        save_json(journal, read_required(prior))
    budget = BatchBudget(journal)
    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        if browser.version != protocol["chromium"]:
            raise ValueError("Chromium differs from the frozen experiment")
        try:
            for slot in protocol["schedule"]:
                journal_path = attempts / f"{slot['slot']:03}.json"
                if journal_path.exists():
                    continue
                started = monotonic()
                begun = {**slot, "state": "started", "started_at_utc": utc_now()}
                save_json(journal_path, begun)
                try:
                    report = run_slot(browser, args, slot, args.root / "runs", budget, config, embedder)
                except Exception as error:  # noqa: BLE001 - preserve failures without replaying their side effects
                    report = {"state": "execution_error", "error_type": type(error).__name__, "verdict": "NOT_EVALUATED",
                              "reason": "environment_error", "elapsed_ms": round((monotonic() - started) * 1000)}
                record = {**begun, **report, "ended_at_utc": utc_now()}
                save_json(journal_path, record)
                print(slot["slot"], slot["case_id"], slot["group"], record["verdict"], record.get("reason"), flush=True)
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("validate", "freeze", "run"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8078)
    args = parser.parse_args()
    args.root.mkdir(parents=True, exist_ok=True)
    with (args.root / ".lock").open("a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        health = httpx.get(f"http://127.0.0.1:{args.port}/healthz", timeout=5, trust_env=False)
        if health.status_code != 200 or health.headers.get("X-Fixture-Version") != SITE_VERSION:
            parser.error("The local fixture is unavailable or has the wrong release")
        {"validate": validate, "freeze": freeze, "run": execute}[args.stage](args)


if __name__ == "__main__":
    main()
