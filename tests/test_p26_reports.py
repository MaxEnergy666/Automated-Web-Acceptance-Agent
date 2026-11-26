"""Exercise the durable record, native trace, independently reopened reports, and clean reruns."""

import hashlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import uuid4
from zipfile import ZipFile

import pytest
from jinja2 import TemplateError
from playwright.sync_api import expect
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from acceptance_fixture import case_runner, reporting
from acceptance_fixture.case_files import load_json, save_json
from acceptance_fixture.contracts import Contract, seed_rows
from acceptance_fixture.control import prepare, snapshot
from acceptance_fixture.evidence import EvidenceError, reference, verified_bytes
from acceptance_fixture.records import RecordError, record_store

pytestmark = pytest.mark.skipif(os.environ.get("P26_E2E") != "1",
                                reason="Run bash scripts/verify-p23.sh --with-reports")
BIN = Path(sys.executable).parent


def command(*args, code=0):
    proc = subprocess.run([BIN / "acceptance-fixture", *map(str, args)], text=True,
                          capture_output=True, timeout=150, check=False)
    assert proc.returncode == code, (proc.stdout, proc.stderr)
    return json.loads(proc.stdout)


@contextmanager
def local_server(args, ready_path):
    with socket.socket() as reserved:
        reserved.bind(("127.0.0.1", 0))
        port = reserved.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen([*args, "--port", str(port)], start_new_session=True,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                with urlopen(url + ready_path, timeout=1):
                    break
            except URLError:
                assert proc.poll() is None
                time.sleep(.1)
        else:
            pytest.fail("Local viewer did not start")
        yield url
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=10)


@pytest.fixture(scope="module")
def samples(fixture_url):
    root = Path(os.environ["P25_EVIDENCE_DIR"]).parent / "reports"
    port = urlsplit(fixture_url).port
    ledger = {}
    runs = {}
    for name, case, flags, code in (("normal", "DEV-01", [], 0), ("fault", "DEV-05", ["--variant", "fault"], 1),
                                    ("partial", "DEV-01", ["--exercise", "partial"], 2)):
        result = command("run-case", case, "--root", root, "--port", port, *flags, code=code)
        assert result["report_state"] == "ready" and Path(result["report_file"]).is_file()
        runs[name] = root / result["run_id"]
        ledger[name] = {"run_id": result["run_id"], "verdict": result["verdict"], "report": f"{result['run_id']}/report.html"}
    yield root, runs, ledger
    save_json(root / "verification.json", ledger)


@pytest.mark.parametrize("sample,verdict", [("normal", "PASS"), ("fault", "FAIL"), ("partial", "INCONCLUSIVE")])
def test_persisted_rows_and_file_bindings(samples, sample, verdict):
    _, runs, _ = samples
    folder = runs[sample]
    with record_store() as records:
        data = records.details(folder.name)
    run = data["run"]
    assert run["state"] == "finished" and run["verdict"] == verdict and run["rag_snapshot"] == "not_applicable"
    assert run["started_at"] <= run["finished_at"] and run["report_sha256"] == hashlib.sha256(
        (folder / "report.html").read_bytes()).hexdigest()
    assert data["steps"] == load_json(folder / "steps.json")
    assert all(s["started_at"] <= s["finished_at"] for s in data["steps"])
    evidence = {entry["evidence_id"]: entry for entry in data["files"]}
    for item in evidence.values():
        assert verified_bytes(folder, item)
    assert evidence["page.png"]["step_no"] == len(data["steps"])
    original = load_json(folder / "result.json")
    for check, actual in zip(original["checks"], data["checks"], strict=True):
        assert actual["run_id"] == folder.name and actual["case_version"] == run["case_version"]
        assert (actual["check_key"], actual["expected"], actual["actual"], actual["status"], actual["reason"]) == (
            check["key"], check["expected"], check["actual"], check["status"], check["reason"])
        assert [reference(value) for value in check["evidence"]] == [(r["name"], r["step"]) for r in actual["refs"]]
        assert all(ref["name"] in evidence for ref in actual["refs"])
    with ZipFile(folder / "trace.zip") as trace:
        assert set(trace.namelist()) == {"trace.trace", "trace.network"} and not trace.read("trace.network")
        events = [json.loads(line) for line in trace.read("trace.trace").splitlines()]
    assert events[0]["title"] == folder.name
    assert any(e.get("method") == "goto" for e in events)
    assert all(e.get("params", {}) == {} for e in events)


