"""Exercise the HTTP entry point, actual Redis and MySQL, and the local practice site."""

import base64
import json
import os
import re
import signal
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from shutil import copytree
from statistics import median
from threading import Event, Lock
from time import monotonic, sleep
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from test_p3_agent import CREATE, TEST_KEY, TEST_MODEL, model_server, program

from acceptance_fixture import task_worker
from acceptance_fixture.browser import BrowserActions
from acceptance_fixture.case_files import check_archive, load_json, save_json
from acceptance_fixture.comparison import P6_ARCHIVE
from acceptance_fixture.contracts import FAMILIES, SITE_VERSION, Contract
from acceptance_fixture.readback import snapshot
from acceptance_fixture.records import TERMINAL, Records, record_store
from acceptance_fixture.task_api import create_task_app
from acceptance_fixture.task_queue import TASK, TaskSettings, celery_app
from acceptance_fixture.task_store import TaskJobs

pytestmark = pytest.mark.skipif(os.getenv("P5_E2E") != "1", reason="Run verify-p23.sh --with-tasks")
CLI = (sys.executable, "-m", "acceptance_fixture.cli")
QUEUE = "acceptance-p5:acceptance-p5"


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=25).strip()


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def wait_until(read, condition=bool, *, seconds=25):
    last = None
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        try:
            last = read()
            if condition(last):
                return last
        except (httpx.TransportError, RedisError, FileNotFoundError):
            pass
        sleep(0.1)
    pytest.fail(f"Condition was not met within {seconds}s. Last observation: {last!r}")


