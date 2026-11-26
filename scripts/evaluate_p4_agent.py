"""Run the frozen P4 development comparison on an already running fixture."""

import argparse
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from tempfile import mkdtemp
from time import monotonic

from acceptance_fixture.case_files import check_archive, load_json, save_json
from acceptance_fixture.model import ModelConfig

CASES = (
    ("simple-create", "DEV-01", "normal", "", "PASS"),
    ("filter-paging", "DEV-03", "normal", "组合筛选后，下一页会保留原先条件吗？", "PASS"),
    ("confirmed-save", "DEV-01", "fault", "提交新事项后，怎样回看刚创建的事项？", "FAIL"),
)


def run_sample(command, root, expected):
    started = monotonic()
    result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=150)
    elapsed = round((monotonic() - started) * 1000)
    try:
        output = json.loads(result.stdout)
        folder = root / output["run_id"]
    except (ValueError, KeyError):
        return {"process_exit": result.returncode, "error": result.stderr[-400:], "elapsed_ms": elapsed}
    archive = check_archive(folder)
    assert archive["verdict"] == output["verdict"] and output["report_state"] == "ready"
    agent = load_json(folder / "agent.json")
    retrieval = load_json(folder / "retrieval.json")
    return {
        "report": f"{folder.name}/report.html", "run_id": folder.name,
        "verdict": archive["verdict"], "reason": archive["reason"], "complete": archive["verdict"] == expected,
        "model": agent["model"], "limits": agent["limits"], "model_calls": agent["call_count"],
        "model_tokens": agent["reported_usage"], "actions": agent["action_count"],
        "lookup_statuses": [call["status"] for call in retrieval["calls"]],
        "citations": [cite for call in retrieval["calls"] for cite in call["delivered_citations"]],
        "elapsed_ms": elapsed, "retrieval_ms": sum(call["elapsed_ms"] for call in retrieval["calls"]),
        "estimated_peak_cny": agent.get("cost", {}).get("estimated_total_peak_cny"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot_id")
    parser.add_argument("--port", default=8072, type=int)
    parser.add_argument("--rag-root", type=Path)
    args = parser.parse_args()
    model = ModelConfig.from_environment()
    if model.max_call_cny is None or model.max_call_cny > Decimal(5):
        parser.error("Configure the authorized model's CNY limit before the paid comparison.")
    parent = Path("artifacts/p4")
    parent.mkdir(parents=True, exist_ok=True)
    root = Path(mkdtemp(prefix="compare.", dir=parent))
    executable = Path(sys.executable).with_name("acceptance-fixture")
    evidence = root / "agent-comparison.json"
    summary = {"snapshot_id": args.snapshot_id, "model": model.model, "cases": []}
    print(root, flush=True)
    for i, (label, case, variant, question, expected) in enumerate(CASES):
        modes = ("baseline", "on") if i % 2 == 0 else ("on", "baseline")
        entry = {"label": label, "case": case, "variant": variant, "question": question,
                 "expected": expected, "order": modes, "runs": {}}
        summary["cases"].append(entry)
        for mode in modes:
            cmd = [executable, "run-agent", case, "--port", str(args.port), "--root", root,
                   "--variant", variant, "--rag", mode, "--reference-question", question]
            if mode == "on":
                cmd += ["--rag-snapshot", args.snapshot_id]
            if args.rag_root:
                cmd += ["--rag-root", args.rag_root]
            row = run_sample(cmd, root, expected)
            entry["runs"][mode] = row
            save_json(evidence, summary)
            print(json.dumps({"label": label, "mode": mode, **row}, ensure_ascii=False), flush=True)
    return 0 if all("verdict" in result for case in summary["cases"] for result in case["runs"].values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