def test_report_browser_links_and_native_trace(samples, browser):
    root, runs, ledger = samples
    folder = runs["normal"]
    route = f"/runs/{folder.name}/"
    with local_server([BIN / "acceptance-fixture", "serve-reports"], route) as url, browser.new_page() as page:
        response = page.goto(url + route)
        assert response.status == 200
        expect(page.locator("#display")).to_have_text("通过")
        page.get_by_text("实际保存条数", exact=True).click()
        assert page.locator("details[open] pre").all_text_contents() == ["1", "1"]
        page.get_by_text("实际操作", exact=True).click()
        page.locator('details[open] a[href^="#step-"]').first.click()
        assert page.locator("li:target").count() == 1
        page.locator('a.figure').click()
        assert page.url.endswith("/files/page.png") and page.locator("img").evaluate("img => img.naturalWidth") > 600
        page.go_back()
        with page.expect_download() as download:
            page.locator('#evidence a[data-file="trace.zip"]').click()
        assert download.value.failure() is None
        assert Path(download.value.path()).read_bytes() == (folder / "trace.zip").read_bytes()
        for name, expected in (("normal", "通过"), ("fault", "发现问题"), ("partial", "无法判断")):
            page.goto(url + f"/runs/{runs[name].name}/")
            expect(page.locator("#display")).to_have_text(expected)
            page.screenshot(path=root / f"report-{name}.png")
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(url + route)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.screenshot(path=root / "report-mobile.png")
        # Only the fresh sample is touched. Restore the exact file before leaving the test.
        proof = folder / "after.json"
        saved = folder / "after.held"
        proof.rename(saved)
        try:
            page.reload()
            expect(page.locator("#display")).to_have_text("证据失效")
            assert page.request.get(url + route + "files/after.json").status == 409
        finally:
            saved.rename(proof)
        page.reload()
        expect(page.locator("#display")).to_have_text("通过")
    viewer = [BIN / "playwright", "show-trace", "--host", "127.0.0.1", folder / "trace.zip"]
    with local_server(viewer, "/") as url, browser.new_page() as page:
        page.goto(url)
        rows = page.get_by_role("treeitem")
        rows.first.wait_for(timeout=12_000)
        assert rows.count() > 5
        rows.first.click()
        page.screenshot(path=root / "trace-viewer.png")
        ledger["native_trace"] = {"actions_shown": rows.count(), "screenshot": "trace-viewer.png"}


@pytest.mark.parametrize("kind,name", [("missing", "after.json"), ("changed", "before.json"), ("foreign", "after.json")])
def test_copied_evidence_invalidates_report(samples, browser, kind, name):
    root, runs, ledger = samples
    original = runs["normal"]
    folder = root / "copies" / kind / original.name
    shutil.copytree(original, folder)
    source = folder / name
    if kind == "missing":
        source.unlink()
    elif kind == "changed":
        payload = source.read_bytes()
        changed = payload.replace(b"Alpha", b"Omega", 1)
        assert changed != payload and len(changed) == len(payload)
        source.write_bytes(changed)
    else:
        shutil.copyfile(runs["fault"] / name, source)
    output = command("report", folder.name, "--directory", folder, code=2)
    assert output["display"] == "证据失效" and output["invalid_evidence"] == [name]
    assert command("check-run", folder, code=2)["reason"] == "missing_evidence"
    with browser.new_page() as page:
        page.goto((folder / "report.html").as_uri())
        expect(page.locator("#display")).to_have_text("证据失效")
        assert name in page.locator("#issues").inner_text()
        assert not page.locator(f'a[data-file="{name}"]').count()
        page.screenshot(path=root / f"report-{kind}.png")
        page.goto((original / "report.html").as_uri())
        page.locator("#local-files").set_input_files(folder)
        expect(page.locator("#display")).to_have_text("证据失效")
        page.locator("#local-files").set_input_files(original)
        expect(page.locator("#display")).to_have_text("通过")
    ledger[kind] = {"evidence": name, "report": str((folder / "report.html").relative_to(root)), "display": output["display"]}


