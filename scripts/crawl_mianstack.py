"""从 https://mianstack.com/ 礼貌抓取少量面试题作为示例语料（纯标准库）。

依据：
- 站点 robots.txt 对 `*` 为 Allow: /（仅封禁 GPTBot / ClaudeBot）；本脚本使用可识别的
  自有 User-Agent，并默认 0.8 秒间隔、小批量抓取，不做全站镜像。
- 题库正文来自 MIT 开源项目 didilili/mianstack（见 corpus/mianstack_repo/LICENSE），
  每份落盘文件保留原始 URL、题号与许可说明。

用法：
    python scripts/crawl_mianstack.py                       # 抓取首页精选/热问榜示例题
    python scripts/crawl_mianstack.py --ids q-0047,q-0171   # 指定题号
    python scripts/crawl_mianstack.py --count 20            # 从站点地图顺序抓取 N 道
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "corpus" / "mianstack"
MANIFEST = ROOT / "corpus" / "manifest" / "sources.json"
BASE = "https://mianstack.com"
UA = "CodeStudyStudyBot/0.2 (personal educational corpus; polite low-rate)"

# 首页「题目精选」与「面试热问榜」中的代表题（RAG / Agent / 上下文工程 / 八股）
CURATED_IDS = [
    "q-0047", "q-0171", "q-0051", "q-0625", "q-2667",
    "q-0037", "q-0246", "q-0899",
]


class _AnswerExtractor(HTMLParser):
    """只提取 <section id="answer"> 内的正文，忽略导航/脚本/提示条/页脚。"""

    SKIP_TAGS = {"script", "style", "svg", "nav", "button", "img", "form"}
    BLOCK_TAGS = {"p", "li", "div", "blockquote", "pre", "h1", "h2", "h3", "h4", "h5", "tr", "table"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_answer = False
        self.depth = 0
        self._skip_stack: list[str] = []
        self.lines: list[str] = []
        self._buf: list[str] = []
        self._heading: str | None = None
        self._in_pre = False
        self._in_cell = False
        self._cells: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if not self.in_answer:
            if tag == "section" and attr.get("id") == "answer":
                self.in_answer = True
                self.depth = 1
            return
        self.depth += 1
        cls = attr.get("class") or ""
        if self._skip_stack or tag in self.SKIP_TAGS or "answer-source-note" in cls or "article-section-title" in cls:
            self._skip_stack.append(tag)
            return
        if tag == "table":
            self.lines.append("")
        elif tag == "tr":
            self._cells = []
        elif tag in ("td", "th"):
            self._flush()
            self._in_cell = True
        elif tag in ("p", "li", "blockquote", "div"):
            self._flush()
        elif tag in ("h2", "h3", "h4", "h5"):
            self._flush()
            self._heading = "#" * (int(tag[1]) + 1)
        elif tag == "pre":
            self._flush()
            self._in_pre = True

    def handle_endtag(self, tag: str) -> None:
        if not self.in_answer:
            return
        if self._skip_stack:
            if self._skip_stack[-1] == tag:
                self._skip_stack.pop()
            return
        if tag in ("td", "th"):
            self._flush()
            self._in_cell = False
        elif tag == "tr":
            if self._cells:
                self.lines.append("| " + " | ".join(self._cells) + " |")
                self._cells = []
        elif tag in self.BLOCK_TAGS or tag == "section":
            self._flush()
            if tag in ("h2", "h3", "h4", "h5"):
                self._heading = None
            elif tag == "pre":
                self._in_pre = False
        self.depth -= 1
        if self.depth <= 0:
            self.in_answer = False

    def handle_data(self, data: str) -> None:
        if not self.in_answer or self._skip_stack:
            return
        self._buf.append(data if self._in_pre else re.sub(r"\s+", " ", data))

    def _flush(self) -> None:
        text = "".join(self._buf).strip()
        self._buf = []
        if not text:
            return
        if self._in_cell:
            self._cells.append(text)
        elif self._heading:
            self.lines.extend(["", f"{self._heading} {text}", ""])
        elif self._in_pre:
            self.lines.append(f"```\n{text}\n```")
        else:
            self.lines.append(text)

    def markdown(self) -> str:
        self._flush()
        out: list[str] = []
        blank = 0
        for line in self.lines:
            s = line.strip()
            if not s:
                blank += 1
                if blank <= 1 and out:
                    out.append("")
                continue
            blank = 0
            out.append(s)
        return "\n".join(out).strip()


def fetch(url: str, timeout: int = 20, retries: int = 1) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xml"})
    for i in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="ignore")
        except (urllib.error.URLError, TimeoutError, OSError):
            if i >= retries:
                raise
            time.sleep(1.0)


def robots_allowed() -> bool:
    try:
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url(f"{BASE}/robots.txt")
        rp.parse(fetch(f"{BASE}/robots.txt", timeout=15).splitlines())
        return rp.can_fetch("CodeStudyStudyBot", f"{BASE}/question/q-0047/")
    except Exception:  # noqa: BLE001
        return False


def sitemap_ids(limit: int) -> list[str]:
    xml = fetch(f"{BASE}/sitemap-question-0-9999.xml")
    ids = re.findall(r"/question/(q-\d+)/", xml)
    return ids[:limit]


def crawl_question(qid: str, delay: float = 0.8) -> dict[str, str] | None:
    url = f"{BASE}/question/{qid}/"
    page = fetch(url)
    m = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
    title = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else qid
    parsed = _AnswerExtractor()
    parsed.feed(page)
    body = parsed.markdown()
    if len(body) < 200:
        return None
    time.sleep(delay)
    return {"id": qid, "title": title, "url": url, "body": body}


def update_manifest(records: list[dict[str, str]]) -> None:
    if MANIFEST.exists():
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    else:
        data = {"sources": []}
    crawls = data.setdefault("web_crawls", [])
    known = {item.get("url") for item in crawls}
    for r in records:
        if r["url"] not in known:
            crawls.append({
                "id": f"mianstack-{r['id']}",
                "title": r["title"],
                "url": r["url"],
                "filename": f"mianstack/{r['id']}.md",
                "license": "MIT (didilili/mianstack)",
                "category": "interview-web",
                "crawled_at": datetime.now(timezone.utc).date().isoformat(),
            })
    MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="礼貌抓取面栈面试题示例")
    ap.add_argument("--ids", default="", help="逗号分隔题号，如 q-0047,q-0171")
    ap.add_argument("--count", type=int, default=0, help="从 sitemap 顺序抓取 N 道新题")
    ap.add_argument("--delay", type=float, default=0.8, help="请求间隔秒数")
    args = ap.parse_args()

    if not robots_allowed():
        print("robots.txt 不允许抓取，已停止。", file=sys.stderr)
        return 2

    if args.ids:
        ids = [x.strip().lower() for x in args.ids.split(",") if x.strip()]
    elif args.count > 0:
        ids = sitemap_ids(args.count)
    else:
        ids = CURATED_IDS

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ok, fail = 0, 0
    records: list[dict[str, str]] = []
    for qid in ids:
        dest = OUT_DIR / f"{qid}.md"
        if dest.exists():
            print(f"[SKIP] {qid} (exists)", flush=True)
            continue
        try:
            item = crawl_question(qid, delay=args.delay)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"[FAIL] {qid}: {exc}", flush=True)
            fail += 1
            continue
        if not item:
            print(f"[FAIL] {qid}: 无有效参考答案", flush=True)
            fail += 1
            continue
        content = (
            f"# {item['title']}\n\n"
            f"> 题号：{item['id']} | 来源：[面栈 MianStack]({item['url']}) | "
            f"许可：MIT（didilili/mianstack）\n\n"
            f"## 参考答案\n\n{item['body']}\n"
        )
        dest.write_text(content, encoding="utf-8")
        records.append(item)
        ok += 1
        print(f"[OK] {qid}: {item['title']} ({len(item['body'])} chars)", flush=True)

    if records:
        update_manifest(records)
    print(f"\nDone: {ok} crawled, {fail} failed -> {OUT_DIR}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
