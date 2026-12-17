"""Offline compatibility tests for the exact acdb083 implementation and production worker pool."""
import asyncio
from collections import Counter
from hashlib import sha256
import importlib.util
import json
import os
import shutil
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

import test_step17_production as fixture


@unittest.skipUnless(importlib.util.find_spec("graphrag"), "needs graphrag-baseline")
class Concurrency(unittest.TestCase):
    """Use real native operations, temporary SQLite stores and synthetic HTTP only."""

    def setup_case(self, size=6):
        """Share the production fixture's socket block and synthetic population."""
        case = fixture.ProductionTest("test_summary_resume")
        self.addCleanup(case.doCleanups)
        case.size = size
        case.setUp()
        self.case = case
        self.root = case.root / "run"
        return case

    def events(self):
        """Read only the synthetic event chain."""
        db = sqlite3.connect(self.root / "state.sqlite")
        try:
            return db.execute("SELECT meta,body,hash FROM events ORDER BY seq").fetchall()
        finally:
            db.close()

    def predecessor(self, mode):
        """Run unedited modules and the mock fixture from the actual predecessor commit."""
        from src.evaluation.step17_production.compatibility import PREDECESSOR
        from src.evaluation.step17_smoke.__main__ import SETTINGS

        case = self.setup_case()
        case.cfg.summarize_descriptions.max_input_tokens = 1
        old = case.root / "predecessor"
        pins = json.loads(SETTINGS.with_name("production-concurrency.json").read_bytes())[PREDECESSOR]
        for path in [*pins, "tests/test_step17_production.py", "configs/study2_step17/settings.yaml"]:
            data = subprocess.check_output(
                ["git", "show", f"{PREDECESSOR}:{path}"],
                cwd=SETTINGS.parents[2],
                env=dict(os.environ, GIT_NO_LAZY_FETCH="1"),
                timeout=5,
            )
            if path in pins:
                self.assertEqual(sha256(data).hexdigest(), pins[path])
            file = old / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        code = """
import sys
sys.path[:0]=[".","tests"]
from test_step17_production import ProductionTest,Path
case=ProductionTest("test_summary_resume")
case.setUp()
case.root=Path(sys.argv[1])
case.folder=case.root/"population"
case.cfg.summarize_descriptions.max_input_tokens=1
case.mode=sys.argv[2]
try:
    case.execute()
except Exception:
    sys.exit(72)
finally:
    case.doCleanups()
"""
        child = subprocess.run(
            [sys.executable, "-I", "-B", "-c", code, str(case.root), mode],
            cwd=old,
            capture_output=True,
            timeout=40,
        )
        self.assertEqual(child.returncode, 72, child.stderr[-500:])
        events = self.events()
        self.assertEqual(json.loads(events[0][1])["runtime"]["implementation"], pins)
        self.assertTrue(any(json.loads(m)["kind"] == "unit" for m, _, _ in events))
        outcomes = [json.loads(m) for m, _, _ in events if json.loads(m)["kind"] == "outcome"]
        self.assertEqual([r["key"] for r in outcomes if r["data"].get("failure")], [mode])
        return events

    def compare(self, original):
        """Check the unmodified event prefix and a single validated result per logical request."""
        events = self.events()
        self.assertEqual(original, events[: len(original)])
        success = Counter()
        for meta, _, _ in events:
            r = json.loads(meta)
            if r["kind"] == "outcome" and r["data"]["status"] == 200:
                success[r["key"]] += 1
        self.assertEqual(set(success.values()), {1})
        self.case.execute("reference")
        self.assertEqual(self.case.tables("reference"), self.case.tables("run"))

    def test_predecessor_glean_and_rollback(self):
        """Resume a partial glean at 16, then resume a partial summary at four."""
        original = self.predecessor("5/gleaning")
        case = self.case
        # The transition cannot bypass the original event hash chain.
        damaged = case.root / "damaged"
        shutil.copytree(self.root, damaged)
        db = sqlite3.connect(damaged / "state.sqlite")
        with db:
            db.execute("UPDATE events SET body=x'01' WHERE seq=3")
        db.close()
        with self.assertRaisesRegex(Exception, "event_integrity"):
            case.execute("damaged", resume=True, concurrency=16)
        self.assertFalse(case.calls)
        case.mode = "entity-0/1/summary"
        with self.assertRaises(Exception):
            case.execute(resume=True, concurrency=16)
        self.assertIn(("5/gleaning", "flex"), case.calls)
        self.assertNotIn(("5/initial", "flex"), case.calls)
        evidence = next(self.root.glob("attempts/*/execution.json"))
        session = json.loads(evidence.read_bytes())
        self.assertEqual(session["concurrency"], 16)
        self.assertEqual(session["initial_chain_sha256"], original[-1][2].hex())
        case.mode = ""
        result = case.execute(resume=True, concurrency=4)
        self.assertEqual(result["execution"]["concurrency"], 4)
        self.assertEqual(result["execution"]["implementation"], session["implementation"])
        self.assertEqual(result["restored_units"], 6)
        self.compare(original)

    def test_predecessor_summary(self):
        """Recover previous summary passes at 16 even with changed completion order."""
        original = self.predecessor("entity-0/1/summary")
        case = self.case
        case.reverse = True
        result = case.execute(resume=True, concurrency=16)
        self.assertEqual(result["restored_units"], 6)
        self.assertGreater(result["replayed_this_session"], 0)
        self.assertNotIn(("entity-0/0/summary", "flex"), case.calls)
        self.assertIn(("entity-0/1/summary", "flex"), case.calls)
        self.compare(original)

    def test_pinned_transition_only(self):
        """Neither endpoint nor any other binding field may drift."""
        from src.evaluation.step17_production.compatibility import check_binding, PREDECESSOR
        from src.evaluation.step17_production import runtime
        from src.evaluation.step17_production.store import pack
        from src.evaluation.step17_smoke.__main__ import SETTINGS
        from src.evaluation.step17_smoke import Stop

        case = self.setup_case()
        pins = json.loads(SETTINGS.with_name("production-concurrency.json").read_bytes())
        current = dict(
            runtime=runtime(case.cfg), tables={"population": "same"}, pilot={"binding": "same"}
        )
        self.assertEqual(pins["successor"], current["runtime"]["implementation"])
        original = dict(current, runtime=dict(current["runtime"], implementation=pins[PREDECESSOR]))
        check_binding(pack(original), current)
        for side in ("old", "new"):
            for field in ("implementation", "versions", "configuration", "tables", "pilot"):
                first, last = json.loads(pack(original)), json.loads(pack(current))
                target = first if side == "old" else last
                target = target if field in ("tables", "pilot") else target["runtime"]
                if isinstance(target[field], dict):
                    target[field][next(iter(target[field]))] = "changed"
                else:
                    target[field] += "changed"
                with self.subTest(side=side, field=field), self.assertRaisesRegex(Stop, "restart_drift"):
                    check_binding(pack(first), last)
        for bad in (0, 5, 17):
            with self.assertRaisesRegex(Stop, "invalid_concurrency"):
                case.execute(concurrency=bad)

    def test_worker_pools_and_hybrid(self):
        """Measure simultaneous extraction, entity and relationship summary HTTP calls."""
        import httpx
        from src.evaluation.step17_production.journal import SUMMARY

        case = self.setup_case(20)
        original = case.handler
        active, peak = Counter(), Counter()
        gates = {}

        async def measure(req):
            """Hold each first wave until the requested number of workers reaches HTTP."""
            row = SUMMARY.get()
            phase = row[0].split("-")[0] if row else "extract"
            active[phase] += 1
            peak[phase] = max(peak[phase], active[phase])
            gate = gates.setdefault(phase, asyncio.Event())
            if active[phase] >= target:
                gate.set()
            try:
                await asyncio.wait_for(gate.wait(), 3)
                response = await original(req)
                if row or response.status_code != 200:
                    return response
                body = response.json()
                message = body["choices"][0]["message"]
                if message["content"] != "<|COMPLETE|>":
                    records = []
                    for i in range(16):
                        records.extend(
                            [
                                f'("entity"<|>A{i}<|>PERSON<|>person {body["id"]})',
                                f'("relationship"<|>A{i}<|>A{(i+1)%16}<|>edge {body["id"]}<|>2)',
                            ]
                        )
                    message["content"] = "##".join(records) + "##<|COMPLETE|>"
                    return httpx.Response(200, json=body, headers={"x-request-id": body["id"]})
                return response
            finally:
                active[phase] -= 1

        case.handler = measure
        for target in (16, 12, 8, 4):
            with self.subTest(target=target):
                case.mode = "flex" if target == 16 else ""
                peak.clear()
                gates.clear()
                case.calls.clear()
                options = {} if target == 4 else {"concurrency": target}
                report = case.execute(str(target), **options)
                self.assertEqual(peak, dict.fromkeys(("extract", "entity", "relationship"), target))
                self.assertEqual(report["execution"]["concurrency"], target)
                if target == 16:
                    self.assertEqual(report["production_usage"]["flex"]["capacity_rejections"], 1)
                    rejected = case.calls[0][0]
                    self.assertEqual(
                        [tier for key, tier in case.calls if key == rejected], ["flex", "default"]
                    )
                    self.assertTrue(all(tier == "default" for _, tier in case.calls[target:]))

    def test_sixteen_uncertain(self):
        """All concurrent timeouts block ordinary resume and require explicit recovery."""
        import httpx

        case = self.setup_case(20)
        arrivals = []
        gate = asyncio.Event()

        async def timeout(req):
            """Allow all sixteen attempts to commit before reporting any failure."""
            arrivals.append(req.headers["x-client-request-id"])
            if len(arrivals) == 16:
                gate.set()
            await asyncio.wait_for(gate.wait(), 3)
            raise httpx.ReadTimeout("synthetic")

        with patch.object(case, "handler", timeout), self.assertRaises(Exception):
            case.execute(concurrency=16)
        self.assertEqual(len(set(arrivals)), 16)
        with self.assertRaisesRegex(Exception, "ambiguous_dispatches=16"):
            case.execute(resume=True, concurrency=8)
        self.assertFalse(case.calls)
        result = case.execute(resume=True, retry=True, concurrency=8)
        self.assertEqual(result["production_usage"]["overall"]["ambiguous"], 16)
        self.assertEqual(result["completed_units"], 20)
        self.assertEqual(result["unresolved"], 0)
