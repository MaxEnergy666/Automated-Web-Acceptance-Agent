"""Read-only presentation of the same checks and evidence as the original report."""

from .reporting import LABELS, formatted, report_view

LOOKUP_LABELS = {
    "found": "命中", "no_evidence": "无适用资料", "conflict": "资料冲突", "disabled": "检索关闭",
    "withdrawn": "已撤回", "unavailable": "检索不可用", "lookup_budget": "达到查询上限",
}


def cited_material(retrieval):
    if retrieval is None:
        return None
    calls = []
    for call in retrieval["calls"]:
        delivered = set(call["delivered_citations"])
        calls.append({
            "query": call["query"], "status": LOOKUP_LABELS.get(call["status"], call["status"]),
            "citations": [{key: item[key] for key in ("citation", "heading", "text", "source")}
                          for item in call["selected"] if item["citation"] in delivered],
        })
    return {"snapshot": retrieval["snapshot_id"], "calls": calls}


def task_review(records, run_id):
    view = report_view(records, run_id, live=True)
    run, errors = view["run"], view["errors"]
    report = f"/runs/{run_id}/"
    files = {}
    for file in view["files"]:
        name = file["evidence_id"]
        files[name] = {"name": name, "label": LABELS.get(name, name), "error": errors.get(name),
                       "href": None if name in errors else report + "files/" + file["relative_path"]}
    checks = []
    for check in view["checks"]:
        invalid = any(ref["name"] in errors for ref in check["refs"])
        checks.append({
            "number": check["check_no"], "label": LABELS.get(check["check_key"], check["check_key"]),
            "outcome": "INCONCLUSIVE" if invalid else check["status"],
            "display": "证据失效" if invalid else LABELS[check["status"]],
            "expected": formatted(check["expected"]), "actual": formatted(check["actual"]),
            "reason": LABELS.get(check["reason"], check["reason"]), "differences": check["differences"],
            "references": check["refs"],
        })
    return {
        "title": view["title"], "state": LABELS[run["state"]], "display": view["display"],
        "outcome": "INCONCLUSIVE" if errors else "NOT_EVALUATED" if run["state"] == "cancelled" else run["verdict"],
        "summary": "保存的证据缺失或内容发生变化。" if errors else run["summary"],
        "reason": LABELS.get(run["reason"], run["reason"]), "evidence_invalid": bool(errors),
        "remaining": sum(check["status"] == "NOT_EVALUATED" for check in view["checks"]),
        "checks": checks, "files": files, "retrieval": cited_material(view["retrieval"]),
        "report": report if run["report_state"] == "ready" else None,
    }
