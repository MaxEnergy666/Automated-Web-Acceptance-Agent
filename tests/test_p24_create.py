"""Live checks of the public actions. Only this maintenance side reads the database."""

import json
import os
import subprocess
import sys
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

import pytest

from acceptance_fixture.browser import MAX_ACTIONS, browser_session
from acceptance_fixture.cli import record_creation
from acceptance_fixture.conditions import Fault
from acceptance_fixture.control import prepare, snapshot
from acceptance_fixture.create_flow import create_item_steps, creation_title

pytestmark = pytest.mark.skipif(os.environ.get("P24_E2E") != "1",
                                reason="Run bash scripts/verify-p23.sh --with-create")


@pytest.fixture
def port(fixture_url):
    return urlsplit(fixture_url).port or 80


def item_endpoint(port):
    return ("http://127.0.0.1" if port == 80 else f"http://127.0.0.1:{port}") + "/items"


def save_evidence(name, session, steps, *, before, after, page=None):
    folder = Path(os.environ["P24_EVIDENCE_DIR"]) / name
    folder.mkdir()
    for file, data in (("steps.json", steps), ("facts.json", {
        "run_id": session.run_id, "before": before, "after": after,
    })):
        content = json.dumps(data, ensure_ascii=False, indent=2)
        for private in (session.token, "fixture_session", "csrf_token", "submission_id", "BUG-01"):
            assert private not in content
        (folder / file).write_text(content + "\n", encoding="utf-8")
    if page is not None:
        page.screenshot(path=folder / "page.png", full_page=True)


@pytest.mark.parametrize(("name", "fault", "submit", "count"), [
    ("normal", Fault.NORMAL, True, 1), ("false-success", Fault.CREATE_NOT_SAVED, True, 0),
    ("unsubmitted", Fault.NORMAL, False, 0),
])
def test_create_flow(browser, port, name, fault, submit, count):
    session = prepare(fault=fault)
    title = creation_title(session.run_id)
    fields = {"title": title, "project": "Alpha", "status": "待办", "priority": "高"}
    before = snapshot(session.run_id)
    assert len(before) == 8 and all(row["title"] != title for row in before)
    with browser_session(browser, port, session, title) as actions:
        page = browser.contexts[-1].pages[0]
        actual_posts = []
        page.on("request", lambda req: actual_posts.append(req.url) if req.method == "POST" else None)
        steps = list(create_item_steps(actions, title, submit=submit))
        after = snapshot(session.run_id)
        save_evidence(name, session, steps, before=before, after=after, page=page)

    assert {s["run_id"] for s in steps} == {session.run_id}
    assert [s["step_id"] for s in steps] == list(range(1, len(steps) + 1))
    assert all(s["status"] == "ok" for s in steps), steps[-1]
    views = [s["page"] for s in steps if "page" in s]
    assert views[0]["heading"] == "事项列表"
    assert {"role": "link", "name": "创建事项"} in views[0]["controls"]
    assert views[1]["heading"] == "创建事项"
    assert {c["name"]: c["value"] for c in views[2]["controls"] if "value" in c} == {
        "标题": title, "项目": "Alpha", "状态": "待办", "优先级": "高",
    }
    assert steps[-1]["action"] == "refresh" and steps[-1]["http_status"] == 200
    assert views[-1]["heading"] == "事项列表" and views[-1]["path"] == "/"
    records = [row for row in after if row["title"] == title]
    assert [row for row in after if row["title"] != title] == before
    assert len(records) == count
    assert all({key: row[key] for key in fields} == fields for row in records)
    submissions = [s for s in steps if s["action"] == "submit"]
    if submit:
        assert actual_posts == [item_endpoint(port)]
        assert len(submissions) == 1 and submissions[0]["click_completed"]
        assert submissions[0]["requests"] == [{"method": "POST", "url": actual_posts[0],
                                                "marker_matches": True, "fields": fields,
                                                "response_status": 303}]
        assert views[-2]["notice"] == "事项已创建。"
        assert views[-1]["count"] == f"共 {count} 条"
        assert views[-1]["rows"] == [{"id": f"T{row['item_no']}", **fields} for row in records]
    else:
        assert actual_posts == submissions == []
        assert views[-1]["count"] == "共 8 条" and views[-1]["notice"] is None


