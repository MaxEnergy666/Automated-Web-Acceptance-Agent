"""Reproduce the manually labelled P4 retrieval and snapshot checks in a fresh directory."""

import argparse
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory, mkdtemp
from unittest.mock import patch

from qdrant_client import QdrantClient

from acceptance_fixture.rag import RagStore
from acceptance_fixture.rag_corpus import RagError, RagWithdrawn

MODES = ("dense", "lexical", "hybrid")
ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests/data/p4"
CORPUS = ROOT / "rag_corpus"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def stage_corpus(destination, *, include_fixtures=False, omit=None):
    documents = []
    sources = [(CORPUS, "manifest.json")]
    if include_fixtures:
        sources.append((FIXTURES, "fixture_manifest.json"))
    destination.mkdir()
    for folder, manifest in sources:
        for row in read_json(folder / manifest)["documents"]:
            if row["id"] != omit:
                copyfile(folder / row["path"], destination / row["path"])
                documents.append(row)
    save_json(destination / "manifest.json", {"documents": documents})
    return destination


def ids_in_candidates(response):
    return {row["document_id"] for rows in response["candidates"].values() for row in rows}


def score_case(session, mode, case):
    response = session.retrieve(case["query"], mode=mode)
    facts = case["relevant"]
    top = response["selected"]
    matching = {row["document_id"] for row in top if row["document_id"] in facts}
    supporting = {
        row["document_id"] for row in top if row["document_id"] in facts
        and all(fragment in row["text"] for fragment in facts[row["document_id"]])
    }
    outcome = {
        "status_matches": response["status"] == case["expected_status"],
        "top1_supported": bool(top and top[0]["document_id"] in supporting),
        "recall_at_4": len(matching) / len(facts) if facts else None,
        "citation_support_at_4": bool(supporting) if facts else None,
    }
    return {**case, **outcome, "retrieval": response}


def relevance(session, cases):
    results, summaries = {}, {}
    for mode in MODES:
        measured = [score_case(session, mode, case) for case in cases]
        positives = [row for row in measured if row["relevant"]]
        negatives = [row for row in measured if not row["relevant"]]
        summaries[mode] = {
            "positive_count": len(positives), "negative_count": len(negatives),
            "top1_supported": sum(row["top1_supported"] for row in positives),
            "queries_with_supported_citation_at_4": sum(row["citation_support_at_4"] for row in positives),
            "macro_recall_at_4": sum(row["recall_at_4"] for row in positives) / len(positives),
            "no_evidence_on_negative": sum(row["status_matches"] and not row["retrieval"]["selected"] for row in negatives),
        }
        results[mode] = measured
    return {"metrics": summaries, "cases": results}


def check_filters(store, snapshot):
    suite = read_json(FIXTURES / "scope_cases.json")
    conflict = suite["conflict"]
    results = {}
    with store.session(snapshot) as current:
        for mode in MODES:
            rows = []
            for case in suite["cases"]:
                response = current.retrieve(case["query"], mode=mode)
                assert case["excluded"] not in ids_in_candidates(response)
                assert case["excluded"] not in {row["document_id"] for row in response["selected"]}
                assert response["status"] == "no_evidence"
                rows.append({**case, "retrieval": response})
            response = current.retrieve(conflict["query"], mode=mode)
            assert response["status"] == "conflict" and not response["selected"]
            assert set(conflict["sources"]) <= ids_in_candidates(response)
            results[mode] = {"filters": rows, "conflict": {**conflict, "retrieval": response}}

    # Prove the old-version, other-site and scoped examples were eligible when the respective filter changed.
    exceptions = (
        {"version": "fixture-p2.2"}, {"site": "warehouse-demo"}, {"scope": "staff"},
    )
    found = []
    for case, filters in zip(suite["cases"][:3], exceptions, strict=True):
        with store.session(snapshot, **filters) as historical:
            response = historical.retrieve(case["query"])
            assert response["status"] == "found"
            assert case["excluded"] in {row["document_id"] for row in response["selected"]}
            found.append({**case, "filters": filters, "retrieval": response})
    return {"current_scope": results, "eligible_in_other_scope": found}


class SimulatedIndexFault(RuntimeError):
    pass


