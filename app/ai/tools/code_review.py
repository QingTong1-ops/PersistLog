from __future__ import annotations

import json
import re
from typing import Any

from app.ai.client import JSONProvider
from app.ai.json_utils import parse_json_content
from app.core.errors import AppError

MAX_TOOL_ROUNDS = 4
MAX_TOOL_CALLS = 8
MAX_READ_LINES = 120
MAX_READ_CHARS = 12000

CODE_REVIEW_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "read_code_lines",
            "description": "读取用户提交代码的指定行范围，返回带行号的文本。只读快照，不执行代码。",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_line": {"type": "integer", "minimum": 1},
                    "end_line": {"type": "integer", "minimum": 1},
                },
                "required": ["start_line", "end_line"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_code",
            "description": "在提交代码中做不区分大小写的字面量搜索，返回命中的行号和文本。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "minLength": 1, "maxLength": 200},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 20},
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_symbols",
            "description": "列出提交代码中的函数、类和接口定义及行号。",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "self_test_summary",
            "description": "读取用户提交时声明的自测信息（是否自测、通过数、总数、失败说明）。",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
]

TOOL_PROMPT_SUFFIX = """

你可以使用以下只读工具检查同一份提交快照：read_code_lines、search_code、list_symbols、self_test_summary。
工具只能读取用户提交的代码和自测声明，不能执行代码、不能运行测试、不能访问网络或外部系统。
在输出最终 JSON 前，至少调用一次 list_symbols（或 read_code_lines）确认代码结构；需要引用具体行时再用 read_code_lines/search_code 核对。最多进行 4 轮工具调用；证据足够后，只输出符合 JSON Schema 的最终 JSON 对象，不要输出工具调用说明或 Markdown。"""

_SYMBOL_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\("), "function"),
    (re.compile(r"^\s*class\s+([A-Za-z_]\w*)"), "class"),
    (re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_]\w*)\s*\("), "function"),
    (re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_]\w*)\s*=\s*(?:async\s*)?\("), "function"),
    (re.compile(r"^\s*(?:public|private|protected|static|final|abstract|\s)*\b(?:class|interface|enum)\s+([A-Za-z_]\w*)"), "class"),
)


class CodeReviewToolbox:
    """Executes read-only inspection tools against one immutable submission."""

    def __init__(self, payload: dict[str, Any]) -> None:
        self.code_text = str(payload.get("code_text") or "")
        self.file_name = str(payload.get("file_name") or "solution")
        self.lines = self.code_text.splitlines()
        self.self_test = payload.get("self_test")

    def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        try:
            if name == "read_code_lines":
                return self._read_lines(arguments)
            if name == "search_code":
                return self._search(arguments)
            if name == "list_symbols":
                return self._symbols()
            if name == "self_test_summary":
                return self._self_test()
            return {"ok": False, "summary": f"未知工具：{name}", "data": {"error": "unknown_tool"}}
        except AppError as exc:
            return {"ok": False, "summary": exc.message, "data": {"error": exc.code}}
        except Exception:  # noqa: BLE001
            return {"ok": False, "summary": "工具执行失败", "data": {"error": "tool_failed"}}

    def _read_lines(self, arguments: dict[str, Any]) -> dict[str, Any]:
        start = int(arguments.get("start_line") or 0)
        end = int(arguments.get("end_line") or 0)
        if start < 1 or end < start:
            raise AppError("TOOL_ARGS_INVALID", "行号范围不合法", status_code=422)
        if start > len(self.lines):
            raise AppError("TOOL_ARGS_INVALID", "起始行超出代码范围", status_code=422)
        end = min(end, len(self.lines), start + MAX_READ_LINES - 1)
        text = "\n".join(
            f"{number}: {self.lines[number - 1]}"
            for number in range(start, end + 1)
        )
        if len(text) > MAX_READ_CHARS:
            text = text[:MAX_READ_CHARS] + "\n…（已截断）"
        return {
            "ok": True,
            "summary": f"读取 {self.file_name} 第 {start}–{end} 行",
            "data": {
                "file": self.file_name,
                "start_line": start,
                "end_line": end,
                "total_lines": len(self.lines),
                "text": text,
            },
        }

    def _search(self, arguments: dict[str, Any]) -> dict[str, Any]:
        query = str(arguments.get("query") or "").strip()
        if not query:
            raise AppError("TOOL_ARGS_INVALID", "搜索内容不能为空", status_code=422)
        limit = min(max(int(arguments.get("max_results") or 10), 1), 20)
        matches = [
            {"line": index, "text": line.strip()[:300]}
            for index, line in enumerate(self.lines, start=1)
            if query.lower() in line.lower()
        ][:limit]
        return {
            "ok": True,
            "summary": f"搜索「{query[:60]}」命中 {len(matches)} 处",
            "data": {"query": query, "matches": matches, "truncated": len(matches) >= limit},
        }

    def _symbols(self) -> dict[str, Any]:
        found: list[dict[str, Any]] = []
        seen: set[tuple[int, str]] = set()
        for index, line in enumerate(self.lines, start=1):
            for pattern, kind in _SYMBOL_PATTERNS:
                match = pattern.match(line)
                if match:
                    key = (index, match.group(1))
                    if key not in seen:
                        seen.add(key)
                        found.append({"line": index, "kind": kind, "name": match.group(1)})
                    break
        return {
            "ok": True,
            "summary": f"识别到 {len(found)} 个函数/类定义",
            "data": {"file": self.file_name, "symbols": found[:200]},
        }

    def _self_test(self) -> dict[str, Any]:
        value = self.self_test if isinstance(self.self_test, dict) else None
        return {
            "ok": True,
            "summary": "已读取用户声明的自测信息",
            "data": {"self_test": value, "note": "这是用户声明，不是系统实际执行结果。"},
        }


