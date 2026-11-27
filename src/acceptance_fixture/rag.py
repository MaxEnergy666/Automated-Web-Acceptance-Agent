"""Versioned, read-only guidance for the acceptance agent."""

import json
import sqlite3
import unicodedata
from collections import OrderedDict, defaultdict
from contextlib import contextmanager
from copy import deepcopy
from functools import cached_property
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic

from .rag_corpus import (
    RagError,
    RagUnavailable,
    RagWithdrawn,
    canonical,
    load_corpus,
    sha_bytes,
    shanghai_date,
)
from .rag_index import (
    COLLECTION,
    DENSE_CUTOFF,
    FILTER_FIELDS,
    LexicalIndex,
    LocalEmbedder,
    absent_exact_terms,
    adequate_lexical_match,
    conflicting_context,
    create_vectors,
    dense_search,
    embedding_vector,
    evidence_rows,
    exact_terms,
    select_context,
    tokenize,
    vector_client,
)

__all__ = ["RagError", "RagStore", "RagUnavailable", "RagWithdrawn"]
INDEX_VERSION = "rag-p4-2"
MODES = ("dense", "lexical", "hybrid")


def snapshot_content(embedder, sources, chunks, as_of):
    return {
        "index_version": INDEX_VERSION, "embedding_model": embedder.name,
        "embedding_release": getattr(embedder, "release", None), "dimension": embedder.dimension,
        "as_of": as_of, "documents": sources, "chunks": chunks,
    }


def snapshot_key(digest):
    return "rag-" + digest[:24]


def group_key(values):
    return sha_bytes(canonical(values))[:24]


def prepare_lexical(root, chunks, as_of):
    partitions = defaultdict(dict)
    for chunk in chunks:
        if chunk["effective"] <= as_of:
            values = tuple(chunk[k] for k in FILTER_FIELDS)
            partitions[values][chunk["chunk_id"]] = chunk
    for values, eligible in partitions.items():
        target = root / group_key(values)
        index = LexicalIndex(eligible)
        index.save(target)
        LexicalIndex(eligible, target)


