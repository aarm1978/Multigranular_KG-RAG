"""Offline native production traversal using tiny synthetic fixtures and a mock transport."""
import asyncio
from collections import Counter
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4


@unittest.skipUnless(importlib.util.find_spec("graphrag"), "needs graphrag-baseline")
class ProductionTest(unittest.TestCase):
    """All physical attempts are local and the native prompts use invented texts."""

    def setUp(self):
        """Block network access and create six occurrences including one repeated ID."""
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
        for name in ("socket.socket.connect", "socket.getaddrinfo", "tiktoken.load.read_file"):
            self.enterContext(patch(name, side_effect=AssertionError("offline")))
        import pyarrow as pa
        import pyarrow.parquet as pq
        from src.evaluation.step17_smoke.__main__ import config
        from src.evaluation.step17_production import population, digest

        self.cfg = config()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.root / "population"
        self.folder.mkdir()
        rows = []
        docs = []
        units = []
        size = getattr(self, "size", 6)
        for i in range(size):
            uid = f"unit-{i%5}"
            doc = f"d{i}"
            rows.append(
                dict(
                    position=i,
                    occurrence=doc + ":0",
                    document=doc,
                    parent=doc,
                    unit_id=uid,
                    family="test",
                )
            )
            docs.append(dict(id=doc, text_unit_ids=[uid]))
            units.append(dict(id=uid, document_id=doc, text=f"TEST-NATIVE-{i%5}"))
        for name, items in (("documents", docs), ("text_units", units)):
            pq.write_table(pa.Table.from_pylist(items), self.folder / (name + ".parquet"))
        for name, items in (("selection", rows[:1]), ("occurrences", rows)):
            (self.folder / (name + ".json")).write_text(json.dumps(items))
        (self.folder / "population.json").write_text(
            json.dumps(dict(hashes={p.name: digest(p) for p in self.folder.iterdir()}))
        )
        self.rows = population(self.folder, (size, 5, size, size))
        self.history = dict(population=digest(self.folder / "population.json"), historical={})
        self.nonce = uuid4().hex
        self.mode = ""
        self.calls = []
        self.saved = {}
        self.imports = {}
        self.reverse = False

    async def handler(self, request):
        """Control interruptions by occurrence and operation, independent of timing."""
        import httpx
        from src.evaluation.step17_production.journal import SUMMARY, CURRENT

        body = json.loads(request.content)
        messages = body["messages"]
        row = SUMMARY.get()
        key = (
            row[0] + "/" + str(row[1] - 1) + "/summary"
            if row
            else CURRENT.get() + ("/initial" if len(messages) == 1 else "/gleaning")
        )
        self.calls.append((key, body["service_tier"]))
        n = len(self.calls)
        if self.mode == "terminate" and n <= 4:
            if n == 4:
                os._exit(71)
            await asyncio.Event().wait()
        await asyncio.sleep(0.005 if (key.startswith("entity-0") != self.reverse) else 0.001)
        if self.mode == "timeouts" and n <= 4:
            raise httpx.ReadTimeout("offline")
        if self.mode == "malformed" and n == 1:
            return httpx.Response(200, headers={"x-request-id": self.nonce + str(n)}, content=b"broken")
        if self.mode == key:
            return httpx.Response(
                503, headers={"x-request-id": self.nonce + str(n)}, json={"error": "failed"}
            )
        if self.mode == "flex" and n == 1:
            return httpx.Response(
                429,
                headers={"x-request-id": self.nonce + str(n), "Retry-After": "300"},
                json=dict(error=dict(type="resource_unavailable", code="flex_unavailable")),
            )
        content = "<|COMPLETE|>"
        if row:
            content = "Summary " + sha256(request.content).hexdigest()[:12]
        elif len(messages) == 1 and CURRENT.get() != "4":
            i = CURRENT.get()
            content = (
                f'("entity"<|>A<|>PERSON<|>first {i})##("entity"<|>B<|>PERSON<|>second {i})##'
                f'("relationship"<|>A<|>B<|>relation {i}<|>5)##("relationship"<|>A<|>C<|>missing<|>2)##<|COMPLETE|>'
            )
        response = httpx.Response(
            200,
            headers={"x-request-id": self.nonce + str(n)},
            json=dict(
                id=self.nonce + str(n),
                model=body["model"],
                created=1,
                object="chat.completion",
                service_tier=body["service_tier"],
                choices=[
                    dict(index=0, message=dict(role="assistant", content=content), finish_reason="stop")
                ],
                usage=dict(
                    prompt_tokens=11,
                    completion_tokens=2,
                    total_tokens=13,
                    completion_tokens_details=dict(reasoning_tokens=1),
                ),
            ),
        )
        self.saved[key] = (request.content, response.content)
        return response

    def execute(self, name="run", resume=False, retry=False, **options):
        """Use the production lock, store, native workflow and publication path."""
        import httpx
        from src.evaluation.step17_production.__main__ import run

        with patch(
            "src.evaluation.step17_production.__main__.pilot", return_value=(self.imports, self.history)
        ), patch("src.evaluation.step17_production.__main__.population", return_value=self.rows):
            return run(
                self.cfg,
                self.root / name,
                self.folder,
                httpx.MockTransport(self.handler),
                resume=resume,
                retry=retry,
                **options,
            )

    def tables(self, name):
        """Compare every native value except the fresh graph UUIDs."""
        import pyarrow.parquet as pq

        graph = self.root / name / "checkpoint/graph"
        return [
            pq.read_table(graph / (k + ".parquet")).drop(["id"]).to_pylist()
            for k in ("entities", "relationships")
        ]

    def test_summary_resume(self):
        """Resume one failed summary with reversed timing and no repeat of successful calls."""
        from src.evaluation.step17_smoke import Stop

        self.execute("reference")
        self.mode = "entity-1/0/summary"
        with self.assertRaises(Exception):
            self.execute()
        n = len(self.calls)
        self.mode = ""
        self.reverse = True
        result = self.execute(resume=True)
        self.assertEqual(result["restored_units"], 6)
        self.assertEqual(result["coverage"]["distinct_ids"], 5)
        self.assertEqual(result["zero_yield"], 1)
        self.assertEqual(result["aggregation"]["removed"], 1)
        self.assertNotIn(("entity-0/0/summary", "flex"), self.calls[n:])
        self.assertEqual(self.tables("reference"), self.tables("run"))
        self.assertEqual(result["unresolved"], 0)
        with self.assertRaisesRegex(Stop, "already_completed"):
            self.execute(resume=True)

    def test_glean_resume(self):
        """An initial completion survives an interrupted gleaning and changed scheduling."""
        self.mode = "0/gleaning"
        with self.assertRaises(Exception):
            self.execute()
        self.mode = ""
        with self.assertRaisesRegex(Exception, "explicit_resume_required"):
            self.execute()
        result = self.execute(resume=True)
        counts = Counter(key for key, t in self.calls)
        self.assertEqual((counts["0/initial"], counts["0/gleaning"]), (1, 2))
        self.assertEqual(result["production_usage"]["overall"]["failed"], 1)

    def test_ambiguous(self):
        """Four uncertain sends need opt-in. Count both old and replacement attempts."""
        self.mode = "timeouts"
        with self.assertRaises(Exception):
            self.execute()
        self.assertEqual(len(self.calls), 4)
        with self.assertRaisesRegex(Exception, "ambiguous_dispatches=4"):
            self.execute(resume=True)
        with self.assertRaisesRegex(Exception, "retry_requires_resume"):
            self.execute(retry=True)
        self.assertEqual(len(self.calls), 4)
        self.mode = ""
        report = self.execute(resume=True, retry=True)
        self.assertEqual(report["production_usage"]["overall"]["ambiguous"], 4)
        self.assertEqual(report["production_usage"]["overall"]["dispatched"], len(self.calls))
        self.assertEqual(report["unresolved"], 0)

    def test_reuse(self):
        """Supply a previously validated synthetic occurrence. Recompute all summaries."""
        from src.evaluation.step17_smoke import validate

        self.execute("reference")
        for stage in ("initial", "gleaning"):
            key = "0/" + stage
            request, response = self.saved[key]
            data = json.loads(response)
            r = dict(response_sha256=sha256(response).hexdigest(), request_id=data["id"])
            validate(data, r)
            self.imports[key] = (dict(source="v3", receipt=r), request, response)
        n = len(self.calls)
        result = self.execute()
        new = self.calls[n:]
        self.assertFalse(any(key.startswith("0/") for key, tier in new))
        self.assertEqual(sum(key.endswith("summary") for key, tier in new), 3)
        self.assertEqual(result["pilot_responses"], 2)
        self.assertEqual(self.tables("reference"), self.tables("run"))

    def test_hybrid_and_publish(self):
        """Reopen a sealed unpublished checkpoint without running finalize_graph again."""
        with patch("src.evaluation.step17_production.__main__.publish", side_effect=OSError):
            self.mode = "flex"
            with self.assertRaises(OSError):
                self.execute()
        n = len(self.calls)
        result = self.execute(resume=True)
        self.assertEqual(len(self.calls), n)
        self.assertIn(("0/initial", "default"), self.calls)
        self.assertEqual(result["production_usage"]["flex"]["capacity_rejections"], 1)
        self.assertEqual(result["physical_this_session"], n)

    def test_corruption(self):
        """Alter an existing event and verify rejection before any new call."""
        self.mode = "0/initial"
        with self.assertRaises(Exception):
            self.execute()
        n = len(self.calls)
        db = sqlite3.connect(self.root / "run/state.sqlite")
        with db:
            db.execute("UPDATE events SET body=x'00' WHERE seq=2")
        db.close()
        with self.assertRaisesRegex(Exception, "event_integrity"):
            self.execute(resume=True, retry=True)
        self.assertEqual(len(self.calls), n)

    def child(self, mode):
        """Start the same mocked traversal in an independent Python interpreter."""
        import subprocess
        import sys

        code = """
import sys
sys.path.insert(0,"tests")
from test_step17_production import ProductionTest,Path
case=ProductionTest("test_summary_resume")
case.setUp()
case.root=Path(sys.argv[1])
case.folder=case.root/"population"
case.mode=sys.argv[2]
case.cfg.summarize_descriptions.max_input_tokens=1
try:
    case.execute()
except Exception:
    sys.exit(72)
finally:
    case.doCleanups()
"""
        result = subprocess.run(
            [sys.executable, "-B", "-c", code, str(self.root), mode],
            env=dict(os.environ, TMPDIR=str(self.root)),
            capture_output=True,
            timeout=45,
        )
        return result.returncode

    def test_process_death(self):
        """Hard exit leaves four dispatch markers without outcome events."""
        self.cfg.summarize_descriptions.max_input_tokens = 1
        self.assertEqual(self.child("terminate"), 71)
        with self.assertRaisesRegex(Exception, "ambiguous_dispatches=4"):
            self.execute(resume=True)
        self.assertFalse(self.calls)
        report = self.execute(resume=True, retry=True)
        self.assertEqual(report["production_usage"]["overall"]["ambiguous"], 4)
        self.assertEqual(report["physical_this_session"], len(self.calls))

    def test_partial_summary_process(self):
        """Replay a partial multi-pass summary after a fresh interpreter and changed scheduling."""
        self.cfg.summarize_descriptions.max_input_tokens = 1
        self.assertEqual(self.child("entity-0/1/summary"), 72)
        self.reverse = True
        result = self.execute(resume=True)
        self.assertNotIn(("entity-0/0/summary", "flex"), self.calls)
        self.assertIn(("entity-0/1/summary", "flex"), self.calls)
        self.assertGreater(result["summary_requests"], 3)
        self.execute("reference")
        self.assertEqual(self.tables("reference"), self.tables("run"))

    def test_guardrails(self):
        """No simultaneous process, configuration drift or silent reset of a missing store."""
        import fcntl

        root = self.root / "run"
        root.mkdir()
        with (root / "run.lock").open("a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):
                self.execute()
        self.mode = "0/gleaning"
        with self.assertRaises(Exception):
            self.execute()
        n = len(self.calls)
        self.cfg.summarize_descriptions.max_length += 1
        with self.assertRaisesRegex(Exception, "restart_drift"):
            self.execute(resume=True)
        (root / "state.sqlite").write_bytes(b"")
        with self.assertRaises(sqlite3.DatabaseError):
            self.execute(resume=True, retry=True)
        self.assertEqual(len(self.calls), n)

    def test_malformed(self):
        """A potentially billable invalid success cannot be retried on ordinary resume."""
        self.mode = "malformed"
        with self.assertRaises(Exception):
            self.execute()
        n = len(self.calls)
        with self.assertRaisesRegex(Exception, "ambiguous_dispatches=1"):
            self.execute(resume=True)
        self.assertEqual(len(self.calls), n)
        self.mode = ""
        report = self.execute(resume=True, retry=True)
        self.assertEqual(report["production_usage"]["overall"]["ambiguous"], 1)

    def test_summary_native_parity(self):
        """Compare the native merge and multi-pass descriptions, including shared titles."""
        import pandas as pd
        from types import SimpleNamespace
        from graphrag.callbacks.noop_workflow_callbacks import NoopWorkflowCallbacks
        from graphrag.index.workflows.extract_graph import get_summarized_entities_relationships
        from src.evaluation.step17_production.checkpoints import summarize

        async def complete(messages):
            """Return a deterministic value bound to the entire prompt."""
            return SimpleNamespace(content=sha256(messages.encode()).hexdigest())

        def run(function):
            """Use fresh frames because the native workflow drops a column in place."""
            nodes = pd.DataFrame(
                [
                    dict(title="A", type=t, description=descs)
                    for t, descs in [("person", ["x", "z", "x", "y"]), ("other", ["short"])]
                ]
            )
            edges = pd.DataFrame([dict(source="A", target="B", description=["z", "j", "a"])])
            model = SimpleNamespace(tokenizer=SimpleNamespace(num_tokens=len), completion_async=complete)
            return asyncio.run(
                function(
                    extracted_entities=nodes,
                    extracted_relationships=edges,
                    callbacks=NoopWorkflowCallbacks(),
                    model=model,
                    max_summary_length=5,
                    max_input_tokens=1,
                    summarization_prompt="{entity_name} {description_list} {max_length}",
                    num_threads=4,
                )
            )

        for actual, expected in zip(
            run(summarize), run(get_summarized_entities_relationships), strict=True
        ):
            pd.testing.assert_frame_equal(actual, expected)
