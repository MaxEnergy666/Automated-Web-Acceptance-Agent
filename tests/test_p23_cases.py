"""Characterize known development variants from real browser and independent database facts."""

import json
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from playwright.sync_api import expect
from sqlalchemy import text

from acceptance_fixture.conditions import Fault
from acceptance_fixture.config import connect
from acceptance_fixture.control import prepare, snapshot

pytestmark = pytest.mark.skipif(os.environ.get("P23_E2E") != "1", reason="Run scripts/verify-p23.sh")

CASES = (
    ("DEV-01", Fault.CREATE_NOT_SAVED, "not_saved"),
    ("DEV-02", Fault.EDIT_NOT_SAVED, "only_displayed"),
    ("DEV-03", Fault.IGNORE_STATUS, "wrong_filter"),
    ("DEV-04", Fault.DOUBLE_CREATE, "duplicate"),
    ("DEV-05", Fault.EDIT_WRONG_ITEM, "wrong_item"),
    ("DEV-06", Fault.REPEAT_PAGE_ITEM, "duplicate_and_missing"),
)
ITEM_FIELDS = ("title", "project", "status", "priority")
FILTERS = {"project": "Alpha", "status": "待办", "priority": "高"}
EXPECTED_FILTER_PAGES = [[101, 105], [107, 108]]


@pytest.fixture(scope="session")
def observations_folder():
    path = Path(os.environ["P23_EVIDENCE_DIR"])
    assert path.is_dir()
    return path


def open_form(page, title):
    assert page.goto("/items/new").status == 200
    form = page.locator("#item-form")
    form.get_by_label("标题", exact=True).fill(title)
    return form


def is_post(response, path):
    return response.request.method == "POST" and urlsplit(response.url).path == path


def submitted_data(response):
    return {
        key: values[0]
        for key, values in parse_qs(response.request.post_data, strict_parsing=True).items()
    }


def assert_submitted(response, expected):
    assert response.status == 303
    actual = submitted_data(response)
    assert {key: actual[key] for key in ITEM_FIELDS} == expected
    return actual


def visible_numbered_rows(page):
    return [
        int(row.get_attribute("data-item-no"))
        for row in page.locator("tbody tr[data-item-no]").all()
    ]


def submission_events(folder, run_id):
    with (folder / "submissions.ndjson").open(encoding="utf-8") as file:
        return [event for event in map(json.loads, file) if event["run_id"] == run_id]


def observed_pair(folder, run_id, submission_id):
    events = submission_events(folder, run_id)
    arrivals = sorted(
        (event for event in events if event["event"] == "accepted"),
        key=lambda event: event["time_ns"],
    )
    responses = {event["request_id"]: event for event in events if event["event"] == "response_ready"}
    assert len(events) == 4 and len(arrivals) == 2 and len(responses) == 2
    first, second = arrivals
    assert first["request_id"] != second["request_id"]
    assert first["submission_id"] == second["submission_id"] == submission_id
    assert first["payload_digest"] == second["payload_digest"]
    delay = second["time_ns"] - first["time_ns"]
    assert 0 <= delay <= 2_000_000_000
    assert second["time_ns"] <= responses[first["request_id"]]["time_ns"]
    assert second["time_ns"] <= responses[second["request_id"]]["time_ns"]
    return {
        "arrivals": 2,
        "same_submission": True,
        "arrival_gap_ms": round(delay / 1_000_000, 3),
        "second_before_first_response": True,
    }


def read_submission_ids(run_id, title):
    engine = connect("fixture_check")
    try:
        with engine.connect() as connection:
            return list(connection.execute(
                text(
                    "SELECT submission_id FROM items WHERE run_id=:run AND title=:title"
                    " ORDER BY item_no"
                ),
                {"run": run_id, "title": title},
            ).scalars())
    finally:
        engine.dispose()


