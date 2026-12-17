"""Synthetic offline Step 17 population, HTTP, restart and native graph checks."""
import asyncio
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec("graphrag"), "requires graphrag-baseline")
class Pilot(unittest.TestCase):
    """Run the installed native implementation only on invented fixtures."""

    def setUp(self):
        """Block every external connection before importing native modules."""
        self.enterContext(
            patch.dict(
                os.environ,
                dict(
                    LITELLM_LOCAL_MODEL_COST_MAP="True",
                    HF_HUB_OFFLINE="1",
                    TRANSFORMERS_OFFLINE="1",
                    GRAPHRAG_API_KEY="synthetic",
                    GRAPHRAG_RUN_ID="test",
                ),
            )
        )
        for name in ["socket.socket.connect", "socket.getaddrinfo", "tiktoken.load.read_file"]:
            self.enterContext(patch(name, side_effect=AssertionError("offline")))
        from src.evaluation.step17_smoke.__main__ import config
        from src.evaluation.step17_pilot import FAMILIES, prepare

        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cfg = config()
        self.calls = []
        self.active = self.peak = 0
        self.fail = False
        docs = []
        refs = []
        for f in FAMILIES:
            for i in range(11):
                uid = f + "-" + str(i)
                docs.append(dict(id=uid, title="Title", text="Same text"))
                refs.append(dict(id=uid, family=f, kind="primary", parent_id=None))
        pins = {}
        for name, rows in [("documents.jsonl", docs), ("manifest.jsonl", refs)]:
            data = b"".join(json.dumps(x).encode() + b"\n" for x in rows)
            (self.root / name).write_bytes(data)
            pins[name] = hashlib.sha256(data).hexdigest()
        (self.root / "summary.json").write_text(
            json.dumps(
                dict(status="ready", artifacts=len(docs), documents=len(docs), output_sha256=pins)
            )
        )
        self.report = asyncio.run(
            prepare(self.cfg, self.root, self.root / "population", expected=len(docs))
        )

    async def handle(self, request):
        """Return a local missing endpoint, a pooled match and one genuine orphan."""
        import httpx

        body = json.loads(request.content)
        self.assertEqual(body["service_tier"], "flex")
        self.calls.append(body)
        i = len(self.calls)
        self.active += 1
        self.peak = max(self.active, self.peak)
        await asyncio.sleep(0.003)
        self.active -= 1
        if self.fail:
            raise httpx.ReadTimeout("synthetic")
        if len(body["messages"]) == 3:
            content = "<|COMPLETE|>"
        elif "Same text" in body["messages"][0]["content"]:
            content = (
                '("entity"<|>A<|>PERSON<|>First)##("relationship"<|>A<|>B<|>Related<|>9)##'
                '("relationship"<|>A<|>C<|>Unknown<|>5)##<|COMPLETE|>'
                if i == 1
                else '("entity"<|>A<|>PERSON<|>Second)##("entity"<|>B<|>PERSON<|>Other)##<|COMPLETE|>'
            )
        else:
            content = "A summary."
        return httpx.Response(
            200,
            headers={"x-request-id": str(i)},
            json=dict(
                id=str(i),
                model=body["model"],
                created=1,
                object="chat.completion",
                service_tier="flex",
                choices=[
                    dict(index=0, message=dict(role="assistant", content=content), finish_reason="stop")
                ],
                usage=dict(
                    prompt_tokens=10,
                    completion_tokens=3,
                    total_tokens=13,
                    prompt_tokens_details=dict(cached_tokens=2, cache_write_tokens=3),
                    completion_tokens_details=dict(reasoning_tokens=1),
                ),
            ),
        )

    def pilot(self, resume=False):
        """Supply only the synthetic transport."""
        import httpx
        from src.evaluation.step17_pilot.__main__ import live

        return live(self.cfg, self.root, resume, httpx.MockTransport(self.handle))

    def test_population(self):
        """Equal content retains all occurrences and family membership."""
        from src.evaluation.step17_pilot import load_sample, draw, read

        sample = load_sample(self.root / "population")
        self.assertEqual(self.report["population"]["occurrences"], 44)
        self.assertEqual(len(sample), 40)
        self.assertEqual(len({x["unit_id"] for x in sample}), 1)
        self.assertEqual(len({x["parent"] for x in sample}), 40)
        for f in self.report["families"].values():
            self.assertEqual(f["sample"]["occurrences"], 10)
        rows = read(self.root / "population/occurrences.json")
        self.assertEqual(draw(rows), draw(rows[::-1]))

    def test_graph(self):
        """Native aggregation, summary, concurrency and post-merge orphan measurements."""
        result = self.pilot()
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["aggregation"]["removed"], 1)
        self.assertEqual(result["aggregation"]["families"]["ciroh_hub"]["resolved_elsewhere_edges"], 1)
        self.assertEqual(result["finalized"], dict(entities=2, relationships=1))
        self.assertEqual(len(self.calls), 81)
        self.assertEqual(self.peak, 4)
        self.assertEqual(result["usage"]["overall"]["cache_write_tokens"], 243)
        self.assertEqual(result["usage"]["overall"]["reasoning_tokens"], 81)
        with self.assertRaisesRegex(Exception, "already_completed"):
            self.pilot(True)

    def test_uncertain(self):
        """An ambiguous attempt cannot be retried even with explicit resume."""
        self.fail = True
        result = self.pilot()
        self.assertEqual(result["status"], "failed")
        n = len(self.calls)
        self.assertTrue(0 < n <= 4)
        with self.assertRaisesRegex(Exception, "prior_failure|ambiguous_dispatch"):
            self.pilot(True)
        self.assertEqual(len(self.calls), n)

    def test_restart(self):
        """Interrupt after paid stages, then replay without any extra HTTP requests."""
        from unittest.mock import AsyncMock

        with patch(
            "graphrag.index.workflows.finalize_graph.run_workflow",
            new=AsyncMock(side_effect=RuntimeError),
        ):
            result = self.pilot()
        self.assertEqual(result["status"], "failed")
        self.assertEqual(len(self.calls), 81)
        with self.assertRaisesRegex(Exception, "explicit_resume_required"):
            self.pilot()
        result = self.pilot(True)
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["replayed"], 81)
        self.assertEqual(len(self.calls), 81)

    def test_missing_receipt(self):
        """A dispatch marker alone blocks every call, including calls for other units."""
        self.fail = True
        self.pilot()
        for p in (self.root / "ledger").glob("*/*.receipt.json"):
            p.unlink()
        self.calls.clear()
        with self.assertRaisesRegex(Exception, "ambiguous_dispatch"):
            self.pilot(True)
        self.assertFalse(self.calls)

    def test_parent_diversity(self):
        """Take one occurrence per parent first, with a deterministic fallback for small strata."""
        from src.evaluation.step17_pilot import draw, read

        rows = read(self.root / "population/occurrences.json")
        for row in rows:
            row["parent"] = row["family"] + str(row["position"] % 3)
        picked = draw(rows)
        self.assertEqual(len(set(x["parent"] for x in picked)), 12)
        self.assertEqual(len(set(x["occurrence"] for x in picked)), 40)

    def test_tampered_selection(self):
        """Changing a selected occurrence cannot silently start a paid traversal."""
        (self.root / "population/selection.json").write_bytes(b"[]")
        with self.assertRaisesRegex(Exception, "population_drift"):
            self.pilot()
        self.assertFalse(self.calls)
