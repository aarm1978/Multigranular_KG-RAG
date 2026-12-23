"""R4.4 offline safeguards and source-to-request reconciliation."""
from collections import Counter
import json
import unittest

from src.evaluation import publications_reconciliation as r


class ReconciliationTests(unittest.TestCase):
    """Guard exact membership and protect frozen decisions."""

    def test_distinction(self):
        """Check each authority independently, including the pre-deduplication endpoints."""
        check = r.conflicts_with_identity
        self.assertTrue(check(["a", "b"], ["x", "x"], {}, []))
        self.assertTrue(check(["a", "b"], ["x", "y"], {"a": "g", "b": "g"}, []))
        self.assertTrue(check(["a", "b"], ["x", "y"], {}, [dict(entireCandidateWithinSubset=True)]))
        self.assertFalse(check(["a", "b"], ["x", "y"], {"a": "g"}, [dict(entireCandidateWithinSubset=False)]))

    def test_no_closure(self):
        """A shared witness does not make a third comparison or a three-member identity."""
        pairs = {
            k: dict(pairKeySha256=k, coverageState="validated_recommendation", occurrenceIDs=list(k))
            for k in ("ab", "bc")
        }
        scopes = r.containers([], pairs)
        self.assertEqual([s["occurrenceIDs"] for s in scopes], [["a", "b"], ["b", "c"]])
        for scope in scopes:
            scope.update(state=r.auto.ACCEPTED, holdReasons=[], holdKinds=[])
        r.auto.prevent_overlaps(scopes)
        self.assertTrue(all(scope["state"] == r.auto.HELD for scope in scopes))

    def test_shape(self):
        """Representative collapse is independent of membership in an existing group."""
        owner = {"a": "x", "b": "x", "c": "y"}
        for ids, kind in (
            ("aa", "same_representative"),
            ("ab", "within_group"),
            ("ac", "cross_group"),
            ("ad", "extension"),
            ("de", "new_scope"),
        ):
            self.assertEqual(r.shape(list(ids), owner), kind)

    def test_oversized(self):
        """Preserve the original 32-member boundary."""

        def block(n):
            """Create a direct lexical key with no semantic evidence."""
            return r.direct(
                {
                    str(i): dict(
                        ontologyClass="Tool",
                        preparationFlags=[],
                        normalizedLabels=["label"],
                        identifierDeclarations=[],
                    )
                    for i in range(n)
                }
            )[0]

        self.assertEqual(len(block(32)["occurrenceIDs"]), 32)
        self.assertEqual(block(33)["occurrenceIDs"], [])

    def test_incremental_only(self):
        """Old-only neighborhoods are never sent, even when they overlap each other."""
        old = [
            dict(simulationID=k, occurrenceIDs=list(k), preOverlapState=r.auto.ACCEPTED, deltaKeys=[])
            for k in ("ab", "bc")
        ]
        self.assertEqual(r.units_for(old, {}, {}), ([], []))
        links = {
            "cd": dict(category="shared_reference_target_only", occurrenceIDs=["c", "d"]),
            "ef": dict(category=r.POS, occurrenceIDs=["e", "f"]),
        }
        units, _ = r.units_for(old, links, {})
        self.assertEqual([x["occurrenceIDs"] for x in units], [["c", "d"]])
        self.assertIsNone(links["ef"]["unitIDForReview"])


@unittest.skipUnless((r.DEST / "manifest.json").exists(), "Private R4.4 authority unavailable")
class AuthorityTests(unittest.TestCase):
    """Verify the prepared inventory without regenerating any historical data."""

    def test_authorities(self):
        """Independent pair-level reconciliation with R4.3.1 and the prior invalid slots."""
        r.review.cache.verify(r.DEST, "b6cd03f0f7889679726e53623e6d3820677f7a25dbc25416f9d4b0451cd638c5")
        pairs = r.indexed(r.DEST / "pair-routing.jsonl", "pairKeySha256")
        rejected = {
            x["pairKeySha256"]
            for x in r.rows(r.discovery.DECISION / "pair-inventory.jsonl")
            if x["coverageState"] == "invalid_unresolved"
        }
        self.assertEqual(len(rejected), 6)
        self.assertEqual(rejected, {k for k, x in pairs.items() if x["historicalSupplement"]})
        self.assertFalse(any(pairs[k]["holds"] for k in rejected))
        self.assertEqual(len(pairs), 7235)
        for name in ("comparisons", "historical-diagnostic"):
            for x in r.rows(r.amendment.DEST / (name + ".jsonl")):
                y = pairs.pop(x["pairKeySha256"])
                self.assertEqual(y["assessment"], x["operational"])
                self.assertEqual(y["recommendationReference"]["recordSha256"], r.token(x))
                self.assertEqual(r.token(y["occurrenceIDs"]), y["pairKeySha256"])
        self.assertFalse(pairs)

    def test_requests(self):
        """Reconstruct quotation, alias, artifact and lead coverage from serialized requests."""
        pairs = r.indexed(r.DEST / "pair-routing.jsonl", "pairKeySha256")
        prov = r.indexed(r.DEST / "occurrence-provenance.jsonl")
        aliases = r.read(r.DEST / "alias-bindings.json")
        sources = r.read(r.DEST / "source-artifact-bindings.json")
        nominated = Counter()
        seen = set()
        for row, u in zip(r.rows(r.DEST / "requests.jsonl"), r.rows(r.DEST / "units.jsonl"), strict=True):
            uid = row["custom_id"]
            self.assertNotIn(uid, seen)
            seen.add(uid)
            self.assertEqual(uid, u["unitID"])
            self.assertTrue(u["coPresentDeltaKeys"])
            body = row["body"]
            self.assertEqual(r.token(body), u["bodySha256"])
            self.assertEqual(body["instructions"], r.workflow.PROMPT + r.workflow.SOURCE_CONTEXT_INSTRUCTION)
            content = json.loads(body["input"])
            self.assertEqual(set(content), {"occurrences", "allowedPredicates"})
            self.assertEqual(body["text"]["format"]["schema"], r.workflow.response_schema(content))
            self.assertLessEqual(len(content["occurrences"]), 12)
            for entity in content["occurrences"]:
                oid = aliases[uid][entity["occurrenceID"]]
                ep = prov[oid]["endpoint"]
                self.assertEqual(ep["sourceArtifacts"], [sources[uid][entity["sourceArtifactRef"]]])
                self.assertEqual(
                    [e["literalExcerpt"] for e in ep["selectedEvidence"]],
                    [e["text"] for e in entity["evidence"]],
                )
            for key in u["nominationPairKeys"]:
                self.assertTrue(set(pairs[key]["occurrenceIDs"]) <= set(aliases[uid].values()))
                nominated[key] += 1
        self.assertEqual(len(seen), 204)
        self.assertTrue(all(v == 1 for v in nominated.values()))
        typed = {k for k, x in pairs.items() if x["typedRelationLead"]}
        self.assertEqual(len(typed), 443)
        self.assertTrue(typed <= nominated.keys())
