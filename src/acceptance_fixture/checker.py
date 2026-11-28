"""Read-only adjudication of the frozen P2 contracts. No page or preparation handle."""

import hashlib
import json
import re
from collections import Counter

from sqlalchemy.exc import SQLAlchemyError

from .contracts import (
    FIELDS,
    FILTER_PAGES,
    FILTERS,
    Contract,
    seed_rows,
)
from .eval_cases import LABELS

AGENT_STOPS = {
    "rag_withdrawn": ("environment_error", "资料快照已撤回，停止当前运行"),
    "time_budget": ("budget_exceeded", "本次运行已达到总时间上限"),
    "action_budget": ("budget_exceeded", "已用完浏览器操作次数"),
    "model_budget": ("budget_exceeded", "已用完模型调用次数"),
    "model_timeout": ("environment_error", "模型响应超时"),
    "model_auth_error": ("environment_error", "模型服务未接受当前凭据"),
    "model_rate_limited": ("environment_error", "模型服务限制了调用，请查看服务额度"),
    "model_http_error": ("environment_error", "模型服务返回错误"),
    "model_connection_error": ("environment_error", "未能连接模型服务"),
    "model_protocol_error": ("environment_error", "模型服务返回的格式无法识别"),
    "model_cost_limit": ("budget_exceeded", "模型请求无法控制在本机设定的单次费用内，已拦截"),
    "repeated_failure": ("agent_action_error", "连续出现相同的操作错误，已结束运行"),
    "read_retries_exhausted": ("environment_error", "读取重试已用完"),
    "duplicate_submit": ("agent_action_error", "重复提交被拒绝"),
    "submission_stopped": ("agent_action_error", "提交未完成，已结束操作"),
    "uncertain_write": ("missing_evidence", "提交结果待确认，已停止写入"),
    "cancelled": ("cancelled", "操作者要求取消"),
}


class Insufficient(Exception):
    def __init__(self, detail, reason="missing_evidence"):
        self.detail = detail
        self.reason = reason


def require(condition, detail, reason="missing_evidence"):
    if not condition:
        raise Insufficient(detail, reason)


def step_ref(step):
    return f"steps.json#step-{step['step_id']}"


def controls(page):
    return {c["name"]: c["value"] for c in page["controls"] if "value" in c}


def visible_rows(page):
    """An observed empty table is valid. Absent or incomplete table evidence is unknown."""
    require(isinstance(page.get("rows"), list), "缺少此页实际行记录")
    rows = []
    for row in page["rows"]:
        number = re.fullmatch(r"T([1-9][0-9]*)", row["id"])
        require(number and all(isinstance(row.get(k), str) for k in FIELDS), "页面行的编号或字段缺失")
        rows.append({"item_no": int(number[1]), **{k: row[k] for k in FIELDS}})
    return rows


def recorded_facts(facts, run_id):
    require(isinstance(facts, dict) and facts.get("run_id") == run_id, "快照缺失或属于其他运行")
    if facts.get("status") == "unavailable":
        raise Insufficient("项目的只读查询不可用", "environment_error")
    rows = facts.get("rows")
    require(facts.get("status") == "ok" and isinstance(rows, list), "缺少已完成的只读查询")
    for row in rows:
        require(type(row.get("item_no")) is int and all(isinstance(row.get(k), str) for k in FIELDS),
                "只读记录的编号或字段缺失")
    require(len({r["item_no"] for r in rows}) == len(rows), "只读快照含重复编号")
    return sorted(rows, key=lambda r: r["item_no"])


def fields_for_edit():
    return {**{k: seed_rows()[0][k] for k in FIELDS}, "status": "已完成"}


