"""Harness 运行循环（原生 OpenAI Tool Calling + 门禁流水线 + 停止条件 + Trace）。"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from ..agents.evidence import assess_coverage, coverage_hint
from ..agents.gates import citation_gate, fallback_answer
from ..agents.pipeline import GateContext, GatePipeline, default_pipeline
from ..agents.router import Router
from ..context import ContextBuilder, gather_packets
from ..observability.trace_logger import TraceLogger, new_run_id
from ..schema import Citation, RunResult
from ..security import mask_text
from ..tools.tool_filter import filter_tools
from .budget import CallBudget
from .components import AgentComponents
from .llm import LLMResponse

# 2.0 薄 Harness 全局核心契约：安全/事实边界做硬，业务解题路径交还主模型
THIN_HARNESS_SYSTEM_PROMPT = (
    "你是 CodeStudy 软件工程学习智能体，帮助个人开发者学习语言、前后端架构、数据库、"
    "RAG、AI Agent 与高频面试题。\n"
    "优先理解用户真正要解决的问题；需要事实时用可用只读工具自主获取证据，按缺口继续查证，"
    "不预设固定步骤，也不重复已确认的查询。\n"
    "接口定义以 YApi/公开文档为准，运行行为以代码为准，业务流程以已核验资料为依据；"
    "不同来源冲突时明确说明。\n"
    "不编造文件名、页码、行号、配置键、接口名或数值；引用必须来自工具返回的可定位来源，"
    "证据不足时说明已确认部分与待确认项。\n"
    "先直接回答用户的问题，再给出必要依据；根据问题复杂度决定篇幅，"
    "只在有需要时提供接入步骤、示例与风险说明。"
)


class HarnessRuntime:
    def __init__(
        self,
        components: AgentComponents,
        router: Router | None = None,
        pipeline: GatePipeline | None = None,
    ) -> None:
        self.c = components
        self.router = router or Router()
        self.pipeline = pipeline or default_pipeline()

    def _execute_tool_call(
        self,
        tc: Any,
        question: str,
        role: str,
        round_num: int,
    ) -> dict[str, Any]:
        """单条工具调用：硬门禁 → 熔断 → 执行；只读工具可并行调度。"""
        out: dict[str, Any] = {
            "id": tc.id, "name": tc.name, "ok": False, "content": "",
            "citations": [], "gate_records": [], "events": [], "error": "",
        }
        spec = self.c.tools.get_spec(tc.name)
        d_res, d_recs = self.pipeline.run(
            "pre_decide",
            GateContext(
                question=question, role=role, config=self.c.config,
                decision={"action": "tool", "tool": tc.name, "args": tc.arguments},
            ),
        )
        out["gate_records"].extend({"stage": "pre_decide", **r} for r in d_recs)
        if not d_res.allowed:
            out["content"] = f"拦截：{d_res.reason}"
            return out

        a_res, a_recs = self.pipeline.run(
            "pre_act",
            GateContext(
                question=question, role=role, config=self.c.config,
                tool_name=tc.name, tool_args=tc.arguments, spec=spec,
            ),
        )
        out["gate_records"].extend({"stage": "pre_act", **r} for r in a_recs)
        if not a_res.allowed:
            out["content"] = f"鉴权拒绝：{a_res.reason}"
            return out

        if not self.c.circuit_breaker.allow(tc.name):
            out["content"] = f"工具 {tc.name} 熔断跳过"
            return out

        t_args = dict(tc.arguments)
        if tc.name == "search_corpus" and "round_num" not in t_args:
            t_args["round_num"] = round_num
        tres = self.c.tools.execute(tc.name, t_args)
        out["citations"] = list(tres.citations)
        if tres.ok:
            self.c.circuit_breaker.record_success(tc.name)
            out["ok"] = True
            out["content"] = tres.content[:3200]
        else:
            self.c.circuit_breaker.record_failure(tc.name)
            out["error"] = str(tres.error)
            out["content"] = f"工具失败：{tres.error}"
        return out

    def _execute_tool_batch(
        self,
        calls: list[Any],
        question: str,
        role: str,
        round_num: int,
    ) -> list[dict[str, Any]]:
        """第一批证据并行获取；单调用直接执行，顺序与模型 tool_calls 一致。"""
        if len(calls) <= 1:
            return [self._execute_tool_call(c, question, role, round_num) for c in calls]
        with ThreadPoolExecutor(max_workers=min(3, len(calls))) as pool:
            return list(pool.map(lambda c: self._execute_tool_call(c, question, role, round_num), calls))

    def run(
        self,
        question: str,
        role: str = "learner",
        session_id: str | None = None,
        system_prompt: str = "",
        agent_name: str = "ReActStudyAgent",
    ) -> RunResult:
        for ev in self.run_stream(question, role, session_id, system_prompt, agent_name):
            if ev["type"] == "done":
                return ev["result"]
        raise RuntimeError("运行循环未产生结果")

    def run_stream(
        self,
        question: str,
        role: str = "learner",
        session_id: str | None = None,
        system_prompt: str = "",
        agent_name: str = "ReActStudyAgent",
        stream: bool = True,
    ):
        """2.0 流式运行：实时产出进度、工具证据与答案增量，最后产出完整 RunResult。"""
        def event(stage: str, label: str, **extra: Any) -> dict[str, Any]:
            return {"type": "progress", "stage": stage, "label": label, **extra}

        run_id = new_run_id()
        trace = TraceLogger(self.c.config.trace_log_path)
        budget = CallBudget(
            max_calls=self.c.config.budget_calls,
            max_tokens=self.c.config.max_tokens,
            timeout_seconds=self.c.config.request_timeout,
        )
        gate_records: dict[str, list[dict[str, Any]]] = {"pre_decide": [], "pre_act": [], "validator": [], "post_act": []}
        collected_citations: list[Citation] = []
        seen_cites: set[tuple[str, str]] = set()
        pending: list[str] = []

        trace.record("observe", "收到学习请求", role=role, session_id=session_id or "")

        # 1. 前置路由（只收紧不放宽）
        route_dec = self.router.route(question)
        trace.record("route", f"意图={route_dec.intent} 路由={route_dec.route}", **route_dec.as_dict())
        yield event("route", f"前置判断：{route_dec.intent} · {route_dec.reason}", intent=route_dec.intent)

        if route_dec.route == "reject":
            # 仍走 pre_decide 门禁落痕
            yield event("route", "安全门禁前置拦截", intent=route_dec.intent)
            gctx = GateContext(question=question, role=role, config=self.c.config)
            res, recs = self.pipeline.run("pre_decide", gctx)
            gate_records["pre_decide"].extend(recs)
            ans = f"请求已被安全门禁拦截：{res.reason or route_dec.reason}"
            metrics = {"total_ms": budget.elapsed_ms(), "rounds": 0, "model_calls": 0, "tokens": 0}
            trace.flush_run(run_id, question, "blocked", metrics)
            yield {"type": "token", "text": ans}
            yield {"type": "done", "result": RunResult(
                answer=ans,
                citations=[],
                pending=[],
                status="blocked",
                run_id=run_id,
                route=route_dec.as_dict(),
                trace=trace.events,
                gates=gate_records,
                metrics=metrics,
                agent_name=agent_name,
            )}
            return

        if route_dec.route == "direct":
            yield event("route", "寒暄/能力直答（0 轮）", intent=route_dec.intent)
            ans = mask_text(route_dec.direct_answer)
            metrics = {"total_ms": budget.elapsed_ms(), "rounds": 0, "model_calls": 0, "tokens": 0}
            trace.record("direct", "0 轮直答")
            trace.flush_run(run_id, question, "completed", metrics)
            yield {"type": "token", "text": ans}
            yield {"type": "done", "result": RunResult(
                answer=ans,
                citations=[],
                pending=[],
                status="completed",
                run_id=run_id,
                route=route_dec.as_dict(),
                trace=trace.events,
                gates=gate_records,
                metrics=metrics,
                agent_name=agent_name,
            )}
            return

        # 2. 强制 pre_decide 危险命令门禁（即便路由放行也不可跳过）
        pre_res, pre_recs = self.pipeline.run("pre_decide", GateContext(question=question, role=role, config=self.c.config))
        gate_records["pre_decide"].extend(pre_recs)
        if not pre_res.allowed:
            ans = f"请求已被安全门禁拦截：{pre_res.reason}"
            metrics = {"total_ms": budget.elapsed_ms(), "rounds": 0, "model_calls": 0, "tokens": 0}
            trace.record("gate:pre_decide", pre_res.reason, code=pre_res.code)
            trace.flush_run(run_id, question, "blocked", metrics)
            yield event("gate", pre_res.reason, code=pre_res.code)
            yield {"type": "token", "text": ans}
            yield {"type": "done", "result": RunResult(
                answer=ans,
                status="blocked",
                run_id=run_id,
                route=route_dec.as_dict(),
                trace=trace.events,
                gates=gate_records,
                metrics=metrics,
                agent_name=agent_name,
            )}
            return

        # 3. 组装上下文工程（Gather → MMR Select → Structure → Budget）
        history_pairs = self.c.sessions.history_pairs(session_id, limit=4) if session_id else []
        packets = gather_packets(
            question=question,
            profile_store=self.c.profile,
            memory_store=self.c.memory,
            skills_loader=self.c.skills,
            history_pairs=history_pairs,
        )
        ctx_result = ContextBuilder(max_tokens=self.c.config.max_tokens).build(packets)
        trace.record("context", "构建上下文预算完成", **ctx_result.diagnostics)
        yield event("context", "上下文与技能已装配", **ctx_result.diagnostics)

        # 4. 构造原生 OpenAI messages 与 tools
        avail_specs = filter_tools(self.c.tools.all_specs(enabled_only=True), role=role, hints=route_dec.hints)
        openai_tools = [s.to_openai_tool() for s in avail_specs]
        sys_parts = [system_prompt or THIN_HARNESS_SYSTEM_PROMPT]
        if self.c.config.model_ready:
            effort = self.c.config.reasoning_effort or "默认"
            sys_parts.append(
                f"[运行配置，非语料依据] 当前对话底层模型标识：{self.c.config.model}；reasoning_effort={effort}。"
            )
        if ctx_result.rendered:
            sys_parts.append(ctx_result.rendered)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": "\n\n".join(sys_parts)},
            {"role": "user", "content": question},
        ]

        # 5. Harness Loop（≤ max_rounds）
        max_rounds = self.c.config.max_rounds
        candidate_answer = ""
        final_status = "degraded"
        rounds_used = 0
        consecutive_tool_failures = 0
        stagnant_rounds = 0

        for round_num in range(1, max_rounds + 1):
            rounds_used = round_num
            exhausted, ex_reason = budget.exhausted()
            if exhausted:
                pending.append(ex_reason)
                trace.record("budget", ex_reason)
                break

            yield event("decide", f"第 {round_num} 轮 · 主模型理解与决策", round=round_num)
            resp: LLMResponse | None = None
            if stream and hasattr(self.c.llm, "stream_chat"):
                buf: list[str] = []
                final_chunk = None
                emitted = 0
                for ch in self.c.llm.stream_chat(messages, openai_tools, self.c.config.temperature):
                    if ch.raw.get("error"):
                        final_chunk = ch
                        break
                    if ch.text:
                        buf.append(ch.text)
                        if len("".join(buf)) - emitted >= 160:
                            emitted = len("".join(buf))
                            yield event("decide", f"第 {round_num} 轮 · 主模型正在生成回答（{emitted} 字）", round=round_num)
                    if ch.tool_calls or ch.usage or ch.model or ch.raw:
                        final_chunk = ch
                if final_chunk is not None and final_chunk.raw.get("error"):
                    # 流式网关不支持时退回标准请求，避免让 SSE 通道成为新的单点故障
                    yield event("decide", "流式通道不可用，已切换标准模型请求", round=round_num)
                    resp = self.c.llm.chat(messages=messages, tools=openai_tools, temperature=self.c.config.temperature)
                else:
                    resp = LLMResponse(
                        content="".join(buf),
                        tool_calls=final_chunk.tool_calls if final_chunk else [],
                        usage=final_chunk.usage if final_chunk else {},
                        model=final_chunk.model if final_chunk else "",
                        raw=final_chunk.raw if final_chunk else {},
                    )
            if resp is None:
                resp = self.c.llm.chat(messages=messages, tools=openai_tools, temperature=self.c.config.temperature)
            budget.record_call(tokens=int((resp.usage or {}).get("total_tokens", 0)))
            if resp.raw.get("error"):
                pending.append(f"模型调用失败：{resp.raw['error']}")
                trace.record("error", pending[-1])
                yield event("error", pending[-1])
                break
            trace.record(
                "decide",
                f"第 {round_num} 轮模型决策",
                model=resp.model,
                tool_calls=len(resp.tool_calls),
            )

            # 5a. 模型自主选择工具 → 并行获取第一批证据 / 按缺口补查
            if resp.tool_calls:
                calls = resp.tool_calls[:3]
                assistant_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": resp.content or None,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {"name": tc.name, "arguments": json.dumps(tc.arguments, ensure_ascii=False)},
                        }
                        for tc in calls
                    ],
                }
                messages.append(assistant_msg)

                before = len(collected_citations)
                for res in self._execute_tool_batch(calls, question, role, round_num):
                    messages.append({"role": "tool", "tool_call_id": res["id"], "content": res["content"]})
                    for gr in res["gate_records"]:
                        gate_records[gr["stage"]].append({k: v for k, v in gr.items() if k != "stage"})
                    if res["ok"]:
                        consecutive_tool_failures = 0
                        for cite in res["citations"]:
                            key = (cite.source, cite.locator)
                            if key not in seen_cites:
                                seen_cites.add(key)
                                collected_citations.append(cite)
                        trace.record("act", f"执行 {res['name']} 成功", citations=len(res["citations"]))
                        yield event(
                            "act",
                            f"取证 {res['name']} · 新增 {len(res['citations'])} 条引用",
                            tool=res["name"],
                            citations=len(res["citations"]),
                            total_citations=len(collected_citations),
                        )
                    else:
                        consecutive_tool_failures += 1
                        trace.record("act", f"执行 {res['name']} 失败：{res['error']}")
                        yield event("act", f"取证 {res['name']} 失败：{res['error']}", tool=res["name"])

                # 证据覆盖度：只给模型 user 参考提示，不写进引用、不锁定工具
                coverage = assess_coverage(
                    question, " ".join(f"{c.title} {c.snippet}" for c in collected_citations)
                )
                hint = coverage_hint(coverage)
                if hint:
                    messages.append({"role": "user", "content": hint})
                    trace.record("evidence", "发现证据缺口", missing=coverage.missing[:5])
                    yield event("evidence", f"证据缺口补查：{'、'.join(coverage.missing[:3])}", missing=coverage.missing[:5])

                if len(collected_citations) == before:
                    stagnant_rounds += 1
                else:
                    stagnant_rounds = 0
                if stagnant_rounds >= 2:
                    messages.append(
                        {"role": "user", "content": "[停止提示] 连续两轮没有新增有效证据，请基于现有证据作答，缺口写明待确认。"}
                    )
                    trace.record("evidence", "连续两轮无新增证据，提示收敛")

                if consecutive_tool_failures >= 3:
                    pending.append("工具连续失败，提前结束循环")
                    break
                continue

            # 5b. 模型不再调用工具 → 校验最终答案
            candidate_answer = (resp.content or "").strip()
            messages.append({"role": "assistant", "content": candidate_answer})

            cit_res, valid_cites = citation_gate(
                candidate_answer,
                collected_citations,
                self.c.retrieval.store,
                require_citation=bool(collected_citations),
            )
            gate_records["validator"].append({"gate": "citation", **cit_res.as_dict()})
            trace.record("validate", cit_res.reason, code=cit_res.code, valid_count=len(valid_cites))
            yield event("validate", f"引用校验：{cit_res.reason}", valid_count=len(valid_cites))

            if not cit_res.allowed:
                if cit_res.fallback == "retry" and round_num < max_rounds:
                    messages.append(
                        {
                            "role": "user",
                            "content": f"[校验反馈] {cit_res.reason}。请先调用检索工具获取可定位引用后再作答。",
                        }
                    )
                    continue
                collected_citations = valid_cites
                pending.append(cit_res.reason)
                break

            collected_citations = valid_cites

            post_res, post_recs = self.pipeline.run(
                "post_act",
                GateContext(
                    question=question,
                    role=role,
                    config=self.c.config,
                    answer=candidate_answer,
                    citations=collected_citations,
                ),
            )
            gate_records["post_act"].extend(post_recs)
            trace.record("post_act", post_res.reason, code=post_res.code)
            yield event("post_act", f"安全与事实校验：{post_res.reason}")

            if post_res.allowed:
                final_status = "completed"
                break
            if post_res.fallback == "retry" and round_num < max_rounds:
                messages.append(
                    {"role": "user", "content": f"[校验反馈] {post_res.reason}。请严格依据已检索引用重写答案。"}
                )
                continue
            pending.append(post_res.reason)
            break

        if final_status != "completed":
            fb_ans, fb_pending = fallback_answer(
                question,
                collected_citations,
                "; ".join(pending) or "达到最大轮次仍未通过全部门禁",
            )
            final_answer = mask_text(fb_ans)
            pending = fb_pending
        else:
            final_answer = mask_text(candidate_answer)

        metrics = {
            "total_ms": budget.elapsed_ms(),
            "rounds": rounds_used,
            "model_calls": budget.calls,
            "tokens": budget.tokens,
            "citations": len(collected_citations),
        }
        trace.flush_run(run_id, question, final_status, metrics)

        if session_id:
            self.c.sessions.ensure_session(session_id)
            self.c.sessions.append(session_id, "user", question, run_id=run_id)
            self.c.sessions.append(
                session_id,
                "assistant",
                final_answer,
                run_id=run_id,
                meta={"status": final_status, "citations": [c.as_dict() for c in collected_citations]},
            )

        if stream:
            yield event("answer", "校验通过，正在输出最终回答")
            for i in range(0, len(final_answer), 12):
                yield {"type": "token", "text": final_answer[i : i + 12]}
                time.sleep(0.008)
        yield {"type": "done", "result": RunResult(
            answer=final_answer,
            citations=collected_citations,
            pending=pending,
            status=final_status,
            run_id=run_id,
            route=route_dec.as_dict(),
            trace=trace.events,
            gates=gate_records,
            metrics=metrics,
            agent_name=agent_name,
        )}
