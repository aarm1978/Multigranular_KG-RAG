"""Synthetic reconciliation and tracked-only contracts for the approved review."""
import json
import unittest

from src.evaluation import step17_documentary_review as review
from src.evaluation import step17_facts as facts


class DocumentaryReviewTests(unittest.TestCase):
    def setUp(self):
        """Keep two use assertions and a companion citation on one logical pair."""
        self.pairs = {
            "FR-04": [dict(case="A", logical=["p", "d"], assertions=["u", "v"], citations=["c"])],
            "FR-05": [dict(case="B", logical=["d", "r"], assertions=["g"], citations=[])],
            "FR-06": [
                dict(
                    case="C",
                    logical=["d", "b"],
                    assertions=["l"],
                    citations=[],
                    priorWitness=dict(qualifiers=["version"]),
                )
            ],
        }
        self.cases = [
            dict(
                items[0],
                category=code,
                prior_E12=code == "prod",
                locator_flags=flags,
                rationale="PRIVATE TEST MATERIAL",
            )
            for items, code, flags in zip(
                self.pairs.values(), ["ctx", "prod", "version"], [["u", "c"], [], []]
            )
        ]

    def counts(self, cases):
        """Aggregate the synthetic records against their immutable pair bindings."""
        return review.check_cases(cases, self.pairs, {"c", "u"}, "g")

    def test_pair_unit_and_privacy(self):
        """Alternative paths do not multiply classifications or leak free text."""
        out = self.counts(self.cases)
        self.assertEqual(out, self.counts(self.cases[::-1]))
        self.assertEqual(out["FR-04"]["Contextual support"], 1)
        self.assertEqual(sum(out["FR-04"].values()), 1)
        self.assertNotIn("PRIVATE", facts.encode(out))

    def test_bijection(self):
        """Reject dropped cases, aliases, reversed roles, missing alternatives and citation drift."""
        for cases in [self.cases[:2], self.cases[1:] + self.cases[1:2]]:
            with self.assertRaises(ValueError):
                self.counts(cases)
        for changes in (
            dict(logical=["d", "p"]),
            dict(assertions=["u"]),
            dict(citations=[]),
            dict(category="prod"),
            dict(locator_flags=["u"]),
            dict(prior_E12=True),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.counts([dict(self.cases[0], **changes), *self.cases[1:]])

    def test_review_boundaries(self):
        """Reject reassignment of the exact E-12 witness or the explicit version."""
        for index, change in [
            (1, dict(prior_E12=False)),
            (1, dict(category="stage")),
            (2, dict(category="derive")),
        ]:
            cases = self.cases.copy()
            cases[index] = dict(cases[index], **change)
            with self.assertRaises(ValueError):
                self.counts(cases)

    def test_locator_conventions(self):
        """A separator can break containment while both recorded line numbers match."""
        loc = dict(storedLines=[2, 2], uniqueLiteralLines=[2, 2], storedRangeMatches=False)
        for sep in ("\f", "\x1c"):
            self.assertTrue(review.locator_exception("left" + sep + "right\nquote", "quote", loc))
        self.assertFalse(
            review.locator_exception("first\nquote", "quote", dict(loc, storedRangeMatches=True))
        )
        for text in ("quote\nquote", "first\nsecond\nquote", "first\nmissing"):
            with self.assertRaises(ValueError):
                review.locator_exception(text, "quote", loc)

    def test_publication(self):
        """Verify historical bytes, category partitions and current English rendering."""
        data = json.loads(review.SUMMARY.read_bytes())
        original = review.read(facts.OUT / "results.json", review.RESULTS)
        self.assertEqual(len(original["patterns"]), 8)
        self.assertEqual(data["bindings"]["approval"], review.APPROVED)
        self.assertEqual(facts.encode(data).encode(), review.SUMMARY.read_bytes())
        for k, counts in data["counts"].items():
            self.assertEqual(set(counts), set(review.CATEGORIES[k].values()))
            self.assertEqual(sum(counts.values()), original["patterns"][k]["tuples"])
        self.assertEqual(data["locatorExceptions"]["matchingLineRanges"], 7)
        self.assertEqual(data["locatorExceptions"]["affectedPairs"], 5)
        self.assertEqual(facts.markdown(original, data).encode(), (facts.OUT / "README.md").read_bytes())