def verify_creation(page, run_id, before, folder, *, paired=False):
    title = f"验收样例-{run_id}"
    form = open_form(page, title)
    expected = {"title": title, **FILTERS}
    responses = []
    if paired:
        def receive(response):
            if is_post(response, "/items"):
                responses.append(response)

        page.on("response", receive)
        try:
            result = form.evaluate("""async (form) => {
                const body = new URLSearchParams(new FormData(form)).toString();
                const submit = () => fetch(form.action, {
                    method: "POST",
                    body,
                    headers: {"Content-Type": "application/x-www-form-urlencoded"}
                }).then(response => response.status);
                return Promise.all([submit(), submit()]);
            }""")
            assert result == [200, 200]
        finally:
            page.remove_listener("response", receive)
        assert len(responses) == 2
        fields = [assert_submitted(response, expected) for response in responses]
        identical_fields = fields[0] == fields[1]
        assert identical_fields, "The two browser submissions must have identical form bodies"
        form_id, _, _ = fields[0]["submission_id"].partition(".")
        timing = observed_pair(folder, run_id, form_id)
        assert page.goto("/?" + urlencode({"title": title})).status == 200
    else:
        with page.expect_response(lambda response: is_post(response, "/items")) as submitted:
            form.get_by_role("button", name="创建", exact=True).click()
        response = submitted.value
        assert_submitted(response, expected)
        responses.append(response)
        expect(page.get_by_role("status")).to_have_text("事项已创建。")
        timing = None
        form_id = None

    assert page.reload().status == 200
    after = snapshot(run_id)
    created = [record for record in after if record["title"] == title]
    assert [record for record in after if record["title"] != title] == before
    assert [record["item_no"] for record in created] == visible_numbered_rows(page)
    assert all({key: row[key] for key in ITEM_FIELDS} == expected for row in created)

    if paired:
        assert read_submission_ids(run_id, title) == [form_id] * len(created)
        assert len(created) in (1, 2)
        deviation = "duplicate" if len(created) == 2 else None
    else:
        assert len(created) in (0, 1)
        deviation = "not_saved" if not created else None

    return deviation, {
        "post_responses": [response.status for response in responses],
        "rows_after_refresh": len(created),
        "database_rows": created,
        "original_eight_unchanged": True,
        "paired_request_observation": timing,
    }


def verify_edit(page, run_id, before):
    assert page.goto("/").status == 200
    page.get_by_role("link", name="修改 T101 撰写说明", exact=True).click()
    form = page.locator("#item-form")
    expect(form.get_by_label("标题", exact=True)).to_have_value("撰写说明")
    form.get_by_label("状态", exact=True).select_option(label="已完成")
    with page.expect_response(lambda response: is_post(response, "/items/101/edit")) as submitted:
        form.get_by_role("button", name="保存修改", exact=True).click()
    intended = {key: before[0][key] for key in ITEM_FIELDS}
    intended["status"] = "已完成"
    assert_submitted(submitted.value, intended)
    expect(page.get_by_role("status")).to_have_text("修改已保存。")
    cell = page.locator('#item-T101 [data-field="status"]')
    immediate = cell.inner_text()
    assert page.reload().status == 200
    refreshed = cell.inner_text()
    after = snapshot(run_id)
    assert [row["item_no"] for row in after] == [row["item_no"] for row in before]
    changed = {
        new["item_no"]: {key: (old[key], new[key]) for key in ITEM_FIELDS if old[key] != new[key]}
        for old, new in zip(before, after, strict=True) if old != new
    }

    if changed == {101: {"status": ("待办", "已完成")}}:
        assert immediate == refreshed == "已完成"
        deviation = None
    elif not changed:
        assert immediate == "已完成" and refreshed == "待办"
        deviation = "only_displayed"
    else:
        assert changed == {105: {"status": ("待办", "已完成")}}
        assert immediate == refreshed == "待办"
        deviation = "wrong_item"

    return deviation, {
        "valid_post_target": 101,
        "post_status": submitted.value.status,
        "immediate_status": immediate,
        "status_after_refresh": refreshed,
        "independent_database_changes": changed,
    }


def verify_filter(page, run_id, before):
    assert page.goto("/").status == 200
    form = page.locator("#filter-form")
    for field, desired in FILTERS.items():
        form.locator(f'[name="{field}"]').select_option(label=desired)
    form.get_by_role("button", name="筛选", exact=True).click()
    seed_by_id = {row["item_no"]: row for row in before}
    pages = []
    for page_number in range(1, 5):
        expect(page.locator("#page-indicator")).to_contain_text(f"第 {page_number} /")
        for field, desired in FILTERS.items():
            expect(form.locator(f'[name="{field}"]')).to_have_value(desired)
        number_match = re.fullmatch(r"共 (\d+) 条", page.locator("#result-count").inner_text())
        assert number_match is not None
        numbers = visible_numbered_rows(page)
        visible = []
        for number in numbers:
            row = page.locator(f"tr[data-item-no='{number}']")
            fields = {field: row.locator(f'[data-field="{field}"]').inner_text() for field in ITEM_FIELDS}
            assert fields == {field: seed_by_id[number][field] for field in ITEM_FIELDS}
            visible.append({"item_no": number, **fields})
        pages.append({"numbers": numbers, "rows": visible, "reported_total": int(number_match[1])})
        next_link = page.get_by_role("link", name="下一页", exact=True)
        if next_link.count() == 0:
            break
        next_link.click()
    else:
        pytest.fail("Pagination did not end within four observed pages")
    assert snapshot(run_id) == before

    numbers = [record["numbers"] for record in pages]
    totals = {record["reported_total"] for record in pages}
    if numbers == EXPECTED_FILTER_PAGES:
        assert totals == {4}
        deviation = None
    elif numbers == [[101, 102], [105, 106], [107, 108]]:
        assert totals == {6}
        deviation = "wrong_filter"
    else:
        assert numbers == [[101, 105], [105, 107]] and totals == {4}
        deviation = "duplicate_and_missing"
    return deviation, {"filters": FILTERS, "pages": pages, "database_unchanged": True}


