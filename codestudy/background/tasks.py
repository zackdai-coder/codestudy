"""轻量后台任务管理（异步预热索引、增量导入等，带 SQLite 状态记录）。"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from ..storage import init_app_db


class BackgroundTaskManager:
    def __init__(self, db_path) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        self._threads: dict[str, threading.Thread] = {}

    def submit(self, name: str, fn: Callable[[], Any]) -> str:
        task_id = f"bg_{uuid.uuid4().hex[:8]}"
        now = datetime.now(timezone.utc).isoformat()
        conn = init_app_db(self.db_path)
        conn.execute(
            "INSERT INTO bg_tasks(task_id, name, status, detail, created_at, updated_at) VALUES(?,?,?,?,?,?)",
            (task_id, name, "running", "", now, now),
        )
        conn.commit()
        conn.close()

        def _worker() -> None:
            status = "done"
            detail = ""
            try:
                res = fn()
                detail = str(res)[:400] if res is not None else "ok"
            except Exception as exc:  # noqa: BLE001
                status = "failed"
                detail = f"{type(exc).__name__}: {exc}"[:400]
            finally:
                c = init_app_db(self.db_path)
                c.execute(
                    "UPDATE bg_tasks SET status=?, detail=?, updated_at=? WHERE task_id=?",
                    (status, detail, datetime.now(timezone.utc).isoformat(), task_id),
                )
                c.commit()
                c.close()

        t = threading.Thread(target=_worker, name=f"codestudy-{name}", daemon=True)
        with self._lock:
            self._threads[task_id] = t
        t.start()
        return task_id

    def list_tasks(self, limit: int = 20) -> list[dict[str, Any]]:
        conn = init_app_db(self.db_path)
        rows = conn.execute(
            "SELECT task_id, name, status, detail, created_at, updated_at FROM bg_tasks ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]
