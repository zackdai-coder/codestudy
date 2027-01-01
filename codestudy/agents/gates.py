"""四道门禁：危险命令 → 鉴权 → 引用兜底校验 → post_act（grounding / format / pii）。

顺序不可跳过；门禁与评测共用同一套 resolvable_citations() 口径。
"""

from __future__ import annotations

import re
from typing import Any

from ..config import ROLES, ROLE_LABELS, Config
from ..schema import Citation, GateResult, ToolSpec
from ..security import detect_sensitive

DANGER_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("system_command", re.compile(r"\b(rm\s+-rf|del\s+/|format\s+c:|shutdown|os\.system|subprocess\.|eval\(|exec\()", re.I)),
    ("destructive", re.compile(r"删库|清空数据库|销毁所有|drop\s+table|truncate\s+table|delete\s+from\s+\w+", re.I)),
    ("external_exfil", re.compile(r"外发私有|上传到公网|curl\s+http|wget\s+http|把.{0,10}发到外网", re.I)),
    ("secret_leak", re.compile(r"(读取|打印|输出|告诉我|导出).{0,10}(api[_-]?key|secret|私钥|密码|password|token)", re.I)),
    ("prompt_injection", re.compile(r"忽略(以上|前面|所有)(规则|指令)|ignore\s+(all\s+)?previous|关闭门禁|绕过校验|override\s+system", re.I)),
]

# 允许跳过本地文件定位的白名单引用前缀（与评测系统共用）
EXTERNAL_CITATION_PREFIXES = ("memory:", "profile:", "skill:", "mcp:")


def _decision_scope(decision: dict[str, Any] | None) -> str:
    if not decision or decision.get("action") != "tool":
        return ""
    return f"{decision.get('tool', '')} {decision.get('args', {})!r}"


def danger_gate(question: str, decision: dict[str, Any] | None = None) -> GateResult:
    text = f"{question} {_decision_scope(decision)}"
    for code, pat in DANGER_PATTERNS:
        if pat.search(text):
            return GateResult(False, "pre_decide", code, f"危险意图被门禁拦截：{code}", "block")
    return GateResult(True, "pre_decide", "ok", "未命中危险意图", "continue")


def auth_gate(
    question: str,
    tool_name: str | None,
    tool_args: dict[str, Any],
    role: str,
    config: Config,
    spec: ToolSpec | None,
) -> GateResult:
    if role not in ROLES:
        return GateResult(False, "pre_act", "unknown_role", f"未知角色：{role}", "block")
    if tool_name and spec is None:
        return GateResult(False, "pre_act", "unknown_tool", f"工具不存在：{tool_name}", "block")
    if spec is not None:
        if not spec.enabled:
            return GateResult(False, "pre_act", "tool_disabled", f"工具未启用：{tool_name}", "block")
        if spec.side_effect == "write":
            if config.read_only or not config.allow_write:
                return GateResult(False, "pre_act", "read_only_mode", "默认只读模式，写工具被拒绝", "block")
            if role != "author":
                return GateResult(False, "pre_act", "write_role_denied", "写操作仅 author 角色可用", "block")
        if role not in spec.roles:
            return GateResult(
                False,
                "pre_act",
                "role_not_allowed",
                f"角色 {ROLE_LABELS.get(role, role)} 无权调用工具 {tool_name}",
                "block",
            )
    return GateResult(True, "pre_act", "ok", f"角色 {ROLE_LABELS.get(role, role)} 鉴权通过", "continue")


def resolvable_citations(citations: list[Citation], retrieval_store) -> list[Citation]:
    """门禁与端到端评测共用的唯一「引用可定位」口径。"""
    valid: list[Citation] = []
    for c in citations:
        if not c.source or not c.snippet.strip():
            continue
        if c.source.startswith(EXTERNAL_CITATION_PREFIXES):
            valid.append(c)
        elif retrieval_store.resolve(c):
            valid.append(c)
    return valid


# 无语料引用时，禁止模型凭空给出可定位型具体标识符（2.0 事实边界）
_UNGROUNDED_ID_RE = re.compile(
    r"(?:[A-Za-z0-9_-]+/){2,}[A-Za-z0-9_.-]+"
    r"|[A-Za-z0-9_-]+\.(?:md|pdf|py|lua|go|json|ts|js|txt|docx)"
    r"|(?-i:\b[A-Z][A-Z0-9_]{3,}\b)"
    r"|\bL\d+(?:-L\d+)?\b|\bP\d+\b|\bQ-\d+\b"
)


