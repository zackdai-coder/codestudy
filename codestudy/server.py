"""轻量 Web 服务（零依赖 stdlib ThreadingHTTPServer，开箱即用）。

提供 REST 端点与对齐 box_harness_agent 视觉风格的三栏学习工作台：
  GET  /                  -> ui/index.html
  GET  /api/health        -> 服务、索引、模型与门禁配置
  GET  /api/tools         -> 已注册工具与启用状态
  GET  /api/sources       -> corpus/manifest/sources.json 与面栈语料源
  GET  /api/skills        -> 内置 Skills 列表
  GET  /api/memory        -> 近期学习记忆与画像
  GET  /api/logs          -> 近期运行审计轨迹 (traces.jsonl)
  GET  /api/sessions      -> 会话列表
  GET  /api/session/<id>  -> 单个会话消息
  POST /api/ask           -> 执行 Harness 学习问答
  POST /api/reindex       -> 增量重建语料索引
"""

from __future__ import annotations

import json
import mimetypes
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .agents import default_pipeline
from .app import build_app
from .config import Config
from .core.streaming import format_sse
from .retrieval import CorpusIngestor
from .tools.builtin.roadmap_tool import ROADMAPS

UI_DIR = Path(__file__).resolve().parent.parent / "ui"


def _create_handler(components, agents):
    pipe_desc = default_pipeline().describe()

    def _read_sources() -> dict:
        manifest = components.config.corpus_root / "manifest" / "sources.json"
        if manifest.exists():
            try:
                return json.loads(manifest.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
        return {"sources": []}

    def _read_logs(limit: int = 30) -> list[dict]:
        p = components.config.trace_log_path
        if not p.exists():
            return []
        lines = [ln for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
        out = []
        for ln in reversed(lines[-limit:]):
            try:
                out.append(json.loads(ln))
            except Exception:  # noqa: BLE001
                continue
        return out

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            sys.stderr.write(f"[codestudy] {format % args}\n")

        def _send_json(self, code: int, payload: dict) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _start_sse(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()

        def _send_sse(self, event: str, data: dict) -> None:
            try:
                self.wfile.write(format_sse(event, data).encode("utf-8"))
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass

        def _send_file(self, path: Path) -> None:
            if not path.exists() or not path.is_file():
                self._send_json(404, {"error": "not found"})
                return
            mime, _ = mimetypes.guess_type(str(path))
            data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", (mime or "application/octet-stream") + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            p = parsed.path
            if p in ("/", "/index.html"):
                return self._send_file(UI_DIR / "index.html")
            if p in ("/style.css", "/app.js"):
                return self._send_file(UI_DIR / p.lstrip("/"))
            if p == "/api/health":
                return self._send_json(
                    200,
                    {
                        "status": "ok",
                        "model_ready": components.config.model_ready,
                        "model": components.config.model if components.config.model_ready else "离线 FakeLLM",
                        "read_only": components.config.read_only,
                        "max_rounds": components.config.max_rounds,
                        "retrieval_mode": components.config.retrieval_mode,
                        "vector_backend": components.config.vector_backend,
                        "gates": pipe_desc,
                        "index": components.retrieval.stats(),
                        "skills": [s.name for s in components.skills.list_skills()],
                    },
                )
            if p == "/api/tools":
                return self._send_json(
                    200,
                    {
                        "tools": [
                            {
                                "name": s.name,
                                "description": s.description,
                                "side_effect": s.side_effect,
                                "risk": s.risk,
                                "enabled": s.enabled,
                                "domain": s.domain,
                            }
                            for s in components.tools.all_specs(enabled_only=False)
                        ]
                    },
                )
            if p == "/api/skills":
                return self._send_json(
                    200,
                    {
                        "skills": [
                            {"name": s.name, "title": s.title, "description": s.description, "tags": s.tags}
                            for s in components.skills.list_skills()
                        ]
                    },
                )
            if p == "/api/sources":
                return self._send_json(200, _read_sources())
            if p == "/api/roadmaps":
                return self._send_json(200, {"roadmaps": ROADMAPS})
            if p == "/api/memory":
                return self._send_json(
                    200,
                    {
                        "profile": components.profile.get_all(),
                        "mastery": components.profile.get_mastery(),
                        "memories": components.memory.list_recent(limit=20),
                    },
                )
            if p == "/api/logs":
                return self._send_json(200, {"logs": _read_logs(30)})
            if p == "/api/sessions":
                return self._send_json(200, {"sessions": components.sessions.list_sessions()})
            if p.startswith("/api/session/"):
                sid = p.split("/api/session/", 1)[1].strip()
                return self._send_json(200, {"session_id": sid, "messages": components.sessions.get_messages(sid)})
            return self._send_json(404, {"error": f"unknown route: {p}"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            length = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8"))
            except Exception:  # noqa: BLE001
                return self._send_json(400, {"error": "invalid json"})

            if parsed.path in ("/api/ask", "/api/ask/stream"):
                question = str(body.get("question", "")).strip()
                agent_key = str(body.get("agent", "react")).strip().lower()
                role = str(body.get("role", "learner")).strip().lower()
                session_id = components.sessions.ensure_session(body.get("session_id") or None)
                if not question:
                    return self._send_json(400, {"error": "question is required"})
                agent = agents.get(agent_key, agents["react"])

                if parsed.path == "/api/ask/stream":
                    self._start_sse()
                    try:
                        for ev in agent.run_stream(question, role=role, session_id=session_id, stream=True):
                            etype = ev["type"]
                            if etype == "done":
                                res = ev.get("result")
                                payload = res.as_dict() if hasattr(res, "as_dict") else dict(ev)
                                payload["session_id"] = session_id
                            else:
                                payload = {k: v for k, v in ev.items() if k != "type"}
                            self._send_sse(etype, payload)
                    except Exception as exc:  # noqa: BLE001
                        self._send_sse("error", {"message": f"服务端运行异常：{type(exc).__name__}: {exc}"})
                    finally:
                        self._send_sse("end", {})
                    return

                res = agent.run(question, role=role, session_id=session_id)
                data = res.as_dict()
                data["session_id"] = session_id
                return self._send_json(200, data)

            if parsed.path == "/api/session/rename":
                sid = str(body.get("session_id", "")).strip()
                title = str(body.get("title", "")).strip()
                if not sid or not title:
                    return self._send_json(400, {"error": "session_id and title are required"})
                ok = components.sessions.rename_session(sid, title)
                return self._send_json(200 if ok else 404, {"ok": ok})

            if parsed.path == "/api/session/delete":
                sid = str(body.get("session_id", "")).strip()
                if not sid:
                    return self._send_json(400, {"error": "session_id is required"})
                ok = components.sessions.delete_session(sid)
                return self._send_json(200 if ok else 404, {"ok": ok})

            if parsed.path == "/api/reindex":
                max_q = int(body.get("max_mianstack_questions", 600))
                ing = CorpusIngestor(components.retrieval.store)
                stats = ing.ingest_all(max_mianstack_questions=max_q)
                return self._send_json(200, {"ok": True, "stats": stats})

            return self._send_json(404, {"error": f"unknown route: {parsed.path}"})

    return Handler


def main() -> None:
    cfg = Config.from_env()
    components, agents = build_app(cfg)
    server = ThreadingHTTPServer((cfg.host, cfg.port), _create_handler(components, agents))
    mode_label = cfg.model if cfg.model_ready else "离线 FakeLLM（CODESTUDY_ALLOW_MODEL=0）"
    stats = components.retrieval.stats()
    print("=" * 60)
    print(f"CodeStudy Harness Agent 已启动：http://{cfg.host}:{cfg.port}")
    print(f"模型模式：{mode_label}")
    print(f"检索模式：{cfg.retrieval_mode} | 向量后端：{cfg.vector_backend}")
    print(f"语料索引：{stats['files']} 文件 / {stats['chunks']} 切片")
    print("=" * 60)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止服务。")


if __name__ == "__main__":
    main()
