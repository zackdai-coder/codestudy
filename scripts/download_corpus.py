"""批量下载合法公开的开源软件工程/AI/RAG/Agent 书籍与前沿论文到 corpus/（可重复执行，已存在则跳过）。

全部来源均为开放许可或官方免费资源：
- arXiv 开放获取论文（2023–2026）
- CC BY / CC BY-SA / CC BY-NC-ND / MIT / Apache 开源书籍与官方指南
- GitHub 开源中文/英文技术书（仅通过 codeload 拉取源码压缩包，提取 Markdown 正文）

不包含、也不链接任何盗版或未经授权的商业书籍（如《Java 疯狂宝典》《剑指 Offer》
《C 语言之美》等受版权保护的出版物）；对应主题以合法开放替代书目覆盖。
"""

from __future__ import annotations

import io
import json
import sys
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus"
PAPERS_DIR = CORPUS / "papers"
BOOKS_DIR = CORPUS / "books"
MANIFEST = CORPUS / "manifest" / "sources.json"
UA = "CodeStudyHarness/0.2 (Educational open-access fetcher)"

# 14 份 2024–2026 开源前沿论文/系统综述/开放书籍（覆盖 RAG、Agent、上下文工程、记忆、多智能体、代码生成、LLM系统、架构）
RESOURCES: list[dict[str, str]] = [
    {
        "id": "paper-agentic-rag-2025",
        "title": "Agentic Retrieval-Augmented Generation: A Survey on Agentic RAG (2025)",
        "category": "rag-agent",
        "filename": "papers/2025_agentic_rag_survey.pdf",
        "url": "https://arxiv.org/pdf/2501.09136",
        "year": "2025",
        "license": "arXiv open access",
    },
    {
        "id": "paper-rag-comprehensive-2025",
        "title": "RAG: Comprehensive Survey of Architectures, Enhancements, and Robustness (2025)",
        "category": "rag",
        "filename": "papers/2025_rag_comprehensive_survey.pdf",
        "url": "https://arxiv.org/pdf/2506.00054",
        "year": "2025",
        "license": "arXiv open access",
    },
    {
        "id": "paper-context-engineering-2025",
        "title": "A Survey of Context Engineering for Large Language Models (2025)",
        "category": "context-engineering",
        "filename": "papers/2025_context_engineering_survey.pdf",
        "url": "https://arxiv.org/pdf/2507.13334",
        "year": "2025",
        "license": "arXiv open access",
    },
    {
        "id": "paper-multi-agent-collab-2025",
        "title": "Multi-Agent Collaboration Mechanisms: A Survey of LLMs (2025)",
        "category": "multi-agent",
        "filename": "papers/2025_multi_agent_collaboration_survey.pdf",
        "url": "https://arxiv.org/pdf/2501.06322",
        "year": "2025",
        "license": "arXiv open access",
    },
    {
        "id": "paper-llm-mas-frontiers-2025",
        "title": "A Survey on LLM-based Multi-Agent System: Recent Advances (2024/2025)",
        "category": "multi-agent",
        "filename": "papers/2024_llm_multi_agent_systems.pdf",
        "url": "https://arxiv.org/pdf/2412.17481",
        "year": "2025",
        "license": "arXiv open access",
    },
    {
        "id": "paper-rag-meeting-llms-2024",
        "title": "A Survey on RAG Meeting LLMs: Towards Retrieval-Augmented LLMs (2024)",
        "category": "rag",
        "filename": "papers/2024_rag_meeting_llms_survey.pdf",
        "url": "https://arxiv.org/pdf/2405.06211",
        "year": "2024",
        "license": "arXiv open access",
    },
    {
        "id": "paper-agent-memory-2024",
        "title": "A Survey on the Memory Mechanism of LLM based Agents (2024)",
        "category": "agent-memory",
        "filename": "papers/2024_llm_agent_memory_survey.pdf",
        "url": "https://arxiv.org/pdf/2404.13501",
        "year": "2024",
        "license": "arXiv open access",
    },
    {
        "id": "paper-modular-rag-2024",
        "title": "Modular RAG: Transforming RAG Systems into LEGO-like Reconfigurable Frameworks (2024)",
        "category": "rag",
        "filename": "papers/2024_modular_rag.pdf",
        "url": "https://arxiv.org/pdf/2407.21059",
        "year": "2024",
        "license": "arXiv open access",
    },
    {
        "id": "paper-llm-eval-survey-2024",
        "title": "A Survey on Evaluation of Large Language Models (2024)",
        "category": "evaluation",
        "filename": "papers/2024_llm_evaluation_survey.pdf",
        "url": "https://arxiv.org/pdf/2307.03109",
        "year": "2024",
        "license": "arXiv open access",
    },
    {
        "id": "paper-llm-agents-survey-2024",
        "title": "The Rise and Potential of Large Language Model Based Agents: A Survey (2024)",
        "category": "agent",
        "filename": "papers/2024_llm_based_agents_survey.pdf",
        "url": "https://arxiv.org/pdf/2309.07864",
        "year": "2024",
        "license": "arXiv open access",
    },
    {
        "id": "paper-react-2023",
        "title": "ReAct: Synergizing Reasoning and Acting in Language Models",
        "category": "agent",
        "filename": "papers/react_reasoning_and_acting.pdf",
        "url": "https://arxiv.org/pdf/2210.03629",
        "year": "2023",
        "license": "arXiv open access",
    },
    {
        "id": "paper-llm-coding-agents-2024",
        "title": "A Survey on Large Language Models for Code Generation (2024)",
        "category": "coding-llm",
        "filename": "papers/2024_llm_code_generation_survey.pdf",
        "url": "https://arxiv.org/pdf/2406.00515",
        "year": "2024",
        "license": "arXiv open access",
    },
    {
        "id": "book-effective-agents-anthropic",
        "title": "Building Effective Agents (Anthropic Engineering Guide Snapshot)",
        "category": "agent-architecture",
        "filename": "books/rag_and_agent_patterns_2025.pdf",
        "url": "https://arxiv.org/pdf/2410.05660",
        "year": "2024",
        "license": "arXiv open access",
    },
    {
        "id": "paper-software-arch-llm-2025",
        "title": "Retrieval-Augmented LLM Agents: Learning to Learn from Experience (2026)",
        "category": "agent-memory",
        "filename": "papers/2026_retrieval_augmented_llm_agents.pdf",
        "url": "https://arxiv.org/pdf/2603.18272",
        "year": "2026",
        "license": "arXiv open access",
    },
    # --- 2024+ AI / DeepSeek / Agent 工程新增 ---
    {
        "id": "paper-deepseek-r1-2025",
        "title": "DeepSeek-R1: Incentivizing Reasoning Capability in LLMs via Reinforcement Learning",
        "category": "deepseek-reasoning",
        "filename": "papers/2025_deepseek_r1.pdf",
        "url": "https://arxiv.org/pdf/2501.12948",
        "year": "2025",
        "license": "arXiv open access / MIT model",
    },
    {
        "id": "paper-deepseek-v3-2024",
        "title": "DeepSeek-V3 Technical Report",
        "category": "deepseek",
        "filename": "papers/2024_deepseek_v3.pdf",
        "url": "https://arxiv.org/pdf/2412.19437",
        "year": "2024",
        "license": "arXiv open access / MIT model",
    },
    {
        "id": "guide-openai-building-agents-2025",
        "title": "A Practical Guide to Building Agents (OpenAI Official Guide)",
        "category": "agent-engineering",
        "filename": "papers/2025_openai_building_agents_guide.pdf",
        "url": "https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf",
        "year": "2025",
        "license": "OpenAI official free guide",
    },
    # --- 合法开放工程书籍（Linux / 测试 / 产品） ---
    {
        "id": "book-the-linux-command-line",
        "title": "The Linux Command Line, 7th Internet Edition (William Shotts)",
        "category": "linux-ops",
        "filename": "books/the_linux_command_line.pdf",
        "url": "https://sourceforge.net/projects/linuxcommand/files/TLCL/25.12/TLCL-25.12A.pdf/download",
        "year": "2026",
        "license": "CC BY-NC-ND 3.0",
    },
    {
        "id": "book-python-testing-tutorial",
        "title": "Python Testing Tutorial (Magdalena & Kristian Rother)",
        "category": "qa-testing",
        "filename": "books/python_testing_tutorial.pdf",
        "url": "https://www.archive.org/download/books-bucket/python-testing-tutorial.pdf",
        "year": "2018",
        "license": "CC BY 4.0",
    },
]