def paired_form(contract, requests, events, expected):
    require(isinstance(events, list) and len(events) == 4, "需要同次运行的两次到达和两次响应准备记录")
    refs = [r.get("form_ref") for r in requests]
    digest = hashlib.sha256(json.dumps(expected, ensure_ascii=False, sort_keys=True,
                                       separators=(",", ":")).encode()).hexdigest()
    require(isinstance(refs[0], str) and re.fullmatch("[0-9a-f]{64}", refs[0]) and refs[0] == refs[1],
            "两份浏览器请求的表单标识不一致或缺失")
    for event in events:
        require(event["run_id"] == contract.run_id and event["form_ref"] == refs[0]
                and event["payload_digest"] == digest and type(event["time_ns"]) is int,
                "服务端记录与本次运行、表单或字段不匹配")
    arrivals = sorted((e for e in events if e["event"] == "accepted"), key=lambda e: e["time_ns"])
    replies = {e["request_id"]: e["time_ns"] for e in events if e["event"] == "response_ready"}
    require(len(arrivals) == 2 and len(replies) == 2 and {e["request_id"] for e in arrivals} == set(replies),
            "两次独立到达未配对到各自的响应")
    first, second = arrivals
    gap = second["time_ns"] - first["time_ns"]
    require(0 <= gap <= 2_000_000_000 and second["time_ns"] < replies[first["request_id"]]
            and second["time_ns"] <= replies[second["request_id"]], "第二次到达超窗或没有先于首次响应")
    return {"form_ref": refs[0], "arrivals": len(arrivals), "arrival_gap_ms": round(gap / 1_000_000, 3),
            "second_before_first_response": True}


def refreshed_list(c, later, expected):
    views = []
    for i, step in enumerate(later):
        if step["status"] != "ok":
            continue
        if step["action"] == "refresh" and step.get("http_status") == 200:
            views.append((step, [step_ref(step)]))
        elif c.case_id == "DEV-01" and step["action"] == "open" and step["target"] == "/" and step.get("http_status") == 200:
            if "page" in step:
                views.append((step, [step_ref(step)]))
            elif i + 1 < len(later) and later[i + 1]["action"] == "observe" and later[i + 1]["status"] == "ok":
                views.append((later[i + 1], [step_ref(step), step_ref(later[i + 1])]))
        elif c.case_id == "DEV-01" and step["action"] == "filter" and step.get("query", {}).get("response_status") == 200:
            query = step["query"]
            if query.get("method") == "GET" and query.get("url") == c.origin + "/":
                views.append((step, [step_ref(step)]))
    require(views, "缺少提交之后重新读取列表的页面观察")
    step, refs = views[-1]
    view = step["page"]
    require(view["path"] == "/" and view["heading"] == "事项列表", "重新读取的页面不是事项列表")
    rows = visible_rows(view)
    matches = [r for r in rows if (r["item_no"] == 101 if c.family == "edit" else r["title"] == expected["title"])]
    selected = controls(view)
    focused = (selected.get("标题") == expected["title"]
               and all(selected.get(label) in ("", expected[key]) for label, key in
                       (("项目", "project"), ("状态", "status"), ("优先级", "priority")))
               and re.fullmatch(r"第 1 / [1-9][0-9]* 页 · 每页 2 条", view["page"]) is not None)
    require(matches or focused, "已访问的列表范围不足以证明目标是否可见")
    return matches, refs


