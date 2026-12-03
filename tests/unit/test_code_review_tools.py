from __future__ import annotations

from typing import Any

from app.ai.tools.code_review import CodeReviewToolbox, CodeReviewToolProvider


def _payload() -> dict[str, Any]:
    return {
        "file_name": "solution.py",
        "code_text": "class Solver:\n    def solve(self, value):\n        return value + 1\n",
        "self_test": {"provided": True, "passed": 1, "total": 1, "failures": []},
    }


def test_toolbox_reads_searches_symbols_and_self_test() -> None:
    toolbox = CodeReviewToolbox(_payload())

    read = toolbox.execute("read_code_lines", {"start_line": 2, "end_line": 3})
    assert read["ok"] is True
    assert "2:     def solve" in read["data"]["text"]
    assert read["data"]["total_lines"] == 3

    search = toolbox.execute("search_code", {"query": "return", "max_results": 5})
    assert search["ok"] is True
    assert search["data"]["matches"][0]["line"] == 3

    symbols = toolbox.execute("list_symbols", {})
    assert symbols["ok"] is True
    assert {(item["kind"], item["name"]) for item in symbols["data"]["symbols"]} >= {
        ("class", "Solver"),
        ("function", "solve"),
    }

    self_test = toolbox.execute("self_test_summary", {})
    assert self_test["ok"] is True
    assert self_test["data"]["self_test"]["passed"] == 1

    invalid = toolbox.execute("read_code_lines", {"start_line": 9, "end_line": 10})
    assert invalid["ok"] is False
    assert invalid["data"]["error"] == "TOOL_ARGS_INVALID"


class _FakeToolProvider:
    name = "fake-tools"
    model = "fake-tools-v1"

    def __init__(self) -> None:
        self.calls = 0

    def complete_with_tools(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        timeout_seconds: float,
    ) -> dict[str, Any]:
        self.calls += 1
        if self.calls == 1:
            return {
                "content": None,
                "tool_calls": [
                    {
                        "id": "call-1",
                        "type": "function",
                        "function": {
                            "name": "search_code",
                            "arguments": '{"query": "return"}',
                        },
                    }
                ],
                "finish_reason": "tool_calls",
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
        assert messages[-1]["role"] == "tool"
        return {
            "content": '{"summary": "ok"}',
            "tool_calls": [],
            "finish_reason": "stop",
            "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
        }


def test_tool_provider_emits_events_and_aggregates_usage() -> None:
    base = _FakeToolProvider()
    events: list[dict[str, Any]] = []
    provider = CodeReviewToolProvider(base, CodeReviewToolbox(_payload()), max_rounds=2)
    provider.on_event = events.append

    result = provider.complete_json(
        system_prompt="system",
        user_prompt="user",
        timeout_seconds=10,
    )

    assert result == {"summary": "ok"}
    assert base.calls == 2
    assert provider.last_usage is not None
    assert provider.last_usage["total_tokens"] == 45
    assert [event["type"] for event in events] == ["tool_call", "tool_result"]
    assert events[0]["name"] == "search_code"
    assert events[1]["ok"] is True
