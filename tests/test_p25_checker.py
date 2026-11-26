"""End-to-end verdicts and blinded controls for all six frozen development contracts."""

import json
import os
import socket
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from acceptance_fixture.browser import browser_session
from acceptance_fixture.case_files import (
    check_archive,
    check_directory,
    load_json,
    save_json,
    save_manifest,
)
from acceptance_fixture.case_runner import run_case
from acceptance_fixture.checker import evaluate
from acceptance_fixture.contracts import FAMILIES, Contract
from acceptance_fixture.control import prepare
from acceptance_fixture.evidence import KINDS, file_record
from acceptance_fixture.readback import read_facts, snapshot

pytestmark = pytest.mark.skipif(os.environ.get("P25_E2E") != "1",
                                reason="Run bash scripts/verify-p23.sh --with-checker")


@pytest.fixture(scope="module")
def batch(browser, fixture_url):
    root = Path(os.environ["P25_EVIDENCE_DIR"])
    matrix, controls = {}, []

    def run(case_id, scenario):
        folder, result = run_case(
            browser, urlsplit(fixture_url).port or 80, case_id, output=root,
            fault=scenario == "fault", exercise=scenario if scenario not in ("normal", "fault") else "full",
            observations=Path(os.environ["P23_EVIDENCE_DIR"]) / "submissions.ndjson",
            action_ms=2200 if scenario == "wrong-target" else 10_000,
        )
        assert check_directory(folder) == result
        brief = {"case": case_id, "scenario": scenario, "run_id": folder.name,
                 "verdict": result["verdict"], "reason": result["reason"], "result": f"{folder.name}/result.json"}
        if scenario in ("normal", "fault"):
            matrix[(case_id, scenario)] = brief
        else:
            controls.append(brief)
        return folder, result

    yield root, run, controls
    save_json(root / "matrix.json", list(matrix.values()))
    save_json(root / "controls.json", controls)


@pytest.fixture(scope="module", params=tuple(FAMILIES))
def normal(request, batch):
    return batch[1](request.param, "normal")


def check_columns(result):
    assert result["checks"] and all(
        {"key", "expected", "actual", "status", "reason", "evidence"} <= item.keys()
        for item in result["checks"]
    )


def expect_unknown(result, reason=None):
    check_columns(result)
    assert result["verdict"] == "INCONCLUSIVE", result
    assert any(check["status"] == "NOT_EVALUATED" for check in result["checks"])
    assert not any(check["status"] == "FAIL" for check in result["checks"])
    if reason:
        assert result["reason"] == reason, result


def test_normal_contract(normal):
    folder, result = normal
    check_columns(result)
    assert result["verdict"] == "PASS", result
    assert all(c["status"] == "PASS" for c in result["checks"])
    assert (folder / "page.png").stat().st_size > 1000
    for check in result["checks"]:
        assert check["evidence"]
        assert all((folder / name.partition("#")[0]).is_file() for name in check["evidence"])
    text = json.dumps(result)
    assert "BUG-" not in text and "prepared_variant" not in text and "fixture_session" not in text
    if result["case_id"] == "DEV-04":
        assert_pair_timing_and_form_binding(folder)


@pytest.mark.parametrize(("case_id", "failed_key"), [
    ("DEV-01", "saved_count"), ("DEV-02", "target"), ("DEV-03", "visible_fields_and_filters"),
    ("DEV-04", "saved_count"), ("DEV-05", "other_items"), ("DEV-06", "membership"),
])
def test_corresponding_fault(batch, case_id, failed_key):
    folder, result = batch[1](case_id, "fault")
    check_columns(result)
    assert result["verdict"] == "FAIL" and result["reason"] == "product_defect", result
    checks = {check["key"]: check for check in result["checks"]}
    assert checks["trigger"]["status"] == checks["readback"]["status"] == "PASS"
    assert checks[failed_key]["status"] == "FAIL"
    if case_id in ("DEV-01", "DEV-04"):
        assert checks[failed_key]["actual"] == (0 if case_id == "DEV-01" else 2)
        if case_id == "DEV-01":
            steps = load_json(folder / "steps.json")
            for step in steps:
                if "page" in step:
                    step["page"]["notice"] = None
            # An empty database alone cannot establish the specific false-success contract.
            expect_unknown(evaluate(Contract(**load_json(folder / "contract.json")),
                                    load_json(folder / "before.json"), steps, lambda: load_json(folder / "after.json"),
                                    execution=load_json(folder / "execution.json")))
    elif case_id == "DEV-05":
        assert [r["item_no"] for r, old in zip(checks[failed_key]["actual"], checks[failed_key]["expected"], strict=True)
                if r != old] == [105]
    elif case_id == "DEV-06":
        assert checks[failed_key]["actual"] == {"duplicates": [105], "missing": [108], "extra": []}