def write_trigger(c, steps, events):
    edit = c.family == "edit"
    pair = c.family == "paired-fixture"
    expected = fields_for_edit() if edit else {"title": c.title, **FILTERS}
    form_path = "/items/101/edit" if edit else "/items/new"
    action = "pair" if pair else "submit"
    writes = [s for s in steps if s["action"] in ("submit", "pair")]
    require(writes, "没有本次合同要求的提交动作")
    if pair and len(writes) == 1 and writes[0]["action"] == "submit":
        raise Insufficient("实际只提交了一次，缺少第二份同表单请求")
    require(len(writes) == 1 and writes[0]["action"] == action,
            "提交次数或提交方式与任务不符", "agent_action_error")
    submitted = writes[0]
    prior = steps[:submitted["step_id"] - 1]
    later = steps[submitted["step_id"]:]
    if edit:
        links = [s for s in prior if s["action"] == "click" and str(s["target"]).startswith("修改 T")]
        require(links, "缺少选择修改对象的记录")
        require(links[-1]["target"] == "修改 T101 撰写说明", f"实际选择了 {links[-1]['target']}", "agent_action_error")
        selected = [s for s in prior if s["step_id"] > links[-1]["step_id"] and
                    s["action"] == "select" and s["target"] == "状态" and s["status"] == "ok"]
        require(selected, "缺少实际选择新状态的记录")
        require(selected[-1]["value"] == "已完成", "实际选择的新状态不符", "agent_action_error")
        last_input = selected[-1]
    else:
        typed = [s for s in prior if s["action"] == "fill" and s["target"] == "标题" and s["status"] == "ok"]
        require(typed, "缺少填写本次标题的记录")
        require(typed[-1]["value"] == c.title, "实际填写了其他标题", "agent_action_error")
        last_input = typed[-1]
    forms = [s for s in prior if s["action"] == "observe" and s["status"] == "ok"
             and s.get("page", {}).get("path") == form_path]
    require(last_input.get("page_path", form_path if forms else None) == form_path,
            "无法将填写或选择动作关联到目标表单")
    require(submitted["status"] == "ok", "本次提交或响应未确认")
    require(submitted["target"] == ("保存修改" if edit else "创建"), "提交控件与任务不符", "agent_action_error")
    require(submitted.get("completed_responses") == [200, 200] if pair else submitted.get("click_completed") is True,
            "缺少完成提交的浏览器观察")
    requests = submitted.get("requests")
    require(isinstance(requests, list) and len(requests) == (2 if pair else 1), "缺少准确数量的业务请求")
    for req in requests:
        require(req.get("method") == "POST" and req.get("url") == c.origin + (form_path if edit else "/items"),
                "业务请求的实际方法或目标地址不符")
        require(req.get("marker_matches") is True and req.get("fields") == expected, "请求未匹配本次任务字段")
        status = req.get("response_status")
        require(type(status) is int and (200 <= status < 300 or status == 303), "缺少对应业务请求的受理响应")
    timing = paired_form(c, requests, events, expected) if pair else None
    rows, page_refs = refreshed_list(c, later, expected)
    refs = [step_ref(last_input), step_ref(submitted), *page_refs]
    if edit:
        refs.insert(0, step_ref(links[-1]))
    if forms:
        refs.insert(0, step_ref(forms[-1]))
    notices = [s.get("page", {}).get("notice") for s in (submitted, *later) if s["status"] == "ok"]
    if pair:
        refs.append("pair.json")
    return {"rows": rows, "timing": timing, "create_notice": "事项已创建。" in notices,
            "requests": requests, "refs": refs}


def filter_trigger(c, steps):
    require(not any(s["action"] in ("submit", "pair") for s in steps),
            "只读筛选期间发生写入尝试", "agent_action_error")
    searches = [s for s in steps if s["action"] == "filter"]
    require(searches, "没有执行组合筛选")
    search = searches[-1]
    selected_steps = [s for s in steps[:search["step_id"] - 1] if s["action"] == "select" and s["status"] == "ok"]
    selections = {s["target"]: s.get("value") for s in selected_steps}
    labels = {"项目": "Alpha", "状态": "待办", "优先级": "高"}
    require(all(k in selections for k in labels), "三项筛选操作记录不全")
    require(all(selections[k] == v for k, v in labels.items()), "操作者设置了其他筛选条件", "agent_action_error")
    pages = [search]
    for step in steps[search["step_id"]:]:
        if step["action"] == "click" and step["target"] == "下一页":
            pages.append(step)
        else:
            require(step["action"] == "observe", "筛选结果访问顺序或条件被改变", "agent_action_error")
    observations = []
    for n, step in enumerate(pages, 1):
        require(step["status"] == "ok", "筛选或翻页动作未完成")
        query, view = step["query"], step["page"]
        require(query["method"] == "GET" and query["url"] == c.origin + "/" and query["response_status"] == 200
                and view["heading"] == "事项列表" and view["path"] == "/", "缺少同站筛选请求与实际列表页面")
        f = query["fields"]
        require(all(f.get(k) == v for k, v in FILTERS.items()) and f.get("title") == ""
                and f.get("page", "1") == str(n), "本页请求的筛选值或页码不匹配")
        displayed = controls(view)
        require(all(displayed.get(k) == v for k, v in labels.items()) and displayed.get("标题") == "",
                "无法证明各页筛选条件相同")
        number = re.fullmatch(r"第 (\d+) / (\d+) 页 · 每页 2 条", view["page"])
        count = re.fullmatch(r"共 (\d+) 条", view["count"])
        require(number and count and int(number[1]) == n and int(number[2]) >= n, "页号、页数或总数证据不完整")
        observations.append({"rows": visible_rows(view), "total": int(count[1]), "pages": int(number[2])})
    seed = {r["item_no"]: r for r in seed_rows()}
    # DEV-03 permits an early failure only for a concrete out-of-filter seed actually seen.
    early = c.case_id == "DEV-03" and any(
        row == seed.get(row["item_no"]) and any(row[k] != v for k, v in FILTERS.items())
        for page in observations for row in page["rows"]
    )
    complete = len(observations) >= 2 and all(p["pages"] == len(observations) for p in observations)
    require(complete or early, "未取得完整结果页，也未观察到已冻结的提前失败条件")
    return {"pages": observations, "complete": complete, "refs": [step_ref(s) for s in (*selected_steps, *pages)]}


