"""Offline tests for the R4.4.2 contextual amendment."""
from copy import deepcopy
import unittest

from src.evaluation import publications_contextual_amendment as amendment
from test_step14_alignment_workflow import fixture


class ContextualAmendmentTests(unittest.TestCase):
    """Use native payloads and preserve the authored structured output."""

    def setUp(self):
        """Prepare independent local evidence for both abstentions."""
        self.body, self.value = fixture()
        self.aliases = {"model": "source-A", "repo": "source-B"}
        self.a, self.b = self.value["assessments"]
        self.a["supportingEvidenceIDs"] = ["E1Q1"]
        self.b["supportingEvidenceIDs"] = ["E2Q1"]

    def recover(self):
        """Check immutability through the complete amendment."""
        before = deepcopy(self.value)
        result = amendment.recover(self.value, self.body, self.aliases)
        self.assertEqual(self.value, before)
        return result

    def test_roles_and_alias_resolution(self):
        """Context stays traceable, with authored roles and anchor preserved."""
        self.a.update(
            broaderReferent="Authored",
            supportingEvidenceIDs=["E2Q1", "E1Q1"],
            contradictoryEvidenceIDs=["E2Q1"],
        )
        r = self.recover()
        self.assertEqual(r["status"], amendment.VALID)
        (change,) = r["changes"]
        self.assertEqual(change["original"], self.a)
        self.assertEqual(
            [x["role"] for x in change["context"]], ["supportingEvidenceIDs", "contradictoryEvidenceIDs"]
        )
        self.assertEqual(change["context"][0]["occurrenceID"], "source-B")
        self.assertEqual(r["resolved"]["typedRelations"][0]["subject"], "source-A")
        self.assertEqual(
            r["hypotheses"]["assessments"][0],
            dict(self.a, broaderReferent=None, supportingEvidenceIDs=["E1Q1"], contradictoryEvidenceIDs=[]),
        )
        amendment.w.validate(r["hypotheses"], self.body)

    def test_hold_unsupported_or_foreign(self):
        """Never borrow sibling support or discard unknown evidence as context."""
        for refs in (["E2Q1"], ["E1Q1", "unknown"]):
            self.a["supportingEvidenceIDs"] = refs
            r = self.recover()
            self.assertEqual(r["status"], "held")
            self.assertEqual(r["finalFailure"], "UNASSESSED_OCCURRENCE")
            self.assertEqual(r["hypotheses"]["assessments"], [self.b])

    def test_gap_disposition(self):
        """A missing endpoint stays diagnostic without losing the typed relation."""
        gap = dict(
            occurrenceIDs=["model"], evidenceIDs=["E1Q1"], proposedMeaning="Unbound", uncertainty="unknown"
        )
        self.value["ontologyGaps"] = [
            gap,
            dict(gap, occurrenceIDs=["model", "repo"], evidenceIDs=["E1Q1", "E2Q1"]),
        ]
        r = self.recover()
        self.assertEqual(r["gapDiagnostics"][0]["original"], gap)
        self.assertEqual(r["hypotheses"]["typedRelations"], self.value["typedRelations"])
        self.assertEqual(r["hypotheses"]["ontologyGaps"], self.value["ontologyGaps"][1:])

    def test_broader_claim_and_invalid_typed_sibling(self):
        """Preserve actual broader referents and reject unsupported directed claims."""
        self.a.update(
            category="broader_correspondence",
            occurrenceIDs=["model", "repo"],
            broaderReferent="Family",
            supportingEvidenceIDs=["E1Q1", "E2Q1"],
        )
        self.value["typedRelations"].append(dict(self.value["typedRelations"][0], evidenceIDs=["E1Q1"]))
        r = self.recover()
        self.assertEqual(r["held"][0]["reason"], "RELATION_UNCITED_ENDPOINT")
        self.assertEqual(r["hypotheses"]["assessments"][0], self.a)
        self.assertEqual(len(r["hypotheses"]["typedRelations"]), 1)

    def test_opposed_claims(self):
        """Matching identity and nonidentity claims cannot enter the projection."""
        import json

        payload = json.loads(self.body["input"])
        payload["occurrences"][1]["ontologyClass"] = payload["occurrences"][0]["ontologyClass"]
        self.body["input"] = json.dumps(payload)
        self.value["typedRelations"] = []
        self.a.update(
            category="strict_identity",
            occurrenceIDs=["model", "repo"],
            broaderReferent="anchor",
            supportingEvidenceIDs=["E1Q1", "E2Q1"],
        )
        self.b.update(self.a, category="distinct")
        r = self.recover()
        self.assertEqual([x["reason"] for x in r["held"]], ["OPPOSED_MEMBERSHIP"] * 2)

    def test_accepted_guard(self):
        """Do not transform an already validated envelope."""
        with self.assertRaisesRegex(ValueError, "ALREADY_ACCEPTED"):
            self.recover()

    @unittest.skipUnless((amendment.DEST / "manifest.json").exists(), "private R4.4.2 output absent")
    def test_published_projection(self):
        """Replay all projections and reconstruct original assessments from the change ledger."""
        source = amendment.source
        w = amendment.w
        records = source.indexed(amendment.DEST / "responses.jsonl", "custom_id")
        requests = source.indexed(source.DEST / "requests.jsonl", "custom_id")
        self.assertEqual(records.keys(), requests.keys())
        for uid, record in records.items():
            value = record["hypotheses"]
            self.assertEqual(record["status"], amendment.VALID)
            self.assertEqual(w.validate(value, requests[uid]["body"])["status"], amendment.VALID)
            self.assertEqual(w.resolve_output(value, record["aliasBindings"]), record["resolved"])
            prefix = amendment.RESULTS / "execution" / uid
            if record["originalStatus"] == amendment.VALID:
                for name, key in [("hypotheses", "hypotheses"), ("resolved-hypotheses", "resolved")]:
                    self.assertEqual(record[key], amendment.read(prefix.with_suffix(f".{name}.json")))
                continue
            response = amendment.read(prefix.with_suffix(".response.json"))
            original = w.transport.decode(w.live.provider.extract_model_output(response))
            rebuilt = deepcopy(value)
            for change in record["changes"]:
                row = rebuilt[change["field"]][change["operationalIndex"]]
                for ref in change["context"]:
                    row[ref["role"]].insert(ref["index"], ref["evidenceID"])
                if change["field"] == "assessments":
                    row["broaderReferent"] = change["original"]["broaderReferent"]
            for gap in record["gapDiagnostics"]:
                rebuilt["ontologyGaps"].insert(gap["index"], gap["original"])
            self.assertEqual(rebuilt, original)
