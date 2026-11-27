"""Maintenance-side evidence files. Replay reads observations without opening a browser."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from .checker import evaluate
from .contracts import CHECKER_VERSION, Contract
from .evidence import ARCHIVE_VERSION, EvidenceError, verified_bytes


def save_json(path: Path, data):
    pending = None
    try:
        with NamedTemporaryFile("w", dir=path.parent, prefix=f".{path.stem}-", encoding="utf-8", delete=False) as out:
            pending = Path(out.name)
            json.dump(data, out, ensure_ascii=False, indent=2)
            out.write("\n")
        pending.replace(path)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


def load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None


def save_manifest(folder, files, *, purpose="run"):
    manifest = {"run_id": folder.name, "version": ARCHIVE_VERSION, "purpose": purpose, "files": files}
    save_json(folder / "manifest.json", manifest)
    if load_json(folder / "manifest.json") != manifest:
        raise EvidenceError("证据清单未完整保存")


def cancelled_result(result):
    return {**result, "verdict": "INCONCLUSIVE", "reason": "cancelled",
            "summary": "运行已取消。已完成的检查仍可查看，网站上已发生的变更不会自动撤销。"}


def check_directory(folder: Path, *, read_after=None):
    try:
        manifest = load_json(folder / "contract.json")
        contract = Contract(**manifest)
        if str(UUID(folder.name)) != contract.run_id or folder.name != contract.run_id:
            raise ValueError("Run directory mismatch")
    except (TypeError, ValueError, AttributeError):
        return {"run_id": folder.name, "case_id": None, "checker_version": CHECKER_VERSION,
                "verdict": "INCONCLUSIVE", "reason": "invalid_case", "checks": [
                    {"key": "binding", "expected": "支持的冻结合同及其运行目录", "actual": "登记缺失、版本未知或运行不符",
                     "status": "INCONCLUSIVE", "reason": "invalid_case", "evidence": ["contract.json"]},
                    {"key": "business", "expected": "完整业务检查", "actual": "前置证据不足，未执行",
                     "status": "NOT_EVALUATED", "reason": None, "evidence": []},
                ]}
    return evaluate(contract, load_json(folder / "before.json"), load_json(folder / "steps.json"),
                    read_after if read_after is not None else lambda: load_json(folder / "after.json"),
                    execution=load_json(folder / "execution.json"), pair_events=load_json(folder / "pair.json"))


def check_archive(folder: Path):
    """Offline CLI replay. A P2.5 folder predates checksums and retains its original rules."""
    execution = load_json(folder / "execution.json")
    if not ((isinstance(execution, dict) and "archive_version" in execution) or (folder / "manifest.json").exists()):
        return check_directory(folder)
    try:
        manifest = load_json(folder / "manifest.json")
        if (not isinstance(manifest, dict) or manifest.get("version") != ARCHIVE_VERSION
            or manifest.get("run_id") != folder.name or not isinstance(manifest.get("files"), list)):
            raise EvidenceError("证据清单缺失或不属于本次运行")
        required = {"contract.json", "before.json", "execution.json", "steps.json", "result.json"}
        seen = set()
        for entry in manifest["files"]:
            name = entry["evidence_id"]
            if entry["run_id"] != folder.name or name in seen or name == "manifest.json":
                raise EvidenceError("证据清单的归属或条目无效")
            verified_bytes(folder, entry)
            seen.add(name)
        if not required <= seen:
            raise EvidenceError("证据清单缺少必要文件")
        result = check_directory(folder)
        if manifest.get("purpose") == "cancelled":
            result = cancelled_result(result)
        if result != load_json(folder / "result.json"):
            raise EvidenceError("已保存结论与当时的证据不一致")
        return result
    except (KeyError, TypeError, OSError, EvidenceError) as error:
        detail = str(error) if isinstance(error, EvidenceError) else "证据清单或文件无法读取"
        return {"run_id": folder.name, "case_id": execution.get("case_id") if isinstance(execution, dict) else None,
                "checker_version": CHECKER_VERSION, "verdict": "INCONCLUSIVE", "reason": "missing_evidence",
                "summary": detail, "checks": [
                    {"key": "evidence_integrity", "expected": "本次运行的证据完整", "actual": detail,
                     "status": "INCONCLUSIVE", "reason": "missing_evidence", "evidence": ["manifest.json"]},
                    {"key": "business", "expected": "独立核对业务结果", "actual": "前置证据不足，未执行",
                     "status": "NOT_EVALUATED", "reason": None, "evidence": []}]}
