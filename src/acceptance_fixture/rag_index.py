"""Local dense and lexical search over a versioned Markdown corpus."""

import hashlib
import logging
import math
import os
import re
from collections import defaultdict
from contextlib import contextmanager
from functools import cached_property
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from .config import state_dir
from .rag_corpus import RagUnavailable

COLLECTION = "reviewed_chunks"
EMBEDDING_MODEL = "BAAI/bge-small-zh-v1.5"
EMBEDDING_DIMENSION = 512
EMBEDDING_RELEASE = "46fbe35fd4374a00fee7de77dfddaeb6dd6a2c59"
EMBEDDING_SHA256 = "1294ea4b6331115a353d81f96b85e8c8d7fdcc284453d5b2fab5b016230aad38"
QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："
SEARCH_LIMIT = 10
CONTEXT_LIMIT = 4
DENSE_CUTOFF = 0.49
RRF_CONSTANT = 60
FILTER_FIELDS = ("site", "site_version", "scope")
EXACT_TERMS = re.compile(r"https?://[a-z0-9./?=&%#:{}_-]+|/[a-z][a-z0-9./?={}_-]*|[a-z0-9][a-z0-9_.-]*")
TOKENS = re.compile(EXACT_TERMS.pattern + r"|[\u3400-\u9fff]+|[%_]")
STOP_WORDS = frozenset({
    "的", "了", "和", "是", "有", "在", "也", "请", "我", "要", "怎么", "如何", "是否", "可以",
    "查看", "哪个", "什么", "一下", "没有", "哪些", "这", "那", "上", "里", "到", "先", "个",
})


class LocalEmbedder:
    name = EMBEDDING_MODEL
    dimension = EMBEDDING_DIMENSION
    release = EMBEDDING_RELEASE

    @cached_property
    def model(self):
        from fastembed import TextEmbedding

        cache = Path(os.environ.get("ACCEPTANCE_EMBEDDING_CACHE", state_dir() / "models")).expanduser()
        local_path = Path(os.environ.get("ACCEPTANCE_EMBEDDING_MODEL_DIR", cache / "bge-small-zh-v1.5")).expanduser()
        try:
            with (local_path / "model_optimized.onnx").open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != EMBEDDING_SHA256:
                    raise RagUnavailable("本机中文向量模型与固定版本校验值不一致")
        except OSError as exc:
            raise RagUnavailable("未找到固定版本的本机中文向量模型") from exc
        return TextEmbedding(
            self.name, cache_dir=str(cache), threads=1, local_files_only=True, specific_model_path=str(local_path),
        )

    def passage_embed(self, texts):
        return self.model.passage_embed(texts)

    def query_embed(self, text):
        return self.model.query_embed(QUERY_PREFIX + text)


def embedding_vector(value, dimension):
    vector = [float(item) for item in value]
    if len(vector) != dimension or not all(math.isfinite(item) for item in vector) or not any(vector):
        raise RagUnavailable("向量长度、数值或范数异常")
    return vector


@contextmanager
def vector_client(directory):
    from qdrant_client import QdrantClient

    try:
        client = QdrantClient(path=str(directory))
    except (OSError, RuntimeError, ValueError) as exc:
        raise RagUnavailable("无法打开本机向量索引") from exc
    try:
        yield client
    finally:
        client.close()


def indexed_text(chunk):
    return f"{chunk['heading']}\n{chunk['text']}"


def create_vectors(directory, chunks, embedder):
    from qdrant_client import models

    with vector_client(directory) as client:
        client.create_collection(
            COLLECTION, vectors_config=models.VectorParams(size=embedder.dimension, distance=models.Distance.COSINE),
        )
        values = embedder.passage_embed([indexed_text(chunk) for chunk in chunks])
        points = [
            models.PointStruct(
                id=str(uuid5(NAMESPACE_URL, chunk["chunk_id"])),
                vector=embedding_vector(vector, embedder.dimension),
                payload={field: chunk[field] for field in (*FILTER_FIELDS, "effective", "chunk_id")},
            )
            for chunk, vector in zip(chunks, values, strict=True)
        ]
        client.upsert(COLLECTION, points=points, wait=True)
        sizes = client.get_collection(COLLECTION).config.params.vectors
        if client.count(COLLECTION, exact=True).count != len(chunks) or sizes.size != embedder.dimension:
            raise RagUnavailable("向量索引条数或维度校验失败")


