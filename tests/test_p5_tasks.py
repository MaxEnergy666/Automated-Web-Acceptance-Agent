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
from redis import Redis
from redis.exceptions import RedisError
from test_p3_agent import CREATE, TEST_KEY, TEST_MODEL, model_server, program

from acceptance_fixture import task_worker
from acceptance_fixture.browser import BrowserActions
from acceptance_fixture.case_files import check_archive, load_json, save_json
from acceptance_fixture.readback import snapshot
from acceptance_fixture.records import TERMINAL, Records, record_store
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


def test_cancel_winning_during_verification_keeps_individual_checks(suite, monkeypatch):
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
def test_lost_post_reply_allows_reads_only_after_matched_commit(suite, monkeypatch, scenario):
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


def test_rag_cache_expires_falls_back_and_preserves_task_verdict(suite):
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
    finally:
        cache.close()

    suite.ledger["rag_cache"] = {"old_snapshot": original, "snapshot": current,
                                 "uncached_lookup_ms": [row["duration_ms"] for row in uncached],
                                 "warm_lookup_ms": [row["duration_ms"] for row in warm],
                                 "median_uncached_ms": median(row["duration_ms"] for row in uncached),
                                 "median_warm_ms": median(row["duration_ms"] for row in warm),
                                 "warm_hits": len(warm), "expired_entry_recomputed": True,
                                 "revoked_rerun_http_status": response.status_code, "tasks": statuses}