@pytest.mark.parametrize("case_id", tuple(FAMILIES))
@pytest.mark.parametrize("scenario", ("empty", "partial", "wrong-target"))
def test_live_execution_controls(batch, case_id, scenario):
    folder, result = batch[1](case_id, scenario)
    expect_unknown(result, "agent_action_error" if scenario == "wrong-target" else None)
    assert not (folder / "after.json").exists(), "A failed trigger must stop the checker before business reads"
    # Independent maintenance probe demonstrates that absence of a write is not itself a product failure.
    actual = snapshot(folder.name)
    save_json(folder / "control-observation.json", {"run_id": folder.name, "rows": actual})
    if scenario == "empty" or (scenario == "partial" and case_id != "DEV-04"):
        assert len(actual) == 8
    if case_id == "DEV-04" and scenario == "partial":
        assert len(actual) == 9 and len(load_json(folder / "pair.json")) == 2
    if case_id == "DEV-05" and scenario == "wrong-target":
        assert next(r for r in actual if r["item_no"] == 105)["status"] == "已完成"


def copied_control(batch, folder, name, *, change=None, unavailable=False):
    root, _, ledger = batch
    target = root / "controls" / name / folder.name
    target.mkdir(parents=True)
    for file in ("contract.json", "execution.json", "before.json", "steps.json", "pair.json", "after.json"):
        if (folder / file).is_file():
            save_json(target / file, load_json(folder / file))
    if change is not None:
        change(target)
    if unavailable:
        def read():
            # The port is reserved but not listening. PyMySQL actually attempts a read-only connection.
            with socket.socket() as reserved, pytest.MonkeyPatch.context() as patch:
                reserved.bind(("127.0.0.1", 0))
                patch.setenv("ACCEPTANCE_MYSQL_PORT", str(reserved.getsockname()[1]))
                facts = read_facts(folder.name)
            assert facts["status"] == "unavailable"
            save_json(target / "after.json", facts)
            return facts
        result = check_directory(target, read_after=read)
    else:
        result = check_directory(target)
    save_json(target / "result.json", result)
    # These independent copies have their own missing/unavailable facts and keep the source run intact.
    files = [file_record(target, folder.name, name) for name in KINDS if (target / name).is_file()]
    save_manifest(target, files, purpose="control")
    assert check_archive(target) == result
    ledger.append({"case": result["case_id"], "scenario": name, "run_id": folder.name,
                   "verdict": result["verdict"], "reason": result["reason"],
                   "result": (target / "result.json").relative_to(root).as_posix()})
    return result


def test_missing_essential_evidence(normal, batch):
    folder, original = normal

    def omit(target):
        if original["case_id"] == "DEV-04":
            save_json(target / "pair.json", load_json(target / "pair.json")[:-1])
            return
        steps = load_json(target / "steps.json")
        if original["case_id"] in ("DEV-03", "DEV-06"):
            del steps[-1]["page"]["rows"]
        else:
            del next(s for s in steps if s["action"] == "submit")["requests"][0]["response_status"]
        save_json(target / "steps.json", steps)

    expect_unknown(copied_control(batch, folder, "missing-evidence", change=omit), "missing_evidence")
    assert check_directory(folder) == original


def test_unavailable_read_channel(normal, batch):
    result = copied_control(batch, normal[0], "read-unavailable", unavailable=True)
    expect_unknown(result, "environment_error")
    assert next(c for c in result["checks"] if c["key"] == "trigger")["status"] == "PASS"


def test_mixed_run_and_unfinished_evidence(normal):
    folder, _ = normal
    contract = Contract(**load_json(folder / "contract.json"))
    before = load_json(folder / "before.json")
    steps = load_json(folder / "steps.json")
    execution = load_json(folder / "execution.json")

    def no_read():
        pytest.fail("The checker accessed the database before establishing the trigger")

    other = "e17cac7a-20c5-4a01-ac4a-5a6ef0911111"
    for record, log, actions in [
        (before, execution, [dict(steps[0], run_id=other), *steps[1:]]),
        (dict(before, run_id=other), execution, steps),
        (before, execution, steps[:-1]),
        (before, execution, [dict(steps[0], step_id=2), *steps[1:]]),
        (before, dict(execution, case_version="other"), steps),
        (before, dict(execution, state="interrupted"), steps),
    ]:
        expect_unknown(evaluate(contract, record, actions, no_read, execution=log))


