"""R4.5.1 offline wire, execution and replay regression tests."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from src.evaluation import publications_collective_batch as b
from test_step14_collective_item_replay import ALIASES, fixture


class CollectiveBatchTests(unittest.TestCase):
    """Use actual durable state and synthetic provider files only."""

    def setUp(self):
        """Isolate the authority and forbid all network traffic."""
        guard = patch("socket.socket.connect", side_effect=AssertionError("network forbidden"))
        guard.start()
        self.addCleanup(guard.stop)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "v1"
        self.invalid, body, refs, members = fixture()
        self.valid = deepcopy(self.invalid)
        self.valid["assessments"][1]["supportingEvidenceIDs"] = ["CQ"]
        requests = {u: dict(custom_id=u, method="POST", url="/v1/responses", body=body) for u in ("U", "V")}
        raw = b"".join(b.w.live.encode(x) + b"\n" for x in requests.values())
        self.plan = b.Plan(
            raw,
            requests,
            {u: ALIASES for u in requests},
            {u: {"S1": "artifact"} for u in requests},
            {u: refs for u in requests},
            members,
            set(),
            {},
        )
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

    def test_terminal_replay(self):
        """Account for a valid strict item in a rejected response and verify raw identities."""
        self.execute("prepare")
        self.assertEqual(self.execute("status")["localState"], "not_submitted")
        self.assertEqual(self.execute("submit")["pending"], 2)
        self.execute("submit")
        self.api.create.assert_called_once()
        self.api.upload.assert_called_once()
        self.assertEqual(self.api.upload.call_args.args[0].read_bytes(), self.plan.raw)
        state = self.root / b.replay.digest(self.plan.raw)
        self.api.retrieve.return_value = dict(
            b.read(state / "created.json"),
            status="completed",
            output_file_id="output",
            request_counts=dict(total=2, completed=2, failed=0),
        )
        self.assertEqual(self.execute("remote")["completed"], 2)
        rows = [self.row("V", self.invalid), self.row("U", self.valid)]
        raw = b"".join(b.w.live.encode(row) + b"\n" for row in rows)
        self.api.content.side_effect = [TimeoutError(), raw]
        with self.assertRaises(TimeoutError):
            self.execute("collect")
        result = self.execute("collect")
        self.assertEqual((state / "output_file_id.jsonl").read_bytes(), raw)
        self.assertEqual(result["providerOutcomes"], {"completed": 2})
        self.assertEqual(
            result["wholeResponses"], {"validated_hypotheses_only": 1, "invalid_or_incomplete": 1}
        )
        self.assertEqual(result["admissibleFromRejected"], 1)
        self.assertEqual(result["usage"]["total_tokens"], 24)
        self.assertEqual(result, self.execute("verify"))
        self.assertEqual(result, self.execute("status"))
        path = self.root / "results/item-ledger.jsonl"
        items = list(b.source.rows(path))
        self.assertEqual(len(items), 4)
        self.assertFalse(any(x["canonicalApproved"] for x in items))
        self.assertEqual(items[2]["citations"][0]["binding"]["reference"], "quote/A")
        self.assertEqual(items[3]["externalEvidenceIDs"], ["AQ"])
        path.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "RESULT_DRIFT"):
            self.execute("verify")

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

    def test_incomplete_and_failed(self):
        """Never extract apparent hypotheses from unfinished or failed requests."""
        self.root.mkdir()
        summary = b.validate(
            self.root,
            self.plan,
            {"U": self.row("U", self.valid, "incomplete"), "V": {"error": {"code": "failed"}}},
        )
        self.assertEqual(summary["decoded"], 0)
        self.assertFalse(summary["itemStatus"])
        self.assertEqual(summary["providerOutcomes"], dict(incomplete=1, provider_error=1))

    def test_opposition_and_missing(self):
        """Keep review flags even for a mechanically admissible prediction."""
        self.root.mkdir()
        self.plan.protected.add(ALIASES["A"])
        summary = b.validate(self.root, self.plan, {"U": self.row("U", self.valid)})
        self.assertEqual(summary["providerOutcomes"]["missing"], 1)
        first = next(b.source.rows(self.root / "item-ledger.jsonl"))
        self.assertFalse(first["downstreamPolicyEvaluationPermitted"])
        self.assertIn("protected_membership", first["reconciliationFlags"])

    @unittest.skipUnless((b.source.DEST / "manifest.json").exists(), "private R4.5 input absent")
    def test_actual_workload(self):
        """Verify the actual file through one mocked upload and a complete native replay."""
        plan = b.workload()
        self.api.create.side_effect = lambda f, m: dict(
            id="batch", input_file_id=f, metadata=m, endpoint="/v1/responses", status="validating"
        )
        self.plan = plan
        self.execute("prepare")
        self.execute("submit")
        self.api.create.assert_called_once()
        self.assertEqual(
            self.api.upload.call_args.args[0].read_bytes(), (b.source.DEST / "requests.jsonl").read_bytes()
        )
        self.assertEqual(len(plan.requests), 146)
        self.assertEqual(len(plan.members), 491)
        values = {}
        for uid, aliases in plan.aliases.items():
            abstentions = [
                dict(self.valid["assessments"][1], occurrenceIDs=[o], supportingEvidenceIDs=[o + "Q1"])
                for o in aliases
            ]
            values[uid] = self.row(uid, dict(assessments=abstentions, typedRelations=[], ontologyGaps=[]))
        out = self.root / "mock"
        out.mkdir()
        self.assertEqual(b.validate(out, plan, values)["wholeResponses"], {"validated_hypotheses_only": 146})
