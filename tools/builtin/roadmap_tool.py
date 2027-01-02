"""学习路线 / 技能树查询工具。"""

from __future__ import annotations

from schema import Citation, ToolSpec
from tools.registry import ToolRegistry
from tools.response import ToolResponse

ROADMAPS: dict[str, str] = {
    "rag": (
        "RAG 学习路线：\n"
        "1. 基础链路：文档解析(PDF/DOCX/MD) → 切片(chunk/overlap) → BM25 + Embedding 向量索引\n"
        "2. 检索优化：混合召回 + RRF 融合 → Query 改写 → Cross-Encoder 重排\n"
        "3. 进阶架构：Modular RAG → GraphRAG → Self-RAG / CRAG → Agentic RAG\n"
        "4. 评测与治理：Recall@K / MRR / Faithfulness / Citation Gate"
    ),
    "agent": (
        "AI Agent 与 Harness 学习路线：\n"
        "1. 基础范式：OpenAI 原生 Function Calling → ReAct → Plan-and-Solve → Reflection\n"
        "2. 核心子系统：上下文工程(Budget/MMR/截断) + 记忆系统(工作/情景/语义/画像) + MCP 工具协议\n"
        "3. 工程治理(Harness)：前置路由(只收紧) → 门禁流水线 → 熔断/重试 → 轨迹与审计 → 离线评测"
    ),
    "backend": (
        "后端与系统架构学习路线：\n"
        "1. 语言与并发：Python/Go/Java 内存模型、协程/线程、IO 多路复用\n"
        "2. 存储与中间件：MySQL 索引/事务/MVCC、Redis 持久化/缓存一致性、Kafka 顺序与重试\n"
        "3. 分布式架构：CAP/BASE、分布式锁、限流熔断、可观测性(Trace/Metrics/Logs)"
    ),
    "frontend": (
        "前端工程学习路线：\n"
        "1. 语言基础：JS 事件循环、闭包、原型链、TypeScript 类型系统\n"
        "2. 框架与渲染：React/Vue 响应式与 Diff、虚拟 DOM、浏览器渲染管线\n"
        "3. 工程与性能：打包构建、首屏优化、SSE/WebSocket 流式交互与安全(XSS/CSRF)"
    ),
}


def register_roadmap_tool(registry: ToolRegistry) -> None:
    spec = ToolSpec(
        name="get_roadmap",
        description="获取软件工程学习路线图（rag / agent / backend / frontend）。",
        parameters={
            "type": "object",
            "properties": {
                "domain": {"type": "string", "description": "方向：rag | agent | backend | frontend"},
            },
            "required": ["domain"],
        },
        side_effect="read",
        risk="low",
        enabled=True,
        domain="plan",
        priority=30,
        triggers=("路线", "规划", "怎么学", "学习路径", "roadmap"),
    )

    def _run(args: dict) -> ToolResponse:
        dom = str(args.get("domain", "agent")).strip().lower()
        key = "agent"
        for k in ROADMAPS:
            if k in dom:
                key = k
                break
        if "后端" in dom:
            key = "backend"
        elif "前端" in dom:
            key = "frontend"
        body = ROADMAPS[key]
        cite = Citation(source=f"skill:roadmap_{key}", locator="L1-L5", snippet=body, score=1.0, title=f"{key.upper()} 学习路线", kind="skill")
        return ToolResponse(True, spec.name, body, citations=[cite])

    registry.register(spec, _run)