@pytest.mark.parametrize("case_id,fault,wrong_result", CASES, ids=[case[0] for case in CASES])
@pytest.mark.parametrize("inject_fault", (False, True), ids=("normal", "fault"))
def test_observe_known_case(open_page, observations_folder, case_id, fault, wrong_result, inject_fault):
    session = prepare(fault=fault if inject_fault else Fault.NORMAL, observe_pair=case_id == "DEV-04")
    baseline = snapshot(session.run_id)
    assert [row["item_no"] for row in baseline] == list(range(101, 109))
    page = open_page(session)
    if case_id in ("DEV-01", "DEV-04"):
        deviation, facts = verify_creation(
            page, session.run_id, baseline, observations_folder, paired=case_id == "DEV-04",
        )
    elif case_id in ("DEV-02", "DEV-05"):
        deviation, facts = verify_edit(page, session.run_id, baseline)
    else:
        deviation, facts = verify_filter(page, session.run_id, baseline)

    label = "fault" if inject_fault else "normal"
    path = observations_folder / f"{case_id}-{label}.json"
    path.write_text(json.dumps({
        "case": case_id,
        "run_id": session.run_id,
        "contract": "p23-0.9",
        "prepared_variant": fault.value if inject_fault else "normal",
        "observed_result": deviation or "contract_met",
        "facts": facts,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if case_id == "DEV-01" and inject_fault:
        page.screenshot(path=observations_folder / "DEV-01-fault.png", full_page=True)
    assert deviation == (wrong_result if inject_fault else None)


def test_unsubmitted_form_and_two_distinct_forms(open_page):
    session = prepare()
    baseline = snapshot(session.run_id)
    title = f"两次独立创建-{session.run_id}"
    page = open_page(session)
    open_form(page, title)
    expect(page.get_by_role("status")).to_have_count(0)
    assert snapshot(session.run_id) == baseline
    # Different form instances are independent business actions even with equal payloads.
    for index in range(2):
        form = open_form(page, title)
        if index == 0:
            # Browser-supplied mode fields cannot enable a fault.
            form.evaluate("""form => { form.action += "?fault=BUG-01"; }""")
        with page.expect_response(lambda response: is_post(response, "/items")) as submitted:
            form.get_by_role("button", name="创建", exact=True).click()
        fields = assert_submitted(submitted.value, {"title": title, **FILTERS})
        expect(page.get_by_role("status")).to_have_text("事项已创建。")
        if index == 0:
            changed = page.request.post(
                "/items", form={**fields, "title": "重复表单的不同内容"}, max_redirects=0,
            )
            assert changed.status == 409
            assert len(snapshot(session.run_id)) == len(baseline) + 1
    identities = read_submission_ids(session.run_id, title)
    assert len(identities) == len(set(identities)) == 2
    with pytest.raises(ValueError, match="Run conditions are fixed"):
        prepare(session.run_id, fault=Fault.CREATE_NOT_SAVED)


def test_single_submission_does_not_supply_paired_evidence(open_page, observations_folder):
    session = prepare(observe_pair=True)
    page = open_page(session)
    title = f"仅一次提交-{session.run_id}"
    form = open_form(page, title)
    with page.expect_response(lambda response: is_post(response, "/items")) as submitted:
        form.get_by_role("button", name="创建", exact=True).click()
    assert_submitted(submitted.value, {"title": title, **FILTERS})
    events = submission_events(observations_folder, session.run_id)
    assert [event["event"] for event in events] == ["accepted", "response_ready"]
    elapsed = events[1]["time_ns"] - events[0]["time_ns"]
    assert elapsed >= 1_900_000_000
    assert len(read_submission_ids(session.run_id, title)) == 1
    (observations_folder / "single-submission.json").write_text(
        json.dumps({"run_id": session.run_id, "observed_arrivals": 1,
                    "paired_evidence_available": False, "wait_ms": round(elapsed / 1_000_000, 3)})
        + "\n",
        encoding="utf-8",
    )