class CodeReviewToolProvider:
    """Run the model with read-only tools, then return the final JSON output."""

    def __init__(
        self,
        base: JSONProvider,
        toolbox: CodeReviewToolbox,
        *,
        max_rounds: int = MAX_TOOL_ROUNDS,
    ) -> None:
        self.base = base
        self.toolbox = toolbox
        self.max_rounds = max_rounds
        self.name = base.name
        self.model = base.model
        self.last_usage: dict[str, Any] | None = None
        self.on_event: Any = None

    def _emit(self, event: dict[str, Any]) -> None:
        if callable(self.on_event):
            try:
                self.on_event(event)
            except Exception:  # noqa: BLE001
                pass

    def _merge_usage(self, usage: Any) -> None:
        if not isinstance(usage, dict):
            return
        current = dict(self.last_usage or {})
        for key, value in usage.items():
            if isinstance(value, int):
                current[key] = current.get(key, 0) + value
        self.last_usage = current or None

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: float,
    ) -> dict[str, Any]:
        if not hasattr(self.base, "complete_with_tools"):
            return self.base.complete_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                timeout_seconds=timeout_seconds,
            )
        self.last_usage = None
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt + TOOL_PROMPT_SUFFIX},
            {"role": "user", "content": user_prompt},
        ]
        total_calls = 0
        for round_index in range(self.max_rounds + 1):
            tools = CODE_REVIEW_TOOLS if round_index < self.max_rounds else None
            result = self.base.complete_with_tools(  # type: ignore[attr-defined]
                messages=messages,
                tools=tools,
                timeout_seconds=timeout_seconds,
            )
            self._merge_usage(result.get("usage"))
            calls = list(result.get("tool_calls") or [])
            if not calls:
                content = str(result.get("content") or "")
                return parse_json_content(content, self.name)
            if total_calls >= MAX_TOOL_CALLS:
                break
            messages.append(
                {
                    "role": "assistant",
                    "content": result.get("content") or None,
                    "tool_calls": calls,
                }
            )
            for call in calls:
                if total_calls >= MAX_TOOL_CALLS:
                    break
                total_calls += 1
                function = call.get("function") or {}
                name = str(function.get("name") or "")
                call_id = str(call.get("id") or f"call-{total_calls}")
                raw_arguments = function.get("arguments") or "{}"
                try:
                    arguments = (
                        json.loads(raw_arguments)
                        if isinstance(raw_arguments, str)
                        else dict(raw_arguments)
                    )
                except (ValueError, TypeError):
                    arguments = {}
                self._emit(
                    {
                        "type": "tool_call",
                        "call_id": call_id,
                        "name": name,
                        "arguments": arguments,
                    }
                )
                outcome = self.toolbox.execute(name, arguments)
                self._emit(
                    {
                        "type": "tool_result",
                        "call_id": call_id,
                        "name": name,
                        "ok": outcome["ok"],
                        "summary": outcome["summary"],
                    }
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "content": json.dumps(outcome, ensure_ascii=False),
                    }
                )
        messages.append(
            {
                "role": "user",
                "content": "已达到工具调用上限。不要再调用工具，只输出符合 Schema 的最终 JSON 对象。",
            }
        )
        result = self.base.complete_with_tools(  # type: ignore[attr-defined]
            messages=messages,
            tools=None,
            timeout_seconds=timeout_seconds,
        )
        self._merge_usage(result.get("usage"))
        return parse_json_content(str(result.get("content") or ""), self.name)
