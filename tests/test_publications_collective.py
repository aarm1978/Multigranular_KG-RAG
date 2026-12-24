"""Focused offline R4.5 checks."""
import json
import unittest

from src.evaluation import publications_collective as c


def decide(keys, protected=(), projection=None):
    """Submit exact synthetic scopes to the original overlap precedence."""
    rep = {o: o for k in keys for o in k}
    rep.update(projection or {})
    scopes = {
        tuple(k): dict(
            id=k,
            status="candidate",
            routes=[route],
            shape="new_group",
            representatives=sorted({rep[o] for o in k}),
        )
        for k, route in keys.items()
    }
    c.adjudicate(scopes, {}, set(protected), rep)
    return {x["id"]: x["status"] for x in scopes.values()}


class ReconciliationTests(unittest.TestCase):
    """Guard occurrence versus projected comparisons."""

    def test_chain_is_not_a_scope(self):
        """Equal overlapping claims stay unresolved unless independently covered."""
        self.assertEqual(
            decide({"ab": "C", "bc": "C"}), dict(ab="unresolved_equal_support", bc="unresolved_equal_support")
        )
        result = decide({"ab": "C", "bc": "C", "abc": "C"})
        self.assertEqual(result["abc"], "compatible_new_group")
        self.assertEqual(result["ab"], "represented_by_complete_superset")

    def test_precedence_and_protection(self):
        """Do not promote a weaker competitor or enlarge a protected approval."""
        self.assertEqual(decide({"ab": "C", "bc": "B"})["bc"], "held_stronger_competing_scope")
        self.assertEqual(decide({"ab": "A", "bc": "C"})["bc"], "held_stronger_competing_scope")
        self.assertEqual(decide({"abc": "C"}, "b")["abc"], "held_protected_membership")

    def test_conflict_after_projection(self):
        """Disjoint occurrences may still compete for one representative."""
        result = decide({"ab": "C", "cd": "B"}, projection={"c": "b"})
        self.assertEqual(set(result.values()), {"projected_competition"})

    def test_extension_requires_whole_target(self):
        """One representative cannot stand in for an existing group."""
        groups = {"G": {"members": ["a", "b"]}, "H": {"members": ["x", "y"]}}
        self.assertEqual(c.shape(set("ax"), {"G", "x1"}, groups), "partial_extension")
        self.assertEqual(c.shape(set("abz"), {"G", "z"}, groups), "complete_extension")
        self.assertEqual(c.shape(set("ax"), {"G", "H"}, groups), "multiple_groups")


@unittest.skipUnless((c.DEST / "manifest.json").exists(), "private R4.5 authority absent")
class PublishedTests(unittest.TestCase):
    """Inspect private data when present without publishing it."""

    def test_authorized_population(self):
        """Join every unit back to its exact amended object and prior evidence."""
        records = c.indexed(c.DEST / "contextual.jsonl", "unitID")
        self.assertNotIn("W01371", records)
        expected = {}
        for name in ("historical-diagnostic", "responses"):
            for x in c.rows(c.amended.DEST / (name + ".jsonl")):
                if x["status"] == c.amended.VALID:
                    expected[x["custom_id"]] = x
        self.assertEqual(records.keys(), expected.keys())
        for uid, x in records.items():
            for field in c.amended.FIELDS:
                self.assertEqual(x[field], expected[uid]["resolved"][field])
            for a in x["assessments"]:
                if a["category"] == "strict_identity":
                    self.assertEqual(
                        {x["bindings"][q]["occurrenceID"] for q in a["supportingEvidenceIDs"]},
                        set(a["occurrenceIDs"]),
                    )

    def test_no_reinstatement_or_merging(self):
        """Trace the two removed-link hypotheses and frozen boundaries."""
        links = list(c.rows(c.DEST / "typed.jsonl"))
        removed = {
            u for x in links if x["status"] == "removed" for claim in x["claims"] for u, _ in claim["support"]
        }
        self.assertEqual(removed, {"W00951", "W00992"})
        self.assertFalse(any(x["adopted"] for x in links))
        for row in c.rows(c.DEST / "scopes.jsonl"):
            self.assertFalse(row["humanVerified"])
            if row["status"].startswith("compatible"):
                self.assertFalse(row["holds"] or row["internalLinks"] or row["groups"])
        issues = list(c.rows(c.DEST / "opposing-targets.jsonl"))
        self.assertEqual({x["status"] for x in issues}, {"hold"})
        self.assertEqual([l["triple"][1] for x in issues for l in x["links"]], ["hasComponent"])

    def test_whole_windows(self):
        """Check quote bindings, exact scope co-presence and reserved endpoints."""
        aliases = c.read(c.DEST / "alias-bindings.json")
        sources = c.read(c.DEST / "source-artifact-bindings.json")
        provenance = c.indexed(c.DEST / "occurrence-provenance.jsonl")
        frozen = {o for x in c.rows(c.r.history.PROD / "groups.jsonl") for o in x["members"]}
        self.assertFalse(frozen & {x["representative"] for x in provenance.values()})
        requests = c.indexed(c.DEST / "requests.jsonl", "custom_id")
        self.assertEqual(requests.keys(), aliases.keys())
        for uid, row in requests.items():
            body = row["body"]
            self.assertEqual(body["instructions"], c.coverage.collective.INSTRUCTION)
            self.assertLessEqual(len(aliases[uid]), 12)
            c.collective.replay.bind(json.loads(body["input"]), aliases[uid], sources[uid], provenance)
        used = set()
        for x in c.rows(c.DEST / "coverage.jsonl"):
            self.assertEqual(bool(x["requests"]), x["status"] == "prepared")
            for uid in x["requests"]:
                self.assertLessEqual(set(x["occurrenceIDs"]), set(aliases[uid].values()))
                used.add(uid)
        self.assertEqual(used, requests.keys())
