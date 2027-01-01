"""运行轨迹记录器（run_id Trace + 审计 JSONL）。"""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..security import mask_text


def new_run_id() -> str:
    return f"run_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"


class TraceLogger:
    def __init__(self, log_path: Path | None = None) -> None:
        self.log_path = log_path
        self._events: list[dict[str, Any]] = []
        self._t0 = time.perf_counter()

    def record(self, phase: str, message: str, **extra: Any) -> dict[str, Any]:
        evt = {
            "phase": phase,
            "message": message,
            "elapsed_ms": round((time.perf_counter() - self._t0) * 1000, 1),
            "ts": datetime.now(timezone.utc).isoformat(),
        }
        if extra:
            evt["data"] = extra
        self._events.append(evt)
        return evt

    @property
    def events(self) -> list[dict[str, Any]]:
        return list(self._events)

    def flush_run(self, run_id: str, question: str, status: str, metrics: dict[str, Any]) -> None:
        if not self.log_path:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "run_id": run_id,
            "question": mask_text(question)[:300],
            "status": status,
            "metrics": metrics,
            "trace_count": len(self._events),
            "ts": datetime.now(timezone.utc).isoformat(),
        }
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False) + "\n")