class Judgment:
    def __init__(self, contract):
        self.contract = contract
        self.checks = []
        self.stage = "binding"
        self.expected = "同一冻结合同、运行编号和连续步骤"
        self.refs = ["contract.json", "steps.json"]

    def stage_as(self, key, expected, refs):
        self.stage, self.expected, self.refs = key, expected, refs

    def record(self, actual, status="PASS", reason=None):
        self.checks.append({"key": self.stage, "expected": self.expected, "actual": actual,
                            "status": status, "reason": reason, "evidence": self.refs})

    def compare(self, key, expected, actual, refs):
        self.stage_as(key, expected, refs)
        same = actual == expected
        self.record(actual, "PASS" if same else "FAIL", None if same else "product_defect")

    def finish(self):
        uncertain = next((c for c in self.checks if c["status"] == "INCONCLUSIVE"), None)
        failure = next((c for c in self.checks if c["status"] == "FAIL"), None)
        deciding = uncertain or failure
        if uncertain:
            summary = f"无法判断。{uncertain['actual']}。"
        elif failure:
            summary = {
                "saved_count": f"提交已确认，期望保存一条，独立查询得到 {failure['actual']} 条。",
                "target": "已确认提交修改 T101，独立查询得到的目标记录与要求不符。",
                "visible_fields_and_filters": "已经按要求筛选，实际页面出现不符合条件的事项。",
                "page_order": "已访问所需结果页，页面上的实际事项编号与规定顺序不符。",
            }.get(failure["key"], "实际业务结果与冻结要求不符，差异见逐项检查。")
        elif self.contract.evaluation:
            summary = "网页观察和独立数据核对均符合冻结要求。"
        else:
            summary = {"create": "提交一次，刷新可见一条，独立查询确认只保存一条，原八条一致。",
                       "edit": "T101 已完成，刷新后的页面与独立查询一致，其余七条一致。",
                       "filter": "两页均已访问，四条事项的编号、顺序和条件正确。",
                       "paired-fixture": "同一表单两次送达，独立查询确认只保存一条，刷新后可见。"}[self.contract.family]
        return {**self.contract.manifest(), "checker_version": self.contract.checker_version,
                "verdict": deciding["status"] if deciding else "PASS",
                "reason": deciding["reason"] if deciding else None, "summary": summary, "checks": self.checks}


