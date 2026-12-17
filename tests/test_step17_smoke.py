"""Synthetic native smoke, restricted to mock HTTP."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec("graphrag"), "requires graphrag-baseline")
class Smoke(unittest.IsolatedAsyncioTestCase):
    """Exercise the three native calls and their fail-closed wire boundary."""

    def setUp(self):
        """Block network before importing GraphRAG or LiteLLM."""
        self.enterContext(
            patch.dict(
                os.environ,
                dict(
                    LITELLM_LOCAL_MODEL_COST_MAP="True",
                    HF_HUB_OFFLINE="1",
                    TRANSFORMERS_OFFLINE="1",
                    GRAPHRAG_API_KEY="synthetic-secret",
                    GRAPHRAG_RUN_ID="mock",
                ),
            )
        )
        for target in ("socket.socket.connect", "socket.getaddrinfo"):
            self.enterContext(patch(target, side_effect=AssertionError("offline")))
        self.enterContext(patch("tiktoken.load.read_file", side_effect=AssertionError("offline")))
        from src.evaluation.step17_smoke.__main__ import config

        self.cfg = config()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.calls = []
        self.fail_at = 1
        self.change = None
        self.first = '("entity"<|>BASIN<|>ORGANIZATION<|>A gauge operator)\n<|COMPLETE|>'

    def handle(self, request):
        """Return a raw synthetic response with realistic usage and correlation IDs."""
        import httpx

        self.calls.append(json.loads(request.content))
        i = len(self.calls)
        text = [self.first, "<|COMPLETE|>", "Combined."][i - 1]
        raw = dict(
            id=f"response-{i}",
            model="gpt-6.1-sol",
            created=1,
            object="chat.completion",
            service_tier="flex",
            choices=[dict(index=0, message=dict(role="assistant", content=text), finish_reason="stop")],
            usage=dict(
                prompt_tokens=20,
                completion_tokens=12,
                total_tokens=32,
                completion_tokens_details=dict(reasoning_tokens=4),
            ),
        )
        if i == self.fail_at and self.change:
            if self.change == "timeout":
                raise httpx.ReadTimeout("synthetic", request=request)
            if self.change == "429":
                return httpx.Response(429, content=b'{"error":"limited"}')
            if self.change == "malformed":
                return httpx.Response(200, content=b"broken")
            self.change(raw)
        return httpx.Response(200, json=raw, headers={"x-request-id": f"request-{i}"})

    async def attempt(self, name):
        """Use a new local cache and client even in the same test process."""
        import httpx
        from src.evaluation.step17_smoke.__main__ import smoke

        self.calls.clear()
        run = self.root / name
        run.mkdir()
        return await smoke(self.cfg, "Synthetic text", "test", run, httpx.MockTransport(self.handle))

    async def test_success(self):
        """Glean from native history and retain original bodies and reasoning usage."""
        result = await self.attempt("ok")
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["entities"], 1)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(self.calls[1]["messages"][1]["content"], self.first)
        for call in self.calls:
            self.assertEqual(call["service_tier"], "flex")
            self.assertEqual(call["reasoning_effort"], "medium")
            self.assertNotIn("max_completion_tokens", call)
        receipt = json.loads((self.root / "ok/initial.receipt.json").read_bytes())
        self.assertEqual(receipt["reasoning_tokens"], 4)
        from hashlib import sha256

        self.assertEqual(
            receipt["response_sha256"],
            sha256((self.root / "ok/initial.response.bin").read_bytes()).hexdigest(),
        )
        self.assertEqual(receipt["usage"]["total_tokens"], 32)
        self.assertEqual(receipt["request_id"], "request-1")
        self.assertTrue(receipt["client_request_id"])
        self.assertEqual(receipt["response_id"], "response-1")
        for p in (self.root / "ok").rglob("*"):
            if p.is_file():
                self.assertNotIn(b"synthetic-secret", p.read_bytes())

    async def test_zero(self):
        """Only explicit native empty output permits a valid zero yield."""
        self.first = "<|COMPLETE|>"
        result = await self.attempt("zero")
        self.assertEqual(result["status"], "ok", result)
        self.assertTrue(result["zero_yield"])

    async def test_failure(self):
        """Even swallowed failures stop before the next request and cannot become zero yield."""
        cases = [
            lambda r: r.update(service_tier="default"),
            lambda r: r.pop("service_tier"),
            lambda r: r.update(choices=[]),
            lambda r: r.pop("usage"),
            lambda r: r["choices"][0].update(finish_reason="length"),
            lambda r: r["choices"][0]["message"].update(content=" "),
            lambda r: r["choices"][0]["message"].update(content="unparseable"),
            "timeout",
            "429",
            "malformed",
        ]
        for i, self.change in enumerate(cases):
            with self.subTest(index=i):
                result = await self.attempt(str(i))
                self.assertEqual(result["status"], "failed")
                self.assertEqual(len(self.calls), 1)
                self.assertNotIn("zero_yield", result)
                self.assertTrue(result["native_errors"])
                self.assertTrue((self.root / str(i) / "initial.receipt.json").exists())

    async def test_late_failure(self):
        """A bad glean blocks summarization and a bad summary cannot pass."""
        self.change = lambda r: r.update(service_tier="default")
        for self.fail_at in (2, 3):
            result = await self.attempt(str(self.fail_at))
            self.assertEqual(result["failure"], "unverified_tier")
            self.assertEqual(len(self.calls), self.fail_at)

    def test_selection(self):
        """Use the second native window of an eligible synthetic paper and detect changed input."""
        from hashlib import sha256
        from src.evaluation.step17_smoke.__main__ import select_unit, Stop

        doc = dict(id="paper", title="Fixture", text=" lake" * 1100 + " river" * 1200)
        mapping = dict(
            id=doc["id"],
            family="publications",
            kind="primary",
            text_sha256=sha256(doc["text"].encode()).hexdigest(),
        )
        pins = {}
        for name, row in [("documents.jsonl", doc), ("manifest.jsonl", mapping)]:
            data = json.dumps(row).encode() + b"\n"
            (self.root / name).write_bytes(data)
            pins[name] = sha256(data).hexdigest()
        (self.root / "summary.json").write_text(json.dumps(dict(status="ready", output_sha256=pins)))
        unit, uid = select_unit(self.root, self.cfg, self.root)
        self.assertEqual(unit, " river" * 1200)
        self.assertEqual(len(uid), 128)
        (self.root / "documents.jsonl").write_bytes(b"changed")
        with self.assertRaisesRegex(Stop, "pin"):
            select_unit(self.root, self.cfg, self.root)
        self.assertFalse(self.calls)