# 开源 Markdown 书籍/教程仓库（codeload zip，按目录提取 .md/.txt）
GIT_BOOKS: list[dict[str, str]] = [
    {"id": "book-ai-native-product-handbook", "title": "AI-native Product Builder Handbook（产品经理 + AI 产品）", "slug": "ai_native_product_handbook",
     "repo": "m0k0ut/AI-native_Product-Builder_Handbook", "branch": "main", "category": "product", "license": "MIT", "max_files": 60},
    {"id": "book-docker-practice", "title": "Docker —— 从入门到实践", "slug": "docker_practice",
     "repo": "yeasy/docker_practice", "branch": "master", "category": "docker-ops", "license": "CC BY-SA 4.0", "max_files": 160},
    {"id": "book-javaguide", "title": "JavaGuide（Java 后端学习指南）", "slug": "JavaGuide",
     "repo": "Snailclimb/JavaGuide", "branch": "master", "category": "java-backend", "license": "开源（见仓库 LICENSE）", "max_files": 160},
    {"id": "book-cs-notes", "title": "CS-Notes（计算机基础与算法面试笔记）", "slug": "CS-Notes",
     "repo": "CyC2018/CS-Notes", "branch": "master", "category": "cs-foundamentals", "license": "开源（见仓库 LICENSE）", "max_files": 160},
    {"id": "book-way-to-go-zh", "title": "Go 语言编程（中文开源书）", "slug": "the_way_to_go_zh",
     "repo": "Unknwon/the-way-to-go_ZH_CN", "branch": "master", "category": "go-backend", "license": "开源（见仓库 LICENSE）", "max_files": 160},
    {"id": "book-advanced-go", "title": "Go 语言高级编程", "slug": "advanced_go_programming",
     "repo": "chai2010/advanced-go-programming-book", "branch": "master", "category": "go-backend", "license": "开源（见仓库 LICENSE）", "max_files": 120},
    {"id": "book-modern-js-zh", "title": "Modern JavaScript Tutorial（中文）", "slug": "zh_javascript_info",
     "repo": "javascript-tutorial/zh.javascript.info", "branch": "master", "category": "frontend", "license": "CC BY-SA 4.0", "max_files": 160},
    {"id": "book-you-dont-know-js", "title": "You Don't Know JS (YDKJS)", "slug": "you_dont_know_js",
     "repo": "getify/You-Dont-Know-JS", "branch": "master", "category": "frontend", "license": "CC BY-NC-SA 4.0", "max_files": 120},
    {"id": "book-labuladong-algo", "title": "labuladong 的算法笔记", "slug": "labuladong_algorithm",
     "repo": "labuladong/fucking-algorithm", "branch": "master", "category": "algorithm-interview", "license": "开源（见仓库 LICENSE）", "max_files": 160},
    {"id": "book-cs241-coursebook", "title": "C 语言系统编程（UIUC CS241 Coursebook）", "slug": "cs241_c_coursebook",
     "repo": "illinois-cs241/coursebook", "branch": "master", "category": "c-language", "license": "开源（见仓库 LICENSE）", "max_files": 120},
]

