# CodeStudy Harness Agent

> 基于 **OpenAI 原生 API**、参考 [datawhalechina/hello-agents](https://github.com/datawhalechina/hello-agents) 目录分层、并复刻 `box_harness_agent` Harness 治理理念的个人软件工程学习智能体。

## 核心特性

- **hello-agents 原生架构**：`core/` / `agents/` / `tools/` / `context/` / `retrieval/` / `memory/` / `background/` / `observability/` / `skills/` 清晰分层，零重框架耦合。
- **分类快捷提问 Tag**：24 个按「RAG 与检索 / Agent 与 Harness / 面试刷题 / 工程基础 / 测试与产品 / 自测与路线」分组的示例问题，单一数据源 `ui/app.js::QUICK`，首页卡片与输入框「＋ 快捷提问」共用，点击即问。
- **SSE 流式输出与进度可视化**：`/api/ask/stream` 实时推送 `progress`（路由 → 上下文 → 模型理解/生成 → 取证 → 引用与事实校验 → 输出）、`token`、`done`、`error`、`end`；前端运行轨迹卡片按步骤归并重复进度、实时读秒并展示每步耗时与依据数，逐字输出答案，流式失败自动回退 `/api/ask`；LLM 适配器先 `sanitize_messages()` 并对 400/413/429/5xx 降级重试，流式网关不支持时切回标准请求。
- **会话管理与立体圆润界面**：左侧近期对话支持内联重命名与确认删除（`POST /api/session/rename`、`/api/session/delete`）；5 个主题 SVG 图标 + 2 个操作图标统一定义在 `ui/index.html`，界面采用分层阴影、圆角卡片、聚焦光环与磨砂顶栏（参考 box-agent / Cursor / Codex）。
- **2.0 薄 Harness（证据驱动、模型主导）**：安全/权限/只读/引用可定位/出口脱敏做硬，解题路径与工具选择交还主模型；第一批证据并行获取，按证据覆盖度提示缺口补查，连续两轮无新增证据才收敛，不靠堆快捷路由或专属模板。
- **Harness 门禁流水线（不可跳过）**：`pre_decide(danger)` → `pre_act(auth)` → 工具执行（带 `CircuitBreaker` 熔断）→ `citation_gate`（有工具证据必可定位；模型自主直答不强制空引用，但禁编造可定位标识符）→ `post_act(grounding / format / pii)`。
- **Router 只收紧、不放宽**：规则优先，危险意图 0 轮拦截、寒暄 0 轮直答、学习意图只调整工具展示顺序（`hints`），不锁定工具。
- **双通道模型支持**：默认基于 OpenAI 原生 SDK（兼容 DeepSeek / Qwen / Ollama / OpenAI）；`CODESTUDY_ALLOW_MODEL=0` 一键切回离线 `FakeLLM`（同样走原生 `tool_calls` 协议）。
- **混合检索（staged / fusion + RRF）**：SQLite BM25 内容哈希增量索引 + 关键词 + 可选向量重排（默认零依赖 TF-IDF，支持 OpenAI Embedding 与本地 Qdrant 适配器）。
- **开箱即用资料库**（全部开放许可/官方免费/忠实摘要，无盗版商业书）：
  - `corpus/papers/`：16 份 2023–2026 开放论文与官方指南（Agentic RAG、Context Engineering、Multi-Agent、DeepSeek-R1/V3、OpenAI Building Agents、ReAct 等）。
  - `corpus/books/`：977 份开源 Markdown 技术书 + 开放许可 PDF（JavaGuide、CS-Notes、Docker 从入门到实践、Go 语言编程/高级编程、Modern JavaScript Tutorial、You Don't Know JS、labuladong 算法笔记、C 语言系统编程、The Linux Command Line、Python Testing Tutorial、AI-native Product Builder Handbook）。
  - `corpus/mianstack_repo/`：来自 [didilili/mianstack](https://github.com/didilili/mianstack)（MIT）的真实面经与带参考答案高频面试题库；`corpus/mianstack/` 为从 [mianstack.com](https://mianstack.com/) 礼貌抓取的网站示例题（保留原始 URL）。
  - `corpus/articles/`：公众号 / CSDN / 36氪 / JavaGuide 公开文章的忠实摘要笔记卡片（含原文链接，不整篇转载）。

## 目录结构

```text
codestudy/
├── codestudy/          # 主包（参照 hello-agents）
│   ├── core/           # LLM 适配器、BaseAgent、HarnessRuntime、预算、会话、流式
│   ├── agents/         # Router、Gates、GatePipeline、ReAct/Simple/Reflection/PlanSolve
│   ├── tools/          # ToolRegistry、ToolResponse、CircuitBreaker、MCP 占位与内置学习工具
│   ├── context/        # ContextBuilder (MMR + Budget)、TokenCounter、HistoryManager
│   ├── retrieval/      # SQLite BM25、PDF/DOCX/MD 增量入库、RRF staged 检索、可选 Qdrant
│   ├── memory/         # 四类学习记忆 + LearnerProfileStore 掌握度画像
│   ├── background/     # 后台任务管理
│   ├── observability/  # run_id TraceLogger + JSONL 审计
│   ├── skills/         # Markdown 学习方法论 Skills
│   └── server.py       # 零依赖 Web 服务与三栏学习工作台
├── ui/                 # 原生 HTML/CSS/JS 学习工作台（对话 / 引用 / 门禁 / 轨迹）
├── corpus/             # books/、papers/、mianstack_repo/、manifest/sources.json
├── scripts/            # download_corpus.py、build_index.py
├── examples/           # quickstart.py
├── tests/              # 单元测试 + 门禁/路由变异测试
├── AGENTS.md           # Harness 规范
└── pyproject.toml
```

## 快速启动

```powershell
cd D:\code\codestudy

# 1. 构建/增量更新本地语料索引（默认索引 2268 个文件 / 3 万切片）
python scripts/build_index.py

# 2. （可选）安装完整文档与 OpenAI 依赖，用于 PDF 全文解析和在线大模型
python -m pip install -r requirements.txt

# 3. 跑全部单元测试（含门禁与路由变异测试）
python -m unittest discover -s tests -v

# 4. 启动 Web 学习工作台（默认离线 FakeLLM，无需密钥即可体验）
python -m codestudy.server
# 浏览器打开 http://127.0.0.1:8787
```

## 切换真实大模型

复制 `.env.example` 为 `.env`，修改以下几项即可接入任意 OpenAI 兼容网关（OpenAI / DeepSeek / 通义千问 / 本地 Ollama 等）：

```env
CODESTUDY_ALLOW_MODEL=1
OPENAI_API_KEY=sk-your-key
OPENAI_BASE_URL=https://api.openai.com/v1
CODESTUDY_MODEL=gpt-4o-mini
```

## 补充自己的书籍/资料

把任意 PDF / DOCX / MD / TXT 放入 `corpus/custom/`，重新运行 `python scripts/build_index.py`（内容哈希增量，已索引文件不会重复计算）。

可选语料脚本（均可重复执行）：

```powershell
python scripts/download_corpus.py                     # 拉取开放许可论文/书籍与开源技术书
python scripts/crawl_mianstack.py                      # 礼貌抓取面栈精选面试题（--ids / --count 可选）
python scripts/ingest_articles.py                      # 生成公开文章摘要卡片（--url 可追加可直连页面）
```

> 版权边界：只采集开放许可、官方免费与公开摘要；不下载或收录盗版商业书籍。
> 推理开关：`.env` 中 `CODESTUDY_REASONING_EFFORT=none` 会在 hy4 网关上关闭思考推理；如需推理答题请调整该值并接受更长耗时。
