"""Focused R4.10 validation, replacement and private reconciliation tests."""
from copy import deepcopy
import unittest

from src.evaluation import publications_final_identity as f


class FinalIdentityTests(unittest.TestCase):
    """Preserve exact membership, decision source and independently bound evidence."""

    def test_complete_strict_only(self):
        """Incomplete scope or missing direct support cannot supersede a prior extension."""
        case = dict(custom_id="U", ids=["a", "b"])
        binding = dict(aliases={"E1": "a", "E2": "b"})
        item = dict(
            category="strict_identity",
            itemIndex=0,
            reasons=[],
            status=f.batch.replay.VALID,
            occurrenceAliases=["E1", "E2"],
            occurrenceIDs=["a", "b"],
            citations=[
                dict(location="member", field="supportingEvidenceIDs", binding=dict(occurrenceID=o))
                for o in case["ids"]
            ],
        )
        report = dict(status="complete_prediction", assignments=[item], mechanicallyUnresolved=[])
        self.assertEqual(f.verified_item(case, report, binding)["ids"], case["ids"])
        with self.assertRaisesRegex(ValueError, "PARTITION"):
            f.verified_item(case, dict(report, status="partial_prediction"), binding)
        with self.assertRaisesRegex(ValueError, "MEMBERSHIP"):
            f.verified_item(case, report, dict(aliases={"E1": "b", "E2": "a"}))
        item["citations"].pop()
        with self.assertRaisesRegex(ValueError, "SUPPORT"):
            f.verified_item(case, report, binding)

    def test_exact_supersession(self):
        """Neither collision, scope loss nor an authority change can pass."""
        old = dict(
            reference="prior",
            members=["a", "b"],
            authority="automatic_prediction",
            humanEvaluationTransferred=False,
        )
        frame = dict(old, reference=f.FRAME, authority="researcher_production", members=["f", "g"])
        inventory = [old, frame]
        before = deepcopy(inventory)
        item = dict(prior=["prior"], reference=["new", 0], members=["a", "b", "c"])
        decision = dict(audit=dict(members=["f", "g", "h"]))
        result, changes = f.replace(inventory, [item], decision)
        self.assertEqual(inventory, before)
        self.assertEqual([v["added"] for v in changes], [["c"], ["h"]])
        self.assertEqual(result[1]["authority"], "researcher_production")
        with self.assertRaisesRegex(ValueError, "COMPETING_MEMBERSHIP"):
            f.replace(inventory, [dict(item, members=["a", "b", "f"])], decision)
        with self.assertRaisesRegex(ValueError, "SUPERSESSION"):
            f.replace(inventory, [dict(item, members=["a", "c"])], decision)
        with self.assertRaisesRegex(ValueError, "SUPERSESSION"):
            f.replace([dict(old, authority="researcher_production"), frame], [item], decision)

    @unittest.skipUnless((f.DEST / "manifest.json").exists(), "private overlay unavailable")
    def test_private_inventory(self):
        """Compare observed totals, inherited conflicts and frozen records with independent expectations."""
        old = list(f.d.rows(f.d.DEST / "inventory.jsonl"))
        final = list(f.d.rows(f.DEST / "inventory.jsonl"))
        self.assertEqual(len(final), 159)
        self.assertEqual(sum(a == b for a, b in zip(old, final, strict=True)), 156)
        members = [o for x in final for o in x["members"]]
        self.assertEqual(len(members), len(set(members)))
        self.assertEqual(len(members), 1312)
        self.assertEqual(f.Counter(x["kind"] for x in final), {"new": 79, "extension": 80})
        self.assertFalse(any(x["humanEvaluationTransferred"] for x in final))
        (frame,) = [x for x in final if x["reference"] == f.FRAME]
        packet = f.read(f.d.DEST / "frame-proposal.json")
        self.assertEqual(frame["members"], packet["combined"]["members"])
        self.assertEqual(len(frame["members"]), 9)
        self.assertEqual(frame["authority"], "researcher_production")
        py, gh = f.d.rows(f.DEST / "predictions.jsonl")
        self.assertEqual([(len(x["ids"]), len(x["members"])) for x in (py, gh)], [(61, 39), (62, 55)])
        self.assertEqual(len(gh["inheritedPairEvidence"]), 4)
        self.assertTrue(all(v["internalMaterialized"] and not v["incoming"] for v in gh["opposition"]))
        self.assertFalse(
            any(v["simulated"][0] == v["simulated"][2] for v in f.d.rows(f.DEST / "typed-incidence.jsonl"))
        )
