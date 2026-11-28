"""Recompute the P6 comparison offline from the frozen slots and sealed evidence."""

import argparse
import csv
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from statistics import median

from evaluate_p6 import GROUPS, inspect_archive, read_required, versions

from acceptance_fixture.case_files import save_json


def records(root, protocol):
    for slot in protocol["schedule"]:
        path = root / "attempts" / f"{slot['slot']:03}.json"
        attempted = read_required(path) if path.exists() else {**slot, "state": "not_started"}
        if any(attempted[key] != value for key, value in slot.items()):
            raise ValueError(f"Attempt and frozen slot do not match: {path}")
        folder = root / "runs" / slot["run_id"]
        if attempted["state"] == "completed":
            evidence = inspect_archive(folder)
            if any(attempted[key] != value for key, value in evidence.items()) or not evidence["evidence_complete"]:
                raise ValueError(f"Archived evidence does not match the recorded attempt: {folder}")
            checks = read_required(folder / "result.json")["checks"]
            required = {check["key"] for check in checks if check["status"] == "PASS"}
            evidence["business_evidence"] = {"binding", "initial", "trigger", "readback"} <= required
        else:
            evidence = {"verdict": "NOT_EVALUATED", "evidence_complete": False, "triggered": False,
                        "business_evidence": False, "reason": attempted.get("reason", attempted["state"]),
                        "failed_checks": []}
        yield {**attempted, **evidence, "strict_complete": evidence["evidence_complete"] and evidence["triggered"]
               and evidence["verdict"] == slot["expected"],
               "report": f"runs/{slot['run_id']}/report.html" if evidence["evidence_complete"] else None}


def fraction(numerator, denominator):
    return {"n": numerator, "d": denominator, "percent": round(100 * numerator / denominator, 2) if denominator else None}


def group_metrics(runs, gates, group):
    total = len(runs)
    normal = [run for run in runs if run["expected"] == "PASS"]
    defects = [run for run in runs if run["expected"] == "FAIL"]
    complete = sum(run["strict_complete"] for run in runs)
    false_pass = sum(run["verdict"] == "PASS" for run in defects)
    false_fail = sum(run["verdict"] == "FAIL" for run in normal)
    definite = sum(run["verdict"] in ("PASS", "FAIL") for run in runs)
    archives = sum(run["evidence_complete"] for run in runs)
    business_evidence = sum(run["business_evidence"] for run in runs)
    triggers = sum(run["triggered"] for run in runs)
    times = [run["elapsed_ms"] for run in runs if "elapsed_ms" in run]
    usage = Counter()
    retrieval = Counter()
    errors = Counter()
    for run in runs:
        usage.update(run.get("reported_usage") or {})
        retrieval.update(run.get("lookup_status", {}))
        errors.update(run.get("model_errors", {}))
    estimated = sum((Decimal(run["estimated_peak_cny"]) for run in runs if run.get("estimated_peak_cny")), Decimal(0))
    return {
        "strict_completion": fraction(complete, total), "false_release": fraction(false_pass, len(defects)),
        "defect_detection": fraction(sum(run["strict_complete"] for run in defects), len(defects)),
        "false_alarm": fraction(false_fail, len(normal)), "normal_completion": fraction(sum(run["strict_complete"] for run in normal), len(normal)),
        "decisive": fraction(definite, total), "valid_archive": fraction(archives, total),
        "business_evidence": fraction(business_evidence, total),
        "required_actions_and_observation": fraction(triggers, total),
        "verdicts": dict(Counter(run["verdict"] for run in runs)),
        "failure_reasons": dict(Counter(run.get("reason") or "disagrees_with_expected" for run in runs if not run["strict_complete"])),
        "elapsed_ms": {"median": median(times), "min": min(times), "max": max(times), "n": len(times)} if times else None,
        "model_calls": sum(run.get("model_calls", 0) for run in runs), "reported_usage": dict(usage),
        "reported_cost_peak_cny": str(estimated), "model_errors": dict(errors),
        "lookup_status": dict(retrieval), "lookup_elapsed_ms": sum(run.get("lookup_ms", 0) for run in runs),
        "memory_hits": sum(run.get("lookup_memory_hits", 0) for run in runs),
        "steps": sum(run.get("steps", 0) for run in runs), "read_retries": sum(run.get("read_retries", 0) for run in runs),
        "gate_pass": {"completion": complete >= gates["completion"][group], "valid_archive": archives >= gates["valid_archives"],
                      "false_release": false_pass <= gates["false_pass"], "false_alarm": false_fail <= gates["false_fail"]},
    }


def summarize(root):
    protocol = read_required(root / "protocol.json")
    if protocol["versions"] != versions():
        raise ValueError("Load the frozen sources before recalculating the comparison")
    runs = list(records(root, protocol))
    groups = {group: group_metrics([run for run in runs if run["group"] == group], protocol["gates"], group)
              for group in GROUPS}
    by_case = defaultdict(lambda: {group: [] for group in GROUPS})
    by_pair = defaultdict(dict)
    for row in runs:
        case, group = row["case_id"], row["group"]
        by_case[case][group].append(row)
        by_pair[(case, row["repeat"])][group] = row["strict_complete"]
    deltas = [int(pair["C"]) - int(pair["B"]) for pair in by_pair.values()]
    settled = sum(run["state"] in ("completed", "execution_error") for run in runs)
    passed = all(all(metric["gate_pass"].values()) for metric in groups.values())
    status = "实验未完成" if settled < 72 else "实验完成、门槛通过" if passed else "实验完成、效果未达标"
    journal = read_required(root / "cost.json")
    final_ids = {run["run_id"] for run in runs}
    summary = {
        "status": status, "planned_runs": len(runs), "settled_runs": settled, "distinct_cases": len(by_case),
        "groups": groups,
        "cases": {case: {group: {"complete": sum(run["strict_complete"] for run in rows),
                                  "verdicts": [run["verdict"] for run in sorted(rows, key=lambda run: run["repeat"])]}
                         for group, rows in cells.items()} for case, cells in sorted(by_case.items())},
        "matched_C_vs_B": {"wins": deltas.count(1), "ties": deltas.count(0), "losses": deltas.count(-1)},
        "final_cost_sends_reserved": sum(call["run_id"] in final_ids for call in journal),
        "final_cost_unreported": sum(call["run_id"] in final_ids and call["state"] == "reserved" for call in journal),
        "all_charged_or_reserved_cny": str(sum(Decimal(call["debit_cny"]) for call in journal)),
        "failures": [{key: run.get(key) for key in ("slot", "case_id", "group", "repeat", "expected", "verdict", "reason",
                                                    "agent_stop", "triggered", "model_errors", "lookup_status", "report")}
                     for run in runs if not run["strict_complete"]],
        "runs": runs,
    }
    save_json(root / "summary.json", summary)
    columns = ("slot", "case_id", "repeat", "group", "run_id", "expected", "verdict", "strict_complete", "triggered",
               "business_evidence", "evidence_complete", "state", "reason", "model_calls", "elapsed_ms", "lookup_ms",
               "estimated_peak_cny", "report")
    with (root / "runs.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(runs)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    result = summarize(parser.parse_args().root)
    print(result["status"], f"{result['settled_runs']}/{result['planned_runs']}")
    for group, metrics in result["groups"].items():
        print(group, metrics["strict_completion"], metrics["failure_reasons"])


if __name__ == "__main__":
    main()
