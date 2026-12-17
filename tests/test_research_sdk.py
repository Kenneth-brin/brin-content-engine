"""The gather loop through the real Anthropic SDK, with the HTTP layer stood in.

No network and no key: a local transport answers the SDK's requests with
canned JSON shaped like the API's. This proves the SDK accepts the requests
the engine builds, parses real-shaped responses, and that search results go
back to the API unchanged (encrypted_content must not be altered, or the
API rejects the next request).
"""

from __future__ import annotations

import json
from datetime import date

import anthropic
import httpx2

from engine.llm import Claude
from engine.research.gather import gather
from engine.research.prompts import record_tool

URL = "https://www.reddit.com/r/MedSpa/comments/abc/missed_calls/"
STREAMS = ["PP-01", "PP-02", "industry-news", "competitor"]


def _message(content, stop, **usage):
    return {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5", "content": content,
        "stop_reason": stop, "stop_sequence": None, "container": None,
        "usage": {
            "input_tokens": 1200, "output_tokens": 300,
            "server_tool_use": {"web_search_requests": 1, "web_fetch_requests": 0}, **usage,
        },
    }


FIRST = _message(
    [
        {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search", "input": {"query": "med spa missed calls"}},
        {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1",
         "content": [{"type": "web_search_result", "url": URL, "title": "Missed calls", "encrypted_content": "ENC-abc123",
                      "page_age": "December 14, 2026"}]},
        {"type": "tool_use", "id": "toolu_1", "name": "record_evidence", "input": {"items": [{
            "url": URL, "stream": "PP-01", "source_type": "reddit", "site": "r/MedSpa", "title": "Missed calls",
            "quote": "I can't pick up while I'm injecting, and u/someone said they lose 5 bookings a week.",
            "published": "2026-12-14", "upvotes": 41, "comments": 17, "why_relevant": "missed calls while with clients",
        }]}},
    ],
    "tool_use",
)
SECOND = _message([{"type": "text", "text": "Done."}], "end_turn")


def _client(handler) -> anthropic.Anthropic:
    transport = httpx2.MockTransport(handler)
    return anthropic.Anthropic(api_key="test-key-not-real", http_client=httpx2.Client(transport=transport), max_retries=0)


def test_gather_through_the_real_sdk(services):
    requests: list[dict] = []
    answers = [FIRST, SECOND]

    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/v1/messages"
        requests.append(json.loads(request.content))
        return httpx2.Response(200, json=answers.pop(0))

    client = _client(handler)
    result = gather(
        Claude(services, client), step="research.gather.A", model="claude-haiku-5-5", effort="medium", system="s",
        prompt="p", record_tool=record_tool(STREAMS), streams=set(STREAMS), today=date(2026, 12, 15), over_budget=lambda: False,
    )

    # The evidence came through, checked and cleaned.
    assert len(result.items) == 1 and result.rejected == {}
    item = result.items[0]
    assert item["url"] == "https://reddit.com/r/MedSpa/comments/abc/missed_calls"
    assert "[user]" in item["quote"] and "u/someone" not in item["quote"]
    assert item["published_on"] == date(2026, 12, 15).replace(day=14) and item["upvotes"] == 41

    first, second = requests
    # What the engine asked for, as the SDK sent it.
    tools = {t.get("type", "custom"): t for t in first["tools"]}
    assert tools["web_search_20260318"]["max_uses"] == 4 and tools["web_search_20260318"]["user_location"]["country"] == "US"
    assert tools["web_fetch_20260318"]["max_content_tokens"] == 6000
    assert tools["custom"]["name"] == "record_evidence" and tools["custom"]["strict"] is True
    assert first["output_config"] == {"effort": "medium"} and first["model"] == "claude-haiku-5-5"
    # The second request sent exactly the same tools: the API refuses earlier thinking otherwise.
    assert second["tools"] == first["tools"]
    # The assistant turn went back exactly as received, encrypted search content included,
    # followed by the result for the record_evidence call.
    assistant, tool_results = second["messages"][1], second["messages"][2]
    assert assistant["role"] == "assistant"
    search_block = next(b for b in assistant["content"] if b["type"] == "web_search_tool_result")
    assert search_block["content"][0]["encrypted_content"] == "ENC-abc123"
    assert tool_results["role"] == "user" and tool_results["content"][0]["tool_use_id"] == "toolu_1"


def test_structured_answer_through_the_real_sdk(services):
    requests: list[dict] = []
    answer = {"queries": [{"stream": "PP-01", "query": "med spa missed calls", "intent": "first-hand posts"}]}

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(json.loads(request.content))
        body = _message([{"type": "text", "text": json.dumps(answer)}], "end_turn")
        body["model"] = "claude-opus-5-5"
        return httpx2.Response(200, json=body)

    client = _client(handler)
    schema = {"type": "object", "properties": {"queries": {"type": "array", "items": {"type": "object"}}},
              "required": ["queries"], "additionalProperties": False}
    got = Claude(services, client).structured(
        step="research.plan", model="claude-opus-5-5", system="s", prompt="p", schema=schema, effort="medium"
    )
    assert got == answer
    sent = requests[0]
    assert sent["output_config"] == {"effort": "medium", "format": {"type": "json_schema", "schema": schema}}
    assert "thinking" not in sent  # Opus 5.5: thinking is always on; sending a disabled setting would be a 400