def assert_pair_timing_and_form_binding(folder):
    contract = Contract(**load_json(folder / "contract.json"))
    events = load_json(folder / "pair.json")
    args = (contract, load_json(folder / "before.json"), load_json(folder / "steps.json"),
            lambda: pytest.fail("Unproven pair reached the database"))
    execution = load_json(folder / "execution.json")
    for key, value in (("time_ns", events[0]["time_ns"] + 2_100_000_000), ("form_ref", "different"),
                       ("payload_digest", "different"), ("request_id", events[0]["request_id"])):
        changed = deepcopy(events)
        second = [e for e in changed if e["event"] == "accepted"][1]
        second[key] = value
        expect_unknown(evaluate(*args, execution=execution, pair_events=changed))


def test_short_create_path_with_independent_evidence(browser, fixture_url, batch, tmp_path):
    session = prepare()
    port = urlsplit(fixture_url).port or 80
    contract = Contract("DEV-01", session.run_id, port)
    folder = batch[0] / "alternate" / session.run_id
    folder.mkdir(parents=True)
    save_json(folder / "contract.json", contract.manifest())
    save_json(folder / "before.json", read_facts(session.run_id))
    # The form already displays the requested project, status and priority.
    with browser_session(browser, port, session, contract.title) as actions:
        steps = [actions.act("open", "/items/new"), actions.act("fill", "标题", contract.title),
                 actions.act("submit", "创建"), actions.act("refresh")]
    save_json(folder / "steps.json", steps)
    save_json(folder / "execution.json", {**contract.manifest(), "state": "finished", "step_count": len(steps)})
    save_json(folder / "after.json", read_facts(session.run_id))
    result = check_directory(folder)
    assert result["verdict"] == "PASS", result
    save_json(folder / "result.json", result)
    for key, replacement in (("run_id", "foreign"), ("case_version", "unknown")):
        other = tmp_path / key / session.run_id
        other.mkdir(parents=True)
        save_json(other / "contract.json", {**contract.manifest(), key: replacement})
        expect_unknown(check_directory(other), "invalid_case")
    assert check_directory(folder) == result


@pytest.mark.parametrize(("case_id", "verdict"), [("DEV-03", "FAIL"), ("DEV-06", "INCONCLUSIVE")])
def test_only_predefined_first_page_violation_can_fail_early(browser, fixture_url, batch, case_id, verdict):
    folder, report = run_case(browser, urlsplit(fixture_url).port or 80, case_id, fault=True, exercise="partial",
                              output=batch[0] / "early")
    assert report["verdict"] == verdict
    assert any(c["status"] == "NOT_EVALUATED" for c in report["checks"])
    assert check_directory(folder) == report


def test_read_only_workflow_cannot_submit_and_create_cannot_pair(browser, fixture_url):
    port = urlsplit(fixture_url).port or 80
    session = prepare()
    before = snapshot(session.run_id)
    for workflow, action in (("create", "pair"), ("edit", "pair"), ("filter", "submit")):
        with browser_session(browser, port, session, "", workflow=workflow) as tool:
            assert tool.act(action, "创建")["reason"] == "action_or_target_not_allowed"
    assert snapshot(session.run_id) == before


def test_command_entry_points(batch, fixture_url):
    root = batch[0]
    command = Path(sys.executable).with_name("acceptance-fixture")
    for flags, verdict, code in (([], "PASS", 0), (["--variant", "fault"], "FAIL", 1),
                                 (["--exercise", "partial"], "INCONCLUSIVE", 2)):
        run = subprocess.run([command, "run-case", "DEV-01", "--root", str(root / "cli"),
                              "--port", str(urlsplit(fixture_url).port or 80), *flags],
                             capture_output=True, text=True, timeout=130, check=False)
        assert run.returncode == code, run.stdout
        output = json.loads(run.stdout)
        result_file = Path(output["result_file"])
        replay = subprocess.run([command, "check-run", str(result_file.parent)],
                                capture_output=True, text=True, timeout=10, check=False)
        assert replay.returncode == code and json.loads(replay.stdout) == load_json(result_file)
        assert output["verdict"] == verdict
