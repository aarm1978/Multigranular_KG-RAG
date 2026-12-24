"""R4.7 offline inventory and independent execution regressions."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_publications_components as previous
from test_step14_final_components import fixture, group
from src.evaluation import publications_partition_batch as run

src = run.source


class ReconciliationTests(unittest.TestCase):
    """Check exact support, protected boundaries and prior presentations."""

    def test_opposition(self):
        """Retain opposition within one projected representative and across the proposed boundary."""
        s = SimpleNamespace(
            projected={("x",): {("assessment", 1)}, ("x", "y"): {("pair", 2)}, ("y", "z"): {("pair", 3)}}
        )
        self.assertEqual([x["pair"] for x in src.conflicts(s, ["x", "y"])], [("x",), ("x", "y")])

    @unittest.skipUnless((src.DEST / "manifest.json").exists(), "private authority unavailable")
    def test_real_inventories(self):
        """Verify private workloads with independent membership, lock and repetition checks."""
        large, extra = [run.workload(lane) for lane in run.LANES]
        self.assertEqual((len(large.requests), len(extra.requests)), (8, 60))
        seen = set()
        locks = []
        for plan in (large, extra):
            for uid, binding in plan.bindings.items():
                ids = set(binding["aliases"].values())
                self.assertFalse(ids & seen)
                seen.update(ids)
                payload = json.loads(plan.requests[uid]["body"]["input"])
                frozen = [[binding["aliases"][a] for a in g] for g in payload.get("lockedMemberships", [])]
                self.assertEqual(frozen, binding["protectedMemberships"])
                locks.extend(frozen)
                self.assertTrue(all(set(g) <= ids for g in binding["priorTargets"].values()))
        self.assertTrue(locks)
        self.assertEqual(len(seen), 1804)
        assignments = list(src.rows(src.DEST / "assignments.jsonl"))
        approved = [x for x in assignments if x["disposition"] == "extension"]
        self.assertEqual(len(approved), 9)
        self.assertTrue(all(not x["flags"] and not x["humanVerified"] for x in approved))
        for x in assignments:
            if x["unit"].startswith(("E-c7b4", "E-30e2")):
                self.assertIn("historical_boundary", x["flags"])
        lstm, tds = list(src.rows(src.DEST / "joint.jsonl"))
        self.assertEqual(sum(x["separate"] for x in lstm["history"]), 2)
        self.assertTrue(lstm["opposition"])
        self.assertFalse(tds["history"])
        self.assertEqual(
            sum(set(tds["ids"]) == set(x["aliases"].values()) for x in extra.bindings.values()), 1
        )
        self.assertFalse(any(set(lstm["ids"]) <= set(x["aliases"].values()) for x in extra.bindings.values()))
        self.assertEqual(len(list(src.rows(src.DEST / "leads.jsonl"))), 184)


class PartitionRunner(previous.ComponentExecution):
    """Exercise inherited interruption and duplicate checks with the R4.7 runner."""

    def setUp(self):
        """Place the previous two-request fixture in an isolated lane."""
        super().setUp()
        self.root = self.root / "additional"

    def execute(self, action):
        """Route the synthetic first-pass lifecycle through the selectable authority."""
        with patch.multiple(run, DEST=self.root.parent, workload=lambda lane: self.plan), patch.object(
            run.batch, "client", return_value=self.api
        ) as client:
            result = run.run("additional", action)
            self.assertEqual(client.called, action in run.batch.ONLINE)
            return result

    def test_incomplete(self):
        """Keep a failed final partition separate from a missing output."""
        with TemporaryDirectory() as tmp:
            result = run.validate(Path(tmp), self.plan, {"U": self.row("U", {}, "incomplete")})
        self.assertEqual(result["partitions"], {"invalid_or_incomplete": 1, "not_run": 1})

    def test_final_lock(self):
        """A split of a protected membership remains unresolved under native final validation."""
        body, binding = fixture(3)
        binding.update(protectedMemberships=[["o0", "o1"]], priorTargets={"locked": ["o0", "o1"]})
        self.plan.requests["V"]["body"] = body
        self.plan.bindings["V"] = binding
        first = previous.prediction(["E1", "E2"], ["E3"])
        second = dict(assessments=[group("E1"), group("E2", "E3")], relationLeads=[])
        with TemporaryDirectory() as tmp:
            result = run.validate(
                Path(tmp), self.plan, {"U": self.row("U", first), "V": self.row("V", second)}
            )
            report = run.read(Path(tmp) / "execution/V.validation.json")
        self.assertEqual(result["partitions"], {"partial_prediction": 1, "complete_prediction": 1})
        self.assertIn("PROTECTED_MEMBERSHIP_CHANGE", report["assignments"][0]["reasons"])
        self.assertEqual(report["supersessions"][0]["status"], "affected_unresolved")

    def test_separate_intents(self):
        """An ambiguous dispatch blocks a repeat in its original lane."""
        self.execute("prepare")
        self.api.create.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.execute("submit")
        with patch.multiple(run, DEST=self.root.parent, workload=lambda lane: self.plan):
            self.assertEqual(run.run("oversized", "prepare")["localState"], "not_submitted")
        self.assertEqual(self.execute("status")["localState"], "create-intent")