def compare_write(j, c, after, seen):
    refs = ["after.json", *seen["refs"]]
    business = [{k: r[k] for k in ("item_no", *FIELDS)} for r in after]
    seeds = seed_rows()
    if c.family == "edit":
        target = {**seeds[0], "status": "已完成"}
        j.compare("target", [target], [r for r in business if r["item_no"] == 101], ["after.json"])
        j.compare("other_items", seeds[1:], [r for r in business if r["item_no"] != 101], ["before.json", "after.json"])
        j.compare("refreshed_target", [target], seen["rows"], refs)
        return
    created = [r for r in after if r["title"] == c.title]
    if c.family == "paired-fixture":
        require(all("form_ref" in r for r in created), "保存记录缺少用于核对同表单的列")
    if c.family == "create" and not created:
        require(seen["create_notice"], "没有观察到合同所要求的创建成功提示")
    expected = {"title": c.title, **FILTERS}
    j.compare("saved_count", 1, len(created), ["after.json"])
    j.compare("saved_fields", [expected], [{k: r[k] for k in FIELDS} for r in created], ["after.json"])
    j.compare("other_items", seeds, [r for r in business if r["title"] != c.title], ["before.json", "after.json"])
    if c.family == "paired-fixture":
        j.compare("saved_form", [seen["timing"]["form_ref"]], [r.get("form_ref") for r in created], refs)
    target_rows = [r for r in business if r["title"] == c.title]
    j.compare("refreshed_matches_database", target_rows, seen["rows"], refs)
    j.compare("visible_count", 1, len(seen["rows"]), seen["refs"])


def compare_filter(j, after, seen):
    pages = seen["pages"]
    refs = seen["refs"]
    rows = [r for p in pages for r in p["rows"]]
    expected = [101, 105, 107, 108]
    numbers = [r["item_no"] for r in rows]
    j.compare("read_only", seed_rows(), after, ["before.json", "after.json"])
    seed = {r["item_no"]: r for r in seed_rows()}
    invalid = [r["item_no"] for r in rows if r != seed.get(r["item_no"]) or any(r[k] != v for k, v in FILTERS.items())]
    j.compare("visible_fields_and_filters", [], invalid, refs)
    if not seen["complete"]:
        j.stage_as("page_order", FILTER_PAGES, refs)
        j.record("已在访问页发现违规行，其余页未核对", "NOT_EVALUATED")
        return
    j.compare("page_order", FILTER_PAGES, [[r["item_no"] for r in p["rows"]] for p in pages], refs)
    j.compare("reported_totals", [4, 4], [p["total"] for p in pages], refs)
    j.compare("membership", {"duplicates": [], "missing": [], "extra": []},
              {"duplicates": sorted(n for n, count in Counter(numbers).items() if count > 1),
               "missing": sorted(set(expected) - set(numbers)), "extra": sorted(set(numbers) - set(expected))}, refs)


def completed_actions(steps, agent):
    for step in steps:
        if step["status"] == "ok":
            continue
        if (not agent or step["status"] != "failed" or "requests" in step
            or step["action"] not in ("open", "observe", "refresh")
            or step.get("reason") not in ("action_timeout", "browser_error", "navigation_response_missing")):
            return False
        root = step.get("retry_of", step["step_id"])
        for retry in steps[step["step_id"]:root + 2]:
            if (retry.get("retry_of") != root or retry["action"] != step["action"]
                or retry["target"] != step["target"] or "requests" in retry):
                return False
            if retry["status"] == "ok":
                break
        else:
            return False
    return True


def query_filters(query):
    return {field: query[field] for field in FIELDS if query.get(field)}


def page_observation(page):
    require(page.get("path") == "/" and page.get("heading") == "事项列表", "没有观察到事项列表")
    chosen = controls(page)
    require(all(label in chosen for label in LABELS.values()), "缺少列表筛选条件的页面观察")
    require(isinstance(page.get("count"), str) and isinstance(page.get("page"), str), "缺少分页或总数观察")
    return {"filters": {key: chosen[label] for key, label in LABELS.items() if chosen[label]},
            "rows": visible_rows(page), "count": page["count"], "page": page["page"]}


