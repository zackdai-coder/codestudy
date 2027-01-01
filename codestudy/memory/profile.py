"""学习者画像与知识点掌握度存储（SQLite）。"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..storage import init_app_db


class LearnerProfileStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        init_app_db(db_path).close()

    def set(self, key: str, value: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        conn = init_app_db(self.db_path)
        conn.execute(
            "INSERT OR REPLACE INTO learner_profile(key, value, updated_at) VALUES(?,?,?)",
            (key.strip(), value.strip(), now),
        )
        conn.commit()
        conn.close()

    def get_all(self) -> dict[str, str]:
        conn = init_app_db(self.db_path)
        rows = conn.execute("SELECT key, value FROM learner_profile").fetchall()
        conn.close()
        return {r["key"]: r["value"] for r in rows}

    def record_practice(self, topic: str, correct: bool) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        conn = init_app_db(self.db_path)
        row = conn.execute("SELECT * FROM mastery WHERE topic=?", (topic,)).fetchone()
        if row is None:
            attempts, corr, level = 1, (1 if correct else 0), (2 if correct else 1)
        else:
            attempts = int(row["attempts"]) + 1
            corr = int(row["correct"]) + (1 if correct else 0)
            ratio = corr / attempts
            level = min(5, max(1, int(round(1 + ratio * 4))))
        conn.execute(
            "INSERT OR REPLACE INTO mastery(topic, level, attempts, correct, last_reviewed) VALUES(?,?,?,?,?)",
            (topic, level, attempts, corr, now),
        )
        conn.commit()
        conn.close()
        return {"topic": topic, "level": level, "attempts": attempts, "correct": corr, "last_reviewed": now}

    def get_mastery(self, limit: int = 30) -> list[dict[str, Any]]:
        conn = init_app_db(self.db_path)
        rows = conn.execute("SELECT * FROM mastery ORDER BY last_reviewed DESC LIMIT ?", (limit,)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def summary_text(self) -> str:
        prof = self.get_all()
        mastery = self.get_mastery(limit=8)
        parts = []
        if prof:
            parts.append("学习画像：" + "；".join(f"{k}={v}" for k, v in prof.items()))
        if mastery:
            weak = [m["topic"] for m in mastery if int(m["level"]) <= 2]
            if weak:
                parts.append("待加强主题：" + "、".join(weak))
        return "\n".join(parts)