@contextmanager
def process(log, args, env):
    with log.open("wb") as output:
        child = subprocess.Popen(args, stdout=output, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        try:
            yield child
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait(timeout=5)


class LocalModel:
    def __init__(self):
        self.lock = Lock()
        self.reached = Event()
        self.release = Event()
        self.configure()

    def configure(self, commands=CREATE, *, pause=0):
        with self.lock:
            self.calls = {}
            self.respond_with = program(commands)
            self.pause = pause
            self.reached.clear()
            self.release.clear()

    def respond(self, body, _):
        marker = re.search(r"验收样例-[0-9a-f-]{36}", body["messages"][1]["content"])[0]
        with self.lock:
            number = self.calls.get(marker, 0) + 1
            self.calls[marker] = number
        if number == self.pause:
            self.reached.set()
            if not self.release.wait(24):
                return 503, {}
        return self.respond_with(body, number)


@dataclass
class Suite:
    root: Path
    settings: TaskSettings
    model: LocalModel
    env: dict
    container: str
    client: httpx.Client
    redis: Redis
    ledger: dict

    def submit(self, **body):
        response = self.client.post("/tasks", json={"case_id": "DEV-01", **body})
        assert response.status_code == 202, response.text
        task = response.json()
        assert response.headers["Location"] == "/tasks/" + task["run_id"]
        return task["run_id"]

    def status(self, run_id):
        response = self.client.get(f"/tasks/{run_id}")
        response.raise_for_status()
        return response.json()

    def terminal(self, run_id, *, seconds=25):
        return wait_until(lambda: self.status(run_id), lambda task: task["state"] in TERMINAL, seconds=seconds)

    def progress(self, run_id):
        return self.client.get(f"/tasks/{run_id}/progress").raise_for_status().json()

    def evidence(self, run_id):
        return self.client.get(f"/tasks/{run_id}/evidence").raise_for_status().json()

    def folder(self, run_id):
        return self.settings.root / run_id

    def cancel(self, run_id, code):
        response = self.client.post(f"/tasks/{run_id}/cancel")
        assert response.status_code == code, response.text
        return response.json()

    def rerun(self, run_id):
        response = self.client.post(f"/tasks/{run_id}/rerun")
        assert response.status_code == 202, response.text
        task = response.json()
        assert task["rerun_of"] == run_id and task["run_id"] != run_id
        return task["run_id"]

    def send_duplicate(self, run_id):
        with celery_app(self.settings) as queue:
            queue.send_task(TASK, args=[run_id], retry=False)

    def execute_with_test_hook(self, run_id):
        with ThreadPoolExecutor(max_workers=1) as worker:
            worker.submit(task_worker.execute_task, self.settings, run_id).result(timeout=30)

    def worker(self, label, *, prefix=CLI, cache=True):
        command = [*prefix, "task-worker", "--redis-port", str(self.settings.redis_port),
                   "--observations", str(self.settings.observations), "--rag-root", str(self.settings.rag_root)]
        if not cache:
            command.append("--no-query-cache")
        return process(self.root / f"{label}.log", command, self.env)

    def redis_stop(self):
        docker("stop", "--time", "1", self.container)

    def redis_start(self):
        docker("start", self.container)
        wait_until(self.redis.ping)


@pytest.fixture(scope="module")
def suite(fixture_url):
    root = Path(os.environ["P5_EVIDENCE_DIR"]).resolve()
    root.mkdir(parents=True, exist_ok=True)
    configured = json.loads(docker("compose", "--profile", "tasks", "config", "--format", "json"))
    image = configured["services"]["redis"]["image"]
    port = free_port()
    container = docker("run", "--detach", "--name", f"website-acceptance-p5-test-{uuid4().hex[:12]}",
                       "--publish", f"127.0.0.1:{port}:6379", image, "redis-server", "--save", "", "--appendonly", "no")
    ledger = {}
    try:
        settings = TaskSettings(redis_port=port, fixture_port=urlsplit(fixture_url).port, root=root / "jobs",
                                observations=Path(os.environ["P5_OBSERVATIONS"]), rag_root=root / "rag")
        api_port = free_port()
        model = LocalModel()
        with model_server(model.respond) as (endpoint, _):
            env = {**os.environ, "ACCEPTANCE_MODEL_BASE_URL": endpoint, "ACCEPTANCE_MODEL_ID": TEST_MODEL,
                   "ACCEPTANCE_MODEL_API_KEY": TEST_KEY}
            with (Redis(host="127.0.0.1", port=port, socket_timeout=1) as redis,
                  httpx.Client(base_url=f"http://127.0.0.1:{api_port}", timeout=6, trust_env=False) as client):
                wait_until(redis.ping)
                args = (*CLI, "serve-tasks", "--port", str(api_port), "--redis-port", str(port),
                        "--fixture-port", str(settings.fixture_port), "--root", str(settings.root),
                        "--rag-root", str(settings.rag_root))
                with process(root / "api.log", args, env):
                    wait_until(lambda: client.get("/healthz"), lambda response: response.status_code == 200)
                    yield Suite(root, settings, model, env, container, client, redis, ledger)
    finally:
        save_json(root / "verification.json", ledger)
        docker("rm", "--force", container)


def test_queue_recovers_before_and_after_delivery_and_runs_only_once(suite, browser):
    invalid = suite.client.post("/tasks", json={"case_id": "DEV-01", "base_url": "http://127.0.0.1"})
    assert invalid.status_code == 422
    assert suite.client.get("/tasks/not-a-task").status_code == 404
    suite.redis_stop()
    try:
        output = subprocess.check_output([*CLI, "task", "--port", str(suite.client.base_url.port),
                                          "submit", "DEV-01"], text=True, timeout=15)
        run_id = json.loads(output)["run_id"]
        deferred = wait_until(lambda: suite.status(run_id), lambda t: t["delivery"]["last_error"] is not None)
        assert deferred["state"] == "queued" and deferred["delivery"]["last_error"] == "broker_unavailable"
        assert suite.evidence(run_id)["steps"] == []
    finally:
        suite.redis_start()
    queued_message = wait_until(lambda: suite.redis.lindex(QUEUE, 0))
    envelope = json.loads(queued_message)
    args, kwargs, _ = json.loads(base64.b64decode(envelope["body"]))
    assert args == [run_id] and kwargs == {}
    sent = wait_until(lambda: suite.status(run_id), lambda task: task["delivery"]["last_sent_at"])
    assert sent["delivery"]["last_error"] is None

    # Redis acknowledged the publish but lost its volatile queue before any worker was started.
    suite.redis_stop()
    suite.redis_start()
    assert suite.redis.llen(QUEUE) == 0
    with suite.worker("queue-worker"):
        completed = suite.terminal(run_id, seconds=50)
        assert completed["state"] == "finished" and completed["verdict"] == "PASS"
        assert completed["delivery"]["attempts"] > sent["delivery"]["attempts"]
        for _ in range(2):
            suite.send_duplicate(run_id)
        wait_until(lambda: suite.redis.llen(QUEUE), lambda size: size == 0)
    evidence = suite.evidence(run_id)
    writes = [step for step in evidence["steps"] if step["action"] == "submit"]
    assert len(writes) == len(writes[0]["requests"]) == 1 and len(snapshot(run_id)) == 9
    assert suite.cancel(run_id, 200)["cancellation"] == "already_ended"
    assert suite.status(run_id)["verdict"] == "PASS"
    wait_until(lambda: (suite.folder(run_id) / "report.html").is_file())
    page = browser.new_page()
    try:
        page.goto(str(suite.client.base_url.join(completed["links"]["report"])))
        assert page.locator("#display").inner_text() == "通过"
        assert page.get_by_role("heading", name="网站改动核对").is_visible()
        with page.expect_navigation() as followed:
            page.get_by_role("link", name="查看写入核对记录").click()
        assert followed.value.json()["added"][0]["title"] == "验收样例-" + run_id
    finally:
        page.close()
    suite.ledger["delivery"] = {"deferred": deferred, "before_queue_loss": sent, "finished": completed,
                                "payload": args, "duplicates_sent": 2, "actual_writes": 1}


def test_queued_cancel_is_terminal_and_never_claimed(suite):
    run_id = suite.submit()
    assert suite.client.post(f"/tasks/{run_id}/rerun").status_code == 409
    stopped = suite.cancel(run_id, 200)
    assert stopped["state"] == "cancelled" and stopped["verdict"] == "NOT_EVALUATED"
    suite.send_duplicate(run_id)
    with suite.worker("queued-cancel-worker"):
        next_id = suite.submit(case_id="DEV-03")
        assert suite.terminal(next_id)["verdict"] == "PASS"
    assert suite.status(run_id)["started_at"] is None and snapshot(run_id) == []
    assert suite.evidence(run_id)["intents"] == []
    suite.ledger["queued_cancel"] = stopped


@pytest.mark.parametrize("after_save", [False, True], ids=["before-write", "after-write"])
def test_cooperative_cancel_keeps_browser_and_side_effects(suite, browser, after_save):
    suite.model.configure(pause=4 if after_save else 3)
    run_id = suite.submit(executor="agent")
    with suite.worker(f"cancel-worker-{after_save}"):
        try:
            assert suite.model.reached.wait(15), suite.status(run_id)
            assert suite.status(run_id)["state"] == "running" and len(snapshot(run_id)) == (9 if after_save else 8)
            # A second connection cannot acquire this actively held run even if it receives a duplicate.
            with record_store() as records, TaskJobs(records, suite.settings.redis_port).ownership(run_id) as guard:
                assert guard is None
            suite.send_duplicate(run_id)
            assert suite.cancel(run_id, 202)["state"] == "cancel_requested"
        finally:
            suite.model.release.set()
        stopped = suite.terminal(run_id)
    assert stopped["state"] == "cancelled" and stopped["verdict"] == "NOT_EVALUATED"
    evidence = suite.evidence(run_id)
    assert len([intent for intent in evidence["intents"] if intent["action"] == "submit"]) == int(after_save)
    assert len(snapshot(run_id)) == (9 if after_save else 8)
    folder = suite.folder(run_id)
    facts = load_json(folder / "write-observation.json")
    if after_save:
        assert facts["added"][0]["title"] == "验收样例-" + run_id
        page = browser.new_page()
        try:
            page.goto(str(suite.client.base_url.join(stopped["links"]["report"])))
            assert page.locator("#display").inner_text() == "已取消"
            assert "已新增 1 条" in page.get_by_text("只读查询时已新增", exact=False).inner_text()
            page.screenshot(path=suite.root / "cancelled-with-save.png", full_page=True)
        finally:
            page.close()
    else:
        assert facts is None
    suite.ledger[f"cancel_after_save_{after_save}"] = {"status": stopped, "intents": len(evidence["intents"]),
                                                        "saved_rows": int(after_save)}


def test_cancel_winning_during_verification_keeps_individual_checks(suite, monkeypatch, browser):
    original = Records.finish
    run_id = suite.submit()

    def after_result(records, folder, result, **kwargs):
        assert result["verdict"] == "PASS"
        assert suite.status(run_id)["state"] == "verifying"
        assert suite.cancel(run_id, 202)["cancellation"] == "requested"
        return original(records, folder, result, **kwargs)

    monkeypatch.setattr(Records, "finish", after_result)
    suite.execute_with_test_hook(run_id)
    stopped = suite.terminal(run_id)
    assert stopped["state"] == "cancelled" and stopped["verdict"] == "INCONCLUSIVE"
    evidence = suite.evidence(run_id)
    assert len(evidence["checks"]) > 4 and all(check["status"] == "PASS" for check in evidence["checks"])
    assert check_archive(suite.folder(run_id))["reason"] == "cancelled"
    if os.getenv("P9_E2E") == "1":
        with workbench_page(browser, suite) as page:
            show_evidence(page, run_id, "已取消")
            checks = page.get_by_role("region", name="逐项对照")
            expect(checks.get_by_text("通过", exact=True)).to_have_count(len(evidence["checks"]))
            page.screenshot(path=workbench_output(suite) / "p93-partial-cancel.png", full_page=True)
    suite.ledger["cancel_during_verification"] = {"status": stopped, "checks_retained": len(evidence["checks"])}


def test_worker_death_after_site_commit_before_step_log_and_new_run(suite):
    boundary = suite.root / "worker-committed-before-step.txt"
    # Stop only the subprocess started for this test, after a real POST and before step publication.
    code = f"""
from pathlib import Path
from time import sleep
from acceptance_fixture.browser import BrowserActions
from acceptance_fixture.cli import main
submit = BrowserActions._submit
def pause(self, button, step, **kwargs):
    submit(self, button, step, **kwargs)
    Path({str(boundary)!r}).write_text(step['run_id'])
    sleep(60)
BrowserActions._submit = pause
main()
"""
    with suite.worker("interrupted-worker", prefix=(sys.executable, "-c", code)) as worker:
        run_id = suite.submit()
        wait_until(boundary.read_text, lambda value: value == run_id)
        assert suite.status(run_id)["state"] == "running"
        assert len(snapshot(run_id)) == 9
        steps_in_flight = [i for i in suite.evidence(run_id)["intents"] if i["step_status"] is None]
        assert len(steps_in_flight) == 1 and steps_in_flight[0]["action"] == "submit"
        os.killpg(worker.pid, signal.SIGKILL)
        worker.wait(timeout=5)
    interrupted = suite.terminal(run_id)
    assert interrupted["state"] == "interrupted" and interrupted["reason"] == "worker_lost"
    assert interrupted["verdict"] == "NOT_EVALUATED"
    folder = suite.folder(run_id)
    facts = load_json(folder / "write-observation.json")
    assert len(facts["added"]) == 1 and facts["unrecorded_steps"] == [steps_in_flight[0]["step_no"]]
    files = {name: (folder / name).read_bytes() for name in ("write-observation.json", "steps.json", "execution.json")}
    assert all(step["action"] != "submit" for step in suite.evidence(run_id)["steps"])
    suite.send_duplicate(run_id)
    new_id = suite.rerun(run_id)
    with suite.worker("rerun-worker"):
        rerun = suite.terminal(new_id)
        assert rerun["state"] == "finished" and rerun["verdict"] == "PASS" and rerun["rerun_of"] == run_id
    assert suite.status(run_id)["state"] == "interrupted"
    assert len(snapshot(run_id)) == len(snapshot(new_id)) == 9
    assert {name: (folder / name).read_bytes() for name in files} == files
    assert suite.status(new_id)["case_version"] == interrupted["case_version"]
    suite.ledger["worker_loss"] = {"original": interrupted, "missing_step": facts["unrecorded_steps"],
                                  "original_saved_rows": len(facts["added"]), "rerun": rerun,
                                  "original_files_unchanged": True}


@pytest.mark.parametrize("scenario", ["confirmed", "missing", "read-unavailable", "changed-version"])
def test_lost_post_reply_allows_reads_only_after_matched_commit(suite, monkeypatch, scenario, browser):
    submit = BrowserActions._submit
    status_codes = []

    def lost(self, button, step, **kwargs):
        def drop_reply(route):
            response = route.fetch(max_redirects=0, max_retries=0)
            status_codes.append(response.status)
            response.dispose()
            route.abort()

        endpoint = self._origin + "/items"
        self._step_deadline = min(self._step_deadline, monotonic() + 1.3)
        self._page.route(endpoint, drop_reply)
        try:
            submit(self, button, step, **kwargs)
        finally:
            self._page.unroute(endpoint, drop_reply)

    monkeypatch.setattr(BrowserActions, "_submit", lost)
    if scenario == "read-unavailable":
        def unavailable(run_id, **_):
            return {"run_id": run_id, "status": "unavailable"}

        monkeypatch.setattr(task_worker, "read_facts", unavailable)
    if scenario == "changed-version":
        site_check = task_worker.fixture_matches
        seen = []

        def changed(contract):
            seen.append(contract.site)
            return len(seen) == 1 and site_check(contract)

        monkeypatch.setattr(task_worker, "fixture_matches", changed)

    run_id = suite.submit(variant="fault" if scenario == "missing" else "normal")
    suite.execute_with_test_hook(run_id)
    result = suite.terminal(run_id)
    assert result["verdict"] == "INCONCLUSIVE" and status_codes == [303]
    evidence = suite.evidence(run_id)
    writes = [step for step in evidence["steps"] if step["action"] == "submit"]
    assert len(writes) == 1 and writes[0]["reason"] == "matching_response_missing"
    assert writes[0]["requests"][0]["response_status"] is None
    facts = load_json(suite.folder(run_id) / "write-observation.json")
    recovery = facts["recovery"]
    if scenario == "confirmed":
        assert recovery["decision"] == "read_only" and recovery["reason"] == "same_form_committed"
        assert facts["added"][0]["form_ref"] == writes[0]["requests"][0]["form_ref"]
        assert [step["action"] for step in evidence["steps"][-2:]] == ["open", "refresh"]
        assert all(step["source"] == "read_only_recovery" for step in evidence["steps"][-2:])
        assert all(item["status"] == "ok" for item in recovery["followup_steps"])
    else:
        assert recovery["decision"] == "stop" and recovery["followup_steps"] == []
        assert evidence["steps"][-1] == writes[0]
    assert len(snapshot(run_id)) == (8 if scenario == "missing" else 9)
    assert check_archive(suite.folder(run_id))["verdict"] == "INCONCLUSIVE"
    if os.getenv("P9_E2E") == "1" and scenario == "confirmed":
        with workbench_page(browser, suite) as page:
            overall = show_evidence(page, run_id, "无法判断")
            expect(overall.get_by_text("原因 · 缺少证据")).to_be_visible()
            page.screenshot(path=workbench_output(suite) / "p93-inconclusive.png", full_page=True)
    suite.ledger[f"lost_reply_{scenario}"] = {"status": result, "site_responses": status_codes,
                                             "post_count": len(writes), "recovery": recovery}


def test_disconnected_browser_leaves_no_pass(suite, monkeypatch):
    submit = BrowserActions._submit

    def disconnect(self, button, step, **kwargs):
        submit(self, button, step, **kwargs)
        self._page.context.browser.close()

    monkeypatch.setattr(BrowserActions, "_submit", disconnect)
    run_id = suite.submit()
    suite.execute_with_test_hook(run_id)
    stopped = suite.terminal(run_id)
    assert stopped["state"] == "interrupted" and stopped["verdict"] == "NOT_EVALUATED"
    assert len(snapshot(run_id)) == 9
    assert len(load_json(suite.folder(run_id) / "write-observation.json")["added"]) == 1
    suite.ledger["disconnected_browser"] = stopped


def test_rag_cache_expires_falls_back_and_preserves_task_verdict(suite, browser):
    from acceptance_fixture.rag import RagStore
    from acceptance_fixture.retrieval_cache import PREFIX, RedisQueryCache

    query = "创建事项提交后怎样查找保存的结果？"
    store = RagStore(suite.settings.rag_root)
    original = store.build(Path("rag_corpus"))
    newer_corpus = suite.root / "corpus-updated"
    copytree("rag_corpus", newer_corpus)
    manifest_path = newer_corpus / "manifest.json"
    manifest = load_json(manifest_path)
    for doc in manifest["documents"]:
        if doc["id"] == "create-item":
            doc["version"] = "2"
    save_json(manifest_path, manifest)
    current = store.build(newer_corpus)
    assert current != original

    cache = RedisQueryCache(suite.settings.redis_port)
    try:
        def lookup(sid, *, cached):
            # Separate sessions and process-local caches, same loaded embedding model.
            return RagStore(suite.settings.rag_root, store.embedder, query_cache=cache if cached else None
                            ).session(sid).retrieve(query)

        old = lookup(original, cached=True)
        first_keys = set(cache.client.scan_iter(PREFIX + "*"))
        old_key, = first_keys
        old_value = cache.client.get(old_key)
        assert old["query_cache"] == "miss"
        uncached = [lookup(current, cached=False) for _ in range(6)]
        cold = lookup(current, cached=True)
        warm = [lookup(current, cached=True) for _ in range(6)]
        new_key, = set(cache.client.scan_iter(PREFIX + "*")) - first_keys
        assert 0 < cache.client.ttl(new_key) <= 300
        assert cold["query_cache"] == "miss" and all(row["query_cache"] == "hit" for row in warm)
        assert all(row["selected"] == cold["selected"] for row in [*warm, *uncached])
        assert cold["selected"][0]["citation"].startswith("[create-item@2:")
        assert old["selected"][0]["citation"].startswith("[create-item@1:")
        cache.client.expire(new_key, 1)
        wait_until(lambda: cache.client.get(new_key), lambda value: value is None)
        assert lookup(current, cached=True)["query_cache"] == "miss"

        commands = [("lookup", {"query": query}), *CREATE]
        statuses = {}
        citations = []
        for mode in ("disabled", "hit", "invalid", "unavailable"):
            if mode == "invalid":
                cache.client.set(new_key, old_value, ex=30)
            suite.model.configure(commands, pause=1 if mode == "unavailable" else 0)
            run_id = suite.submit(executor="agent", rag="on", rag_snapshot=current)
            with suite.worker(f"rag-cache-{mode}", cache=mode != "disabled"):
                if mode == "unavailable":
                    try:
                        assert suite.model.reached.wait(15)
                        suite.redis_stop()
                        suite.model.release.set()
                        result = suite.terminal(run_id)
                    finally:
                        suite.model.release.set()
                        suite.redis_start()
                else:
                    result = suite.terminal(run_id)
            assert result["verdict"] == "PASS" and result["rag_snapshot"] == current
            observation = load_json(suite.folder(run_id) / "retrieval.json")["calls"][0]
            assert observation.get("query_cache", "disabled") == mode
            assert len(snapshot(run_id)) == 9 and check_archive(suite.folder(run_id))["verdict"] == "PASS"
            citations.append(observation["delivered_citations"])
            statuses[mode] = {"result": result, "delivered_citations": citations[-1]}
        assert citations[0] and all(found == citations[0] for found in citations[1:])

        # Revocation is checked before reading a cache hit, including linked reruns.
        store.withdraw(current)
        response = suite.client.post(f"/tasks/{statuses['hit']['result']['run_id']}/rerun")
        assert response.status_code == 409
        assert suite.status(statuses["hit"]["result"]["run_id"])["verdict"] == "PASS"
        if os.getenv("P9_E2E") == "1":
            run_id = statuses["hit"]["result"]["run_id"]
            observation = load_json(suite.folder(run_id) / "retrieval.json")["calls"][0]
            cited = [item for item in observation["selected"] if item["citation"] in observation["delivered_citations"]]
            with workbench_page(browser, suite) as page:
                show_evidence(page, run_id, "通过")
                visible = page.get_by_role("region", name="查询与引用")
                expect(visible.locator("blockquote")).to_have_count(len(cited))
                for item in cited:
                    expect(visible.get_by_text(item["text"], exact=True)).to_be_visible()
                    expect(visible.get_by_text(f'{item["source"]} · {item["citation"]}', exact=True)).to_be_visible()
                page.screenshot(path=workbench_output(suite) / "p93-citations.png", full_page=True)
    finally:
        cache.close()

    suite.ledger["rag_cache"] = {"old_snapshot": original, "snapshot": current,
                                 "uncached_lookup_ms": [row["duration_ms"] for row in uncached],
                                 "warm_lookup_ms": [row["duration_ms"] for row in warm],
                                 "median_uncached_ms": median(row["duration_ms"] for row in uncached),
                                 "median_warm_ms": median(row["duration_ms"] for row in warm),
                                 "warm_hits": len(warm), "expired_entry_recomputed": True,
                                 "revoked_rerun_http_status": response.status_code, "tasks": statuses}


def test_history_pages_share_status_and_keep_queue_scope(suite):
    catalog = suite.client.get("/tasks/catalog").raise_for_status().json()
    assert catalog["site"]["id"] == SITE_VERSION
    assert [case["id"] for case in catalog["cases"]] == list(FAMILIES)
    assert suite.client.post("/tasks", json={"case_id": "DEV-99"}).status_code == 422
    assert suite.client.post("/tasks", json={"case_id": "DEV-01"},
                             headers={"Origin": "http://127.0.0.1:9"}).status_code == 403
    assert suite.client.get("/tasks", params={"limit": 101}).status_code == 422

    first = suite.submit(case_id="DEV-03")
    second = suite.submit(variant="fault")
    foreign = str(uuid4())
    standalone = str(uuid4())
    port = suite.settings.fixture_port
    with record_store() as records:
        outside_queue = TaskJobs(records, free_port())
        outside_queue.enqueue(Contract("DEV-01", foreign, port), suite.folder(foreign),
                              {"variant": "normal", "executor": "script", "rag": "off", "rag_snapshot": None})
        records.register(Contract("DEV-01", standalone, port), suite.folder(standalone), "normal", "full")
        with records.engine.begin() as conn:
            conn.execute(text("UPDATE acceptance_runs SET started_at=UTC_TIMESTAMP(6) WHERE run_id IN (:first,:second)"),
                         {"first": first, "second": second})

    newest, older = sorted((first, second), reverse=True)
    page = suite.client.get("/tasks", params={"limit": 1}).raise_for_status().json()
    assert page["items"][0]["run_id"] == page["next_before"] == newest
    assert page["items"][0]["state"] == "queued" and page["items"][0]["verdict"] == "NOT_EVALUATED"
    added = suite.submit(case_id="DEV-06")
    next_page = suite.client.get("/tasks", params={"limit": 1, "before": newest}).raise_for_status().json()
    assert [item["run_id"] for item in next_page["items"]] == [older]
    detail = suite.status(older)
    for key in ("case_title", "created_at", "variant", "state", "verdict", "links"):
        assert next_page["items"][0][key] == detail[key]
    history = suite.client.get("/tasks").raise_for_status().json()["items"]
    assert [item["run_id"] for item in history[:3]] == [added, newest, older]
    for unlisted in (foreign, standalone, "invalid"):
        assert suite.client.get("/tasks", params={"before": unlisted}).status_code == 404
        assert suite.client.get(f"/tasks/{unlisted}/progress").status_code == 404
        assert suite.client.get(f"/tasks/{unlisted}/review").status_code == 404
        assert all(item["run_id"] != unlisted for item in history)

    for run_id in (first, second, added):
        assert suite.cancel(run_id, 200)["state"] == "cancelled"
    suite.ledger["history"] = {"newest_first": [added, newest, older], "same_time_pair": [newest, older],
                               "same_status_as_detail": True, "excluded": [foreign, standalone]}


@contextmanager
def workbench_page(browser, suite):
    context = browser.new_context(base_url=str(suite.client.base_url), viewport={"width": 1440, "height": 900})
    context.set_default_timeout(12_000)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        yield page
        assert not errors, errors
    finally:
        context.close()


def workbench_output(suite):
    output = suite.root / "output" / "playwright"
    output.mkdir(parents=True, exist_ok=True)
    return output


@pytest.fixture
def workbench(suite, browser):
    with workbench_page(browser, suite) as page:
        posts = []
        page.on("request", lambda request: posts.append(urlsplit(request.url).path) if request.method == "POST" else None)
        yield page, posts, workbench_output(suite)


def click_post(page, name, path, *, count=1):
    with page.expect_response(lambda reply: urlsplit(reply.url).path == path and reply.request.method == "POST") as done:
        page.get_by_role("button", name=name, exact=True).click(click_count=count)
    return done.value


def submit_from_workbench(page, *, fault=False):
    page.goto("/")
    page.get_by_label("验收用例").select_option("DEV-01")
    if fault:
        page.get_by_role("radio", name="预设故障版").check()
    accepted = click_post(page, "提交验收任务", "/tasks")
    assert accepted.status == 202
    run_id = accepted.headers["location"].rsplit("/", 1)[-1]
    page.wait_for_url(f"**/?run={run_id}")
    expect(page.get_by_text("排队中", exact=True)).to_be_visible()
    return run_id


def show_evidence(page, run_id, display):
    page.goto(f"/?run={run_id}")
    page.get_by_role("link", name="查看验收证据").click()
    expect(page.get_by_role("heading", name="验收证据")).to_be_visible()
    overall = page.get_by_role("region", name="整单结论")
    expect(overall.locator(".pill")).to_have_text(display)
    return overall


@pytest.mark.skipif(os.getenv("P9_E2E") != "1" and os.getenv("P92_E2E") != "1",
                    reason="Build the workbench and set P9_E2E=1")
def test_workbench_recovers_live_progress_cancels_and_reruns(suite, workbench, browser):
    page, posts, output = workbench
    run_id = submit_from_workbench(page)
    expect(page.get_by_text("已记录 0 步")).to_be_visible()
    expect(page.get_by_text("未判定", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="按原设置重跑")).to_have_count(0)
    assert suite.progress(run_id)["latest_step"] is None
    stopped_at = suite.root / "p92-submit-observed"
    release = suite.root / "p92-release-submit"
    # Let the real practice site commit before pausing the worker at the step boundary.
    code = f"""
from pathlib import Path
from time import monotonic, sleep
from acceptance_fixture.browser import BrowserActions
from acceptance_fixture.cli import main
submit = BrowserActions._submit
def pause(self, button, step, **kwargs):
    submit(self, button, step, **kwargs)
    if step["run_id"] == {run_id!r}:
        Path({str(stopped_at)!r}).touch()
        limit = monotonic() + 45
        while not Path({str(release)!r}).exists() and monotonic() < limit:
            sleep(0.05)
BrowserActions._submit = pause
main()
"""
    progress_path = f"/tasks/{run_id}/progress"
    cancel_path = f"/tasks/{run_id}/cancel"
    rerun_path = f"/tasks/{run_id}/rerun"
    with suite.worker("p92-cancel-worker", prefix=(sys.executable, "-c", code)):
        try:
            wait_until(stopped_at.is_file)
            active = suite.progress(run_id)
            assert active["task"]["state"] == "running" and active["pending_step"]["action"] == "submit"
            assert active["recorded_steps"] == len(suite.evidence(run_id)["steps"]) > 0
            assert len(snapshot(run_id)) == 9
            recorded = active["recorded_steps"]
            expect(page.get_by_text("执行中", exact=True)).to_be_visible()
            expect(page.get_by_text(f"已记录 {recorded} 步")).to_be_visible()
            expect(page.get_by_text("提交 · 等待记录", exact=False)).to_be_visible()
            page.screenshot(path=output / "p92-running.png", full_page=True)

            # A temporary service failure has to recover even without an online event.
            failures = []

            def fail_once(route):
                failures.append(route.request.method)
                if len(failures) == 1:
                    route.fulfill(status=503, json={"detail": "任务记录暂不可用"})
                else:
                    route.continue_()

            page.route("**" + progress_path, fail_once)
            expect(page.get_by_text("连接暂时中断，保留上次记录")).to_be_visible()
            expect(page.get_by_text(f"已记录 {recorded} 步")).to_be_visible()
            expect(page.get_by_role("button", name="取消任务")).to_be_disabled()
            expect(page.get_by_text("连接暂时中断，保留上次记录")).to_have_count(0)
            page.unroute("**" + progress_path, fail_once)
            assert len(failures) >= 2 and all(method == "GET" for method in failures)

            accepted = click_post(page, "取消任务", cancel_path)
            assert accepted.status == 202
            expect(page.get_by_text("正在取消", exact=True)).to_be_visible()
            expect(page.get_by_text("未判定", exact=True)).to_be_visible()
            expect(page.get_by_role("button", name="按原设置重跑")).to_have_count(0)
            page.screenshot(path=output / "p92-cancel-requested.png", full_page=True)
            page.context.set_offline(True)
            expect(page.get_by_text("连接暂时中断，保留上次记录")).to_be_visible()
            page.screenshot(path=output / "p92-offline.png", full_page=True)
        finally:
            release.touch()

        stopped = suite.terminal(run_id)
        assert stopped["state"] == "cancelled" and stopped["verdict"] == "NOT_EVALUATED"
        expect(page.get_by_text("正在取消", exact=True)).to_be_visible()
        page.context.set_offline(False)
        expect(page.get_by_text("连接暂时中断，保留上次记录")).to_have_count(0)
        assert page.url.endswith(f"/?run={run_id}")
        expect(page.get_by_text("已取消", exact=True)).to_be_visible()
        expect(page.get_by_text(f"已记录 {recorded + 1} 步")).to_be_visible()
        expect(page.get_by_role("link", name="查看原始报告")).to_be_visible()
        page.get_by_role("button", name="刷新状态").click()
        page.reload()
        expect(page.get_by_text("已取消", exact=True)).to_be_visible()
        assert page.url.endswith(f"/?run={run_id}")
        assert posts == ["/tasks", cancel_path]
        assert len(snapshot(run_id)) == 9
        assert suite.progress(run_id)["pending_step"] is None
        originals = {file.name: file.read_bytes() for file in suite.folder(run_id).iterdir() if file.is_file()}
        page.screenshot(path=output / "p92-cancelled.png", full_page=True)

        accepted = click_post(page, "按原设置重跑", rerun_path, count=2)
        assert accepted.status == 202
        new_id = accepted.headers["location"].rsplit("/", 1)[-1]
        assert new_id != run_id
        page.wait_for_url(f"**/?run={new_id}")
        expect(page.get_by_text("通过", exact=True)).to_be_visible()
        expect(page.get_by_role("link", name="查看原始报告")).to_be_visible()
        expect(page.get_by_role("link", name=run_id, exact=True)).to_be_visible()
        page.screenshot(path=output / "p92-rerun.png", full_page=True)
        page.get_by_role("link", name=run_id, exact=True).click()
        expect(page.get_by_text("已取消", exact=True)).to_be_visible()
        page.get_by_role("link", name="查看原始报告").click()
        expect(page.locator("#display")).to_have_text("已取消")

    rerun = suite.status(new_id)
    assert rerun["rerun_of"] == run_id and rerun["verdict"] == "PASS"
    frozen_fields = ("case_id", "case_version", "variant", "dataset", "site", "checker_version", "executor", "rag")
    assert all(rerun[key] == stopped[key] for key in frozen_fields)
    assert posts == ["/tasks", cancel_path, rerun_path]
    assert {file.name: file.read_bytes() for file in suite.folder(run_id).iterdir() if file.is_file()} == originals
    suite.ledger["p92_live"] = {
        "browser": browser.version, "running": active, "cancelled": suite.progress(run_id), "rerun": rerun,
        "posts": posts, "reconnected_to_original": True, "temporary_service_error_recovered": True,
        "refresh_and_reload_read_only": True, "original_files_unchanged": True, "retained_writes": 1,
    }


@pytest.mark.skipif(os.getenv("P9_E2E") != "1" and os.getenv("P92_E2E") != "1",
                    reason="Build the workbench and set P9_E2E=1")
def test_workbench_cancels_queued_task_and_recovers_unknown_rerun(suite, workbench):
    page, posts, output = workbench
    run_id = submit_from_workbench(page, fault=True)
    cancel_path = f"/tasks/{run_id}/cancel"
    rerun_path = f"/tasks/{run_id}/rerun"
    assert click_post(page, "取消任务", cancel_path).status == 200
    expect(page.get_by_text("已取消", exact=True)).to_be_visible()
    expect(page.get_by_text("未判定", exact=True)).to_be_visible()
    assert snapshot(run_id) == [] and suite.progress(run_id)["recorded_steps"] == 0
    reruns = []

    def drop_reply(route):
        accepted = route.fetch()
        assert accepted.status == 202
        reruns.append(accepted.headers["location"].rsplit("/", 1)[-1])
        route.abort()

    pattern = "**" + rerun_path
    page.route(pattern, drop_reply)
    page.get_by_role("button", name="按原设置重跑").click()
    expect(page.get_by_text("暂时无法确认是否创建了新任务。请先到运行历史核对。")).to_be_visible()
    page.unroute(pattern, drop_reply)
    new_id, = reruns
    assert page.url.endswith(f"/?run={run_id}")
    page.get_by_role("link", name="查看最新历史").click()
    page.locator(f'a[href="/?run={new_id}"]').click()
    expect(page.get_by_text("排队中", exact=True)).to_be_visible()
    with suite.worker("p92-fault-worker"):
        expect(page.get_by_text("发现问题", exact=True)).to_be_visible()
        expect(page.get_by_role("link", name="查看原始报告")).to_be_visible()

    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("innerWidth === document.documentElement.scrollWidth")
    page.screenshot(path=output / "p92-mobile-fault.png", full_page=True)
    page.set_viewport_size({"width": 320, "height": 780})
    assert page.evaluate("innerWidth === document.documentElement.scrollWidth")
    page.get_by_role("link", name="查看原始报告").click()
    expect(page.locator("#display")).to_have_text("发现问题")
    assert posts == ["/tasks", cancel_path, rerun_path]
    assert suite.status(new_id)["rerun_of"] == run_id
    assert suite.status(new_id)["variant"] == "fault"
    assert check_archive(suite.folder(new_id))["verdict"] == "FAIL"
    suite.ledger["p92_uncertain_rerun"] = {
        "queued_cancel": suite.progress(run_id), "rerun": suite.status(new_id), "posts": posts,
        "reply_lost": True, "viewport_widths": [390, 320], "browser_recovered_rerun_from_history": True,
    }


@pytest.mark.skipif(os.getenv("P9_E2E") != "1", reason="Build the workbench and set P9_E2E=1")
def test_workbench_evidence_reads_real_results_and_rechecks_missing_files(suite, workbench):
    page, posts, output = workbench
    normal = submit_from_workbench(page)
    fault = submit_from_workbench(page, fault=True)
    show_evidence(page, fault, "等待执行")
    expect(page.get_by_text("此任务暂无已记录的逐项结论。")).to_be_visible()
    expect(page.get_by_text("此任务暂无已归档的证据。")).to_be_visible()
    with suite.worker("p93-worker"):
        assert suite.terminal(normal)["verdict"] == "PASS"
        assert suite.terminal(fault)["verdict"] == "FAIL"
    for run_id, count, verdict in ((normal, "1", "通过"), (fault, "0", "发现问题")):
        show_evidence(page, run_id, verdict)
        check = page.locator(".check-card").filter(has=page.get_by_text("实际保存条数", exact=True))
        if check.get_attribute("open") is None:
            check.locator("summary").click()
        expect(check.locator(".value-grid pre")).to_have_text(["1", count])
        page.screenshot(path=output / f"p93-{count}-saved.png", full_page=True)
        with page.expect_navigation() as followed:
            page.get_by_role("region", name="证据文件").get_by_role("link", name="执行后数据").click()
        assert followed.value.json()["run_id"] == run_id

    show_evidence(page, normal, "通过")
    after = suite.folder(normal) / "after.json"
    original = after.read_bytes()
    try:
        after.unlink()
        page.get_by_role("button", name="重新核对").click()
        overall = page.get_by_role("region", name="整单结论")
        expect(overall.locator(".pill")).to_have_text("证据失效")
        files = page.get_by_role("region", name="证据文件")
        expect(files.get_by_text("执行后数据 · 失效")).to_be_visible()
        expect(files.get_by_role("link", name="执行后数据")).to_have_count(0)
        assert suite.client.get(f"/runs/{normal}/files/after.json").status_code == 409
        assert suite.status(normal)["verdict"] == "PASS"
        page.screenshot(path=output / "p93-missing-evidence.png", full_page=True)
    finally:
        after.write_bytes(original)
    page.get_by_role("button", name="重新核对").click()
    expect(page.get_by_role("region", name="整单结论").locator(".pill")).to_have_text("通过")
    for width in (390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.evaluate("innerWidth === document.documentElement.scrollWidth")
    page.screenshot(path=output / "p93-mobile-evidence.png", full_page=True)
    assert posts == ["/tasks", "/tasks"]
    suite.ledger["p93_evidence"] = {"normal": normal, "fault": fault, "absent_file_flagged": True,
                                    "same_record_after_restore": True, "posts": posts}


@pytest.mark.skipif(os.getenv("P9_E2E") != "1", reason="Build the workbench and set P9_E2E=1")
def test_workbench_comparison_reads_the_frozen_archive_and_handles_errors(suite, workbench, tmp_path):
    page, posts, output = workbench
    protocol = load_json(P6_ARCHIVE / "protocol.json")
    summary = load_json(P6_ARCHIVE / "summary.json")
    page.goto("/")
    page.get_by_role("link", name="结果比较").click()
    expect(page.get_by_role("heading", name="结果比较")).to_be_visible()
    expect(page.get_by_text("12 个场景", exact=False)).to_be_visible()
    expect(page.get_by_text("72 / 72 次已结束", exact=False)).to_be_visible()
    for group, label in (("A", "固定脚本"), ("B", "关闭检索"), ("C", "开启检索")):
        score = summary["groups"][group]["strict_completion"]
        card = page.get_by_role("article", name=f"{group} {label}")
        expect(card.get_by_text(f'{score["n"]} / {score["d"]}')).to_be_visible()
    matrix = page.get_by_role("table", name="最终场景对照")
    expect(matrix.locator("tbody tr")).to_have_count(summary["distinct_cases"])
    incomplete = matrix.locator("tbody tr").filter(has=page.get_by_text("FIN-10", exact=True))
    expect(incomplete.locator("td").nth(2).get_by_text("无法判断")).to_have_count(2)
    expect(page.get_by_text(protocol["model"], exact=False)).to_be_visible()
    expect(page.get_by_text("其他网站、模型和长期稳定性需要独立验证。", exact=False)).to_be_visible()
    page.screenshot(path=output / "p94-comparison.png", full_page=True)
    with page.expect_download() as download:
        page.get_by_role("link", name="下载逐次结果").click()
    assert download.value.path().read_bytes() == (P6_ARCHIVE / "runs.csv").read_bytes()
    assert suite.client.get("/comparison/files/protocol.json").json() == protocol
    assert suite.client.get("/comparison/files/summary.json").json() == summary
    assert suite.client.get("/comparison/files/cost.json").status_code == 404

    for width in (390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.evaluate("innerWidth === document.documentElement.scrollWidth")
        assert page.locator(".table-scroll").evaluate_all(
            "(tables) => tables.every(table => table.clientWidth === table.scrollWidth)"
        )
        if width == 390:
            page.screenshot(path=output / "p94-mobile-comparison.png", full_page=True)

    local = TestClient(create_task_app(suite.settings, comparison_root=tmp_path), base_url="http://127.0.0.1")
    empty = local.get("/comparison")
    assert empty.status_code == 200 and empty.json() == {"comparison": None}
    save_json(tmp_path / "protocol.json", protocol)
    save_json(tmp_path / "summary.json", {**summary, "runs": summary["runs"][:-1]})
    broken = local.get("/comparison")
    assert broken.status_code == 409
    local.close()

    def respond(route, reply):
        route.fulfill(status=reply.status_code, json=reply.json())

    pattern = "**/comparison"
    page.route(pattern, lambda route: respond(route, empty))
    page.get_by_role("button", name="重新读取").click()
    expect(page.get_by_role("heading", name="暂无正式比较记录")).to_be_visible()
    page.screenshot(path=output / "p94-empty.png", full_page=True)
    page.unroute(pattern)
    page.route(pattern, lambda route: respond(route, broken))
    page.get_by_role("button", name="重新读取").click()
    expect(page.get_by_text("读取比较结果失败", exact=True)).to_be_visible()
    page.screenshot(path=output / "p94-invalid-archive.png", full_page=True)
    page.unroute(pattern)
    page.get_by_role("button", name="重试").click()
    expect(page.get_by_role("heading", name="P6 正式比较")).to_be_visible()
    assert posts == []
    suite.ledger["p94_comparison"] = {"settled": summary["settled_runs"], "versions": {
        name: protocol[name] for name in ("site", "contract", "checker", "model", "snapshot")
    }, "groups": {group: summary["groups"][group]["strict_completion"] for group in ("A", "B", "C")},
        "csv_matches_original": True, "empty_and_error_retry": True, "posts": posts}
