"""Focused R4.6 checks of exact scope, boundary and typed dispositions."""
from copy import deepcopy
import unittest

from src.evaluation import publications_membership as m


class MembershipTests(unittest.TestCase):
    """Do not promote connectivity to support."""

    def test_shared_target_is_not_a_complete_comparison(self):
        """Each member can reach one different target member."""
        ext = {"a": {"G": ["1"]}, "b": {"G": ["2"], "H": ["3"]}}
        pairs = {k: dict(category=m.r.POS, representatives=list(v)) for k, v in [("1", "ac"), ("2", "db")]}
        self.assertEqual(m.target_sets("ab", ext), ({"G", "H"}, {"G"}))
        result = m.cross_support("ab", "G", ext, pairs, {"G": {"members": ["c", "d"]}})
        self.assertTrue(result["common"])
        self.assertFalse(result["full"])
        self.assertEqual((result["observed"], result["possible"]), (2, 4))
        self.assertEqual(m.target_sets("abz", ext)[1], set())
        pairs["1"]["category"] = m.r.NEG
        with self.assertRaisesRegex(ValueError, "EXTENSION_DRIFT"):
            m.cross_support("ab", "G", ext, pairs, {"G": {"members": ["c", "d"]}})

    def test_frozen_sample_and_approval_are_distinct(self):
        """An additional production hypothesis cannot inherit approval or evaluation."""
        x = dict(
            shape="complete_extension",
            routes=["C"],
            groups=["g"],
            occurrenceIDs=list("abc"),
            representatives=list("abc"),
            holds=[],
            status="held_protected_membership",
            routeC=[],
            id="candidate",
        )
        g = {"g": dict(members=["a", "b"], authority="automatic_prediction", disposition="materialized")}

        def check(original="ab", opp=None):
            """Audit one complete proposal."""
            return m.full_extensions([x], {"g": list(original)}, g, {}, opp or {}, {"g"}, {})[0]

        before = deepcopy(g)
        self.assertEqual(check()["disposition"], "supported_extension")
        self.assertTrue(check()["sampledOriginal"])
        self.assertFalse(check()["humanVerified"])
        self.assertEqual(g, before)
        self.assertIn("partial_original_scope", check("abd")["holds"])
        self.assertIn("opposition", check(opp={("a", "c"): ["negative"]})["holds"])
        g["g"]["authority"] = "researcher_approved_exact"
        self.assertIn("protected", check()["holds"])

    def test_projection_preserves_holds_and_no_union(self):
        """Two shared-endpoint appearances remain separate. Collapses disappear only from the shortlist."""
        decisions = {
            tuple(k): dict(groupID=k, collectiveGatePermitted=True, reasons=["tie"], appearanceReferences=[])
            for k in ["ab", "bc", "bd"]
        }
        inventory = m.inventory(decisions, [], dict(a="1", b="2", c="3", d="2"))
        self.assertEqual(set(inventory), {("1", "2"), ("2", "3")})
        self.assertTrue(all(v[0]["reasons"] == ["tie"] for v in inventory.values()))

    def test_typed_direction(self):
        """An inverse edge or a conditional match never becomes an exact link."""
        item = dict(
            unitID="p",
            itemType="typedRelations",
            itemIndex=0,
            modelItem=dict(signatureID="D-27"),
            occurrenceIDs=["a", "b"],
            occurrenceAliases=["E1", "E2"],
            status=m.coll.replay.HELD,
            reasons=["review"],
            citations=[dict(location="member", binding=dict(occurrenceID=o)) for o in "ab"],
        )
        links = {
            ("b", "isVersionOf", "a"): {"status": "materialized"},
            ("a", "isVersionOf", "g"): {"status": "removed"},
        }
        record = m.typed(
            [item],
            dict(a="a", b="b"),
            dict(a="a", b="b"),
            {"b": {"g": []}},
            links,
            {"g": dict(authority="automatic_prediction", disposition="materialized")},
            [],
            [],
        )[0]
        self.assertIsNone(record["exact"])
        self.assertFalse(record["adopted"])
        self.assertEqual(record["options"][0]["exactIfExtended"]["status"], "removed")


@unittest.skipUnless((m.DEST / "manifest.json").exists(), "private authority absent")
class PublishedTests(unittest.TestCase):
    """Check real bindings and counts from independent predecessor records."""

    def test_dispatch_and_projection(self):
        """Recompute candidate keys from gate flags independently of final eligibility."""
        rep = {
            x["occurrenceID"]: x["representative"] for x in m.rows(m.c.DEST / "occurrence-provenance.jsonl")
        }
        items = m.rows(m.batch.DEST / "results/item-ledger.jsonl")
        keys = {
            tuple(sorted({rep[o] for o in x["occurrenceIDs"]}))
            for x in items
            if x["downstreamPolicyEvaluationPermitted"]
        }
        prior = {
            tuple(x["representatives"]) for x in m.rows(m.c.DEST / "projection.jsonl") if x["compatible"]
        }
        expected = prior | {k for k in keys if len(k) > 1}
        published = list(m.rows(m.DEST / "candidates.jsonl"))
        self.assertEqual({tuple(x["representatives"]) for x in published}, expected)
        for x in published:
            self.assertFalse(x["humanVerified"])
            if x["disposition"] == "new_proposal":
                self.assertFalse(x["alternatives"] or x["components"] or x["holds"])

    def test_components_and_typed(self):
        """All noncollapsed holds seed exactly one component. No conditional adoption."""
        held = {
            tuple(x["occurrences"])
            for x in m.rows(m.DEST / "projection.jsonl")
            if x["state"] != m.ACCEPT and len(x["representatives"]) > 1
        }
        seeds = []
        for q in m.rows(m.DEST / "components.jsonl"):
            seeds.extend(tuple(x["ids"]) for x in q["scopes"] if x["seed"])
            if q["status"] == "component_partition":
                self.assertFalse(q["groups"] or q["missing"])
                self.assertEqual(q["fit"], "fits")
        self.assertEqual(len(seeds), len(held))
        self.assertEqual(set(seeds), held)
        links = list(m.rows(m.DEST / "typed.jsonl"))
        self.assertFalse(any(x["adopted"] or x["exact"] for x in links))
        (nwm,) = [x for x in links if x["reference"][0] == "R45-P00081"]
        self.assertEqual(nwm["subjectLinks"][0]["status"], "held_review")
        self.assertIn("held", {t["disposition"] for t in nwm["options"]})