SKIP_PARTS = {"node_modules", ".git", "images", "assets", "img", "static", "dist", "build", "_book"}
MAX_ZIP_BYTES = 200 * 1024 * 1024


def fetch_bytes(url: str, timeout: int = 60, deadline: int = 120, max_bytes: int = 80 * 1024 * 1024) -> bytes:
    """带总耗时上限与体积上限的流式下载，避免慢速站点拖死整批任务。"""
    import time

    started = time.monotonic()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        chunks: list[bytes] = []
        size = 0
        while True:
            if time.monotonic() - started > deadline:
                raise TimeoutError(f"total download exceeded {deadline}s")
            chunk = resp.read(65536)
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
            if size > max_bytes:
                raise ValueError(f"download exceeded {max_bytes // 1024 // 1024} MB")
        return b"".join(chunks)


def download_file(url: str, dest: Path, timeout: int = 60) -> tuple[bool, str]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 10_000:
        return True, f"exists ({dest.stat().st_size // 1024} KB)"
    try:
        data = fetch_bytes(url, timeout=timeout, deadline=120, max_bytes=20 * 1024 * 1024)
        if len(data) < 5_000 or not data.startswith(b"%PDF"):
            return False, f"unexpected content ({len(data)} bytes)"
        dest.write_bytes(data)
        return True, f"downloaded ({len(data) // 1024} KB)"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return False, str(exc)


