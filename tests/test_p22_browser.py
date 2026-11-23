"""P2.2 normal-site checks against a running service and the real project MySQL.

The runner starts the service separately. Set P2_E2E=1 to enable these checks;
once enabled, missing services, browser libraries, or database access are failures.
"""

from __future__ import annotations

import os
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("P2_E2E") != "1",
    reason="Set P2_E2E=1 with the project MySQL and fixture service running",
)

BASE_URL = os.environ.get("P2_FIXTURE_URL", "http://127.0.0.1:8072").rstrip("/")
FIELDS = ("item_no", "title", "project", "status", "priority")
SEED = [
    dict(zip(FIELDS, values, strict=True))
    for values in (
        (101, "撰写说明", "Alpha", "待办", "高"),
        (102, "核对截图", "Alpha", "已完成", "高"),
        (103, "整理资料", "Beta", "待办", "高"),
        (104, "修订报告", "Alpha", "待办", "低"),
        (105, "检查表单", "Alpha", "待办", "高"),
        (106, "补充用例", "Alpha", "进行中", "高"),
        (107, "梳理流程", "Alpha", "待办", "高"),
        (108, "保存录屏", "Alpha", "待办", "高"),
    )
]


def _prepare(run_id=None):
    from acceptance_fixture.control import prepare

    return prepare(run_id)


def _snapshot(run_id):
    from acceptance_fixture.control import snapshot

    return sorted(
        ({field: row[field] for field in FIELDS} for row in snapshot(run_id)),
        key=lambda row: row["item_no"],
    )


def _goto(page, path, expected_status=200):
    response = page.goto(urljoin(BASE_URL + "/", path))
    assert response is not None
    assert response.status == expected_status


def _row_numbers(page):
    return [
        int(row.get_attribute("data-item-no"))
        for row in page.locator("tbody tr[data-item-no]").all()
    ]


def _create(page, title, *, project="Beta", status="进行中", priority="低"):
    _goto(page, "/")
    page.get_by_role("link", name="创建事项", exact=True).click()
    form = page.locator("#item-form")
    form.get_by_label("标题", exact=True).fill(title)
    form.get_by_label("项目", exact=True).select_option(label=project)
    form.get_by_label("状态", exact=True).select_option(label=status)
    form.get_by_label("优先级", exact=True).select_option(label=priority)
    with page.expect_response(
        lambda response: response.request.method == "POST"
        and urlsplit(response.url).path == "/items"
    ) as submitted:
        form.get_by_role("button", name="创建", exact=True).click()
    assert submitted.value.status == 303
    page.wait_for_url(lambda url: urlsplit(url).path == "/")


def _form_payload(page, *, title):
    form = page.locator("#item-form")
    payload = {
        field.get_attribute("name"): field.input_value()
        for field in form.locator("input[type=hidden][name]").all()
    }
    payload.update(title=title, project="Beta", status="待办", priority="低")
    return payload


def test_create_survives_refresh_and_literal_title_search(open_page):
    from playwright.sync_api import expect

    session = _prepare()
    assert _snapshot(session.run_id) == SEED
    page = open_page(session)
    title = f"新增验收-{session.run_id}-%_"

    _create(page, title)
    response = page.reload()
    assert response is not None and response.status == 200

    actual = _snapshot(session.run_id)
    assert [row for row in actual if row["item_no"] <= 108] == SEED
    added = [row for row in actual if row["item_no"] > 108]
    assert len(added) == 1
    expected = {
        "item_no": added[0]["item_no"],
        "title": title,
        "project": "Beta",
        "status": "进行中",
        "priority": "低",
    }
    assert added[0] == expected
    row = page.locator(f'tr[data-item-no="{expected["item_no"]}"]')
    for field in FIELDS[1:]:
        expect(row.locator(f'[data-field="{field}"]')).to_have_text(expected[field])

    # A title search is literal: SQL LIKE wildcards must not reveal all seed rows.
    for needle in ("%", "_"):
        _goto(page, "/")
        form = page.locator("#filter-form")
        form.locator('[name="title"]').fill(needle)
        form.get_by_role("button", name="筛选", exact=True).click()
        expect(page.locator("tbody tr[data-item-no]")).to_have_count(1)
        assert _row_numbers(page) == [expected["item_no"]]
        expect(page.get_by_role("link", name="下一页", exact=True)).to_have_count(0)
    assert _snapshot(session.run_id) == actual


