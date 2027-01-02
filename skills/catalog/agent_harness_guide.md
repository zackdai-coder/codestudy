---
name: agent_harness_guide
title: AI Agent 与 Harness 工程规范
description: 讲解 Agent 循环范式（ReAct/Plan-Solve/Reflection）、原生 Tool Calling、记忆与治理门禁
tags: agent, harness, react, tool calling, function calling, memory, 门禁, 多智能体, 上下文工程
---

学习/讲解 AI Agent 知识点时建议按以下结构展开：
1. **核心公式**：Agent = LLM（推理决策）+ Tools（行动）+ Memory（记忆）+ Context Engineering（上下文）+ Harness（门禁与评测）。
2. **经典范式**：ReAct（思考-行动-观察）、Plan-and-Solve（先规划后执行）、Reflection（自我反思迭代）。
3. **Harness 治理**：前置路由（只收紧不放宽）→ 危险命令门禁 → 鉴权/白名单 → 引用校验 → post_act（grounding/format/pii）→ 预算与轮次上限。
4. **高频追问**：原生 Tool Calling 相比提示词 JSON 输出的优势？上下文溢出如何按整组裁剪？如何防死循环？
