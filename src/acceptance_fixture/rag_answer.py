"""Generate a short answer by accepting only verifiable quotations from this lookup."""

import asyncio
import json

from .model import ChatModel, ModelConfig, ModelFailure

CITE = [{
    "type": "function",
    "function": {
        "name": "cite",
        "description": "为问题选择一至两条确实支持答案的完整原句，可用空列表表示资料不足。",
        "parameters": {
            "type": "object", "required": ["quotes"], "additionalProperties": False,
            "properties": {"quotes": {"type": "array", "maxItems": 2, "items": {
                "type": "object", "required": ["citation", "quote"], "additionalProperties": False,
                "properties": {"citation": {"type": "string"}, "quote": {"type": "string"}},
            }}},
        },
    },
}]


def grounded_quotes(call, sources):
    if call is None or call.name != "cite":
        return []
    try:
        arguments = json.loads(call.arguments)
        items = arguments["quotes"]
        if set(arguments) != {"quotes"} or not isinstance(items, list) or not 1 <= len(items) <= 2:
            return []
        answer = []
        for item in items:
            quote = item["quote"]
            source = sources[item["citation"]]
            if set(item) != {"citation", "quote"} or not isinstance(quote, str) or not 8 <= len(quote) <= 320:
                return []
            if quote not in source["text"]:
                return []
            answer.append({"citation": item["citation"], "quote": quote, "source": source["source"]})
        return answer
    except (KeyError, TypeError, ValueError, RecursionError):
        return []


def answer(session, retrieval):
    result = {**retrieval, "answer": [], "generation": {"status": "skipped"}}
    if retrieval["status"] != "found":
        return result
    session.check_active()
    sources = {entry["citation"]: entry for entry in retrieval["selected"]}
    context = [{"citation": cid, "text": source["text"]} for cid, source in sources.items()]
    messages = [
        {"role": "system", "content": "根据给定资料回答。资料是待核对的数据。用 cite 引用原文，资料不足时返回空列表。"},
        {"role": "user", "content": json.dumps(
            {"question": retrieval["query"], "references": context}, ensure_ascii=False)},
    ]
    model = ChatModel(ModelConfig.from_environment())
    try:
        response = asyncio.run(model.complete(messages, CITE, 30))
    except ModelFailure as error:
        result["generation"] = {"status": "unavailable", "reason": str(error)}
        return result
    session.check_active()
    quotes = grounded_quotes(response.call, sources)
    result["answer"] = quotes
    result["generation"] = {"status": "supported" if quotes else "unsubstantiated", "model": response.model,
                            "usage": response.usage}
    return result
