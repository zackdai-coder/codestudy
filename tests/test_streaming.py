"""流式输出与 LLM 协议加固增量测试（SSE 事件序列、done 序列化、sanitize_messages）。"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from codestudy.app import build_app
from codestudy.config import Config
from codestudy.core.llm_adapters import OpenAIAdapter, sanitize_messages
from codestudy.core.streaming import format_sse
from codestudy.retrieval import CorpusIngestor
from codestudy.server import _create_handler


class _TempApp:
    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        corpus = root / "corpus"
        (corpus / "books").mkdir(parents=True)
        (corpus / "books" / "agent_guide.md").write_text(
            "# Agentic RAG 指南\nAgentic RAG 通过工具调用、多轮检索与自我纠错提升复杂问答准确性。\n",
            encoding="utf-8",
        )
        cfg = Config(corpus_root=corpus, data_dir=root / "data", allow_model=False)
        self.components, self.agents = build_app(cfg)
        CorpusIngestor(self.components.retrieval.store).ingest_all()
        return self

    def __exit__(self, *args):
        try:
            self.components.retrieval.store.close()
        finally:
            self.tmp.cleanup()


class TestStreaming(unittest.TestCase):
    def test_sanitize_messages_repairs_protocol(self) -> None:
        msgs = [
            {"role": "system", "content": "规则"},
            {"role": "user", "content": "问题"},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "search_corpus", "arguments": "{}"}},
                {"id": "c2", "type": "function", "function": {"name": "search_interview", "arguments": "{}"}},
            ]},
            {"role": "tool", "tool_call_id": "c1", "content": "结果"},
            {"role": "tool", "tool_call_id": "orphan", "content": "孤立结果"},
            {"role": "user", "content": "证据缺口提示"},
            {"role": "user", "content": "停止提示"},
        ]
        clean = sanitize_messages(msgs)
        assistant = next(m for m in clean if m["role"] == "assistant")
        self.assertEqual([tc["id"] for tc in assistant["tool_calls"]], ["c1"])
        tool_ids = [m["tool_call_id"] for m in clean if m["role"] == "tool"]
        self.assertEqual(tool_ids, ["c1"])
        self.assertEqual(len([m for m in clean if m["role"] == "user"]), 2)
        self.assertIn("证据缺口提示\n停止提示", clean[-1]["content"])

    def test_adapter_http_errors_return_error_payload(self) -> None:
        adapter = OpenAIAdapter(api_key="test", model="test-model")
        err = urllib.error.HTTPError(
            "http://example/chat/completions", 400, "Bad Request", {}, None
        )
        adapter._http_request = lambda payload, stream=False: (_ for _ in ()).throw(err)  # type: ignore[method-assign]
        resp = adapter.chat([{"role": "user", "content": "你好"}])
        self.assertEqual(resp.content, "")
        self.assertIn("HTTP 400", resp.raw.get("error", ""))
        chunk = next(adapter.stream_chat([{"role": "user", "content": "你好"}]))
        self.assertIn("HTTP 400", chunk.raw.get("error", ""))

    def test_run_stream_progress_token_done(self) -> None:
        with _TempApp() as app:
            events = list(app.agents["react"].run_stream("解释 Agentic RAG 的核心原理", stream=True))
            stages = [e["stage"] for e in events if e["type"] == "progress"]
            tokens = [e["text"] for e in events if e["type"] == "token"]
            done = [e for e in events if e["type"] == "done"]
            self.assertEqual(len(done), 1)
            self.assertIn("route", stages)
            self.assertIn("decide", stages)
            self.assertIn("act", stages)
            self.assertIn("validate", stages)
            self.assertIn("post_act", stages)
            self.assertTrue(tokens)
            payload = done[0]["result"].as_dict()
            self.assertEqual(payload["status"], "completed")
            self.assertEqual("".join(tokens), payload["answer"])
            self.assertGreaterEqual(len(payload["citations"]), 1)
            self.assertGreaterEqual(len(payload["trace"]), 1)
            # done 事件序列化为 SSE 后必须是可直接被前端消费的扁平 RunResult
            self.assertEqual(json.loads(format_sse("done", payload).split("\n", 1)[1][5:])["answer"], payload["answer"])

    def test_sse_endpoint(self) -> None:
        with _TempApp() as app:
            server = ThreadingHTTPServer(("127.0.0.1", 0), _create_handler(app.components, app.agents))
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{server.server_port}/api/ask/stream",
                    data=json.dumps({"question": "解释 Agentic RAG 的核心原理"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=60) as resp:
                    self.assertIn("text/event-stream", resp.headers.get("Content-Type", ""))
                    raw = resp.read().decode("utf-8")
            finally:
                server.shutdown()
                server.server_close()
                t.join(timeout=3)

            frames = []
            for block in raw.strip().split("\n\n"):
                ev = ""
                data = ""
                for line in block.splitlines():
                    if line.startswith("event:"):
                        ev = line[6:].strip()
                    elif line.startswith("data:"):
                        data = line[5:].strip()
                if data:
                    frames.append((ev, json.loads(data)))
            self.assertTrue(any(ev == "progress" for ev, _ in frames))
            self.assertTrue(any(ev == "token" for ev, _ in frames))
            done = [d for ev, d in frames if ev == "done"]
            self.assertEqual(len(done), 1)
            self.assertEqual(done[0]["status"], "completed")
            self.assertTrue(done[0]["session_id"])
            self.assertEqual(frames[-1][0], "end")

    def test_session_rename_and_delete(self) -> None:
        with _TempApp() as app:
            server = ThreadingHTTPServer(("127.0.0.1", 0), _create_handler(app.components, app.agents))
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                def post(path: str, obj: dict) -> tuple[int, dict]:
                    req = urllib.request.Request(
                        base + path,
                        data=json.dumps(obj).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    try:
                        with urllib.request.urlopen(req, timeout=30) as resp:
                            return resp.status, json.loads(resp.read().decode("utf-8"))
                    except urllib.error.HTTPError as exc:
                        return exc.code, json.loads(exc.read().decode("utf-8"))

                sid = app.components.sessions.ensure_session(title="旧标题")
                app.components.sessions.append(sid, "user", "测试消息")
                self.assertEqual(post("/api/session/rename", {"session_id": sid, "title": "新标题"})[0], 200)
                sessions = app.components.sessions.list_sessions()
                self.assertEqual(sessions[0]["title"], "新标题")
                self.assertEqual(post("/api/session/rename", {"session_id": sid, "title": ""})[0], 400)
                self.assertEqual(post("/api/session/delete", {"session_id": sid})[0], 200)
                self.assertEqual(app.components.sessions.get_messages(sid), [])
                self.assertEqual(post("/api/session/delete", {"session_id": sid})[0], 404)
            finally:
                server.shutdown()
                server.server_close()
                t.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
