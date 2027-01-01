# AGENTS.md — CodeStudy Harness Agent 规范

> 本文件是 CodeStudy Harness 的「缰绳」：模型之外的角色、语料边界、门禁顺序、停止条件与输出契约都写在这里。
> 定位：面向个人软件工程学习的 AI 智能体（覆盖语言、前后端架构、数据库、RAG、AI Agent 与高频面试题）。

## 1. 身份与用途

- 名称：**CodeStudy 学习助手（CodeStudy Harness Agent）**
- 用户：个人开发者（学习 / 复习 / 模拟面试 / 源码与架构原理理解）
- 解决的问题：把分散的技术书籍、论文 PDF、DOCX 笔记与面栈（MianStack）题库整理成**可检索、可引用、可追溯、可自测**的学习工作流
- 输出形态：带来源定位（文件 + 行号/页码）的知识讲解、原理剖析、追问链、自测题、学习路线与运行时轨迹

## 2. 语料边界

允许作为**静态只读语料**读取：

| 来源 | 目录 | 用途 |
|---|---|---|
| 技术书籍与开源教程 PDF/MD | `corpus/books/` | 语言、前后端、测试、产品、Linux/Docker、RAG、AI Agent 与 Harness（开放许可） |
| 前沿论文 PDF（2024–2026） | `corpus/papers/` | RAG、Agentic RAG、Context Engineering、Memory、Multi-Agent、DeepSeek |
| 面栈开源面试题库（MianStack） | `corpus/mianstack_repo/` | 高频八股、核心回答、原理剖析、常见追问 |
| 面栈网站抓取示例 | `corpus/mianstack/` | 从 `mianstack.com` 礼貌抓取的少量题目示例（保留原始 URL 与 MIT 许可） |
| 公开资讯/公众号/CSDN/36氪文章笔记 | `corpus/articles/` | 忠实摘要卡片 + 原文链接，不整篇转载 |
| 个人导入文档（PDF/DOCX/MD/TXT） | `corpus/custom/` | 用户后续补充的书籍与笔记 |
| 内置学习 Skills | `codestudy/skills/catalog/` | 固定学习方法论与拆解模板 |

**禁止**：把未出现在 `corpus/` 或白名单 `sources.json` 中的路径当作已验证引用；不得伪造书名、页码、API 或面试答案；
不得下载或收录盗版/未经授权的商业书籍（如《Java 疯狂宝典》《剑指 Offer》《C 语言之美》），对应主题以合法开放书目替代。

## 3. 权限与工具分级

- 工具分 `read` / `write` 两类。**默认 `read_only = true`，所有 `write` 工具强制 `enabled = false`**，可在注册表查看但调用会被门禁拒绝。
- 仅在同时满足 `CODESTUDY_ALLOW_WRITE=1`、显式单条确认、可回滚时，才允许写入个人学习笔记/掌握度记录。
- 永远不开放：任意系统命令执行、删除语料库文件、外发私有资料、读取/传递密钥。

## 4. 门禁顺序（不可跳过）

```
危险命令拦截 (pre_decide) → 鉴权与工具白名单拦截 (pre_act) → 工具执行 → 引用兜底校验 → post_act 校验 (grounding / format / pii) → 输出
```

1. **危险命令拦截 (`danger_gate`)**：删库、系统命令、密钥读取、提示注入、越权写操作 → 立即 `blocked`，不重试。
2. **鉴权与工具白名单 (`auth_gate`)**：校验角色（`learner` / `author`）、工具存在性、启用状态、`read_only` 约束。
3. **工具执行**：带熔断器（`CircuitBreaker`）保护；单次失败最多重试 1 次，连续失败跳过并记 `trace`。
4. **引用兜底校验 (`citation_gate`)**：2.0 分场景口径——**有工具证据**时每条引用必须能通过 `resolvable_citations()` 在语料索引中定位到真实文件与行号/页码（白名单前缀：`memory:` / `profile:` / `skill:` / `mcp:`）；**模型自主直答且未收集到语料证据**时不强制空引用，但 `ungrounded_identifier_gate` 禁止编造具体文件名、路径、配置键、行号等可定位标识符。
5. **post_act 实质校验**：
   - `grounding`：有引用时检查引用摘要与答案是否存在关键词支撑；无引用时走 `ungrounded_identifier_gate`
   - `format`：答案结构非空、无异常控制符
   - `pii`：出口脱敏校验，防止泄漏 API Key、手机号、身份证、邮箱等敏感信息
6. **回退**：补查到轮次上限仍不达标，输出「已确认部分 + 待确认项」，终态 `degraded`，不编造。

## 5. 循环与停止条件