def test_rerun_after_scoped_reset_preserves_old_failure(samples):
    root, runs, ledger = samples
    old = runs["fault"]
    previous = {p.name: p.read_bytes() for p in old.iterdir() if p.is_file()}
    assert next(r for r in snapshot(old.name) if r["item_no"] == 105)["status"] == "已完成"
    prepare(old.name)  # Only this test's newly generated namespace is cleared and seeded again.
    assert snapshot(old.name) == seed_rows()
    for label, options, code in (("repeated", [], 1), ("corrected", ["--variant", "normal"], 0)):
        output = command("rerun", old.name, *options, code=code)
        new = root / output["run_id"]
        assert new.name != old.name and load_json(new / "before.json")["rows"] == seed_rows()
        with record_store() as records:
            current = records.get(new.name)
            assert current["rerun_of"] == old.name and current["case_id"] == "DEV-05"
            assert records.get(old.name)["verdict"] == "FAIL"
        assert f"../{old.name}/report.html" in (new / "report.html").read_text()
        ledger[label] = {"run_id": new.name, "previous": old.name, "verdict": output["verdict"], "report": f"{new.name}/report.html"}
    assert all((old / name).read_bytes() == value for name, value in previous.items())
    ledger["reset"] = {"run_id": old.name, "restored_items": 8, "original_files_unchanged": len(previous)}


def test_render_failure_and_rebuild_from_saved_checks(samples, monkeypatch):
    root, runs, ledger = samples
    folder = runs["partial"]
    previous = (folder / "report.html").read_bytes()
    def fail(_):
        raise TemplateError("simulated unavailable template")

    with record_store() as records:
        with monkeypatch.context() as patch:
            patch.setattr(reporting, "render_report", fail)
            outcome = reporting.build_report(records, folder.name)
        saved = records.get(folder.name)
        assert outcome["report_state"] == saved["report_state"] == "failed" and saved["report_error"]
        assert saved["verdict"] == "INCONCLUSIVE" and saved["state"] == "finished"
        assert (folder / "report.html").read_bytes() == previous
    # Exercise the actual CLI in a new process, with a missing report and no result file in the copy.
    copy = root / "copies" / "rebuild" / folder.name
    shutil.copytree(folder, copy)
    (copy / "report.html").unlink()
    (copy / "result.json").unlink()
    command("report", folder.name, "--directory", copy, code=2)
    rebuilt = (copy / "report.html").read_text()
    assert "没有本次合同要求的提交动作" in rebuilt and "证据失效" in rebuilt
    assert command("report", folder.name)["report_state"] == "ready"
    with record_store() as records:
        assert records.get(folder.name)["report_error"] is None
    ledger["render_recovery"] = {"failed_render": outcome["report_error"], "recovered": True,
                                 "original_verdict": saved["verdict"]}


