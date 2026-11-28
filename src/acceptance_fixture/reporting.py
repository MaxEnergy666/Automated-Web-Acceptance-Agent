"""Render a run from MySQL, checking its archived inputs independently of the practice site."""

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from jinja2 import Environment, PackageLoader, select_autoescape
from jinja2.exceptions import TemplateError

from .eval_cases import CASES
from .evidence import KINDS, EvidenceError, verified_bytes
from .records import RecordError

TITLES = {"DEV-01": "新建事项后确认保存", "DEV-02": "修改事项后刷新", "DEV-03": "组合筛选与翻页",
          "DEV-04": "同一表单连续提交", "DEV-05": "只修改指定事项", "DEV-06": "核对跨页重复与遗漏"}
LABELS = {
    "PASS": "通过", "FAIL": "发现问题", "INCONCLUSIVE": "无法判断", "NOT_EVALUATED": "未执行",
    "binding": "运行与步骤归属", "initial": "初始事项", "trigger": "实际操作", "readback": "独立读取",
    "target": "指定事项", "other_items": "其他事项", "refreshed_target": "刷新后的目标",
    "saved_count": "实际保存条数", "saved_fields": "保存的字段", "saved_form": "同一张表单",
    "visible_count": "刷新后可见条数", "refreshed_matches_database": "页面与保存记录",
    "read_only": "原始事项保持一致", "visible_fields_and_filters": "筛选条件与可见内容",
    "page_order": "逐页编号与顺序", "reported_totals": "各页显示总数", "membership": "重复和遗漏",
    "record_state": "独立读取的事项", "refreshed_list": "刷新后的事项",
    "list_view_1": "第一次列表观察", "list_view_2": "第二次列表观察", "list_view_3": "第三次列表观察",
    "agent_execution": "模型执行与交验", "budget_exceeded": "达到运行上限", "cancelled": "已取消",
    "business": "业务结果", "remaining_business_checks": "剩余检查",
    "invalid_case": "用例不符", "missing_evidence": "缺少证据", "agent_action_error": "操作有误",
    "environment_error": "运行环境异常", "product_defect": "网站结果有误",
    "queued": "等待执行", "running": "执行中", "verifying": "核验中", "finished": "已完成",
    "cancel_requested": "正在取消", "worker_lost": "执行进程失联",
    "interrupted": "已中断", "failed": "执行失败", "ok": "完成", "uncertain": "待确认",
    "open": "打开页面", "observe": "查看页面", "click": "点击", "fill": "填写", "select": "选择",
    "submit": "提交", "pair": "连续提交", "filter": "筛选", "refresh": "刷新",
    "contract.json": "验收要求", "execution.json": "执行登记", "steps.json": "浏览器步骤",
    "before.json": "执行前数据", "after.json": "执行后数据", "pair.json": "两次提交的到达记录",
    "write-observation.json": "写入核对", "result.json": "原始判定", "page.png": "页面截图", "trace.zip": "浏览器轨迹",
    "manifest.json": "证据清单", "agent.json": "模型操作与用量",
    "retrieval.json": "资料检索记录", "lookup": "查询资料",
    "model_no_tool": "模型未选择操作", "unknown_tool": "工具未获授权",
    "action_or_target_not_allowed": "动作或目标未获授权", "invalid_tool_arguments": "操作参数无效",
    "target_outside_task": "所选事项超出任务范围", "value_outside_task": "所填内容超出任务范围",
    "multiple_tool_calls": "一轮请求了多个操作", "model_timeout": "模型响应超时",
    "ready_for_verification": "已完成操作，等待交验",
}
ENV = Environment(loader=PackageLoader("acceptance_fixture", "templates"), autoescape=select_autoescape(["html"]))
ENV.filters["label"] = lambda value: LABELS.get(value, value or "—")


def formatted(value):
    if isinstance(value, str):
        return value
    if value == []:
        return "无"
    if isinstance(value, list) and all(isinstance(r, dict) and "item_no" in r and "title" in r for r in value):
        return "\n".join(f"T{r['item_no']}  " + " · ".join(str(r.get(k, "")) for k in
                         ("title", "project", "status", "priority")) for r in value)
    return json.dumps(value, indent=2, ensure_ascii=False)


ENV.filters["readable"] = formatted


def changed_fields(check):
    if check["status"] != "FAIL" or check["check_key"] not in ("target", "other_items", "refreshed_target"):
        return []
    actual = {r["item_no"]: r for r in check["actual"]}
    changes = []
    for row in check["expected"]:
        item = row["item_no"]
        if item not in actual:
            changes.append(f"缺少 T{item}。")
            continue
        for key, label in (("title", "标题"), ("project", "项目"), ("status", "状态"), ("priority", "优先级")):
            if row[key] != actual[item][key]:
                changes.append(f"T{item} 的{label}应为“{row[key]}”，实际为“{actual[item][key]}”。")
    return changes