def evaluation_trigger(contract, steps):
    """Require the public task's actual commands before judging site behavior."""
    profile = contract.evaluation
    writes = [step for step in steps if step["action"] in ("submit", "pair")]
    if profile.views:
        require(not writes, "只读任务发生写入尝试", "agent_action_error")
        targets = {"筛选", "上一页", "下一页", "清空筛选"}
        visits = [step for step in steps if step["target"] in targets and step["action"] in ("click", "filter")]
        require([(step["action"], step["target"]) for step in visits] == [view.action for view in profile.views],
                "缺少规定顺序的筛选或导航操作", "agent_action_error")
        for step in visits:
            query = step.get("query", {})
            require(step["status"] == "ok" and (query.get("method"), query.get("url"), query.get("response_status"))
                    == ("GET", contract.origin + "/", 200), "没有捕获成功的列表请求和响应")
        first = visits[0]["query"]["fields"]
        require(query_filters(first) == profile.views[0].filters and first.get("page", "1") == "1",
                "实际提交的筛选条件与任务不同", "agent_action_error")
        return {"visits": visits, "refs": [step_ref(step) for step in visits]}

    require(len(writes) == 1 and writes[0]["action"] == "submit", "缺少一次明确的提交或提交次数错误")
    submitted = writes[0]
    edit = profile.edit_id
    form = f"/items/{edit}/edit" if edit else "/items/new"
    expected = dict(zip(FIELDS, (contract.title, *profile.fields), strict=True))
    require(submitted["target"] == ("保存修改" if edit else "创建") and submitted.get("page_path") == form,
            "表单或提交目标不符", "agent_action_error")
    prior = steps[:submitted["step_id"] - 1]
    action = ("select", "优先级", profile.fields[2]) if edit else ("fill", "标题", contract.title)
    inputs = [step for step in prior if (step["action"], step["target"], step.get("value")) == action
              and step["status"] == "ok" and step.get("page_path") == form]
    require(inputs, "缺少目标表单上的实际输入或选择")
    if edit:
        require(any(step["action"] == "click" and step["target"] == f"修改 T{edit} {contract.title}"
                    and step["status"] == "ok" for step in prior), "未观察到选择指定事项")
    requests = submitted.get("requests", [])
    require(submitted["status"] == "ok" and submitted.get("click_completed") is True and len(requests) == 1,
            "提交或请求未确认")
    request = requests[0]
    require(request.get("method") == "POST" and request.get("url") == contract.origin + (form if edit else "/items")
            and request.get("marker_matches") is True and request.get("fields") == expected,
            "实际提交地址或字段不符", "agent_action_error")
    require(request.get("response_status") == 303, "缺少对应提交的受理响应")
    observed = [step for step in steps[submitted["step_id"]:] if step["action"] == "refresh" and step["status"] == "ok"
                and step.get("http_status") == 200 and step.get("page", {}).get("path") == "/"]
    require(observed, "缺少提交后重新读取列表的页面观察")
    view = page_observation(observed[-1]["page"])
    require(view["filters"] == {"title": contract.title}, "刷新结果范围与本次事项不匹配", "agent_action_error")
    return {"expected": expected, "visible": view["rows"],
            "refs": [step_ref(inputs[-1]), step_ref(submitted), step_ref(observed[-1])]}


