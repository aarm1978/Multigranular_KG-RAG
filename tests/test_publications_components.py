"""Offline R4.6.1 contract checks and synthetic transport lifecycle."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from src.evaluation import publications_component_batch as b
from test_step14_component_adjudication import fixture, prediction


class ComponentPreparation(unittest.TestCase):
    """Separate assessed evidence from the partition question."""

    def test_prior_scope(self):
        """Only a matching, fully supported strict partition qualifies for the prior hold."""
        body, binding = fixture()
        ids = list(binding["members"])
        unit = dict(
            aliasBindings=binding["aliases"], partitionExact=True, v3Status="validated_hypotheses_only"
        )
        item = dict(
            unitID="P",
            category="strict_identity",
            occurrenceIDs=ids,
            status=b.replay.VALID,
            reconciliationFlags=["competing_complete_membership"],
        )
        prior = ({("collective", "P"): set(ids)}, {"P": unit}, [item], {}, {"P": {"body": body}})

        def matches():
            """Compare the stored presentation."""
            return b.source.prior_partition({"ids": ids}, body, binding["aliases"], prior)[0]

        self.assertTrue(matches()["completeStrict"])
        item["category"] = "broader_correspondence"
        self.assertNotIn("completeStrict", matches())
        unit["aliasBindings"] = {}
        with self.assertRaisesRegex(ValueError, "PRIOR_EVIDENCE_DRIFT"):
            matches()

    @unittest.skipUnless((b.source.DEST / "manifest.json").exists(), "private preparation unavailable")
    def test_bound_population(self):
        """Verify sealed inputs and disjoint audit and wire populations."""
        plan = b.workload()
        cases = list(b.source.rows(b.source.DEST / "cases.jsonl"))
        self.assertEqual(sum(len(x["aliases"]) for x in plan.bindings.values()), 143)
        self.assertEqual([x["unitID"] for x in cases if x["status"] == "prior_partition_hold"], ["R46-006"])
        self.assertEqual(sum(x["second"] and not x["estimate"]["failures"] for x in cases), 8)
        self.assertEqual(len(list(b.source.rows(b.source.DEST / "lead-review.jsonl"))), 184)


class ComponentExecution(unittest.TestCase):
    """Use local synthetic responses only."""

    def setUp(self):
        """Isolate the execution authority."""
        guard = patch("socket.socket.connect", side_effect=AssertionError("network forbidden"))
        guard.start()
        self.addCleanup(guard.stop)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "v1"
        body, binding = fixture()
        requests = {u: dict(custom_id=u, method="POST", url="/v1/responses", body=body) for u in ("U", "V")}
        raw = b"".join(b.w.live.encode(x) + b"\n" for x in requests.values())
        self.plan = b.Plan(raw, requests, {u: binding for u in requests}, {})
        self.api = Mock()
        self.api.listing.return_value = []
        self.api.upload.side_effect = lambda p: dict(id="f", filename=p.name, bytes=p.stat().st_size)
        self.api.create.side_effect = lambda f, m: dict(
            id="batch",
            input_file_id=f,
            metadata=m,
            endpoint="/v1/responses",
            status="in_progress",
            request_counts=dict(total=2, completed=0, failed=0),
        )

    def row(self, uid, value, status="completed"):
        """Encode a Responses envelope without modifying the model-authored value."""
        body = dict(
            id="resp-" + uid,
            status=status,
            usage=dict(input_tokens=10, output_tokens=2, total_tokens=12),
            output=[dict(type="message", content=[dict(type="output_text", text=json.dumps(value))])],
        )
        return dict(custom_id=uid, response=dict(status_code=200, body=body))

    def execute(self, action):
        """Exercise the CLI controller on the fixture digest."""
        with patch.multiple(
            b, DEST=self.root, INPUT=b.replay.digest(self.plan.raw), workload=lambda: self.plan
        ), patch.object(b.batch, "client", return_value=self.api) as client:
            result = b.run(action)
            self.assertEqual(client.called, action in b.batch.ONLINE)
            return result

    def test_collection(self):
        """Partial coverage holds a partition. An invalid optional lead alone does not."""
        self.execute("prepare")
        self.assertEqual(self.execute("status")["localState"], "not_submitted")
        self.execute("submit")
        self.execute("submit")
        self.api.create.assert_called_once()
        self.api.upload.assert_called_once()
        state = self.root / b.replay.digest(self.plan.raw)
        self.api.retrieve.return_value = dict(
            b.read(state / "created.json"),
            status="completed",
            output_file_id="out",
            request_counts=dict(total=2, completed=2, failed=0),
        )
        self.assertEqual(self.execute("remote")["completed"], 2)
        valid = prediction(["E1", "E2"], ["E3"])
        valid["relationLeads"] = [{}]
        rows = [self.row("V", prediction(["E1", "E2"])), self.row("U", valid)]
        raw = b"".join(b.w.live.encode(x) + b"\n" for x in rows)
        self.api.content.side_effect = [TimeoutError(), raw]
        with self.assertRaises(TimeoutError):
            self.execute("collect")
        result = self.execute("collect")
        self.assertEqual(result["partitions"], {"held": 1, "complete_prediction": 1})
        self.assertEqual(result["relationLeads"], {"review_required": 1})
        self.assertEqual(result["usage"]["total_tokens"], 24)
        self.assertEqual((state / "output_file_id.jsonl").read_bytes(), raw)
        self.assertEqual(result, self.execute("verify"))
        (self.root / "results/unit-summaries.jsonl").write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "RESULT_DRIFT"):
            self.execute("verify")

    def test_incomplete(self):
        """An incomplete response and a missing response produce no predictions."""
        self.root.mkdir()
        summary = b.validate(
            self.root, self.plan, {"U": self.row("U", prediction(["E1", "E2", "E3"]), "incomplete")}
        )
        self.assertEqual(summary["partitions"], {"invalid_or_incomplete": 1, "not_run": 1})
        self.assertFalse(summary["assignmentStatus"])

    def test_uncertain_create(self):
        """No second POST after an ambiguous submission."""
        self.execute("prepare")
        self.api.create.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.execute("submit")
        self.assertEqual(self.execute("status")["localState"], "create-intent")
        with self.assertRaisesRegex(ValueError, "UNCERTAIN_BATCH_CREATION"):
            self.execute("submit")
        self.api.create.assert_called_once()