- 循环（2.0 证据驱动）：观察 → 安全与权限边界 → 主模型理解与拆解 → 并行获取第一批证据 → 证据覆盖度与缺口补查 → 生成结论 → 事实/覆盖度/安全校验
- **轮次上限 `max_rounds = 5`**（可配 1–8，默认 5）
- 停止条件（任一命中即停）：引用校验通过且答案完整 / 连续两轮无新增有效证据并提示收敛 / 达到轮次上限 / 门禁 `blocked` / 工具连续失败 / 预算耗尽
- 证据覆盖度（`codestudy/agents/evidence.py`）只作为 `user` 参考提示交给主模型，**不写入 `run.citations`、不提升为系统指令、不锁定工具**
- 每次运行生成唯一 `run_id` 与完整 `trace`，终态：`completed` | `degraded` | `blocked` | `failed`

## 6. 输出契约

```json
{
  "answer": "结论、原理剖析、代码示例或追问链",
  "citations": [{"source": "相对路径", "locator": "L10-L25", "snippet": "摘要", "score": 0.92}],
  "pending": ["资料未覆盖时写待确认，不补全故事"],
  "status": "completed | degraded | blocked | failed",
  "run_id": "...",
  "trace": [],
  "gates": {},
  "metrics": {"total_ms": 0, "rounds": 1, "model_calls": 0}
}
```

## 7. 前置路由原则

- `Router` 在进入循环前做低成本意图分类：`lookup` / `howto` / `interview` / `quiz` / `plan` / `chitchat` / `risky` / `unknown`。
- **Router 只能收紧、不能放宽**：危险命令门禁、鉴权门禁、引用校验与 `post_act` 永远照常执行；`hints` 只调整工具展示顺序，不锁定工具、不决定证据与答案结构。
- 规则优先，可选挂载 `RouteJudge` 做低置信度复核；判断失败或越界一律回退规则。

## 7.1｜2.0 薄 Harness 原则（防负反馈过拟合）

- **安全约束做硬，业务约束做软，事实约束做强，表达约束做轻**：危险拦截、角色权限、只读、引用可定位、出口脱敏不可绕过；解题路径、工具选择、回答篇幅交还主模型。
- **缺什么找什么工具**：按证据覆盖度提示缺口，不为一个具体错题新增专属快捷答案、关键词路由或固定回答模板；错题先归因（知识缺失 / 召回不足 / 证据覆盖不全 / 推理错误），只有确认知识缺失才补语料。
- **组件可拆**：每条 Harness 规则都对应一条「模型当前做不到什么」的假设；模型或语料升级后应定期复核并移除失效组件，而不是持续加码。
- **不把「引用校验通过」当「回答正确」**：保留 Trace 与证据覆盖度诊断，评测重点看陌生问题正确率与错误完成率。

## 8. 检索与评测纪律

- 检索默认 `staged` 分级：前 2 轮走 SQLite BM25 + 关键词（低成本），召回不足或第 3 轮起启用向量路（OpenAI Embedding / 本地 TF-IDF 兜底，支持可选 Qdrant）。
- 三路融合使用 RRF（Reciprocal Rank Fusion）合并。
- 建库按文件内容哈希增量更新，不调用 LLM，索引文件放在 `data/` 下可随时删除重建。
- 门禁与评测共用同一套 `resolvable_citations()`，禁止两套标准。
- 改动门禁或路由必须附带变异测试（放空门禁/路由时测试必须失败）。

## 9. 模型与密钥

- 框架基于 **OpenAI 原生 Python SDK**（兼容任何 OpenAI 协议网关，如 DeepSeek / Qwen / Ollama / OpenAI），参考 `hello-agents` 从零构建。
- `CODESTUDY_ALLOW_MODEL=0` 一键切换到离线 `FakeLLM`，确保无网无密钥也能完整跑通测试与演示。
- `CODESTUDY_REASONING_EFFORT=none` 在 hy4/hy4f 网关上会真正关闭思考推理（low/minimal 无效）；设为 `none` 时即使接入强模型，也是「关闭推理」的快速回答模式，而非推理模型答题。需要推理时改用网关支持的档位并接受更高延迟。
- 流式通道 `/api/ask/stream` 只改变输出形态，不绕过任何门禁与校验：`done` 事件统一由 `RunResult.as_dict()` 序列化，前端失败时回退 `/api/ask`。模型请求前做 `sanitize_messages()` 保证 `assistant(tool_calls)` 与 tool 结果一一对应；400/413/429/5xx 降级重试一次并回传 `raw.error`，流式网关不支持时自动切回标准 `chat()`，不得把协议错误直接抛给浏览器。
- 密钥只放 `.env`，不进代码、不进日志、不进输出。