def compare_evaluation(j, contract, initial, after, seen):
    profile = contract.evaluation
    if profile.views:
        j.compare("read_only", initial, after, ["before.json", "after.json"])
        rows = {row["item_no"]: row for row in initial}
        for number, (expected, visit) in enumerate(zip(profile.views, seen["visits"], strict=True), 1):
            pages = max(1, (expected.total + 1) // 2)
            actual = page_observation(visit["page"])
            actual["request_filters"] = query_filters(visit["query"]["fields"])
            j.compare(f"list_view_{number}", {"filters": expected.filters, "request_filters": expected.filters,
                      "rows": [rows[item] for item in expected.ids], "count": f"共 {expected.total} 条",
                      "page": f"第 {expected.page} / {pages} 页 · 每页 2 条"}, actual, [step_ref(visit)])
        return
    if profile.edit_id:
        updated = {"item_no": profile.edit_id, **seen["expected"]}
        expected = [updated if row["item_no"] == profile.edit_id else row for row in initial]
    else:
        expected = [*initial, {"item_no": initial[-1]["item_no"] + 1, **seen["expected"]}]
    visible = [row for row in expected if row["title"] == contract.title]
    j.compare("record_state", expected, after, ["before.json", "after.json", *seen["refs"]])
    j.compare("refreshed_list", visible, seen["visible"], seen["refs"])


def evaluate(contract: Contract, before, steps, read_after, *, execution, pair_events=None):
    """Gate independent reads on valid observations. read_after is a scoped, read-only supplier."""
    j = Judgment(contract)
    try:
        j.refs = ["contract.json", "execution.json", "steps.json"]
        require(isinstance(execution, dict) and all(execution.get(k) == v for k, v in contract.manifest().items()),
                "执行登记缺失或与冻结合同不符")
        agent = execution.get("executor") == "agent"
        require(execution.get("state") == "finished" or (agent and execution.get("state") == "interrupted"),
                "执行已中断或仍在进行", "environment_error")
        require(isinstance(steps, list) and len(steps) <= 20, "步骤文件缺失或超过合同预算")
        require(type(execution.get("step_count")) is int and execution["step_count"] == len(steps),
                "实际留存步骤数与执行登记不符")
        for index, step in enumerate(steps, 1):
            require(isinstance(step, dict) and step.get("run_id") == contract.run_id
                    and type(step.get("step_id")) is int and step["step_id"] == index,
                    "步骤编号缺失、重复、顺序错误或来自其他运行")
        j.record({"run_id": contract.run_id, "steps": len(steps)})
        j.stage_as("initial", f"{contract.dataset} 的原始记录" if contract.evaluation else "SEED-DEV-01 的八条原始记录",
                   ["before.json"])
        initial = recorded_facts(before, contract.run_id)
        require(initial == contract.initial(), "实际起点与冻结种子不一致", "invalid_case")
        j.record({"dataset": contract.dataset, "count": len(initial)})
        if agent:
            j.stage_as("agent_execution", "模型已交验且执行正常结束", ["execution.json", "agent.json"])
            stop = execution.get("agent_stop")
            reason, detail = AGENT_STOPS.get(stop, ("environment_error", "模型操作未正常结束"))
            require(stop == "handed_off" and execution["state"] == "finished", detail, reason)
            j.record("模型已交验")
        j.stage_as("trigger", "同次运行中按目标操作，且取得合同所需的请求及页面观察", ["steps.json"])
        if contract.family == "paired-fixture":
            j.refs = ["steps.json", "pair.json"]
        require(steps, "本次运行没有执行任何浏览器操作")
        if contract.evaluation:
            seen = evaluation_trigger(contract, steps)
        elif contract.family == "filter":
            seen = filter_trigger(contract, steps)
        else:
            seen = write_trigger(contract, steps, pair_events)
        require(completed_actions(steps, agent), "存在未完成的操作或不确定写入")
        j.refs = seen["refs"]
        if contract.evaluation:
            j.record({"confirmed_steps": seen["refs"]})
        elif contract.family == "filter":
            j.record({"visited_pages": len(seen["pages"])})
        else:
            observation = {"requests": seen["requests"], "refreshed_rows": seen["rows"]}
            if contract.family == "create":
                observation["creation_notice_seen"] = seen["create_notice"]
            if seen["timing"]:
                observation["server_pair"] = seen["timing"]
            j.record(observation)
        j.stage_as("readback", "本次运行事务提交后的独立只读快照", ["after.json"])
        try:
            facts = read_after()
        except (OSError, RuntimeError, SQLAlchemyError) as error:
            raise Insufficient("项目的只读查询不可用", "environment_error") from error
        after = recorded_facts(facts, contract.run_id)
        j.record({"run_id": contract.run_id, "count": len(after)})
        j.stage_as("business", "已取得全部必要业务事实", ["after.json", *seen["refs"]])
        if contract.evaluation:
            compare_evaluation(j, contract, initial, after, seen)
        elif contract.family == "filter":
            compare_filter(j, after, seen)
        else:
            compare_write(j, contract, after, seen)
    except (Insufficient, KeyError, TypeError, ValueError, AttributeError, IndexError) as error:
        detail, reason = ("观察字段缺失或格式不完整", "missing_evidence")
        if isinstance(error, Insufficient):
            detail, reason = error.detail, error.reason
        j.record(detail, "INCONCLUSIVE", reason)
        key = "remaining_business_checks" if j.stage == "business" else "business"
        j.stage_as(key, "核对保存记录及页面结果" if contract.family != "filter" else "核对已访问页的条件、编号与顺序", [])
        j.record("前置证据不足，剩余业务检查未执行", "NOT_EVALUATED")
    return j.finish()
