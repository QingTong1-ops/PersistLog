from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, Protocol

import httpx

from app.ai.json_utils import parse_json_content
from app.core.config import get_settings
from app.core.errors import AppError


class JSONProvider(Protocol):
    name: str
    model: str

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: float,
    ) -> dict[str, Any]: ...


class OpenAICompatibleJSONClient:
    """Generic OpenAI-compatible JSON completion client for AI tasks."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        name: str = "openai_compatible",
        temperature: float = 0.1,
    ) -> None:
        self.name = name
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.temperature = temperature
        self.last_usage: dict[str, Any] | None = None
        self.on_delta: Callable[[str], None] | None = None

    def _endpoint(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return f"{self.base_url}/chat/completions"

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: float,
    ) -> dict[str, Any]:
        if self.on_delta is not None:
            return self._complete_json_stream(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                timeout_seconds=timeout_seconds,
            )
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.temperature,
            "response_format": {"type": "json_object"},
        }
        try:
            response = httpx.post(
                self._endpoint(),
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=timeout_seconds,
                follow_redirects=False,
            )
        except httpx.HTTPError as exc:
            raise AppError(
                "AI_PROVIDER_ERROR",
                "AI 服务请求失败",
                status_code=502,
                details={"provider": self.name, "reason": type(exc).__name__},
                retryable=True,
            ) from exc

        if response.status_code != 200:
            raise AppError(
                "AI_PROVIDER_ERROR",
                "AI 服务返回错误",
                status_code=502,
                details={
                    "provider": self.name,
                    "status": response.status_code,
                    "body": response.text[:300],
                },
                retryable=response.status_code >= 500 or response.status_code == 429,
            )

        try:
            body = response.json()
            usage = body.get("usage")
            self.last_usage = usage if isinstance(usage, dict) else None
            content = body["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AppError(
                "AI_PROVIDER_ERROR",
                "AI 响应结构不正确",
                status_code=502,
                details={"provider": self.name},
                retryable=True,
            ) from exc
        return parse_json_content(content, self.name)

    def complete_with_tools(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        timeout_seconds: float,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        try:
            response = httpx.post(
                self._endpoint(),
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=timeout_seconds,
                follow_redirects=False,
            )
        except httpx.HTTPError as exc:
            raise AppError(
                "AI_PROVIDER_ERROR",
                "AI 服务请求失败",
                status_code=502,
                details={"provider": self.name, "reason": type(exc).__name__},
                retryable=True,
            ) from exc
        if response.status_code != 200:
            raise AppError(
                "AI_PROVIDER_ERROR",
                "AI 服务返回错误",
                status_code=502,
                details={
                    "provider": self.name,
                    "status": response.status_code,
                    "body": response.text[:300],
                },
                retryable=response.status_code >= 500 or response.status_code == 429,
            )
        try:
            body = response.json()
            usage = body.get("usage")
            self.last_usage = usage if isinstance(usage, dict) else None
            message = body["choices"][0]["message"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AppError(
                "AI_PROVIDER_ERROR",
                "AI 响应结构不正确",
                status_code=502,
                details={"provider": self.name},
                retryable=True,
            ) from exc
        return {
            "content": message.get("content"),
            "tool_calls": message.get("tool_calls") or [],
            "finish_reason": body["choices"][0].get("finish_reason"),
            "usage": self.last_usage,
        }

    def _complete_json_stream(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: float,
    ) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.temperature,
            "response_format": {"type": "json_object"},
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        parts: list[str] = []
        usage: dict[str, Any] | None = None
        try:
            with httpx.stream(
                "POST",
                self._endpoint(),
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=timeout_seconds,
                follow_redirects=False,
            ) as response:
                if response.status_code != 200:
                    body = response.read().decode("utf-8", errors="replace")[:300]
                    raise AppError(
                        "AI_PROVIDER_ERROR",
                        "AI 服务返回错误",
                        status_code=502,
                        details={"provider": self.name, "status": response.status_code, "body": body},
                        retryable=response.status_code >= 500 or response.status_code == 429,
                    )
                for line in response.iter_lines():
                    if not line:
                        continue
                    data = line[5:].strip() if line.startswith("data:") else line.strip()
                    if not data or data == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(data)
                    except ValueError:
                        continue
                    if isinstance(chunk.get("usage"), dict):
                        usage = chunk["usage"]
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    piece = delta.get("content")
                    if piece:
                        parts.append(piece)
                        if self.on_delta is not None:
                            self.on_delta(piece)
        except httpx.HTTPError as exc:
            raise AppError(
                "AI_PROVIDER_ERROR",
                "AI 服务请求失败",
                status_code=502,
                details={"provider": self.name, "reason": type(exc).__name__},
                retryable=True,
            ) from exc
        finally:
            self.last_usage = usage
        content = "".join(parts)
        if not content.strip():
            raise AppError(
                "AI_PROVIDER_ERROR",
                "AI 返回内容为空",
                status_code=502,
                details={"provider": self.name},
                retryable=True,
            )
        return parse_json_content(content, self.name)


class UnavailableJSONProvider:
    name = "unavailable"
    model = ""

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: float,
    ) -> dict[str, Any]:
        raise AppError(
            "AI_PROVIDER_NOT_CONFIGURED",
            "AI Provider 尚未配置",
            status_code=503,
            details={"provider": self.name},
        )


def get_json_provider(provider: str | None = None) -> JSONProvider:
    settings = get_settings()
    selected = (provider or settings.ai_provider).lower()
    if selected in {"deepseek", "openai_compatible"}:
        if settings.ai_api_key and settings.ai_model and settings.ai_base_url:
            return OpenAICompatibleJSONClient(
                base_url=settings.ai_base_url,
                api_key=settings.ai_api_key,
                model=settings.ai_model,
                name=selected,
            )
    return UnavailableJSONProvider()