def report_view(records, run_id, directory=None, *, live=False):
    data = records.details(run_id)
    run = data["run"]
    for check in data["checks"]:
        check["differences"] = changed_fields(check)
    folder = Path(directory) if directory is not None else Path(run["directory"])
    if folder.name != run_id or folder.is_symlink() or folder.resolve().name != run_id:
        raise RecordError("报告目录与运行编号不符")
    errors = {}
    agent_usage = retrieval = write_effects = None
    for entry in data["files"]:
        try:
            contents = verified_bytes(folder, entry)
            if entry["evidence_id"] == "agent.json":
                agent_usage = json.loads(contents)
            if entry["evidence_id"] == "retrieval.json":
                retrieval = json.loads(contents)
            if entry["evidence_id"] == "write-observation.json":
                observed = json.loads(contents)
                if isinstance(observed, dict) and "phase" in observed:
                    write_effects = observed
        except (OSError, ValueError) as error:
            errors[entry["evidence_id"]] = str(error) if isinstance(error, EvidenceError) else "文件不可读取"
    recorded_display = LABELS[run["verdict"]]
    if run["state"] == "cancelled" or (run["verdict"] == "NOT_EVALUATED" and run["state"] != "finished"):
        recorded_display = LABELS[run["state"]]
    parent = None
    if run["rerun_of"]:
        old = records.get(run["rerun_of"])
        parent = f"/runs/{run['rerun_of']}/" if live else Path(
            os.path.relpath(Path(old["directory"]) / "report.html", folder)).as_posix()
    return {**data, "folder": folder, "errors": errors, "display": "证据失效" if errors else recorded_display,
            "recorded_display": recorded_display, "agent_usage": agent_usage,
            "retrieval": retrieval, "write_effects": write_effects,
            "title": CASES[run["case_id"]].name if run["case_id"] in CASES else TITLES[run["case_id"]],
            "live": live, "parent": parent, "prefix": "files/" if live else "",
            "generated": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "hashes": {e["relative_path"]: e["sha256"] for e in data["files"]}}


def render_report(view):
    return ENV.get_template("report.html").render(**view)


def build_report(records, run_id, directory=None):
    view = report_view(records, run_id, directory)
    folder = view["folder"]
    original = folder.resolve() == Path(view["run"]["directory"])
    path = folder / "report.html"
    temporary = None
    try:
        payload = render_report(view).encode("utf-8")
        with NamedTemporaryFile(dir=folder, prefix=".report-", delete=False) as tmp:
            temporary = Path(tmp.name)
            tmp.write(payload)
        if original:
            records.publish_report(run_id, temporary, hashlib.sha256(payload).hexdigest())
        else:
            temporary.replace(path)
    except (OSError, TemplateError) as error:
        message = f"报告生成失败（{type(error).__name__}）"
        if original:
            records.report_failed(run_id, message)
        return {"report_state": "failed", "report_error": message}
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {"report_state": "ready", "report_file": str(path), "display": view["display"],
            "invalid_evidence": list(view["errors"])}


def create_report_app(*, lifespan=None, documentation=False):
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import HTMLResponse, Response

    from .records import record_store

    app = FastAPI(docs_url="/docs" if documentation else None, redoc_url=None, lifespan=lifespan,
                  openapi_url="/openapi.json" if documentation else None)
    headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}

    @app.get("/runs/{run_id}/")
    def show(run_id: str):
        with record_store() as records:
            try:
                view = report_view(records, run_id, live=True)
                return HTMLResponse(render_report(view), headers=headers)
            except RecordError as exc:
                raise HTTPException(404, str(exc)) from exc
            except TemplateError as exc:
                records.report_failed(run_id, "报告生成失败")
                raise HTTPException(500, "报告生成失败，原始执行记录仍可重建") from exc

    @app.get("/runs/{run_id}/files/{name}")
    def evidence(run_id: str, name: str):
        if name not in KINDS:
            raise HTTPException(404, "没有登记这份证据")
        with record_store() as records:
            try:
                data = records.details(run_id)
                entry = next(e for e in data["files"] if e["relative_path"] == name)
                payload = verified_bytes(Path(data["run"]["directory"]), entry)
            except (RecordError, StopIteration) as exc:
                raise HTTPException(404, "没有登记这份证据") from exc
            except (OSError, EvidenceError) as exc:
                raise HTTPException(409, "证据失效，请重新核对运行") from exc
        mime = {"page.png": "image/png", "trace.zip": "application/zip"}.get(name, "application/json")
        return Response(payload, media_type=mime, headers=headers)

    return app