def test_state_constraints_duplicate_and_foreign_steps(samples):
    root, runs, _ = samples
    contract = Contract("DEV-01", str(uuid4()), 8072)
    with record_store() as records:
        records.register(contract, root / contract.run_id, "normal", "full")
        with pytest.raises(RecordError):
            records.advance(contract.run_id, "verifying")
        records.advance(contract.run_id, "running")
        step = load_json(runs["normal"] / "steps.json")[0]
        with pytest.raises(RecordError):
            records.add_step(contract.run_id, step)
        step = {**step, "run_id": contract.run_id}
        records.add_step(contract.run_id, step)
        with pytest.raises(RecordError):
            records.add_step(contract.run_id, step)
        with pytest.raises(IntegrityError), records.engine.begin() as conn:
            conn.execute(text("INSERT INTO run_steps SELECT * FROM run_steps WHERE run_id=:id"), {"id": contract.run_id})
        with pytest.raises(IntegrityError), records.engine.begin() as conn:
            conn.execute(text("""INSERT INTO check_evidence (run_id,check_no,position_no,evidence_id,step_no)
                                 VALUES (:id,1,90,'steps.json',900)"""), {"id": runs["normal"].name})
        records.stop(contract.run_id, "interrupted", "environment_error", "本次测试已中断")
        with pytest.raises(RecordError):
            records.advance(contract.run_id, "running")
        with pytest.raises(RecordError):
            records.stop(contract.run_id, "failed", "environment_error", "重复停止")
        assert records.get(contract.run_id)["verdict"] == "NOT_EVALUATED"
    for ref in (f"../{runs['fault'].name}/after.json", "steps.json#step-0", "page.png#step-1"):
        with pytest.raises(EvidenceError):
            reference(ref)


def test_partial_work_retained_after_interruption(samples, fixture_url, browser, monkeypatch):
    root, _, ledger = samples
    output = root / "interrupt"
    def interrupted(actions, *args):
        yield actions.act("open", "/")
        raise KeyboardInterrupt()

    monkeypatch.setattr(case_runner, "drive_case", interrupted)
    with pytest.raises(KeyboardInterrupt):
        case_runner.run_case(browser, urlsplit(fixture_url).port, "DEV-01", output=output)
    folder, = output.iterdir()
    with record_store() as records:
        data = records.details(folder.name)
    assert data["run"]["state"] == "interrupted" and data["run"]["verdict"] == "NOT_EVALUATED"
    assert len(data["steps"]) == 1 and not data["checks"]
    assert {"steps.json", "trace.zip"} <= {f["evidence_id"] for f in data["files"]}
    assert (folder / "report.html").is_file()
    ledger["interruption"] = {"run_id": folder.name, "steps_saved": 1, "verdict": "NOT_EVALUATED"}


def test_unsealed_evidence_cannot_publish_a_pass(samples, fixture_url, browser, monkeypatch):
    root, _, ledger = samples
    output = root / "before-publication"
    from acceptance_fixture.records import Records

    finish = Records.finish
    def change_before_finish(records, folder, result, **kwargs):
        assert result["verdict"] == "PASS"
        with (folder / "page.png").open("ab") as stream:
            stream.write(b"changed")
        return finish(records, folder, result, **kwargs)

    monkeypatch.setattr(Records, "finish", change_before_finish)
    with pytest.raises(EvidenceError, match="page.png"):
        case_runner.run_case(browser, urlsplit(fixture_url).port, "DEV-01", output=output)
    folder, = output.iterdir()
    with record_store() as records:
        data = records.details(folder.name)
    assert data["run"]["verdict"] == "NOT_EVALUATED" and data["run"]["reason"] == "missing_evidence"
    assert not data["checks"] and not (folder / "manifest.json").exists() and not (folder / "result.json").exists()
    assert "page.png" not in {entry["evidence_id"] for entry in data["files"]}
    assert command("check-run", folder, code=2)["verdict"] == "INCONCLUSIVE"
    ledger["before_publication"] = {"run_id": folder.name, "verdict": data["run"]["verdict"], "changed": "page.png"}


def test_concurrent_rebuilds_leave_one_consistent_report(samples):
    _, runs, _ = samples
    folder = runs["normal"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        values = list(pool.map(lambda _: command("report", folder.name), range(3)))
    assert all(v["report_state"] == "ready" for v in values)
    with record_store() as records:
        assert records.get(folder.name)["report_sha256"] == hashlib.sha256((folder / "report.html").read_bytes()).hexdigest()
