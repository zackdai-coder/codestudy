"""证据覆盖度（Evidence Coverage）与缺口提示：2.0 薄 Harness 的定向补查依据。

职责：从用户问题中轻量抽取「待核实实体」，与已收集证据比对，给出缺口提示。
参考来源：6.3 Astra 架构评审中「Evidence Coverage / 按缺口继续查证」的建议；
          Agentic RAG 多跳取证中的子问题覆盖思想。
本工程取舍：不引入图谱或额外模型调用，纯字符串规则，作为 user 参考提示交给主模型，
          绝不写入 run.citations，也不提升为系统指令。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# 英文标识符、路径末段、配置键与常见技术词（≥3 字符）
_ASCII_ENTITY = re.compile(r"[A-Za-z][A-Za-z0-9_+-]{2,}")
_PATH_TAIL = re.compile(r"/([A-Za-z0-9_-]{3,})")
# 中文并列短语：A 和 B / A 与 B / A、B、C / 对比 A 与 B
_CN_SPLIT = re.compile(r"(?:和|与|及|、|对比|比较| versus | vs )")
_STOPWORDS = {
    "the", "and", "for", "with", "how", "what", "why", "can", "are", "from", "this",
    "that", "agent", "agents", "code", "study", "help", "model", "models", "what's",
    "rag", "llm", "api", "sdk", "app", "config", "data", "info", "test", "file",
}


@dataclass
class EvidenceCoverage:
    required: list[str] = field(default_factory=list)
    covered: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    @property
    def ratio(self) -> float:
        return len(self.covered) / len(self.required) if self.required else 1.0


def extract_entities(question: str, limit: int = 8) -> list[str]:
    """抽取问题中需要被证据覆盖的候选实体，保序去重。"""
    q = (question or "").strip()
    out: list[str] = []

    def add(token: str) -> None:
        t = token.strip().strip("`'\".,:;!?（）()【】[]")
        if not t or t.lower() in _STOPWORDS:
            return
        if t not in out:
            out.append(t)

    for tail in _PATH_TAIL.findall(q):
        add(tail)
    for tok in _ASCII_ENTITY.findall(q):
        add(tok)
    for seg in _CN_SPLIT.split(q):
        s = seg.strip()
        if 2 <= len(s) <= 12 and re.search(r"[\u4e00-\u9fff]", s):
            add(s)
    return out[:limit]


def assess_coverage(question: str, evidence_text: str) -> EvidenceCoverage:
    """比对问题实体与已获证据文本（仅作模型补查提示，不作硬门禁）。"""
    entities = extract_entities(question)
    low = (evidence_text or "").lower()
    covered: list[str] = []
    missing: list[str] = []
    for e in entities:
        # 中文长短语用核心词片段匹配，避免整句精确匹配过严
        probe = e.lower()
        if len(probe) > 8 and re.search(r"[\u4e00-\u9fff]", probe):
            probe = probe[:6]
        if probe in low:
            covered.append(e)
        else:
            missing.append(e)
    return EvidenceCoverage(required=entities, covered=covered, missing=missing)


def coverage_hint(coverage: EvidenceCoverage, max_missing: int = 3) -> str:
    """生成 user 角色的证据缺口提示；没有缺口时返回空串。"""
    if len(coverage.required) < 2 or not coverage.missing:
        return ""
    gaps = "、".join(coverage.missing[:max_missing])
    return f"[证据缺口] 问题中的「{gaps}」尚未出现在已获取证据里，若用于回答请按需调用检索工具补查；已确认的不要重复查。"


def evidence_delta(new_cites: list[str], seen_cites: set[tuple[str, str]]) -> int:
    """计算本轮新增可定位引用数，用于判断取证是否有实质推进。"""
    return len(new_cites)
