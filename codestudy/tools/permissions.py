"""工具权限检查辅助函数。"""

from __future__ import annotations

from ..config import Config
from ..schema import ToolSpec


def can_invoke(spec: ToolSpec, role: str, config: Config) -> tuple[bool, str]:
    if not spec.enabled:
        return False, f"工具 {spec.name} 未启用"
    if spec.side_effect == "write" and (config.read_only or not config.allow_write):
        return False, "当前处于只读模式，写工具被拒绝"
    if role not in spec.roles:
        return False, f"角色 {role} 无权调用 {spec.name}"
    return True, "ok"