def dense_search(directory, vector, eligible, filters):
    from qdrant_client import models

    shared = [models.FieldCondition(key=key, match=models.MatchValue(value=value)) for key, value in filters.items()]
    # Time and withdrawal were already checked by the shared eligible set.
    shared.append(models.FieldCondition(key="chunk_id", match=models.MatchAny(any=sorted(eligible))))
    with vector_client(directory) as client:
        found = client.query_points(
            COLLECTION, query=vector, query_filter=models.Filter(must=shared),
            limit=min(SEARCH_LIMIT, len(eligible)), with_payload=["chunk_id"],
        ).points
    ordered = [(point.payload["chunk_id"], point.score) for point in found]
    if any(chunk_id not in eligible for chunk_id, _ in ordered):
        raise RagUnavailable("向量索引返回了超出范围的资料")
    return sorted(ordered, key=lambda item: (-item[1], item[0]))


def tokenize(text):
    import jieba

    jieba.setLogLevel(logging.WARNING)
    terms = []
    for match in TOKENS.finditer(text.casefold()):
        term = match.group()
        if "\u3400" <= term[0] <= "\u9fff":
            terms.extend(s for s in jieba.cut_for_search(term, HMM=False) if s not in STOP_WORDS and len(s) > 1)
        else:
            terms.append(term)
    return terms


def absent_exact_terms(query, eligible):
    anchors = exact_terms(query)
    vocabulary = set().union(*(exact_terms(indexed_text(chunk) + "\n" + chunk["site_version"])
                               for chunk in eligible.values()))
    return sorted(anchors - vocabulary)


def exact_terms(text):
    terms = {match.group().rstrip(".-") for match in EXACT_TERMS.finditer(text.casefold())}
    return {term for term in terms if len(term) >= 2}


def adequate_lexical_match(query_terms, query_anchors, chunk):
    text = indexed_text(chunk)
    matched = query_terms.intersection(tokenize(text))
    if len(matched) >= 2 or (len(query_terms) == 1 and matched):
        return True
    return bool(query_anchors.intersection(exact_terms(text)))


class LexicalIndex:
    def __init__(self, chunks, directory=None):
        import bm25s

        self.ids = list(chunks)
        if directory is None:
            self.index = bm25s.BM25(method="lucene", backend="numpy")
            self.index.index([tokenize(indexed_text(chunks[chunk_id])) for chunk_id in self.ids], show_progress=False)
        else:
            self.index = bm25s.BM25.load(str(directory), backend="numpy")
        if self.index.scores["num_docs"] != len(self.ids):
            raise RagUnavailable("关键词索引条数校验失败")

    def save(self, directory):
        self.index.save(str(directory))

    def search(self, query):
        terms = list(dict.fromkeys(tokenize(query)))
        if not terms:
            return []
        scores = self.index.get_scores(terms)
        found = [(chunk_id, float(score)) for chunk_id, score in zip(self.ids, scores, strict=True) if score > 0]
        return sorted(found, key=lambda item: (-item[1], item[0]))[:SEARCH_LIMIT]


def evidence_rows(ranked, eligible, *, minimum, allowed=None):
    return [
        {**{key: value for key, value in eligible[chunk_id].items() if key != "text"},
         "rank": rank, "score": round(score, 6),
         "eligible_for_context": score >= minimum and (allowed is None or chunk_id in allowed)}
        for rank, (chunk_id, score) in enumerate(ranked, 1)
    ]


def select_context(candidates, eligible):
    scores = defaultdict(float)
    for rows in candidates.values():
        for row in rows:
            if row["eligible_for_context"]:
                scores[row["chunk_id"]] += 1 / (RRF_CONSTANT + row["rank"])
    selected = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))[:CONTEXT_LIMIT]
    return [{**eligible[chunk_id], "score": round(scores[chunk_id], 8)} for chunk_id in selected]


def conflicting_context(selected, eligible):
    topics = {row["topic"] for row in selected if row["topic"]}
    conflicts = {}
    for topic in sorted(topics):
        competing = {}
        for chunk in eligible.values():
            if chunk["topic"] == topic:
                competing.setdefault((chunk["document_id"], chunk["version"]), chunk["citation"])
        if len(competing) > 1:
            conflicts[topic] = sorted(competing.values())
    return conflicts