def test_edit_only_t101_then_filter_exact_pages(open_page):
    from playwright.sync_api import expect

    session = _prepare()
    before = _snapshot(session.run_id)
    assert before == SEED
    page = open_page(session)
    _goto(page, "/")
    page.get_by_role("link", name="修改 T101 撰写说明", exact=True).click()
    form = page.locator("#item-form")
    expect(form.get_by_label("标题", exact=True)).to_have_value("撰写说明")
    form.get_by_label("状态", exact=True).select_option(label="已完成")
    with page.expect_response(
        lambda response: response.request.method == "POST"
        and urlsplit(response.url).path == "/items/101/edit"
    ) as submitted:
        form.get_by_role("button", name="保存修改", exact=True).click()
    assert submitted.value.status == 303
    page.wait_for_url(lambda url: urlsplit(url).path == "/")
    response = page.reload()
    assert response is not None and response.status == 200
    expect(page.locator('#item-T101 [data-field="status"]')).to_have_text("已完成")
    expected = [dict(row) for row in before]
    expected[0]["status"] = "已完成"
    assert _snapshot(session.run_id) == expected

    _goto(page, "/")
    filters = page.locator("#filter-form")
    filters.get_by_label("项目", exact=True).select_option(label="Alpha")
    filters.get_by_label("状态", exact=True).select_option(label="待办")
    filters.get_by_label("优先级", exact=True).select_option(label="高")
    filters.get_by_role("button", name="筛选", exact=True).click()
    expect(page.locator("tbody tr[data-item-no]")).to_have_count(2)
    assert _row_numbers(page) == [105, 107]
    page.get_by_role("link", name="下一页", exact=True).click()
    expect(page.locator("tbody tr[data-item-no]")).to_have_count(1)
    assert _row_numbers(page) == [108]
    expect(page.get_by_role("link", name="下一页", exact=True)).to_have_count(0)
    for label, value in (("项目", "Alpha"), ("状态", "待办"), ("优先级", "高")):
        expect(page.locator("#filter-form").get_by_label(label, exact=True)).to_have_value(value)
    page.get_by_role("link", name="上一页", exact=True).click()
    expect(page.locator("tbody tr[data-item-no]")).to_have_count(2)
    assert _row_numbers(page) == [105, 107]
    assert _snapshot(session.run_id) == expected


def test_session_required_and_forged_run_id_cannot_cross_runs(open_page):
    from playwright.sync_api import expect

    first, second = _prepare(), _prepare()
    page_a, page_b = open_page(first), open_page(second)
    private_title = f"A专有-{first.run_id}"
    _create(page_a, private_title)
    first_after = _snapshot(first.run_id)
    assert len(first_after) == 9
    assert _snapshot(second.run_id) == SEED

    anonymous = open_page()
    _goto(anonymous, "/?" + urlencode({"run_id": first.run_id}), expected_status=401)
    expect(anonymous.get_by_text("测试会话不可用", exact=True)).to_be_visible()
    response = anonymous.request.post(
        urljoin(BASE_URL + "/", "items"),
        form={"run_id": first.run_id, "title": "不应保存"},
        max_redirects=0,
    )
    assert response.status == 401

    # Reuse A's real post-create search URL, but authenticate as B and forge A's ID.
    parts = urlsplit(page_a.url)
    query = dict(parse_qsl(parts.query))
    query["run_id"] = first.run_id
    forged_url = urlunsplit(parts._replace(query=urlencode(query)))
    _goto(page_b, forged_url)
    expect(page_b.locator("tbody tr[data-item-no]")).to_have_count(0)
    expect(page_b.locator("body")).not_to_contain_text(private_title)

    _goto(page_b, "/items/new")
    own_title = f"B专有-{second.run_id}"
    payload = _form_payload(page_b, title=own_title)
    payload["run_id"] = first.run_id
    response = page_b.request.post(
        urljoin(BASE_URL + "/", "items"), form=payload, max_redirects=0
    )
    assert response.status == 303
    _goto(page_b, response.headers["location"])
    expect(page_b.locator('tbody [data-field="title"]')).to_have_text(own_title)
    assert _snapshot(first.run_id) == first_after
    second_after = _snapshot(second.run_id)
    assert [row for row in second_after if row["item_no"] <= 108] == SEED
    added = [row for row in second_after if row["item_no"] > 108]
    assert len(added) == 1 and added[0]["title"] == own_title

    _goto(page_b, f'/items/{added[0]["item_no"]}/edit?' + urlencode({"run_id": first.run_id}))
    expect(page_b.locator("#item-form").get_by_label("标题", exact=True)).to_have_value(own_title)
    expect(page_b.locator("body")).not_to_contain_text(private_title)


def test_reset_restores_seed_and_revokes_old_cookie(open_page):
    from playwright.sync_api import expect

    original = _prepare()
    old_page = open_page(original)
    _create(old_page, f"重置前-{original.run_id}")
    assert len(_snapshot(original.run_id)) == 9
    _goto(old_page, "/items/new")
    stale_form = _form_payload(old_page, title="旧会话不应写入")

    replacement = _prepare(original.run_id)
    assert replacement.run_id == original.run_id
    assert _snapshot(original.run_id) == SEED
    response = old_page.reload()
    assert response is not None and response.status == 401
    expect(old_page.get_by_text("测试会话不可用", exact=True)).to_be_visible()
    response = old_page.request.post(
        urljoin(BASE_URL + "/", "items"), form=stale_form, max_redirects=0
    )
    assert response.status == 401

    new_page = open_page(replacement)
    _goto(new_page, "/")
    expect(new_page.locator("tbody tr[data-item-no]")).to_have_count(2)
    assert _row_numbers(new_page) == [101, 102]
    assert _snapshot(original.run_id) == SEED
