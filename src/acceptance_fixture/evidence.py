"""Per-run evidence names, local file boundaries, and byte-level verification."""

import hashlib
import os
import re
from pathlib import Path

KINDS = {
    "contract.json": "contract", "execution.json": "execution", "steps.json": "steps",
    "before.json": "initial", "after.json": "readback", "pair.json": "timing",
    "write-observation.json": "readback", "result.json": "decision",
    "page.png": "screenshot", "trace.zip": "trace", "manifest.json": "manifest", "agent.json": "agent",
    "retrieval.json": "references",
}
ARCHIVE_VERSION = "p2.6-1"


class EvidenceError(ValueError):
    pass


def reference(value):
    name, anchor, suffix = value.partition("#")
    if name not in KINDS:
        raise EvidenceError("证据路径不属于本次运行")
    if not anchor:
        return name, None
    if name != "steps.json" or not re.fullmatch(r"step-[1-9][0-9]*", suffix):
        raise EvidenceError("步骤引用格式错误")
    return name, int(suffix[5:])


def local_file(folder: Path, run_id, name):
    if name not in KINDS or folder.name != run_id or folder.resolve().name != run_id or folder.is_symlink():
        raise EvidenceError("目录与证据归属不一致")
    path = folder / name
    if path.is_symlink() or not path.is_file():
        raise EvidenceError(f"{name} 缺失或不可读取")
    return path


def file_record(folder, run_id, name, step_no=None):
    path = local_file(folder, run_id, name)
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        size = os.fstat(stream.fileno()).st_size
    if not size:
        raise EvidenceError(f"{name} 为空")
    return {"run_id": run_id, "evidence_id": name, "relative_path": name, "kind": KINDS[name],
            "step_no": step_no, "byte_size": size, "sha256": digest}


def verified_bytes(folder, entry):
    if entry["evidence_id"] != entry["relative_path"]:
        raise EvidenceError("证据登记的相对位置无效")
    data = local_file(folder, entry["run_id"], entry["relative_path"]).read_bytes()
    if len(data) != entry["byte_size"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise EvidenceError(f"{entry['relative_path']} 与保存时不一致")
    return data
