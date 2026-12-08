import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# Isolate test database before importing app modules
_TEST_DB_DIR = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TEST_DB_DIR.name) / 'test_agent.db'}"

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.repository.chat_repository import chat_repository  # noqa: E402
from app.repository.knowledge_repository import knowledge_repository  # noqa: E402
from app.repository.usage_repository import usage_repository  # noqa: E402


class AgentProjectAPITests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        engine.dispose()
        _TEST_DB_DIR.cleanup()

    def setUp(self) -> None:
        chat_repository.clear()
        usage_repository.clear()
        knowledge_repository.clear_all()
        knowledge_repository.ensure_seeded()
        self.client = TestClient(app)

    def test_root_serves_web_ui_and_health_ok(self) -> None:
        ui_resp = self.client.get("/")
        self.assertEqual(ui_resp.status_code, 200)
        self.assertIn("AgentProject", ui_resp.text)
        self.assertIn("no-store", ui_resp.headers.get("Cache-Control", ""))

        js_resp = self.client.get("/static/app.js")
        self.assertEqual(js_resp.status_code, 200)
        self.assertIn("no-store", js_resp.headers.get("Cache-Control", ""))

        health_resp = self.client.get("/health")
        self.assertEqual(health_resp.status_code, 200)
        payload = health_resp.json()
        self.assertEqual(payload["status"], "ok")
        self.assertIn("X-Request-ID", health_resp.headers)

    def test_interface_metadata(self) -> None:
        resp = self.client.get("/api/v1/agent/interface")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["name"], "AgentProject")
        self.assertIn("nodes", data["graph"])
        self.assertGreater(len(data["endpoints"]), 10)

    def test_knowledge_crud_and_search(self) -> None:
        list_resp = self.client.get("/api/v1/knowledge")
        self.assertEqual(list_resp.status_code, 200)
        initial_count = len(list_resp.json())
        self.assertGreaterEqual(initial_count, 4)

        create_resp = self.client.post(
            "/api/v1/knowledge",
            json={
                "title": "Custom Deployment Guide",
                "content": "Deploy AgentProject using uvicorn or Docker Compose on port 8000.",
                "source": "docs/deploy.md",
            },
        )
        self.assertEqual(create_resp.status_code, 201)
        doc_id = create_resp.json()["id"]

        search_resp = self.client.get(
            "/api/v1/search",
            params={"query": "How to deploy using Docker Compose?"},
        )
        self.assertEqual(search_resp.status_code, 200)
        titles = [hit["title"] for hit in search_resp.json()["results"]]
        self.assertIn("Custom Deployment Guide", titles)

        del_resp = self.client.delete(f"/api/v1/knowledge/{doc_id}")
        self.assertEqual(del_resp.status_code, 200)
        self.assertTrue(del_resp.json()["deleted"])

    def test_agent_chat_history_and_usage_persistence(self) -> None:
        chat_resp = self.client.post(
            "/api/v1/agent/chat",
            json={
                "prompt": "How does streaming work in AgentProject?",
                "session_id": "test-session",
                "use_search": True,
            },
        )
        self.assertEqual(chat_resp.status_code, 200)
        data = chat_resp.json()
        self.assertEqual(data["session_id"], "test-session")
        self.assertTrue(len(data["answer"]) > 0)
        self.assertGreater(len(data["sources"]), 0)
        self.assertGreater(len(data["suggestions"]), 0)

        chats_resp = self.client.get("/api/v1/agent/chats", params={"session_id": "test-session"})
        self.assertEqual(chats_resp.status_code, 200)
        self.assertEqual(len(chats_resp.json()), 1)

        usage_resp = self.client.get("/api/v1/agent/usage")
        self.assertEqual(usage_resp.status_code, 200)
        self.assertEqual(usage_resp.json()["chat_requests"], 1)

        clear_resp = self.client.delete("/api/v1/agent/chats", params={"session_id": "test-session"})
        self.assertEqual(clear_resp.status_code, 200)
        self.assertEqual(clear_resp.json()["deleted"], 1)

    def test_agent_stream_sse(self) -> None:
        with self.client.stream(
            "POST",
            "/api/v1/agent/stream",
            json={"prompt": "Explain AgentProject graph", "session_id": "stream-session"},
        ) as resp:
            self.assertEqual(resp.status_code, 200)
            body = "".join(resp.iter_text())

        self.assertIn("event: status", body)
        self.assertIn("event: sources", body)
        self.assertIn("event: token", body)
        self.assertIn("event: done", body)

        done_lines = [line for line in body.splitlines() if line.startswith("data:") and '"suggestions"' in line]
        self.assertTrue(len(done_lines) >= 1)
        done_data = json.loads(done_lines[-1].replace("data:", "", 1).strip())
        self.assertEqual(done_data["session_id"], "stream-session")

    def test_llm_settings_endpoint(self) -> None:
        with patch("app.api.v1.agent._persist_env_updates"):
            orig_key = settings.openai_api_key
            orig_url = settings.openai_base_url
            orig_model = settings.openai_model
            try:
                upd = self.client.post(
                    "/api/v1/agent/settings",
                    json={
                        "openai_base_url": "http://localhost:11434/v1",
                        "openai_model": "llama3.2",
                    },
                )
                self.assertEqual(upd.status_code, 200)
                self.assertEqual(upd.json()["llm_mode"], "live")
                self.assertEqual(upd.json()["openai_model"], "llama3.2")

                clr = self.client.post(
                    "/api/v1/agent/settings",
                    json={
                        "openai_base_url": "",
                        "openai_model": "gpt-4o-mini",
                        "clear_api_key": True,
                    },
                )
                self.assertEqual(clr.status_code, 200)
                self.assertEqual(clr.json()["llm_mode"], "fallback")

                test_conn = self.client.post("/api/v1/agent/settings/test")
                self.assertEqual(test_conn.status_code, 200)
                self.assertFalse(test_conn.json()["ok"])
            finally:
                settings.openai_api_key = orig_key
                settings.openai_base_url = orig_url
                settings.openai_model = orig_model

    def test_optional_bearer_auth(self) -> None:
        with patch.object(settings, "api_auth_token", "secret-token"):
            unauth = self.client.get("/api/v1/agent/usage")
            self.assertEqual(unauth.status_code, 401)

            authed = self.client.get(
                "/api/v1/agent/usage",
                headers={"Authorization": "Bearer secret-token"},
            )
            self.assertEqual(authed.status_code, 200)

    @staticmethod
    def _reset_rate_limiter() -> None:
        middleware_stack = app.middleware_stack
        while middleware_stack is not None:
            if hasattr(middleware_stack, "reset"):
                middleware_stack.reset()
            middleware_stack = getattr(middleware_stack, "app", None)

    def test_rate_limit_enforced(self) -> None:
        # Ensure Starlette has built the middleware stack before resetting
        self.client.get("/health")
        with patch.object(settings, "rate_limit_per_minute", 2):
            self._reset_rate_limiter()
            try:
                r1 = self.client.get("/api/v1/agent/interface")
                r2 = self.client.get("/api/v1/agent/interface")
                r3 = self.client.get("/api/v1/agent/interface")
                self.assertEqual(r1.status_code, 200)
                self.assertEqual(r1.headers.get("X-RateLimit-Limit"), "2")
                self.assertEqual(r1.headers.get("X-RateLimit-Remaining"), "1")
                self.assertEqual(r2.status_code, 200)
                self.assertEqual(r2.headers.get("X-RateLimit-Remaining"), "0")
                self.assertEqual(r3.status_code, 429)
                self.assertEqual(r3.headers.get("X-RateLimit-Remaining"), "0")
                # Non-API routes remain accessible even when API quota is exhausted
                self.assertEqual(self.client.get("/health").status_code, 200)
                self.assertEqual(self.client.get("/").status_code, 200)
            finally:
                self._reset_rate_limiter()

    def test_whitespace_validation_rejected(self) -> None:
        kb_resp = self.client.post(
            "/api/v1/knowledge",
            json={"title": "   ", "content": "Valid"},
        )
        self.assertEqual(kb_resp.status_code, 422)

        chat_resp = self.client.post(
            "/api/v1/agent/chat",
            json={"prompt": "   "},
        )
        self.assertEqual(chat_resp.status_code, 422)

        search_resp = self.client.get("/api/v1/search", params={"query": "   "})
        self.assertEqual(search_resp.status_code, 422)

    def test_web_search_merges_with_local_hits(self) -> None:
        fake_web = [
            {
                "id": "web-wiki-1",
                "title": "FastAPI Wikipedia",
                "snippet": "FastAPI is a modern Python web framework.",
                "source": "https://en.wikipedia.org/wiki/FastAPI",
                "score": 0.75,
            }
        ]
        with patch("app.services.search_service.SearchService._search_web", return_value=fake_web):
            resp = self.client.get(
                "/api/v1/search",
                params={"query": "AgentProject", "limit": 3, "include_web": "true"},
            )
            self.assertEqual(resp.status_code, 200)
            ids = [hit["id"] for hit in resp.json()["results"]]
            self.assertIn("web-wiki-1", ids)

            web_only = self.client.post(
                "/api/v1/agent/chat",
                json={
                    "prompt": "Tell me about AgentProject",
                    "session_id": "web-only",
                    "use_search": False,
                    "use_web_search": True,
                },
            )
            self.assertEqual(web_only.status_code, 200)
            source_ids = [s["id"] for s in web_only.json()["sources"]]
            self.assertEqual(source_ids, ["web-wiki-1"])

    def test_chunked_search_returns_matching_passage(self) -> None:
        long_doc = ("Introductory filler paragraph. " * 25) + (
            "Special keyword: quantum-kestrel-99 lives in the deep passage. "
        ) + ("Trailing filler paragraph. " * 25)
        created = self.client.post(
            "/api/v1/knowledge",
            json={"title": "Long Manual", "content": long_doc, "source": "manual.md"},
        )
        self.assertEqual(created.status_code, 201)

        search = self.client.get("/api/v1/search", params={"query": "quantum kestrel 99"})
        self.assertEqual(search.status_code, 200)
        hits = search.json()["results"]
        self.assertTrue(len(hits) >= 1)
        self.assertEqual(hits[0]["title"], "Long Manual")
        self.assertIn("quantum-kestrel-99", hits[0]["snippet"])


if __name__ == "__main__":
    unittest.main()
