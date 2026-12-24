"""Offline R4.8 safeguards and accepted private inventory checks."""
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from src.evaluation import publications_partition_reconciliation as r


class PartitionReconciliation(unittest.TestCase):
    """Keep admissibility separate from a proposed membership change."""

    def test_internal_requires_same_materialized_owner(self):
        """Historical holds and cross-group opposition remain active."""
        c = SimpleNamespace(
            target=dict(a="old", b="old", c="held", d="held"),
            projected={("a", "b"): {("pair", 1)}, ("b", "c"): {("pair", 2)}, ("c", "d"): {("pair", 3)}},
            groups={"old": {"disposition": "materialized"}, "held": {"disposition": "held"}},
        )
        self.assertEqual(
            [x["internalMaterialized"] for x in r.opposition(c, set("abcd"))], [True, False, False]
        )

    def test_hold_and_partial_are_local(self):
        """The parent partition state cannot approve or reject an independent item."""
        item = dict(
            partition="partial_prediction",
            assignment=dict(category="strict_identity", reasons=[]),
            added=["b"],
            historical=["G"],
            flags=[],
        )
        self.assertEqual(r.disposition(item), "extension")
        self.assertEqual(r.disposition(dict(item, flags=["typed_collapse"])), "boundary_review")
        item["assignment"]["reasons"] = ["CONTRADICTORY_IDENTITY"]
        self.assertEqual(r.disposition(item), "validation_hold")

    def test_supersession(self):
        """Only explicit full strict supersets replace earlier proposals."""
        previous = [dict(reference="old", kind="extension", members=["a", "b"])]
        item = dict(reference=["u", 0], prior=["old"], disposition="extension", members=["a", "c"])
        with TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "NOT_SUPERSET"):
                r.provisional(previous, [item], Path(tmp))
            item["members"].append("b")
            self.assertEqual(r.provisional(previous, [item], Path(tmp)), ({"extension": 1}, 1))

    @unittest.skipUnless((r.DEST / "manifest.json").exists(), "private inventory unavailable")
    def test_native_and_frame(self):
        """Reconcile the sealed observations, exact locks and withheld proposal."""
        items = list(r.rows(r.DEST / "assignments.jsonl"))
        self.assertEqual(len(items), 161)
        self.assertEqual(len({o for x in items for o in x["ids"]}), 1804)
        self.assertEqual(sum(x["disposition"] == "validation_hold" for x in items), 7)
        self.assertTrue(
            any(x["partition"] == "partial_prediction" and x["disposition"] == "extension" for x in items)
        )
        (lock,) = [x for x in items if "step14-identity-batch01:C032" in x["historical"]]
        self.assertEqual(lock["disposition"], "unchanged")
        (nwm,) = [x for x in items if x["reference"] == [r.NWM, 1]]
        self.assertEqual(len(nwm["ids"]), 246)
        self.assertEqual(sum(not v["internalMaterialized"] for v in nwm["opposition"]), 31)
        self.assertIn("held_group", nwm["flags"])
        frame = r.read(r.DEST / "frame.json")
        self.assertEqual(len(frame["ids"]), 7)
        self.assertFalse(set(frame["ids"]) & set(frame["generic"]))
        self.assertFalse(frame["exactStrict"])
        self.assertFalse(
            any(set(frame["ids"]) <= set(x["members"]) for x in r.rows(r.DEST / "provisional.jsonl"))
        )

    @unittest.skipUnless((r.DEST / "manifest.json").exists(), "private inventory unavailable")
    def test_lead_binding(self):
        """Citations must bind independently to both assignments without a predicate."""
        recovered = []
        for v in r.rows(r.DEST / "optional-leads.jsonl"):
            if v["nativeStatus"] == "evidence_lead" or v["reasons"]:
                continue
            self.assertNotIn("predicate", v)
            self.assertEqual(len({k["index"] for k in v["sides"]}), 2)
            cited = {k["binding"]["occurrenceID"] for k in v["citations"]}
            self.assertTrue(all(cited.intersection(k["membership"]) for k in v["sides"]))
            recovered.append(v)
        self.assertEqual(len(recovered), 14)
        self.assertEqual(
            [v["outsideResolvedSides"] for v in recovered if v["outsideResolvedSides"]], [["E124Q1"]]
        )
