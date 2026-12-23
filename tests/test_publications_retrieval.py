"""R4.2 offline invariants, including optional full private authority checks."""
import json
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from src.evaluation import publications_review as review

discovery = review.discovery
cache = review.cache


class ExtensionTests(unittest.TestCase):
    """Guard discovery direction, non-transitivity and historical coverage."""

    def test_full_search_displaces_old_neighbor(self):
        """A new occurrence must be searchable both ways across an old top-k boundary."""
        items = [
            dict(
                occurrenceID=k,
                ontologyClass="Tool",
                eligible=True,
                sourceArtifacts=[k],
                sourceFamilies=["papers"],
                versions={},
                originalReference={},
                textHashes=dict(name=k, evidence=k),
            )
            for k in "abc"
        ]
        matrix = np.array([[1, 0], [0, 1], [0.8, 0.6]], dtype=np.float32)

        def nominations(records):
            """Use the same exact search with one slot per view for this fixture."""
            return {
                (x["queryID"], x["targetID"])
                for row in cache.views.neighbors(records, matrix, dict(a=0, b=1, c=2), 1, 1, 2)
                for x in row["candidates"]
            }

        self.assertEqual(nominations(items[:2]), {("a", "b"), ("b", "a")})
        self.assertEqual(nominations(items), {("a", "c"), ("b", "c"), ("c", "a")})

    def test_displaced_or_unresolved_never_fresh(self):
        """Preserve all previous routes regardless of current screening."""
        for state in ("validated_recommendation", "invalid_unresolved", "prior_group_assessment_overlap"):
            prior = {"key": dict(coverage=state)}
            for route, expected in ((None, "outside_current_pool"), ("explicit_alias", "retained_history")):
                self.assertEqual(discovery.disposition("key", route, prior, {}, {}, {}), expected)

    def test_group_overlap_is_not_pair_approval(self):
        """Require explicit membership and do not chain separate assessments."""
        self.assertEqual(review.overlap("ab", "ba"), "prior_completed_pair_assessment")
        self.assertEqual(review.overlap("ab", "abc"), "prior_group_assessment_overlap")
        for members in ("ac", "cb"):
            self.assertIsNone(review.overlap("ab", members))

    def test_projection_is_independent(self):
        """Different pair identities can share a projection or become self pairs."""
        occ = {k: dict(representative=v) for k, v in zip("abc", "aac")}
        self.assertEqual(review.projection("ab", occ), ("a",))
        self.assertEqual(review.projection("bc", occ), review.projection("ca", occ))
        self.assertNotEqual(review.token(["a", "c"]), review.token(["b", "c"]))

    def test_integrity(self):
        """Detect output edits without touching any private records."""
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "audit"
            cache.publish(dest, lambda out, pin: dict(count=1))
            cache.verify(dest)
            (dest / "summary.json").write_text("{}")
            with self.assertRaises(ValueError):
                cache.verify(dest)

    @unittest.skipUnless((review.DEST / "manifest.json").exists(), "Private R4.2 outputs unavailable")
    def test_bound_offline_workload(self):
        """Reconcile provider lines independently to current occurrence keys and frozen exclusions."""
        cache.verify(cache.DEST, discovery.RETRIEVAL)
        cache.verify(discovery.DEST, review.CANDIDATES)
        cache.verify(review.DEST, "0c2ea9d7f1662223da367fcf35a17d07ef287b910159f93c0ad02a064004c0d4")
        expected = {
            x["pairKeySha256"]
            for x in review.rows(discovery.DEST / "pairs.jsonl")
            if x["route"] and not x["prior"]
        }
        deferred = {x["pairKeySha256"] for x in review.rows(review.DEST / "deferred.jsonl")}
        self.assertEqual((len(expected), len(deferred)), (7230, 1))
        historical = {x["pairKeySha256"] for x in review.rows(discovery.DECISION / "pair-inventory.jsonl")}
        self.assertFalse(expected & historical)
        endpoints = {
            x["occurrenceID"]: review.token(x) for x in review.rows(review.DEST / "endpoint-provenance.jsonl")
        }
        submitted = set()
        coverage = Counter()
        for item, line in zip(
            review.rows(review.DEST / "prepared.jsonl"),
            review.rows(review.DEST / "batch-input.jsonl"),
            strict=True,
        ):
            body = item["body"]
            self.assertEqual(line["body"], body)
            self.assertEqual(
                (body["model"], body["reasoning"]["effort"], body["max_output_tokens"]),
                ("gpt-6.1-sol", "medium", 16384),
            )
            self.assertEqual(body["instructions"], review.production.INSTRUCTIONS)
            binding = item["binding"]
            for entity in binding["entities"].values():
                self.assertEqual(entity["endpointRecordSha256"], endpoints[entity["occurrenceID"]])
            for pair in json.loads(body["input"])["pairs"]:
                ids = sorted(binding["entities"][eid]["occurrenceID"] for eid in pair["entities"])
                key = review.token(ids)
                self.assertEqual(binding["pairs"][pair["id"]], key)
                coverage[key] += 1
            submitted.add(line["custom_id"])
        self.assertEqual(len(submitted), 2185)
        self.assertEqual(coverage, Counter(expected - deferred))
