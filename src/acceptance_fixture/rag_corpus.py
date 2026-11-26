"""Read only reviewed, explicitly listed Markdown documents."""

import hashlib
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.*?)\s*$")
MAX_BLOCK = 600
TARGET_CHUNK = 440
REQUIRED = {"id", "version", "path", "site", "site_version", "scope", "source", "review", "effective"}
REVIEW_STATES = {"approved", "draft", "withdrawn"}


class RagError(ValueError):
    pass


class RagUnavailable(RagError):
    pass


class RagWithdrawn(RagError):
    pass


def sha_bytes(value):
    return hashlib.sha256(value).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def shanghai_date():
    return datetime.now(timezone(timedelta(hours=8))).date().isoformat()


def read_local(root, name, size_limit):
    rel = Path(name)
    if (rel.is_absolute() or rel.drive or len(rel.parts) != 1 or rel.name != name or "\\" in name
        or not SLUG.fullmatch(name)):
        raise RagError("资料清单只允许同一目录内的文件名")
    path = root / rel
    if path.is_symlink() or path.resolve().parent != root or not path.is_file():
        raise RagError(f"白名单文件不可用：{name}")
    with path.open("rb") as stream:
        content = stream.read(size_limit + 1)
    if len(content) > size_limit:
        raise RagError(f"白名单文件超过大小上限：{name}")
    return content


def metadata(raw):
    if not isinstance(raw, dict) or not REQUIRED <= raw.keys() <= REQUIRED | {"topic"}:
        raise RagError("白名单文档元数据不完整")
    if any(not isinstance(value, str) or not value.strip() for value in raw.values()):
        raise RagError("白名单文档元数据须为非空文本")
    for field in ("id", "version", "site", "site_version", "scope", "topic"):
        if field in raw and not SLUG.fullmatch(raw[field]):
            raise RagError(f"无效文档元数据字段：{field}")
    if (raw["review"] not in REVIEW_STATES or not raw["path"].endswith(".md") or len(raw["source"]) > 240
        or "\n" in raw["source"]):
        raise RagError("审核状态、来源或文件类型不符合白名单格式")
    try:
        if date.fromisoformat(raw["effective"]).isoformat() != raw["effective"]:
            raise ValueError()
    except ValueError:
        raise RagError("生效日期须使用 YYYY-MM-DD") from None
    return raw


def markdown_blocks(text):
    """Yield adjacent lines belonging to one heading and one paragraph or list."""
    heading = "正文"
    lines = []
    start = 1
    for line_no, line in enumerate((*text.splitlines(), ""), 1):
        match = HEADING.fullmatch(line)
        if match or not line.strip():
            if lines:
                yield heading, start, line_no - 1, "\n".join(lines).strip()
                lines.clear()
            if match:
                heading = match.group(1)
        else:
            if not lines:
                start = line_no
            lines.append(line)


def markdown_chunks(text, name):
    blocks = []
    for heading, start, end, block in markdown_blocks(text):
        if len(block) > MAX_BLOCK:
            raise RagError(f"资料段落超过 {MAX_BLOCK} 字符，请按规则或步骤整理后重新审核：{name}:{start}")
        if blocks:
            previous_heading, first, last, previous = blocks[-1]
            if previous_heading == heading and start == last + 2 and len(previous) + len(block) + 2 <= TARGET_CHUNK:
                blocks[-1] = (heading, first, end, previous + "\n\n" + block)
                continue
        blocks.append((heading, start, end, block))
    if not blocks:
        raise RagError(f"白名单文档没有正文：{name}")
    return blocks


def load_corpus(corpus):
    root = Path(corpus).resolve()
    chunks, sources, identities, paths = [], [], set(), set()
    try:
        manifest = json.loads(read_local(root, "manifest.json", 64 * 1024))
        if not isinstance(manifest, dict) or set(manifest) != {"documents"} or not isinstance(manifest["documents"], list):
            raise RagError("白名单格式须为 documents 列表")
        docs = sorted((metadata(raw) for raw in manifest["documents"]), key=lambda row: (row["id"], row["version"]))
        for doc in docs:
            identity = (doc["id"], doc["version"])
            if identity in identities or doc["path"] in paths:
                raise RagError("白名单内文档版本或路径重复")
            identities.add(identity)
            paths.add(doc["path"])
            if doc["review"] != "approved":
                continue
            content = read_local(root, doc["path"], 48 * 1024)
            approved = {**doc, "sha256": sha_bytes(content)}
            sources.append(approved)
            for number, (heading, start, end, block) in enumerate(
                markdown_chunks(content.decode("utf-8-sig"), doc["path"]), 1
            ):
                chunk_id = f"{doc['id']}@{doc['version']}:{number}"
                chunks.append({
                    "chunk_id": chunk_id, "citation": f"[{chunk_id}]", "document_id": doc["id"],
                    "version": doc["version"], "source_file": doc["path"], "source": doc["source"],
                    "site": doc["site"], "site_version": doc["site_version"], "scope": doc["scope"],
                    "review": doc["review"], "effective": doc["effective"], "topic": doc.get("topic"),
                    "document_sha256": approved["sha256"], "content_sha256": sha_bytes(block.encode("utf-8")),
                    "heading": heading, "start_line": start, "end_line": end, "text": block,
                })
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RagError("无法读取白名单或其批准资料") from exc
    if not chunks:
        raise RagError("白名单中没有可索引的已审核资料")
    return sources, chunks
