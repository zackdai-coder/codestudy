"""安全只读文件回读工具（严格限定在 corpus_root 内，防目录穿越）。"""

from __future__ import annotations

from pathlib import Path

from schema import Citation, ToolSpec
from security import is_safe_subpath
from tools.registry import ToolRegistry
from tools.response import ToolResponse


def register_file_tool(registry: ToolRegistry, corpus_root: Path) -> None:
    spec = ToolSpec(
        name="read_corpus_file",
        description="按相对路径与行号范围安全回读 corpus/ 内的 Markdown/TXT 资料原文。",
        parameters={
            "type": "object",
            "properties": {
                "rel_path": {"type": "string", "description": "相对于 corpus/ 的路径"},
                "start_line": {"type": "integer", "default": 1},
                "end_line": {"type": "integer", "default": 60},
            },
            "required": ["rel_path"],
        },
        side_effect="read",
        risk="low",
        enabled=True,
        domain="file",
        priority=50,
    )

    def _run(args: dict) -> ToolResponse:
        rel_path = str(args.get("rel_path", "")).strip()
        if not rel_path:
            return ToolResponse(False, spec.name, "", error="rel_path 不能为空")
        target = corpus_root / rel_path
        if not is_safe_subpath(corpus_root, target):
            return ToolResponse(False, spec.name, "", error="拒绝访问 corpus/ 以外的路径")
        if not target.exists() or not target.is_file():
            return ToolResponse(False, spec.name, "", error=f"文件不存在：{rel_path}")
        if target.suffix.lower() not in (".md", ".txt", ".json"):
            return ToolResponse(False, spec.name, "", error="仅支持文本文件回读")
        lines = target.read_text(encoding="utf-8", errors="ignore").splitlines()
        s = max(1, int(args.get("start_line", 1)))
        e = min(len(lines), max(s, int(args.get("end_line", s + 59))))
        body = "\n".join(f"{i}: {lines[i - 1]}" for i in range(s, e + 1))
        cite = Citation(source=rel_path.replace("\\", "/"), locator=f"L{s}-L{e}", snippet=body[:360], score=1.0, title=target.stem, kind="corpus")
        return ToolResponse(True, spec.name, body, citations=[cite])

    registry.register(spec, _run)
