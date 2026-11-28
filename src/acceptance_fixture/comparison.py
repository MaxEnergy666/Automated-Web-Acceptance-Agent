"""Expose the archived P6 comparison without running or rewriting the experiment."""

import json
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from statistics import median

from .eval_cases import CASES

P6_ARCHIVE = Path(__file__).resolve().parents[2] / "artifacts" / "p6" / "run.2026-11-27"
SOURCE_TYPES = {"protocol.json": "application/json", "summary.json": "application/json", "runs.csv": "text/csv"}
GROUPS = ("A", "B", "C")
SLOT_KEYS = ("slot", "run_id", "case_id", "group", "repeat", "expected")
VERSION_KEYS = ("frozen_at_utc", "base_commit", "site", "contract", "checker", "chromium",
                "model", "published_model_revision", "snapshot")


class ComparisonArchiveError(ValueError):
    pass


def source_bytes(root, name):
    path = root / name
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError(name)
    return path.read_bytes()


def group_view(metrics, runs):
    normal = [run for run in runs if run["expected"] == "PASS"]
    faults = [run for run in runs if run["expected"] == "FAIL"]
    fractions = {
        "strict_completion": (sum(run["strict_complete"] for run in runs), len(runs)),
        "normal_completion": (sum(run["strict_complete"] for run in normal), len(normal)),
        "defect_detection": (sum(run["strict_complete"] for run in faults), len(faults)),
        "false_release": (sum(run["verdict"] == "PASS" for run in faults), len(faults)),
        "false_alarm": (sum(run["verdict"] == "FAIL" for run in normal), len(normal)),
        "valid_archive": (sum(run["evidence_complete"] for run in runs), len(runs)),
    }
    for name, count in fractions.items():
        metric = metrics[name]
        if (metric["n"], metric["d"]) != count:
            raise ComparisonArchiveError("Group figures differ from the archived runs")
    verdicts = Counter(run["verdict"] for run in runs)
    if verdicts != metrics["verdicts"]:
        raise ComparisonArchiveError("Group verdicts differ from the archived runs")
    times = [run["elapsed_ms"] for run in runs if "elapsed_ms" in run]
    elapsed = metrics["elapsed_ms"]
    if (times and (elapsed["median"] != median(times) or elapsed["n"] != len(times))) or (not times and elapsed is not None):
        raise ComparisonArchiveError("Timing figures differ from the archived runs")
    cost = metrics["reported_cost_peak_cny"]
    if not isinstance(cost, str) or not Decimal(cost).is_finite() or Decimal(cost) < 0:
        raise ComparisonArchiveError("The archived cost is unreadable")
    return {**{name: metrics[name] for name in fractions}, "verdicts": metrics["verdicts"],
            "elapsed_ms": elapsed, "reported_cost_peak_cny": cost}


def project_comparison(protocol, summary):
    slots, runs = protocol["schedule"], summary["runs"]
    repeats = protocol["repeats_per_case_group"]
    cases = {slot["case_id"]: slot["expected"] for slot in slots}
    binding = {tuple(slot[key] for key in SLOT_KEYS) for slot in slots}
    recorded = {tuple(run[key] for key in SLOT_KEYS) for run in runs}
    counts = Counter((slot["case_id"], slot["group"]) for slot in slots)
    if (len({slot["run_id"] for slot in slots}) != len(slots) or len(recorded) != len(runs) or recorded != binding or
        len(slots) != summary["planned_runs"] or len(cases) != summary["distinct_cases"] or
        len(cases) != protocol["dataset_counts"]["final"] or
        counts != {(case, group): repeats for case in cases for group in GROUPS} or
        any(slot["expected"] not in ("PASS", "FAIL") or slot["expected"] != cases[slot["case_id"]] for slot in slots)):
        raise ComparisonArchiveError("Run slots differ from the frozen protocol")
    if any(run["strict_complete"] != (run["evidence_complete"] and run["triggered"]
                                     and run["verdict"] == run["expected"]) for run in runs):
        raise ComparisonArchiveError("A completion flag differs from its archived inputs")
    settled = sum(run["state"] in ("completed", "execution_error") for run in runs)
    statuses = ("实验完成、门槛通过", "实验完成、效果未达标") if settled == len(slots) else ("实验未完成",)
    if settled != summary["settled_runs"] or summary["status"] not in statuses:
        raise ComparisonArchiveError("The stated completion differs from the archived runs")

    rows = []
    for case, expected in sorted(cases.items()):
        groups = summary["cases"][case]
        for group in GROUPS:
            samples = sorted((run for run in runs if run["case_id"] == case and run["group"] == group),
                             key=lambda run: run["repeat"])
            if ([run["repeat"] for run in samples] != list(range(1, repeats + 1)) or
                [run["verdict"] for run in samples] != groups[group]["verdicts"] or
                sum(run["strict_complete"] for run in samples) != groups[group]["complete"]):
                raise ComparisonArchiveError("Case figures differ from the archived runs")
        rows.append({"id": case, "title": CASES[case].name, "expected": expected, "groups": groups})

    outcomes = {(run["case_id"], run["repeat"], run["group"]): run["strict_complete"] for run in runs}
    differences = Counter(int(outcomes[case, repeat, "C"]) - int(outcomes[case, repeat, "B"])
                          for case in cases for repeat in range(1, repeats + 1))
    paired = summary["matched_C_vs_B"]
    if paired != {"wins": differences[1], "ties": differences[0], "losses": differences[-1]}:
        raise ComparisonArchiveError("Paired outcomes differ from the archived runs")
    versions = {key: protocol[key] for key in VERSION_KEYS}
    if (any(not isinstance(versions[key], str) for key in VERSION_KEYS
            if key not in ("snapshot", "published_model_revision")) or
        versions["published_model_revision"] is not None and not isinstance(versions["published_model_revision"], str) or
        not isinstance(versions["snapshot"]["id"], str) or not isinstance(versions["snapshot"]["index_version"], str) or
        type(versions["snapshot"]["document_count"]) is not int):
        raise ComparisonArchiveError("The frozen versions are unreadable")
    datetime.fromisoformat(versions["frozen_at_utc"])
    return {
        "status": summary["status"], "planned_runs": len(slots), "settled_runs": settled, "distinct_cases": len(cases),
        "repeats": repeats, "versions": versions,
        "groups": {group: group_view(summary["groups"][group], [run for run in runs if run["group"] == group])
                   for group in GROUPS},
        "cases": rows, "paired": paired,
    }


def read_comparison(root):
    if not (root / "protocol.json").exists() and not (root / "summary.json").exists():
        return None
    try:
        protocol = json.loads(source_bytes(root, "protocol.json"))
        summary = json.loads(source_bytes(root, "summary.json"))
        view = project_comparison(protocol, summary)
    except (KeyError, TypeError, ValueError, OSError, InvalidOperation) as error:
        raise ComparisonArchiveError("P6 归档不完整或记录不一致。") from error
    return {**view, "sources": [name for name in SOURCE_TYPES if (root / name).is_file() and not (root / name).is_symlink()]}
