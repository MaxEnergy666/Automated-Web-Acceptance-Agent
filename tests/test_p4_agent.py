"""Check retrieval feedback, historical citations and restraint at the browser boundary."""

import json
import os
from urllib.parse import urlsplit

import pytest
from test_p3_agent import CREATE, TEST_KEY, TEST_MODEL, model_server, program

from acceptance_fixture.agent import AgentLimits, AgentRun
from acceptance_fixture.case_files import check_archive, load_json
from acceptance_fixture.case_runner import run_case
from acceptance_fixture.model import ChatModel, ModelConfig, ToolCall
from acceptance_fixture.rag import RagWithdrawn
from acceptance_fixture.rag_answer import grounded_quotes
from acceptance_fixture.rag_integration import KnowledgeRun
from acceptance_fixture.records import record_store

pytestmark = pytest.mark.skipif(os.getenv("P4_E2E") != "1", reason="Run verify-p23.sh --with-rag")
EXCERPT = {"citation": "create@guide#2", "heading": "建立事项", "text": "在创建页填写标题，也可以查看默认项目。",
           "source": "create.md#建立事项"}


class Session:
    snapshot_id = "rag-" + "a" * 24
    revoked = False

    def check_active(self):
        if self.revoked:
            raise RagWithdrawn("withdrawn")

    def retrieve(self, query):
        return {"snapshot_id": self.snapshot_id, "query": query, "status": "found",
                "candidates": {"dense": [{"citation": "not_delivered"}], "lexical": []}, "selected": [EXCERPT]}


@pytest.mark.parametrize("enabled", (False, True))
def test_both_arms_have_same_tool_and_cited_feedback(browser, fixture_url, tmp_path, enabled):
    lookup = ("lookup", {"query": "怎样建立事项"})
    guide = Session() if enabled else None
    with model_server(program([lookup, *CREATE])) as (endpoint, requests):
        agent = AgentRun(ChatModel(ModelConfig(TEST_MODEL, endpoint, TEST_KEY)), AgentLimits(), knowledge=KnowledgeRun(guide))
        folder, result = run_case(browser, urlsplit(fixture_url).port, "DEV-01", output=tmp_path, agent=agent)
    assert result["verdict"] == "PASS" and check_archive(folder) == result
    assert {t["function"]["name"] for t in requests[0]["tools"]} == {"browser", "finish", "lookup"}
    feedback = json.loads(requests[1]["messages"][-1]["content"])
    assert feedback == {"status": "found" if enabled else "disabled", "references": [EXCERPT] if enabled else []}
    saved = load_json(folder / "retrieval.json")
    assert saved["calls"][0]["delivered_citations"] == ([EXCERPT["citation"]] if enabled else [])
    assert "not_delivered" not in json.dumps(requests)
    with record_store() as records:
        assert records.get(folder.name)["rag_snapshot"] == (guide.snapshot_id if enabled else "not_applicable")


def test_withdrawn_during_model_request_stops_before_browser(browser, fixture_url, tmp_path):
    guide = Session()
    script = program([("lookup", {"query": "怎样建立事项"}), CREATE[0]])

    def respond(body, n):
        if n == 2:
            guide.revoked = True
        return script(body, n)

    with model_server(respond) as (endpoint, _):
        agent = AgentRun(ChatModel(ModelConfig(TEST_MODEL, endpoint, TEST_KEY)), AgentLimits(),
                         knowledge=KnowledgeRun(guide))
        folder, result = run_case(browser, urlsplit(fixture_url).port, "DEV-01", output=tmp_path, agent=agent)
    assert result["verdict"] == "INCONCLUSIVE" and agent.stop == "rag_withdrawn"
    assert load_json(folder / "steps.json") == []
    assert check_archive(folder) == result
    assert EXCERPT["citation"] in (folder / "report.html").read_text()


def test_generation_accepts_only_excerpts_from_delivered_citations():
    def call(citation, quote):
        return ToolCall("cite", json.dumps({"quotes": [{"citation": citation, "quote": quote}]}), "call-q")

    sources = {EXCERPT["citation"]: EXCERPT}
    assert grounded_quotes(call(EXCERPT["citation"], EXCERPT["text"]), sources)[0]["source"] == EXCERPT["source"]
    assert not grounded_quotes(call("invented", EXCERPT["text"]), sources)
    assert not grounded_quotes(call(EXCERPT["citation"], "不在资料中也能证明的内容"), sources)
