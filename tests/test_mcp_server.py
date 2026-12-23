"""Tests with OpenRouter stubbed out. Run: uv run python -m unittest discover tests"""

import unittest
from unittest import mock

from mcp.server.mcpserver.exceptions import ToolError
from starlette.testclient import TestClient

from backend import config, council, mcp_server

SECRET = "test-secret-0123456789abcdef"


class CouncilToolTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.calls = []
        self.down = set()

        async def one(model, messages, timeout=120.0):
            self.calls.append(model)
            if model in self.down:
                return None
            prompt = messages[0]["content"]
            if "FINAL RANKING" in prompt and "Chairman" not in prompt:
                return {"content": "FINAL RANKING:\n1. Response B\n2. Response A"}
            return {"content": f"answer from {model}"}

        async def many(models, messages, timeout=120.0):
            return {m: await one(m, messages, timeout) for m in models}

        for p in (mock.patch.object(council, "query_model", one),
                  mock.patch.object(council, "query_models_parallel", many),
                  mock.patch.object(config, "OPENROUTER_API_KEY", "fake")):
            p.start()
            self.addCleanup(p.stop)

    async def test_full_run_makes_nine_calls_and_ranks(self):
        out = await mcp_server.ask_council("q")
        self.assertEqual(len(self.calls), 9)
        self.assertIn("Peer ranking", out)
        self.assertTrue(out.startswith(f"answer from {config.ECONOMY_CHAIRMAN}"))

    async def test_quick_makes_five_calls(self):
        out = await mcp_server.ask_council("q", quick=True)
        self.assertEqual(len(self.calls), 5)
        self.assertNotIn("Peer ranking", out)

    async def test_premium_uses_premium_models(self):
        await mcp_server.ask_council("q", quick=True, premium=True)
        self.assertEqual(self.calls, config.PREMIUM_COUNCIL + [config.PREMIUM_CHAIRMAN])

    async def test_free_uses_only_free_models(self):
        await mcp_server.ask_council("q", free=True)
        self.assertEqual(len(self.calls), 9)
        self.assertTrue(all(m.endswith(":free") for m in self.calls))

    async def test_free_and_premium_together_is_an_error(self):
        with self.assertRaisesRegex(ToolError, "not both"):
            await mcp_server.ask_council("q", free=True, premium=True)
        self.assertEqual(self.calls, [])

    async def test_reports_missing_model(self):
        self.down = {"x-ai/grok-4.7"}
        out = await mcp_server.ask_council("q", quick=True)
        self.assertIn("No answer from: grok-4.7", out)

    async def test_all_down_is_an_error(self):
        self.down = set(config.ECONOMY_COUNCIL)
        with self.assertRaisesRegex(ToolError, "No council model"):
            await mcp_server.ask_council("q")


class AccessTests(unittest.TestCase):
    def test_weak_secret_rejected(self):
        for bad in ("", "short", "has/slash-0123456789abcdefgh"):
            with self.assertRaises(ValueError):
                mcp_server.build_app(bad)

    def test_only_secret_path_works(self):
        body = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "t", "version": "1"}}}
        headers = {"Accept": "application/json, text/event-stream"}
        with TestClient(mcp_server.build_app(SECRET)) as client:
            self.assertEqual(client.get("/health").text, "ok")
            self.assertEqual(client.post("/mcp", json=body, headers=headers).status_code, 404)
            ok = client.post(f"/{SECRET}/mcp", json=body, headers=headers)
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(ok.json()["result"]["serverInfo"]["name"], "LLM Council")


if __name__ == "__main__":
    unittest.main()