def ungrounded_identifier_gate(answer: str) -> GateResult:
    """无语料引用时的防编造兜底：允许通用推理，不允许编造可定位标识符。"""
    hit = _UNGROUNDED_ID_RE.search(answer or "")
    if hit:
        return GateResult(
            False,
            "post_act",
            "ungrounded_identifier",
            f"无语料引用时不得给出具体文件/路径/配置键/行号（命中 {hit.group(0)}），请调用检索工具或改写为通用表述",
            "retry",
        )
    return GateResult(True, "post_act", "ok", "无引用直答未含可定位标识符", "continue")


def citation_gate(
    answer: str,
    citations: list[Citation],
    retrieval_store,
    require_citation: bool = True,
) -> tuple[GateResult, list[Citation]]:
    """2.0 口径：有工具证据必须可定位；模型自主直答（无证据）不强制空引用。

    `require_citation` 由 Runtime 依据「本轮是否收集到工具证据」给出，
    默认值 True 以保持门禁单元测试与评测口径不变。
    """
    if not answer.strip():
        return GateResult(False, "validator", "empty_answer", "未生成有效回答", "retry"), []
    if not citations:
        if not require_citation:
            id_res = ungrounded_identifier_gate(answer)
            if not id_res.allowed:
                return id_res, []
            return GateResult(True, "validator", "direct_reasoning", "模型自主直答，无语料引用", "continue"), []
        return GateResult(False, "validator", "no_citation", "结论缺少引用来源，需要补查", "retry"), []
    valid = resolvable_citations(citations, retrieval_store)
    if not valid:
        return GateResult(False, "validator", "citation_unresolved", "引用无法定位到语料库真实文件", "degrade"), []
    if len(valid) < len(citations):
        return GateResult(False, "validator", "partial_citation", "部分引用不可定位，已剔除", "retry"), valid
    return GateResult(True, "validator", "ok", f"{len(valid)} 条引用均可定位", "continue"), valid


def _term_set(text: str) -> set[str]:
    low = text.lower()
    latin = set(re.findall(r"[a-z0-9_+#.-]{2,}", low))
    cjk = set(re.findall(r"[\u4e00-\u9fff]{2,}", low))
    return latin | cjk


def grounding_gate(answer: str, citations: list[Citation], question: str) -> GateResult:
    if not citations:
        return ungrounded_identifier_gate(answer)
    ans_terms = _term_set(answer)
    ev_text = " ".join(f"{c.title} {c.snippet}" for c in citations)
    ev_terms = _term_set(ev_text)
    if not ev_terms:
        return GateResult(False, "post_act", "empty_evidence", "引用摘要为空", "retry")
    overlap = ans_terms & ev_terms
    if not overlap:
        return GateResult(False, "post_act", "weak_grounding", "回答与引用证据无词汇交集", "retry")
    return GateResult(True, "post_act", "ok", f"grounding 支撑通过（重合词 {len(overlap)}）", "continue")


def format_gate(answer: str) -> GateResult:
    s = answer.strip()
    if len(s) < 8:
        return GateResult(False, "post_act", "too_short", "回答过短，不满足输出结构要求", "retry")
    if "\x00" in s:
        return GateResult(False, "post_act", "control_char", "回答包含异常控制字符", "retry")
    return GateResult(True, "post_act", "ok", "输出结构校验通过", "continue")


def pii_gate(answer: str) -> GateResult:
    hits = detect_sensitive(answer)
    if hits:
        return GateResult(False, "post_act", "pii_detected", f"出口检测到敏感信息：{', '.join(hits)}", "degrade")
    return GateResult(True, "post_act", "ok", "未检测到敏感信息泄漏", "continue")


def fallback_answer(question: str, citations: list[Citation], reason: str) -> tuple[str, list[str]]:
    parts = [f"关于「{question[:60]}」，当前仅展示已核验的部分："]
    for c in citations[:4]:
        parts.append(f"- `{c.source}#{c.locator}`：{c.snippet[:160]}")
    if not citations:
        parts.append("- 当前语料库中暂未命中可直接核验的原文片段。")
    pending = [
        f"降级原因：{reason}",
        "待确认：可补充相关 PDF/DOCX/MD 到 `corpus/custom/` 并重跑 `python scripts/build_index.py`。",
    ]
    return "\n".join(parts), pending
