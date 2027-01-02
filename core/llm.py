"""LLM 基类、响应协议与离线 FakeLLM（支持原生 tool_calls 协议）。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolCallRequest:
    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMResponse:
    content: str = ""
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)
    model: str = "fake-offline"
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMChunk:
    """流式事件：text 为增量文本；最后一帧携带 tool_calls / usage / model / raw。"""

    text: str = ""
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)
    model: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


class BaseLLM:
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.2,
    ) -> LLMResponse:
        raise NotImplementedError

    def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.2,
    ):
        """默认回退：非流式响应按片段产出，保证所有适配器与测试替身都可流式驱动。"""
        resp = self.chat(messages=messages, tools=tools, temperature=temperature)
        text = resp.content or ""
        for i in range(0, len(text), 24):
            yield LLMChunk(text=text[i : i + 24])
        yield LLMChunk(tool_calls=resp.tool_calls, usage=resp.usage, model=resp.model, raw=resp.raw)


class FakeLLM(BaseLLM):
    """确定性离线 LLM：无密钥/无网络时完整演示「原生 tool_calls → 观察 → 引用回答」循环。"""

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.2,
    ) -> LLMResponse:
        user_q = ""
        has_tool_result = False
        tool_texts: list[str] = []
        for m in messages:
            if m.get("role") == "user":
                user_q = str(m.get("content", ""))
            elif m.get("role") == "tool":
                has_tool_result = True
                tool_texts.append(str(m.get("content", "")))

        # 第一轮：如果有可用工具且还没有工具结果，优先发起原生 tool_call
        if tools and not has_tool_result:
            avail = {t["function"]["name"] for t in tools if "function" in t}
            q_low = user_q.lower()
            chosen: list[ToolCallRequest] = []
            if any(k in q_low for k in ("面试", "八股", "面经", "mianstack")) and "search_interview" in avail:
                chosen.append(ToolCallRequest(id="call_1", name="search_interview", arguments={"query": user_q, "top_k": 4}))
            elif any(k in q_low for k in ("出题", "自测", "测验", "quiz", "考我")) and "generate_quiz" in avail:
                chosen.append(ToolCallRequest(id="call_1", name="generate_quiz", arguments={"topic": user_q, "count": 3}))
            elif any(k in q_low for k in ("路线", "规划", "怎么学", "roadmap")) and "get_roadmap" in avail:
                chosen.append(ToolCallRequest(id="call_1", name="get_roadmap", arguments={"domain": user_q}))
            elif "search_corpus" in avail:
                chosen.append(ToolCallRequest(id="call_1", name="search_corpus", arguments={"query": user_q, "top_k": 4}))
            if chosen:
                return LLMResponse(content="", tool_calls=chosen, usage={"total_tokens": 64}, model="fake-offline")

        # 后续轮次：基于工具返回的真实片段组织结构化学习回答
        combined = "\n\n".join(tool_texts).strip()
        if combined and "未检索到" not in combined and "暂未命中" not in combined:
            body_lines = [
                f"### 学习要点总结：{user_q[:48]}",
                "",
                "**核心依据（来自本地资料库与面栈题库）**：",
                combined[:1400],
                "",
                "**建议深化与追问方向**：",
                "1. 结合引用来源核对关键术语的定义与适用边界。",
                "2. 用「核心结论 → 底层原理 → 工程权衡 → 常见追问」四段式复述一遍。",
                "3. （当前为离线 FakeLLM 模式，在 `.env` 设置 `CODESTUDY_ALLOW_MODEL=1` 与 `OPENAI_API_KEY` 可切换真实大模型精讲。）",
            ]
            return LLMResponse(content="\n".join(body_lines), tool_calls=[], usage={"total_tokens": 180}, model="fake-offline")

        return LLMResponse(
            content=(
                f"关于「{user_q[:60]}」，当前语料库暂未检索到足够直接的原文依据。\n"
                "建议先执行 `python scripts/build_index.py` 更新索引，或在 `corpus/custom/` 添加相关 PDF/DOCX/MD 笔记后再提问。"
            ),
            tool_calls=[],
            usage={"total_tokens": 48},
            model="fake-offline",
        )


def parse_tool_calls(raw_calls: Any) -> list[ToolCallRequest]:
    out: list[ToolCallRequest] = []
    if not raw_calls:
        return out
    for i, tc in enumerate(raw_calls):
        if isinstance(tc, dict):
            fn = tc.get("function") or {}
            arg_str = fn.get("arguments", "{}")
            name = str(fn.get("name", ""))
            cid = str(tc.get("id", f"call_{i+1}"))
        else:
            fn = getattr(tc, "function", None)
            arg_str = getattr(fn, "arguments", "{}") if fn else "{}"
            name = str(getattr(fn, "name", "")) if fn else ""
            cid = str(getattr(tc, "id", f"call_{i+1}"))
        try:
            args = json.loads(arg_str) if isinstance(arg_str, str) else dict(arg_str)
        except Exception:  # noqa: BLE001
            args = {}
        if name:
            out.append(ToolCallRequest(id=cid, name=name, arguments=args))
    return out