def assert_revoked(store, snapshot, query):
    try:
        with store.session(snapshot) as session:
            session.retrieve(query)
    except RagWithdrawn:
        return
    raise AssertionError("撤回后仍可检索指定快照")


def check_lifecycle(store, old, revised, base_id, base_source):
    query = "fixture-p2.3 修改链接的可访问名称包含哪些词？"
    upsert = QdrantClient.upsert
    partial = []

    def write_then_fail(client, *args, **kwargs):
        result = upsert(client, *args, **kwargs)
        partial.append(str(result.status))
        raise SimulatedIndexFault("停止在向量写入完成、快照发布之前")

    with store.session(old) as running:
        initial = running.retrieve(query)
        assert initial["status"] == "found"
        assert "site-ui-version" in {row["document_id"] for row in initial["selected"]}
        warm = running.retrieve(query)
        assert warm["cache_hit"]
        with patch.object(QdrantClient, "upsert", write_then_fail):
            try:
                store.build(revised)
            except (SimulatedIndexFault, RagError):
                assert partial, "测试必须在向量实际写入之后才模拟中断"
            else:
                raise AssertionError("模拟的索引故障仍发布了快照")
        with store.session() as active:
            after_failure = active.snapshot_id
            assert after_failure == old

        new = store.build(revised)
        assert new != old
        with store.session() as active:
            assert active.snapshot_id == new
            latest = active.retrieve(query)
            assert not latest["cache_hit"]
            assert "site-ui-version" not in ids_in_candidates(latest)
            assert "site-ui-version" not in {row["document_id"] for row in latest["selected"]}
        historical = running.retrieve(query)
        assert historical["cache_hit"] and historical["selected"] == initial["selected"]

        store.withdraw(old, document_id="site-ui-version")
        try:
            running.retrieve(query)
        except RagWithdrawn:
            active_run_blocked = True
        else:
            raise AssertionError("撤回完成后，在途会话仍提供旧缓存")
        assert_revoked(store, old, query)
        assert_revoked(store, base_id, query)
        try:
            store.build(base_source)
        except RagWithdrawn:
            rebuild_blocked = True
        else:
            raise AssertionError("包含明确撤回资料的同一批文档仍可发布")
    with store.session() as active:
        assert active.snapshot_id == new
    return {
        "old_snapshot": old, "partial_index_writes": partial, "active_after_index_failure": after_failure,
        "new_snapshot": new, "historical_selected": historical["selected"], "latest_selected": latest["selected"],
        "historical_cache_hit_before_revocation": historical["cache_hit"],
        "new_snapshot_cache_hit": latest["cache_hit"],
        "revocation_blocks_running_session": active_run_blocked, "revocation_blocks_new_session": True,
        "revocation_applies_across_snapshots": True, "republishing_revoked_document_blocked": rebuild_blocked,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=ROOT / "artifacts/p4")
    args = parser.parse_args()
    args.output_root.mkdir(parents=True, exist_ok=True)
    output = Path(mkdtemp(prefix="retrieval.", dir=args.output_root))
    print(output, flush=True)
    store = RagStore(output / "index")
    labels = read_json(FIXTURES / "retrieval_cases.json")
    with TemporaryDirectory(prefix="p4-evaluation-") as temp:
        staging = Path(temp)
        base_source = stage_corpus(staging / "current")
        first = store.build(base_source)
        with store.session(first, site=labels["site"], version=labels["site_version"], scope=labels["scope"]) as session:
            comparison = relevance(session, labels["cases"])
            holdout = relevance(session, read_json(FIXTURES / "retrieval_holdout.json")["cases"])
        save_json(output / "relevance.json", {"snapshot": first, **comparison})
        save_json(output / "holdout.json", {"snapshot": first, **holdout})
        scoped = store.build(stage_corpus(staging / "scope", include_fixtures=True))
        boundary = check_filters(store, scoped)
        save_json(output / "scope.json", {"snapshot": scoped, **boundary})
        revised = stage_corpus(staging / "revised", omit="site-ui-version")
        lifecycle = check_lifecycle(store, scoped, revised, first, base_source)
        save_json(output / "lifecycle.json", lifecycle)
    print(json.dumps(comparison["metrics"], ensure_ascii=False))


if __name__ == "__main__":
    main()
