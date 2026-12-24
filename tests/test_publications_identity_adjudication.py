"""Focused offline tests for the R4.9 overlay and R4.9.1 Batch."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.evaluation import publications_remaining_batch as b
import test_publications_components as previous

d = b.source


class Decisions(unittest.TestCase):
    """Check exact scope, incident links and the two-authority boundary."""

    def test_exact_only(self):
        """The authorized seven replace one subset and cannot absorb another proposal."""
        ids = list("abcdefg")
        frame = dict(ids=ids, members=ids, historical=[], incident=[], protected=[], excluded={})
        old = dict(reference=["R461-R46-004", 0], members=ids[:4])
        self.assertEqual(d.adopt_exact(frame, [old]), [])
        with self.assertRaisesRegex(ValueError, "UNEXPECTED_OVERLAP"):
            d.adopt_exact(frame, [old, dict(reference="rival", members=["e", "z"])])
        with self.assertRaisesRegex(ValueError, "FRAME_BOUNDARY"):
            d.adopt_exact(dict(frame, members=ids + ["h"]), [old])

    def test_projection_guards(self):
        """Reject self-relations, duplicate memberships, and extension of a locked target."""
        group = dict(members=["a", "b"], authority="automatic_prediction", disposition="materialized")
        c = SimpleNamespace(
            target=dict(a="G", b="G", x="x"),
            groups=dict(G=group),
            links={("G", "hasComponent", "x"): dict(line=1)},
        )
        proposal = dict(kind="extension", reference="test", members=["a", "b", "x"])
        with self.assertRaisesRegex(ValueError, "SELF_RELATION"):
            d.simulate(c, [proposal], [])
        c.links.clear()
        with self.assertRaisesRegex(ValueError, "MEMBERSHIP_OVERLAP"):
            d.simulate(c, [proposal, proposal], [])
        group["authority"] = "researcher_approved_exact"
        with self.assertRaisesRegex(ValueError, "FROZEN_BOUNDARY"):
            d.simulate(c, [proposal], [])

    @unittest.skipUnless((d.DEST / "manifest.json").exists(), "private authority unavailable")
    def test_real_decisions(self):
        """Check all approved boundaries without counting any production ruling as human evaluation."""
        inventory = list(d.rows(d.DEST / "inventory.jsonl"))
        self.assertEqual(len(inventory), 159)
        self.assertEqual(sum(v["authority"] == "researcher_production" for v in inventory), 8)
        self.assertFalse(any(x["humanEvaluationTransferred"] for x in inventory))
        (frame,) = [v for v in inventory if v["reference"] == "Frame comparator"]
        self.assertEqual(len(frame["members"]), 7)
        packet = d.read(d.DEST / "frame-proposal.json")
        self.assertEqual(packet["decision"], "review_only")
        self.assertEqual(set(packet["completeEvidence"]), set(frame["members"] + packet["extra"]))
        self.assertTrue(all(set(v["members"]).isdisjoint(packet["extra"]) for v in inventory))
        self.assertEqual(len(list(d.rows(d.DEST / "boundaries.jsonl"))), 22)
        self.assertEqual(len(list(d.rows(d.DEST / "optional-leads.jsonl"))), 23)
        self.assertFalse(any(x["loops"] for x in d.read(d.DEST / "hec.json")["scenarios"]))
        self.assertEqual(d.read(d.DEST / "hec.json")["decision"], "hold_split")
        self.assertEqual(len(d.read(d.DEST / "adam.json")["groups"]), 3)
        plan = b.workload()
        self.assertEqual(sorted(len(x["aliases"]) for x in plan.bindings.values()), [61, 62])
        self.assertEqual(set(plan.requests), {"R491-" + x for x in d.SOFTWARE})


class RemainingBatch(previous.ComponentExecution):
    """Reuse the synthetic timeout, duplicate-create and interrupted download fixtures."""

    def execute(self, action):
        """Exercise the selected runner without a live credential or connection."""
        with patch.multiple(b, DEST=self.root, workload=lambda: self.plan), patch.object(
            b.batch, "client", return_value=self.api
        ) as client:
            result = b.run(action)
            self.assertEqual(client.called, action in b.batch.ONLINE)
            return result

    def test_incomplete(self):
        """Reject altered sealed bytes before any submission."""
        self.execute("prepare")
        (self.root / (b.replay.digest(self.plan.raw) + ".jsonl")).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "EXECUTION_DRIFT"):
            self.execute("submit")
        self.api.create.assert_not_called()
