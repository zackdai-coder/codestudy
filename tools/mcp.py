"""MCP stdio / HTTP 工具桥接接口占位（遵循只读与失败快速降级原则）。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class MCPServerConfig:
    name: str
    transport: str = "stdio"  # stdio | http
    command: str = ""
    url: str = ""
    enabled: bool = False


class MCPBridge:
    def __init__(self) -> None:
        self._servers: dict[str, MCPServerConfig] = {}

    def register(self, cfg: MCPServerConfig) -> None:
        self._servers[cfg.name] = cfg

    def status(self) -> list[dict[str, Any]]:
        return [{"name": s.name, "transport": s.transport, "enabled": s.enabled} for s in self._servers.values()]
