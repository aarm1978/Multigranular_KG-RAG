"""Regression checks for R4.12 relation-only closure."""
from collections import Counter
import unittest

from src.evaluation import publications_relation_closure as f


class Decisions(unittest.TestCase):
    """Researcher instructions are exact and never become general exceptions."""

    def test_gap(self):
        """A gap may retire only the specified HydroShare prediction."""
        self.assertEqual(f.decide(f.GAP, "gap", 118, None, "x"), "excluded_gap")
        for ref, line in [(f.GAP, 117), (("other", "P2"), 118), (("other", "P2"), 8)]:
            with self.assertRaises(ValueError):
                f.decide(ref, "gap", line, None, "x")

    def test_hold(self):
        """Check the exact subject and directed predicate of the NWM hold."""
        triple = ("x", "isVersionOf", "y")
        self.assertEqual(f.decide(f.HOLD, "relation", None, triple, "x"), "held_E158")
        for key in (triple[::-1], ("x", "hasComponent", "y")):
            with self.assertRaisesRegex(ValueError, "E158_SCOPE"):
                f.decide(f.HOLD, "relation", None, key, "x")
        with self.assertRaisesRegex(ValueError, "E158_CONFLICT"):
            f.decide(("other", "P1"), "relation", None, triple, "x")


@unittest.skipUnless((f.DEST / "manifest.json").exists(), "requires private R4.12 authority")
class Overlay(unittest.TestCase):
    """Verify the published overlay independently of its summary."""

    def test_lineage(self):
        """All retained scopes agree with Order 55 and changed scopes retain separate readings."""
        old = list(f.rows(f.r.history.ALIGN / "typed-relation-frame.jsonl"))
        links = list(f.rows(f.DEST / "relations.jsonl"))
        history = f.r.indexed(f.DEST / "historical-lineage.jsonl", "line")
        self.assertEqual(set(history), set(range(1, len(old) + 1)))
        self.assertEqual(
            Counter(x["predicate"] for x in links), {"hasComponent": 128, "isVersionOf": 80, "isVariantOf": 8}
        )
        self.assertEqual(len({(x["subject"], x["predicate"], x["object"]) for x in links}), len(links))
        self.assertEqual(sum(x["historicalLine"] is None for x in links), 7)
        self.assertEqual(sum(x["decision"] == "reconfirmed" for x in history.values()), 15)
        self.assertEqual(sum(x["changed"] and x["sampled"] for x in history.values()), 10)
        for x in links:
            self.assertFalse(x["humanVerified"])
            self.assertNotEqual(x["subject"], x["object"])
            cited = {o for s in x["support"] for side in s["projectedCitedOccurrences"] for o in side}
            self.assertEqual(x["citedOccurrences"], len(cited))
            line = x["historicalLine"]
            if line:
                h = history[line]
                self.assertFalse(h["humanEvaluationTransferred"])
                self.assertEqual(h["final"], [x["subject"], x["predicate"], x["object"]])
                if h["changed"]:
                    self.assertEqual(h["reading"], [x["support"][0][k] for k in ("unit", "case")])
                else:
                    self.assertEqual(x, dict(old[line - 1], historicalLine=line))

    def test_nonproduction(self):
        """Keep gaps, abstentions and the held prediction away from the production inventory."""
        items = list(f.rows(f.DEST / "judgments.jsonl"))
        self.assertEqual(Counter(x["disposition"] for x in items), {"relation": 23, "gap": 5, "abstain": 8})
        by_id = {(x["unit"], x["case"]): x for x in items}
        self.assertEqual(len(by_id), 36)
        self.assertEqual(by_id[f.GAP]["historicalLine"], 118)
        self.assertEqual(by_id[f.HOLD]["productionDecision"], "held_E158")
        held = by_id[f.HOLD]["prediction"]
        links = list(f.rows(f.DEST / "relations.jsonl"))
        self.assertEqual(
            {x["historicalLine"] for x in links if held[0] in (x["subject"], x["object"])}, {8, 221}
        )
        self.assertFalse(any(x["historicalLine"] in (103, 118) for x in links))
        self.assertTrue(all(not x["reasons"] and not x["priorReasons"] for x in items))