def test_missing_control_and_unmatched_click(browser, port):
    session = prepare()
    title = creation_title(session.run_id)
    before = snapshot(session.run_id)
    with browser_session(browser, port, session, title, action_ms=700) as actions:
        steps = [actions.act("open", "/"), actions.act("submit", "创建"),
                 actions.act("click", "创建事项"), actions.act("submit", "创建"),
                 actions.act("submit", "创建")]
    after = snapshot(session.run_id)
    save_evidence("missing-control-and-request", session, steps, before=before, after=after)
    assert steps[1]["reason"] == "control_not_visible" and "requests" not in steps[1]
    assert steps[3]["status"] == "uncertain" and steps[3]["click_completed"]
    assert steps[3]["reason"] == "matching_request_missing" and steps[3]["requests"] == []
    assert steps[4]["reason"] == "submission_already_attempted"
    assert after == before


def test_response_lost_after_real_write(browser, port):
    session = prepare()
    title = creation_title(session.run_id)
    before = snapshot(session.run_id)
    upstream = []
    with browser_session(browser, port, session, title, action_ms=1100) as actions:
        page = browser.contexts[-1].pages[0]

        def drop_reply(route):
            # Forward exactly once to the actual registered fixture, then drop its reply.
            response = route.fetch(max_redirects=0, max_retries=0)
            upstream.append(response.status)
            response.dispose()
            route.abort()

        page.route(item_endpoint(port), drop_reply)
        folder = Path(os.environ["P24_EVIDENCE_DIR"]) / "lost-response-controller"
        result = record_creation(create_item_steps(actions, title), session.run_id, title, folder)
        steps = json.loads(Path(result["steps_file"]).read_text(encoding="utf-8"))
        attempt = steps[-1]
        steps.extend([actions.act("open", "/items/new"), actions.act("submit", "创建")])
    after = snapshot(session.run_id)
    save_evidence("lost-response", session, steps, before=before, after=after)
    assert upstream == [303] and attempt["action"] == "submit"
    reading = json.loads(Path(result["write_observation_file"]).read_text(encoding="utf-8"))
    assert result["actions_status"] == "uncertain" and reading["read_status"] == "ok"
    assert reading["run_id"] == session.run_id and reading["step_id"] == attempt["step_id"]
    assert reading["matching_rows"] == [after[-1]]
    assert attempt["status"] == "uncertain" and attempt["reason"] == "matching_response_missing"
    assert len(attempt["requests"]) == 1
    assert attempt["requests"][0]["marker_matches"] and attempt["requests"][0]["response_status"] is None
    assert steps[-1]["reason"] == "submission_already_attempted"
    assert [row for row in after if row["title"] != title] == before
    assert len([row for row in after if row["title"] == title]) == 1


def test_uncertain_submission_when_readback_is_unavailable(browser, port, monkeypatch):
    session = prepare()
    title = creation_title(session.run_id)
    before = snapshot(session.run_id)

    def unavailable(run_id):
        assert run_id == session.run_id
        raise RuntimeError("Simulated unavailable read-only connection")

    monkeypatch.setattr("acceptance_fixture.control.snapshot", unavailable)
    folder = Path(os.environ["P24_EVIDENCE_DIR"]) / "unavailable-readback"
    with browser_session(browser, port, session, title, action_ms=700) as actions:
        steps = [actions.act("open", "/items/new"), actions.act("submit", "创建")]
        result = record_creation(steps, session.run_id, title, folder)
        assert actions.act("submit", "创建")["reason"] == "submission_already_attempted"
    reading = json.loads(Path(result["write_observation_file"]).read_text(encoding="utf-8"))
    assert result["actions_status"] == "uncertain"
    assert reading == {"run_id": session.run_id, "step_id": 2, "title": title, "read_status": "unavailable"}
    assert snapshot(session.run_id) == before