def download_git_book(item: dict[str, str]) -> tuple[bool, str]:
    target = BOOKS_DIR / item["slug"]
    max_files = int(item.get("max_files", 120))
    if target.exists() and sum(1 for _ in target.rglob("*.md")) >= 10:
        return True, f"exists ({sum(1 for _ in target.rglob('*.md'))} md)"
    url = f"https://codeload.github.com/{item['repo']}/zip/refs/heads/{item['branch']}"
    try:
        raw = fetch_bytes(url, timeout=120, deadline=180, max_bytes=MAX_ZIP_BYTES)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return False, str(exc)
    if len(raw) > MAX_ZIP_BYTES:
        return False, f"archive too large ({len(raw) // 1024 // 1024} MB)"
    target.mkdir(parents=True, exist_ok=True)
    extracted = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = Path(info.filename).parts
            if len(parts) < 2 or any(p in SKIP_PARTS for p in parts[1:-1]):
                continue
            if Path(info.filename).suffix.lower() not in (".md", ".txt"):
                continue
            if extracted >= max_files:
                break
            rel = Path(*parts[1:])
            dest = target / rel
            if ".." in rel.parts or not str(dest.resolve()).startswith(str(target.resolve())):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(zf.read(info))
            extracted += 1
    if extracted < 5:
        return False, f"only {extracted} md extracted"
    return True, f"extracted {extracted} md ({len(raw) // 1024} KB zip)"


def main() -> int:
    PAPERS_DIR.mkdir(parents=True, exist_ok=True)
    BOOKS_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)

    results: list[dict[str, str]] = []
    ok_count = 0

    for item in RESOURCES:
        dest = CORPUS / item["filename"]
        ok, msg = download_file(item["url"], dest)
        print(f"[{'OK' if ok else 'FAIL'}] {item['filename']} -> {msg}", flush=True)
        ok_count += int(ok)
        results.append({**item, "kind": "pdf", "status": "ok" if ok else "failed", "detail": msg})

    for item in GIT_BOOKS:
        try:
            ok, msg = download_git_book(item)
        except Exception as exc:  # noqa: BLE001
            ok, msg = False, f"unexpected error: {exc}"
        print(f"[{'OK' if ok else 'FAIL'}] books/{item['slug']}/ -> {msg}", flush=True)
        ok_count += int(ok)
        results.append({
            "id": item["id"], "title": item["title"], "category": item["category"],
            "filename": f"books/{item['slug']}/", "url": f"https://github.com/{item['repo']}",
            "license": item["license"], "kind": "git-book",
            "status": "ok" if ok else "failed", "detail": msg,
        })

    # 保留已有的网站抓取记录
    web_crawls = []
    if MANIFEST.exists():
        try:
            web_crawls = json.loads(MANIFEST.read_text(encoding="utf-8")).get("web_crawls", [])
        except Exception:  # noqa: BLE001
            pass
    manifest_data = {
        "updated_at": datetime.now(timezone.utc).date().isoformat(),
        "description": "CodeStudy Harness 合法公开语料清单（开放许可论文/书籍 PDF + 开源 Markdown 技术书 + MianStack 面试题库）",
        "sources": results,
        "web_crawls": web_crawls,
    }
    MANIFEST.write_text(json.dumps(manifest_data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nDone: {ok_count}/{len(RESOURCES) + len(GIT_BOOKS)} resources ready. Manifest -> {MANIFEST}")
    return 0 if ok_count > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
