"""R4.3.1 validation boundaries and independent private provenance checks."""
import base64
import json
import unittest
from collections import Counter
from copy import deepcopy

from jsonschema import ValidationError

from src.evaluation import publications_review_amendment as amendment
from test_step14_queue_compatibility_pilot import payload, recommendation


class AmendmentTests(unittest.TestCase):
    """No provider or alignment activity."""

    def setUp(self):
        """Use the unchanged production request schema and two explicit pairs."""
        context = payload()
        self.value = recommendation()
        binding = dict(
            unitID="C01",
            contextSha256=amendment.token(context),
            entities={x["id"]: dict(occurrenceID=x["id"]) for x in context["entities"]},
            pairs={x["id"]: amendment.token(x["entities"]) for x in context["pairs"]},
        )
        self.p = amendment.production.prepared("C01", context, binding)
        self.a = self.value["assessments"][0]

    def review(self):
        """Simulate clearance for the exact synthetic inputs."""
        return {a["pairID"]: amendment.token(a) for a in self.value["assessments"]}

    def validate(self):
        """Replay a synthetic reviewed response."""
        return amendment.granular(self.p, self.value, self.review())

    def test_scope(self):
        """Only the derived level may change for either permitted category."""
        for category in amendment.ENTITY:
            self.a.update(recommendation=category, identityLevel="conceptual")
            before = deepcopy(self.value)
            result = self.validate()
            self.assertEqual(result["P1"]["operational"], dict(self.a, identityLevel="entity"))
            self.assertEqual(self.value, before)
            self.assertEqual(result["P2"]["operational"], before["assessments"][1])
        self.a["identityLevel"] = "reference_target"
        self.assertIsNone(self.validate()["P1"]["operational"])

    def test_contradiction(self):
        """Substituting contradictory prose invalidates the original review clearance."""
        self.a["identityLevel"] = "conceptual"
        clearance = self.review()
        self.a["rationale"] = "The records explicitly establish different entities."
        result = amendment.granular(self.p, self.value, clearance)
        self.assertEqual(result["P1"]["heldReason"], "SUBSTANTIVE_REVIEW_REQUIRED")
        self.assertIsNone(result["P1"]["operational"])
        self.assertIsNotNone(result["P2"]["operational"])

    def test_conflict_only(self):
        """Allow only distinct-entity bilateral evidence, retaining both citation roles."""
        self.a.update(evidenceIDs=[], conflictEvidenceIDs=["E1Q1", "E2Q1"])
        self.assertIsNone(self.validate()["P1"]["operational"])
        self.a["recommendation"] = amendment.DIFFERENT
        before = deepcopy(self.a)
        self.assertEqual(self.validate()["P1"]["operational"], before)
        self.assertEqual(self.a, before)
        for invalid in ([], ["E1Q1"], ["E1Q1", "E3Q1"], ["E1Q1", "E2Q1", "E2Q1"]):
            self.a["conflictEvidenceIDs"] = invalid
            self.assertIsNone(self.validate()["P1"]["operational"])

    def test_sibling(self):
        """Malformed fields and out-of-pair evidence hold only their own item."""
        self.a.update(identityLevel="conceptual", evidenceIDs=["E3Q1"])
        self.assertEqual(self.validate()["P1"]["heldReason"], "FOREIGN_OR_UNKNOWN_EVIDENCE")
        del self.a["rationale"]
        result = self.validate()
        self.assertTrue(result["P1"]["heldReason"].startswith("SCHEMA:"))
        self.assertIsNotNone(result["P2"]["operational"])

    def test_integrity(self):
        """Reject the entire request on any ambiguity, missing pair or envelope drift."""
        for change in (
            lambda v: v.update(caseID="C02"),
            lambda v: v.update(status="invalid"),
            lambda v: v["assessments"].pop(),
            lambda v: v["assessments"][1].update(pairID="P1"),
            lambda v: v["assessments"][1].update(pairID="foreign"),
        ):
            value = deepcopy(self.value)
            change(value)
            with self.assertRaises((ValueError, ValidationError)):
                amendment.granular(self.p, value, self.review())
        self.p["binding"]["pairs"]["P1"] = self.p["binding"]["pairs"]["P2"]
        with self.assertRaises(ValueError):
            self.validate()

    @unittest.skipUnless((amendment.DEST / "manifest.json").exists(), "private authority absent")
    def test_private_delta(self):
        """Independently compare every operational field to the original provider output."""
        dest = amendment.DEST
        amendment.review.cache.verify(dest)
        prepared = list(amendment.rows(amendment.run.SOURCE / "prepared.jsonl"))
        parent = amendment.run.DEST
        seen = set()
        counts = Counter()
        added = Counter()
        with (parent / "execution.jsonl").open("rb") as journal:
            for prior, item in zip(
                amendment.rows(parent / "reconciliation/comparisons.jsonl"),
                amendment.rows(dest / "comparisons.jsonl"),
                strict=True,
            ):
                self.assertEqual(prior, item["original"])
                key = item["pairKeySha256"]
                p = prepared[item["preparedLine"] - 1]
                self.assertEqual(p["binding"]["pairs"][item["pairID"]], key)
                self.assertNotIn(key, seen)
                seen.add(key)
                journal.seek(prior["receiptOffset"])
                receipt = json.loads(journal.readline())["record"]["payload"]
                self.assertEqual(receipt["row"]["custom_id"], prior["customID"])
                authored = json.loads(base64.b64decode(receipt["rawModelOutputBase64"]))["assessments"][
                    item["assessmentIndex"]
                ]
                self.assertEqual(amendment.token(authored), item["authoredSha256"])
                self.assertEqual(authored["pairID"], item["pairID"])
                if prior["status"] == "validated":
                    self.assertEqual(item["disposition"], "preserved")
                else:
                    added[authored["recommendation"]] += 1
                if item["disposition"] == "derive_entity_level":
                    self.assertEqual(authored["identityLevel"], "conceptual")
                    authored = dict(authored, identityLevel="entity")
                self.assertEqual(item["operational"], authored)
                counts[item["disposition"]] += 1
        self.assertEqual(
            counts, dict(preserved=7207, valid_sibling=7, derive_entity_level=13, bilateral_conflict_only=2)
        )
        self.assertEqual(added, dict(same_entity_candidate=9, different_entities_candidate=13))
        diagnostic = list(amendment.rows(dest / "historical-diagnostic.jsonl"))
        self.assertEqual(len(diagnostic), 6)
        for item in diagnostic:
            self.assertTrue(item["diagnosticOnly"])
            self.assertNotIn(item["pairKeySha256"], seen)
            self.assertEqual(item["originalError"], "RECOMMENDATION_SCOPE_MISMATCH")
            self.assertEqual(item["operational"]["recommendation"], amendment.DIFFERENT)