class RagStore:
    def __init__(self, root: Path, embedder=None, *, query_cache=None):
        self.root = Path(root).resolve()
        self.snapshots = self.root / "snapshots"
        self.snapshots.mkdir(parents=True, exist_ok=True)
        self.embedder = embedder if embedder is not None else LocalEmbedder()
        self.query_cache = query_cache
        self._cache = OrderedDict()
        self._cache_lock = Lock()
        with self.catalog() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS snapshots (
                    id TEXT PRIMARY KEY, digest TEXT NOT NULL, withdrawn INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS current_snapshot (
                    slot INTEGER PRIMARY KEY CHECK(slot = 1), id TEXT NOT NULL REFERENCES snapshots(id)
                );
                CREATE TABLE IF NOT EXISTS documents (
                    snapshot_id TEXT NOT NULL REFERENCES snapshots(id),
                    doc_id TEXT NOT NULL, version TEXT NOT NULL, digest TEXT NOT NULL,
                    PRIMARY KEY (snapshot_id, doc_id, version)
                );
                CREATE TABLE IF NOT EXISTS revoked_documents (
                    doc_id TEXT NOT NULL, version TEXT NOT NULL, digest TEXT NOT NULL,
                    PRIMARY KEY (doc_id, version, digest)
                );
            """)

    @contextmanager
    def catalog(self):
        db = sqlite3.connect(self.root / "catalog.sqlite3", timeout=15)
        try:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db
        except sqlite3.Error as exc:
            raise RagUnavailable("本机资料快照状态不可用") from exc
        finally:
            db.close()

    def _resolve(self, db, snapshot):
        if snapshot is None:
            current = db.execute("SELECT id FROM current_snapshot").fetchone()
            if not current:
                raise RagUnavailable("没有已激活的资料快照")
            snapshot = current[0]
        state = db.execute("SELECT digest, withdrawn FROM snapshots WHERE id = ?", (snapshot,)).fetchone()
        if state is None:
            raise RagUnavailable("找不到指定的资料快照")
        digest, withdrawn = state
        if withdrawn:
            raise RagWithdrawn("资料快照已撤回")
        return snapshot, digest

    def _allowed_documents(self, db, sources):
        for source in sources:
            if db.execute("""
                SELECT 1 FROM revoked_documents
                WHERE doc_id = ? AND (version = ? OR digest = ?)
            """, (source["id"], source["version"], source["sha256"])).fetchone():
                raise RagWithdrawn("待发布资料包含已撤回的文档版本或内容")

    def build(self, corpus: Path) -> str:
        sources, chunks = load_corpus(corpus)
        content = snapshot_content(self.embedder, sources, chunks, shanghai_date())
        raw = canonical(content)
        digest = sha_bytes(raw)
        identifier = snapshot_key(digest)
        with self.catalog() as db:
            self._allowed_documents(db, sources)
            registered = db.execute("SELECT 1 FROM snapshots WHERE id = ?", (identifier,)).fetchone()
            if registered:
                self._resolve(db, identifier)
        try:
            if registered:
                self._validate_snapshot(identifier, digest, content)
                self._promote(identifier, digest, sources)
                return identifier
            with TemporaryDirectory(prefix="building-", dir=self.snapshots) as work:
                staged = Path(work) / "snapshot"
                staged.mkdir()
                create_vectors(staged / "vectors", chunks, self.embedder)
                prepare_lexical(staged / "lexical", chunks, content["as_of"])
                with (staged / "snapshot.json").open("xb") as stream:
                    stream.write(raw)
                self._promote(identifier, digest, sources, staged=staged)
        except RagError:
            raise
        except Exception as exc:
            raise RagUnavailable("索引构建或校验失败，原快照仍可用") from exc
        return identifier

    def _promote(self, identifier, digest, sources, *, staged=None):
        with self.catalog() as db:
            db.execute("BEGIN IMMEDIATE")
            self._allowed_documents(db, sources)
            existing = db.execute("SELECT 1 FROM snapshots WHERE id = ?", (identifier,)).fetchone()
            if existing:
                _, published_digest = self._resolve(db, identifier)
                if published_digest != digest:
                    raise RagUnavailable("快照编号与内容校验值不一致")
            else:
                target = self.snapshots / identifier
                if target.exists():
                    # Recover the directory if a previous process stopped after the rename and before commit.
                    content = self._manifest(identifier, digest)
                    self._validate_assets(identifier, content, db)
                else:
                    staged.rename(target)
                db.execute("INSERT INTO snapshots (id, digest) VALUES (?, ?)", (identifier, digest))
                db.executemany(
                    "INSERT INTO documents (snapshot_id, doc_id, version, digest) VALUES (?, ?, ?, ?)",
                    [(identifier, s["id"], s["version"], s["sha256"]) for s in sources],
                )
            db.execute("""
                INSERT INTO current_snapshot (slot, id) VALUES (1, ?)
                ON CONFLICT(slot) DO UPDATE SET id = excluded.id
            """, (identifier,))

    def _manifest(self, identifier, digest):
        try:
            path = self.snapshots / identifier / "snapshot.json"
            raw = path.read_bytes()
            if sha_bytes(raw) != digest or snapshot_key(digest) != identifier:
                raise RagUnavailable("资料快照校验值不一致")
            return json.loads(raw)
        except (OSError, ValueError) as exc:
            if isinstance(exc, RagError):
                raise
            raise RagUnavailable("资料快照无法读取") from exc

    def _validate_snapshot(self, identifier, digest, content):
        self._manifest(identifier, digest)
        with self.catalog() as db:
            self._validate_assets(identifier, content, db)

    def _validate_assets(self, identifier, content, db):
        base = self.snapshots / identifier
        groups = defaultdict(dict)
        for chunk in content["chunks"]:
            if chunk["effective"] <= content["as_of"]:
                groups[tuple(chunk[k] for k in FILTER_FIELDS)][chunk["chunk_id"]] = chunk
        # Local Qdrant permits one open client per directory.
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        with vector_client(base / "vectors") as client:
            if client.count(COLLECTION, exact=True).count != len(content["chunks"]):
                raise RagUnavailable("向量快照的条数校验失败")
        for key, chunks in groups.items():
            LexicalIndex(chunks, base / "lexical" / group_key(key))

    def session(self, snapshot=None, *, site="fixture", version="fixture-p2.3", scope="public"):
        with self.catalog() as db:
            identifier, digest = self._resolve(db, snapshot)
        content = self._manifest(identifier, digest)
        if (content["embedding_model"], content["embedding_release"], content["dimension"], content["index_version"]) != (
            self.embedder.name, getattr(self.embedder, "release", None), self.embedder.dimension, INDEX_VERSION,
        ):
            raise RagUnavailable("快照的向量模型或索引版本与本机配置不匹配")
        session = RagSession(self, identifier, content, {"site": site, "site_version": version, "scope": scope})
        session.check_active()
        return session

    def withdraw(self, snapshot, document_id=None):
        with self.catalog() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM snapshots WHERE id = ?", (snapshot,)).fetchone() is None:
                raise RagUnavailable("找不到待撤回的资料快照")
            if document_id is None:
                db.execute("UPDATE snapshots SET withdrawn = 1 WHERE id = ?", (snapshot,))
            else:
                documents = db.execute("""
                    SELECT doc_id, version, digest FROM documents WHERE snapshot_id = ? AND doc_id = ?
                """, (snapshot, document_id)).fetchall()
                if not documents:
                    raise RagUnavailable("该快照没有指定文档")
                db.executemany("INSERT OR IGNORE INTO revoked_documents VALUES (?, ?, ?)", documents)
                db.execute("""
                    UPDATE snapshots SET withdrawn = 1 WHERE id IN (
                        SELECT d.snapshot_id FROM documents d JOIN revoked_documents r ON d.doc_id = r.doc_id
                        WHERE d.version = r.version OR d.digest = r.digest
                    )
                """)
            db.execute("DELETE FROM current_snapshot WHERE id IN (SELECT id FROM snapshots WHERE withdrawn = 1)")

    def list_snapshots(self):
        with self.catalog() as db:
            rows = db.execute("""
                SELECT s.id, s.withdrawn, c.id IS NOT NULL FROM snapshots s
                LEFT JOIN current_snapshot c ON s.id = c.id ORDER BY s.rowid
            """).fetchall()
        return [{"snapshot_id": sid, "withdrawn": bool(withdrawn), "current": bool(current)}
                for sid, withdrawn, current in rows]

    def cached(self, key):
        with self._cache_lock:
            value = self._cache.get(key)
            if value is not None:
                self._cache.move_to_end(key)
            return deepcopy(value)

    def remember(self, key, value):
        with self._cache_lock:
            self._cache[key] = deepcopy(value)
            self._cache.move_to_end(key)
            if len(self._cache) > 64:
                self._cache.popitem(last=False)


class RagSession:
    def __init__(self, store, snapshot_id, content, filters):
        self.store = store
        self.snapshot_id = snapshot_id
        self._base = store.snapshots / snapshot_id
        self._filters = filters
        self._chunks = content["chunks"]
        self._as_of = content["as_of"]
        self._eligible = {
            chunk["chunk_id"]: chunk for chunk in self._chunks
            if chunk["effective"] <= self._as_of and all(chunk[key] == value for key, value in filters.items())
        }

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def check_active(self):
        with self.store.catalog() as db:
            self.store._resolve(db, self.snapshot_id)

    @cached_property
    def _lexical(self):
        path = self._base / "lexical" / group_key(tuple(self._filters.values()))
        return LexicalIndex(self._eligible, path)

    def _rank(self, query, mode, key):
        dense, lexical = [], []
        lexical_allowed = set()
        cache_status = "unused"
        if self._eligible and mode in ("dense", "hybrid"):
            embedder = self.store.embedder
            cache = self.store.query_cache
            vector, cache_status = cache.get(key, embedder.dimension) if cache else (None, "disabled")
            if vector is None:
                embedded, = embedder.query_embed(query)
                vector = embedding_vector(embedded, embedder.dimension)
                if cache and cache_status != "unavailable":
                    cache.put(key, vector)
            with self.store.catalog() as db:
                db.execute("BEGIN IMMEDIATE")
                self.store._resolve(db, self.snapshot_id)
                dense = dense_search(self._base / "vectors", vector, self._eligible, self._filters)
        if self._eligible and mode in ("lexical", "hybrid"):
            lexical = self._lexical.search(query)
            terms, anchors = set(tokenize(query)), exact_terms(query)
            lexical_allowed = {chunk_id for chunk_id, _ in lexical
                               if adequate_lexical_match(terms, anchors, self._eligible[chunk_id])}
        return {
            "dense": evidence_rows(dense, self._eligible, minimum=DENSE_CUTOFF),
            "lexical": evidence_rows(lexical, self._eligible, minimum=0, allowed=lexical_allowed),
        }, cache_status

    def retrieve(self, query, mode="hybrid"):
        started = monotonic()
        if not isinstance(query, str) or len(query) > 300 or not query.strip():
            raise RagError("资料查询须为 1 至 300 字符")
        if mode not in MODES:
            raise RagError("资料检索方式须为 dense、lexical 或 hybrid")
        normalized = " ".join(unicodedata.normalize("NFKC", query).casefold().split())
        self.check_active()
        embedder = self.store.embedder
        key = (self.snapshot_id, tuple(self._filters.values()), embedder.name, getattr(embedder, "release", None),
               embedder.dimension, INDEX_VERSION, mode, normalized)
        out = self.store.cached(key)
        cache_hit = out is not None
        if not cache_hit:
            try:
                candidates, cache_status = self._rank(normalized, mode, key)
            except RagError:
                raise
            except Exception as exc:
                raise RagUnavailable("本机资料索引检索失败") from exc
            missing_terms = absent_exact_terms(normalized, self._eligible)
            selected = [] if missing_terms else select_context(candidates, self._eligible)
            conflicts = conflicting_context(selected, self._eligible)
            out = {
                "snapshot_id": self.snapshot_id, "mode": mode, "filters": self._filters,
                "embedding_model": self.store.embedder.name, "embedding_release": getattr(self.store.embedder, "release", None),
                "index_version": INDEX_VERSION,
                "eligible_count": len(self._eligible), "candidates": candidates, "conflicts": conflicts,
                "missing_exact_terms": missing_terms,
                "status": "conflict" if conflicts else ("found" if selected else "no_evidence"),
                "selected": [] if conflicts else selected,
                "excluded": {
                    **{k: sum(chunk[k] != value for chunk in self._chunks) for k, value in self._filters.items()},
                    "effective": sum(chunk["effective"] > self._as_of for chunk in self._chunks),
                },
            }
            self.store.remember(key, out)
        self.check_active()
        return {**out, "query": query, "cache_hit": cache_hit,
                **({"query_cache": "memory" if cache_hit else cache_status} if self.store.query_cache else {}),
                "duration_ms": round((monotonic() - started) * 1000, 2)}
