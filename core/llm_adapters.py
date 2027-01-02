"""多模型适配器：默认基于 OpenAI 原生协议（优先使用 openai SDK，未安装时自动回退 urllib HTTP）。

2.0 薄 Harness 的健壮性边界：
- 消息协议 sanitize：assistant(tool_calls) 与实际 tool 结果严格配对，合并连续 user 消息，
  限制总上下文体积，避免网关 400 Bad Request；
- HTTP 错误不抛出堆栈：记录错误体（脱敏），降级 payload 重试一次，仍失败返回带 raw.error 的
  LLMResponse，由 Runtime 走优雅降级而不是让 Web 服务崩溃。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Iterator

from config import Config
from core.llm import BaseLLM, FakeLLM, LLMChunk, LLMResponse, parse_tool_calls


def sanitize_messages(messages: list[dict[str, Any]], max_chars: int = 14000) -> list[dict[str, Any]]:
    """修复协议与体积问题；不改变消息角色语义。"""
    clean: list[dict[str, Any]] = []
    for pos, raw in enumerate(messages or []):
        m = dict(raw)
        role = m.get("role", "user")
        content = m.get("content")
        if isinstance(content, str) and len(content) > 2800 and role == "tool":
            m["content"] = content[:2800]
        if role == "system" and isinstance(content, str) and len(content) > 4000:
            m["content"] = content[:4000]
        if role == "user" and isinstance(content, str) and len(content) > 4000:
            m["content"] = content[:4000]
        if role == "assistant" and m.get("tool_calls"):
            # 只保留后续确实有 tool 结果的 call_id（协议要求一一对应）
            upcoming_ids: set[str] = set()
            for later in messages[pos + 1 :]:
                if later.get("role") == "assistant":
                    break
                if later.get("role") == "tool" and later.get("tool_call_id"):
                    upcoming_ids.add(str(later["tool_call_id"]))
            calls = [
                tc for tc in m["tool_calls"]
                if str((tc.get("id") if isinstance(tc, dict) else getattr(tc, "id", ""))) in upcoming_ids
            ]
            if calls:
                m["tool_calls"] = calls
            else:
                m.pop("tool_calls", None)
        if role == "user" and clean and clean[-1].get("role") == "user":
            prev = clean[-1].get("content") or ""
            cur = m.get("content") or ""
            clean[-1]["content"] = f"{prev}\n{cur}"[:4000]
            continue
        clean.append(m)

    # 丢弃无对应 assistant(tool_calls) 的孤立 tool 消息
    declared: set[str] = set()
    for m in clean:
        if m.get("role") == "assistant" and m.get("tool_calls"):
            for tc in m["tool_calls"]:
                declared.add(str(tc.get("id") if isinstance(tc, dict) else getattr(tc, "id", "")))
    clean = [
        m for m in clean
        if m.get("role") != "tool" or str(m.get("tool_call_id", "")) in declared
    ]

    # 超出预算时优先保留 system、最后一个 user 与最近的 tool 结果
    def size() -> int:
        return sum(len(str(m.get("content") or "")) for m in clean)

    while len(clean) > 3 and size() > max_chars:
        idx = next((i for i, m in enumerate(clean) if m.get("role") == "tool"), None)
        if idx is None:
            idx = 1
        clean.pop(idx)
    return clean


def _error_detail(exc: urllib.error.HTTPError) -> str:
    try:
        body = exc.read(600).decode("utf-8", errors="ignore").replace("\n", " ")
    except Exception:  # noqa: BLE001
        body = ""
    return f"HTTP {exc.code}: {body[:300] or exc.reason}"


class OpenAIAdapter(BaseLLM):
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4o-mini",
        timeout: float = 30.0,
        reasoning_effort: str = "",
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.reasoning_effort = reasoning_effort
        self._client: Any = None
        try:
            from openai import OpenAI  # type: ignore[import-not-found]

            self._client = OpenAI(api_key=api_key, base_url=self.base_url, timeout=timeout)
        except ImportError:
            self._client = None

    def _payload(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        temperature: float,
        *,
        stream: bool = False,
        trimmed: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": sanitize_messages(messages, max_chars=6500 if trimmed else 14000),
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        if self.reasoning_effort and not trimmed:
            payload["reasoning_effort"] = self.reasoning_effort
        if stream:
            payload["stream"] = True
        return payload

    def _http_request(self, payload: dict[str, Any], stream: bool = False):
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        return urllib.request.urlopen(req, timeout=self.timeout)

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.2,
    ) -> LLMResponse:
        last_err = ""
        for trimmed in (False, True):
            payload = self._payload(messages, tools, temperature, trimmed=trimmed)
            try:
                if self._client is not None:
                    kwargs = {k: v for k, v in payload.items() if k != "stream"}
                    resp = self._client.chat.completions.create(**kwargs)
                    msg = resp.choices[0].message
                    usage_obj = getattr(resp, "usage", None)
                    usage = {}
                    if usage_obj is not None:
                        usage = {
                            "prompt_tokens": int(getattr(usage_obj, "prompt_tokens", 0) or 0),
                            "completion_tokens": int(getattr(usage_obj, "completion_tokens", 0) or 0),
                            "total_tokens": int(getattr(usage_obj, "total_tokens", 0) or 0),
                        }
                    return LLMResponse(
                        content=str(msg.content or ""),
                        tool_calls=parse_tool_calls(getattr(msg, "tool_calls", None)),
                        usage=usage,
                        model=str(getattr(resp, "model", self.model)),
                    )
                with self._http_request(payload) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                msg = data["choices"][0]["message"]
                return LLMResponse(
                    content=str(msg.get("content") or ""),
                    tool_calls=parse_tool_calls(msg.get("tool_calls")),
                    usage=dict(data.get("usage") or {}),
                    model=str(data.get("model", self.model)),
                    raw=data,
                )
            except urllib.error.HTTPError as exc:
                last_err = _error_detail(exc)
                if exc.code not in (400, 413, 429, 500, 502, 503, 504):
                    break
            except Exception as exc:  # noqa: BLE001
                last_err = f"{type(exc).__name__}: {exc}"
                break
        return LLMResponse(
            content="",
            usage={},
            model=self.model,
            raw={"error": last_err or "模型请求失败"},
        )

    def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.2,
    ) -> Iterator[LLMChunk]:
        """原生 SSE 流式输出；失败时降级为一次带 raw.error 的终帧，不抛异常。"""
        last_err = ""
        for trimmed in (False, True):
            payload = self._payload(messages, tools, temperature, stream=True, trimmed=trimmed)
            try:
                if self._client is not None:
                    kwargs = {k: v for k, v in payload.items()}
                    stream = self._client.chat.completions.create(**kwargs)
                    calls: dict[int, dict[str, str]] = {}
                    model = self.model
                    usage: dict[str, int] = {}
                    for part in stream:
                        choice = part.choices[0] if getattr(part, "choices", None) else None
                        delta = getattr(choice, "delta", None)
                        if getattr(part, "model", None):
                            model = str(part.model)
                        if getattr(part, "usage", None):
                            usage["total_tokens"] = int(getattr(part.usage, "total_tokens", 0) or 0)
                        if delta is None:
                            continue
                        txt = getattr(delta, "content", None)
                        if txt:
                            yield LLMChunk(text=str(txt))
                        for tc in getattr(delta, "tool_calls", None) or []:
                            idx = int(getattr(tc, "index", 0) or 0)
                            slot = calls.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                            if getattr(tc, "id", None):
                                slot["id"] = str(tc.id)
                            fn = getattr(tc, "function", None)
                            if fn:
                                if getattr(fn, "name", None):
                                    slot["name"] += str(fn.name)
                                if getattr(fn, "arguments", None):
                                    slot["arguments"] += str(fn.arguments)
                    final_calls = [
                        {"id": c["id"] or f"call_{i+1}", "type": "function",
                         "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}}
                        for i, c in sorted(calls.items()) if c["name"]
                    ]
                    yield LLMChunk(tool_calls=parse_tool_calls(final_calls), usage=usage, model=model)
                    return

                # 标准库 SSE 回退
                calls = {}
                model = self.model
                usage = {}
                with self._http_request(payload, stream=True) as resp:
                    for raw_line in resp:
                        line = raw_line.decode("utf-8", errors="ignore").strip()
                        if not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            obj = json.loads(data_str)
                        except Exception:  # noqa: BLE001
                            continue
                        if obj.get("model"):
                            model = str(obj["model"])
                        if obj.get("usage"):
                            usage = dict(obj["usage"])
                        choice = (obj.get("choices") or [{}])[0]
                        delta = choice.get("delta") or {}
                        if delta.get("content"):
                            yield LLMChunk(text=str(delta["content"]))
                        for tc in delta.get("tool_calls") or []:
                            idx = int(tc.get("index", 0) or 0)
                            slot = calls.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                            if tc.get("id"):
                                slot["id"] = str(tc["id"])
                            fn = tc.get("function") or {}
                            slot["name"] += str(fn.get("name") or "")
                            slot["arguments"] += str(fn.get("arguments") or "")
                final_calls = [
                    {"id": c["id"] or f"call_{i+1}", "type": "function",
                     "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}}
                    for i, c in sorted(calls.items()) if c["name"]
                ]
                yield LLMChunk(tool_calls=parse_tool_calls(final_calls), usage=usage, model=model)
                return
            except urllib.error.HTTPError as exc:
                last_err = _error_detail(exc)
                if exc.code not in (400, 413, 429, 500, 502, 503, 504):
                    break
            except Exception as exc:  # noqa: BLE001
                last_err = f"{type(exc).__name__}: {exc}"
                break
        yield LLMChunk(model=self.model, raw={"error": last_err or "模型流式请求失败"})


def create_llm(config: Config) -> BaseLLM:
    if config.model_ready:
        return OpenAIAdapter(
            api_key=config.openai_api_key,
            base_url=config.openai_base_url,
            model=config.model,
            timeout=config.timeout,
            reasoning_effort=config.reasoning_effort,
        )
    return FakeLLM()