def test_wrong_marker_cannot_supply_matching_evidence(browser, port):
    session = prepare()
    title = creation_title(session.run_id)
    before = snapshot(session.run_id)
    with browser_session(browser, port, session, title, action_ms=700) as actions:
        steps = [actions.act("open", "/items/new"), actions.act("fill", "标题", title + "（其他）"),
                 actions.act("submit", "创建")]
    after = snapshot(session.run_id)
    save_evidence("wrong-marker", session, steps, before=before, after=after)
    assert steps[-1]["reason"] == "matching_request_missing"
    assert steps[-1]["requests"] == [{"method": "POST", "url": item_endpoint(port), "marker_matches": False,
                                       "response_status": 303}]
    assert all(row["title"] != title for row in after)
    assert after[:-1] == before and after[-1]["title"] == title + "（其他）"


@contextmanager
def local_redirect(destination=None):
    hits = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(302 if destination else 200)
            if destination:
                self.send_header("Location", destination)
            self.end_headers()

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_port, hits
        finally:
            server.shutdown()
            thread.join()


def test_local_scope_covers_redirects_and_action_parameters(browser):
    session = prepare()
    before = snapshot(session.run_id)
    with local_redirect() as (other_port, other_hits):
        other = f"http://127.0.0.1:{other_port}/"
        with (
            local_redirect(other) as (registered_port, initial_hits),
            browser_session(browser, registered_port, session, creation_title(session.run_id)) as actions,
        ):
            steps = [actions.act("open", other + "?private=example"), actions.act("open", "/"),
                     actions.act("select", "优先级", "不存在"), actions.act("unknown")]
    after = snapshot(session.run_id)
    save_evidence("scope-and-parameters", session, steps, before=before, after=after)
    assert before == after
    assert initial_hits == ["/"] and other_hits == []
    assert [s["reason"] for s in steps] == [
        "action_or_target_not_allowed", "navigation_outside_scope", "invalid_value", "action_or_target_not_allowed",
    ]
    assert "private" not in json.dumps(steps)


def test_sessions_and_action_budget(browser, port):
    first, second = prepare(), prepare()
    with (
        browser_session(browser, port, first, creation_title(first.run_id)) as a,
        browser_session(browser, port, second, creation_title(second.run_id)) as b,
    ):
        first_steps = list(create_item_steps(a, creation_title(first.run_id)))
        assert first_steps[-1]["status"] == "ok"
        assert list(create_item_steps(b, creation_title(second.run_id)))[-1]["status"] == "ok"
        for _ in range(MAX_ACTIONS - len(first_steps)):
            assert a.act("observe")["status"] == "ok"
        assert a.act("open", "/")["reason"] == "budget_exhausted"
    for session in (first, second):
        rows = snapshot(session.run_id)
        assert len(rows) == 9 and rows[-1]["title"] == creation_title(session.run_id)


def test_wait_obeys_remaining_run_time(browser, port, monkeypatch):
    session = prepare()
    monkeypatch.setattr("acceptance_fixture.browser.RUN_SECONDS", 1)
    with browser_session(browser, port, session, creation_title(session.run_id)) as actions:
        assert actions.act("open", "/")["status"] == "ok"
        missing = actions.act("submit", "创建")
        assert missing["reason"] == "control_not_visible" and missing["elapsed_ms"] < 2500
        assert actions.act("observe")["reason"] == "budget_exhausted"


def test_run_create_command(port):
    command = Path(sys.executable).with_name("acceptance-fixture")
    completed = subprocess.run([command, "run-create", "--port", str(port)], check=False,
                               text=True, capture_output=True, timeout=125)
    assert completed.returncode == 0, completed.stdout
    result = json.loads(completed.stdout)
    evidence = Path(result["steps_file"])
    steps = json.loads(evidence.read_text(encoding="utf-8"))
    assert result["actions_status"] == "ok" and evidence.parent.name == result["run_id"]
    assert steps[-1]["page"]["rows"][0]["title"] == creation_title(result["run_id"])
    assert len(snapshot(result["run_id"])) == 9
    (Path(os.environ["P24_EVIDENCE_DIR"]) / "command.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
