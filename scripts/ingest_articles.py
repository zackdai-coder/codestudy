"""把公开技术资讯/公众号/CSDN/36氪文章整理成可引用笔记卡片（纯标准库）。

原则：
- 只收录标题、出处、原文链接与忠实摘要/要点，不整篇转载全文，避免版权风险；
- 每篇标注来源与「仅个人学习」说明；站点 robots 或反爬拦截时不绕过；
- 输出 Markdown 到 corpus/articles/，与书籍/论文走同一套增量索引。

用法：
    python scripts/ingest_articles.py              # 写入内置精选文章卡片
    python scripts/ingest_articles.py --url <URL>  # 从可直连的 HTML 页面提取正文摘要
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "corpus" / "articles"
MANIFEST = ROOT / "corpus" / "manifest" / "sources.json"
UA = "CodeStudyStudyBot/0.2 (personal educational notes; polite)"

# 精选公开文章（公众号 / CSDN / 36氪 / JavaGuide），摘要基于公开页面核对整理
ARTICLES: list[dict[str, str]] = [
    {
        "slug": "36kr-harness-engineering-14-papers",
        "title": "一文读懂 Harness Engineering：从 14 篇工程文章中，寻找那个让 AI 不再离经叛道的壳",
        "source": "36氪 · 36氪的朋友们",
        "date": "2026-04-02",
        "url": "https://36kr.com/p/3749464991187458",
        "tags": "harness, agent, 约束工程, thin-harness",
        "summary": (
            "文章梳理 2025–2026 年围绕 Harness Engineering 的十余篇工程实践，认为 Harness 不是 CLI、Skill、"
            "外化记忆的简单总和，而是围绕大模型建立的「约束工程」，核心是补偿模型当前做不到的事。"
            "三层演进：第一层管「不听话」（CLAUDE.md、JSON 锁、Git 回滚、Context Reset、Repo-as-truth）；"
            "第二层管「群体操作」（多 Agent 共享仓库的锁竞争与无意义修改，需 Planner-Worker-Judge、DAG 门控）；"
            "第三层管「看不清自己」（独立 Evaluator、对抗式 QA、只读沙盒）。"
            "关键结论：Harness 组件本质是「模型能力缺口上的补丁」，模型增强后应果断拆除失效组件，"
            "「护城河不在 Harness 厚度，而在迁移速度」。"
        ),
    },
    {
        "slug": "36kr-harness-rules-to-environment",
        "title": "Harness：当模型不再是瓶颈，AI 的问题才刚刚开始",
        "source": "36氪 · 时氪分享",
        "date": "2026-03-27",
        "url": "https://36kr.com/p/3736640995721472",
        "tags": "harness, 约束, 规则失效, 环境设计",
        "summary": (
            "文章指出 AI 的问题正从「能不能做」转向「能不能稳定收敛」。规则（system prompt / instruction）"
            "在概率系统中只会被理解而非执行，因此约束必须从文本走向系统、从指令走向环境、从「禁止」走向"
            "「让错误路径无法发生」。稳定性不是一次设计出来的，而是在边界条件下反复试错「长出来的」。"
            "对薄 Harness 的直接启示：安全边界要落到执行结构层，业务约束应尽量软化为可验证的证据反馈。"
        ),
    },
    {
        "slug": "36kr-agent-adult-ceremony",
        "title": "2026 年第一季度，AI Agent 完成了它的成人礼",
        "source": "36氪",
        "date": "2026",
        "url": "https://www.36kr.com/p/3760661823505154",
        "tags": "harness, 成本, 组件拆除, 评测",
        "summary": (
            "文章对比了同一模型裸跑与完整 Harness 的成本/效果（Anthropic 数据：9 美元 20 分钟功能损坏，"
            "200 美元 6 小时成品可用），并引用 LangChain Terminal Bench 2.0 从 52.8% 到 66.5% 的"
            "「只换 Harness 不换模型」实验。重点结论：Harness 是暂时护城河但成本高昂；"
            "「Harness 的每一个组件都编码了一条关于模型做不到什么的假设，当假设不再成立，组件就该走了」。"
            "Anthropic 在 Opus 4.6 后拆除 Context Reset、Sprint Contract，改为最终 QA。"
        ),
    },
    {
        "slug": "csdn-agent-harness-2-0",
        "title": "如何构建 AI Agent Harness 2.0，让 AI Agent 比 99% 的开发者更工程化",
        "source": "CSDN 博客",
        "date": "2026-09-09",
        "url": "https://blog.csdn.net/m0_62051288/article/details/164745664",
        "tags": "harness-2.0, verification, feedback, recovery",
        "summary": (
            "系统阐述 Harness 2.0 的 14 项工程实践：上下文按需检索而非倾倒、工具化 API 访问、"
            "把 instruction 变成可执行 constraint（如「测试通过才算完成」）、失败对 agent 可见、"
            "Hooks 主动干预、分层验证（语法/行为/架构）、恢复与重试边界、Git 感知、规划与执行分离。"
            "核心判断：可靠性不来自 agent 更聪明，而来自「错误能被检测、失败可以恢复、"
            "不安全操作受到约束、成功工作被独立验证」。"
        ),
    },
    {
        "slug": "javaguide-harness-six-layers",
        "title": "Harness 是什么？Harness Engineering 六层架构与 Agent 工程实践",
        "source": "JavaGuide",
        "date": "2026",
        "url": "https://javaguide.cn/ai/agent/harness-engineering.html",
        "tags": "harness, 六层架构, context, verification, evaluation",
        "summary": (
            "提出 Harness 六层职责：L1 信息边界、L2 工具系统、L3 执行编排、L4 记忆与状态、"
            "L5 评估与观测、L6 约束校验与恢复。强调「调用过测试工具」不等于「验证通过」；"
            "examples 包括 OpenAI 将 AGENTS.md 缩到约 100 行作为导航入口并以自定义 Linter 执行架构约束、"
            "Anthropic 用 Planner/Generator/Evaluator 分离生成与评估并在模型升级后逐步拆除旧补偿、"
            "Stripe 用确定性节点与最多两轮 CI 控制无人值守 PR。"
            "结论：Harness 该做厚还是做薄，要以「新增检查捕获的错误 vs 运行成本 vs 升级后必要性」衡量。"
        ),
    },
    {
        "slug": "wechat-agent-harness-30-interview",
        "title": "面向 2027 年的 30 道 Agent Harness 架构面试题与答案",
        "source": "微信公众号",
        "date": "2026",
        "url": "https://mp.weixin.qq.com/s?__biz=MzIyNDkxMjQ3OA==&mid=2247513507&idx=1&sn=0ec8da0bdf321fff9f5e0748c8ed5a41",
        "tags": "harness, 面试题, prompt-context-harness, thin-harness",
        "summary": (
            "以问答形式区分 Prompt Engineering（指令）、Context Engineering（该给模型看什么）与 "
            "Harness Engineering（执行环境、安全边界、可观测与恢复）。"
            "强调极简 Harness（如 Pi 的少量默认工具 + 可扩展插件）与框架的区别："
            "框架帮助构建 Agent，Harness 帮助 Agent 可靠运行；"
            "并指出自我学习型 Harness 的缓存/记忆投毒、知识污染与错误固化风险，"
            "要求记忆溯源、版本管理与定期评估。"
        ),
    },
    {
        "slug": "wechat-392-oss-harness-map",
        "title": "350 多个开源项目，一张图看懂 Agent Harness 工程全栈",
        "source": "微信公众号",
        "date": "2026",
        "url": "https://mp.weixin.qq.com/s?__biz=Mzg2NjA2MDAyOA==&mid=2247487893&idx=1&sn=271ffe4fa8a81be2008c8fd40b890a1a",
        "tags": "harness, ETCLOVG, 知识语义平面, 开源生态",
        "summary": (
            "基于 awesome-agent-harness-engineering 汇总 392 条资源（357 个 GitHub 项目、35 篇阅读资料），"
            "提出 ETCLOVG 七层执行架构：Execution Environment、Tool Interface、Context Management、"
            "Lifecycle/Orchestration、Observability、Verification、Governance；"
            "另设 K1–K4 知识语义平面（语义本体、知识工程与质量、知识管理与服务、知识存储与索引），"
            "强调知识平面与执行架构相对独立、协同工作。"
        ),
    },
]


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "nav", "footer", "svg", "form"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.out: list[str] = []
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.skip or tag in self.SKIP:
            self.skip += 1
            return
        if tag in ("p", "h1", "h2", "h3", "li", "div", "br"):
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        if self.skip:
            self.skip -= 1
            return
        if tag in ("p", "h1", "h2", "h3", "li", "div"):
            self._flush()

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self._buf.append(re.sub(r"\s+", " ", data))

    def _flush(self) -> None:
        text = "".join(self._buf).strip()
        self._buf = []
        if text:
            self.out.append(text)

    def text(self) -> str:
        self._flush()
        return "\n".join(self.out)


def write_card(item: dict[str, str]) -> Path:
    dest = OUT_DIR / f"{item['slug']}.md"
    body = (
        f"# {item['title']}\n\n"
        f"> 来源：{item['source']} | 日期：{item['date']} | 原文：[{item['url']}]({item['url']})\n"
        f"> 标签：{item['tags']} | 仅个人学习摘录，忠实摘要，版权归原作者所有\n\n"
        f"## 摘要\n\n{item['summary']}\n"
    )
    dest.write_text(body, encoding="utf-8")
    return dest


def fetch_url(url: str) -> dict[str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8", errors="ignore")
    extractor = _TextExtractor()
    extractor.feed(raw)
    text = extractor.text()
    m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    title = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else url
    slug = re.sub(r"[^a-z0-9]+", "-", url.lower())[:60].strip("-") or "article"
    summary = " ".join(text.split())[:1800]
    return {
        "slug": f"url-{slug}",
        "title": title,
        "source": url.split("/")[2],
        "date": datetime.now(timezone.utc).date().isoformat(),
        "url": url,
        "tags": "web-article",
        "summary": summary,
    }


def update_manifest(items: list[dict[str, str]]) -> None:
    if MANIFEST.exists():
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    else:
        data = {"sources": []}
    arts = data.setdefault("articles", [])
    known = {x.get("url") for x in arts}
    for item in items:
        if item["url"] not in known:
            arts.append({
                "id": f"article-{item['slug']}",
                "title": item["title"],
                "source": item["source"],
                "url": item["url"],
                "filename": f"articles/{item['slug']}.md",
                "category": "web-article",
                "license": "摘要笔记，仅个人学习",
            })
        MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="整理公开文章笔记卡片")
    ap.add_argument("--url", default="", help="额外抓取一个可直连的 HTML 页面")
    args = ap.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    items = list(ARTICLES)
    if args.url:
        items.append(fetch_url(args.url))
    for item in items:
        write_card(item)
        print(f"[OK] {item['slug']}: {item['title'][:60]}")
    update_manifest(items)
    print(f"\nDone: {len(items)} article notes -> {OUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
