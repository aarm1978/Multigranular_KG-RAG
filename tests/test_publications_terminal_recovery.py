"""Offline-only checks for the seven-request amendment."""
import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from src.evaluation import publications_terminal_recovery as tr


class GuardTests(TestCase):
    """Protect the frozen selection and ambiguous dispatch state."""

    def setUp(self):
        """Use synthetic records for the eligibility boundary."""
        self.rows = [
            dict(
                requestID=k,
                paperID=k,
                population="historical",
                sourceUnitID=k,
                passIdentity=k,
                status="terminal_review",
            )
            for k in sorted(tr.OWNERS)
        ]
        self.errors = [dict(row, category="terminal_review") for row in self.rows]

    def test_selection(self):
        """Zero yield and partial validity never confer eligibility."""
        self.assertEqual(len(tr.eligible(self.rows, self.errors)), 7)
        for status in ("valid", "partially_valid"):
            rows = deepcopy(self.rows)
            rows[0].update(status=status, nodes=0, edges=0)
            with self.assertRaises(ValueError):
                tr.eligible(rows, self.errors)
        with self.assertRaises(ValueError):
            tr.eligible(self.rows + self.rows[:1], self.errors)
        self.rows[0]["selectedAttemptNumber"] = 1
        with self.assertRaises(ValueError):
            tr.eligible(self.rows, self.errors)

    def test_uncertain_submission(self):
        """An interrupted creation can never trigger a second upload or creation."""
        with (
            TemporaryDirectory() as d,
            patch.object(tr, "WORK", Path(d)),
            patch.object(tr, "DEST", Path(d) / "unpublished"),
        ):
            api = Mock()
            api.upload.return_value = dict(id="file", filename="abc.jsonl", bytes=1)
            (Path(d) / "abc.jsonl").write_bytes(b"x")
            api.create.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                tr.submit(api, dict(digest="abc"))
            with self.assertRaisesRegex(ValueError, "UNCERTAIN_BATCH_CREATION"):
                tr.submit(api, dict(digest="abc"))
            api.upload.assert_called_once()
            api.create.assert_called_once()


@skipUnless((tr.v1.DEST / "manifest.json").is_file(), "requires private frozen Publications evidence")
class NativeTests(TestCase):
    """Never access a provider or publish synthetic results in the real workspace."""

    @classmethod
    def setUpClass(cls):
        """Reconstruct the private evidence without saving to the experimental directory."""
        cls.a = tr.run.plan.authorities()
        cls.rows, targets, m = tr.parent()
        cls.manifest, cls.bundles, cls.data = tr.rebuild(cls.a, cls.rows, targets, m)
        cls.job = cls.manifest["jobs"][0]

    def setUp(self):
        """Disable all network access."""
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("network")))

    def test_original_identity(self):
        """Compare all seven against their authentic journal bundles."""
        self.assertEqual(tr.sha(tr.canonical_json(self.manifest) + b"\n"), tr.PLAN)
        self.assertEqual(len(self.data.splitlines()), 7)
        for line, item in zip(self.data.splitlines(), self.job["items"], strict=True):
            p = json.loads(self.bundles[item["id"]])
            original = p["original"]["body"]
            self.assertEqual(original["max_output_tokens"], 32768)
            self.assertEqual(json.loads(line)["body"], dict(original, max_output_tokens=128000))
            self.assertEqual(
                p["binding"], dict(p["original"]["binding"], providerEnvelopeSha256=item["bodySha256"])
            )
            p["body"]["input"] += "drift"
            with self.assertRaisesRegex(ValueError, "UNAUTHORIZED_DELIVERY"):
                tr.validate(self.a, item, p, dict(custom_id=item["custom_id"]), "fake")

    def fixture(self, item, text=None):
        """Return an empty semantic envelope or specified invalid provider output."""
        schema = json.loads(self.bundles[item["id"]])["original"]["schema"]
        if text is None:
            text = json.dumps(dict.fromkeys(schema["required"], []))
        body = dict(
            id="fixture-" + item["id"],
            model=tr.MODEL,
            service_tier="batch",
            status="completed",
            max_output_tokens=128000,
            created_at=1700000000,
            usage=dict(input_tokens=100, output_tokens=20, total_tokens=120),
            output=[dict(type="message", content=[dict(type="output_text", text=text)])],
        )
        return dict(custom_id=item["custom_id"], response=dict(status_code=200, body=body), error=None)

    def test_failures_terminal(self):
        """Malformed, truncated, schema-invalid and transport failures cannot be selected."""
        item = self.job["items"][0]
        p = json.loads(self.bundles[item["id"]])
        incomplete = self.fixture(item)
        incomplete["response"]["body"]["status"] = "incomplete"
        for row in (
            self.fixture(item, "{"),
            self.fixture(item, '{"candidateEdges":123}'),
            incomplete,
            dict(custom_id=item["custom_id"], response=None, error=dict(code="batch_expired")),
        ):
            native = tr.validate(self.a, item, p, row, "fixture")
            self.assertFalse(native["processable"] or native["retryEligible"])
            self.assertIsNone(native["productionResult"])

    def test_collection_and_v2(self):
        """Reconcile mixed outcomes twice, preserving all 11,542 frozen selections exactly."""
        temp = Path(self.enterContext(TemporaryDirectory()))
        work = temp / "v1"
        dest = temp / "v2"
        self.enterContext(patch.object(tr, "WORK", work))
        self.enterContext(patch.object(tr, "DEST", dest))
        self.enterContext(
            patch.object(
                tr.v1,
                "rel",
                side_effect=lambda path: str(path.relative_to(temp))
                if path.is_relative_to(temp)
                else str(path.relative_to(tr.ROOT)),
            )
        )
        self.enterContext(patch.object(tr.run.plan, "authorities", return_value=self.a))
        tr.run.sealed(work / "manifest.json", self.manifest)
        for rid, data in self.bundles.items():
            tr.save(work / "requests" / (rid + ".json"), data)
        filename = self.job["digest"] + ".jsonl"
        tr.save(work / filename, self.data)
        api = Mock()
        api.upload.return_value = dict(id="file", filename=filename, bytes=len(self.data))
        api.create.return_value = dict(
            id="batch", input_file_id="file", metadata=dict(recovery=self.job["digest"], stage="v1")
        )
        api.retrieve.return_value = dict(api.create.return_value, status="completed", output_file_id="out")
        rows = [self.fixture(i) for i in self.job["items"]]
        rows[0] = self.fixture(self.job["items"][0], "{")
        api.content.return_value = b"".join(tr.canonical_json(row) + b"\n" for row in reversed(rows))
        tr.submit(api, self.job)
        tr.submit(api, self.job)
        self.assertEqual(tr.remote(api, self.job)["status"], "completed")
        result = tr.collect(api, self.job)
        self.assertEqual((result["accepted"], result["terminal"]), (6, 1))
        summary = tr.publish(self.job, False)
        self.assertEqual(summary, tr.publish(self.job, True))
        self.assertEqual(summary["processable"], 11548)
        current = list(map(json.loads, (dest / "requests.jsonl").read_bytes().splitlines()))
        retained = [r for r in self.rows if r["status"] != "terminal_review"]
        self.assertEqual([r for r in current if r["population"] != "terminal_recovery"], retained)
        self.assertEqual(len(retained), 11542)
        self.assertTrue(
            all(
                r["selectedAttemptNumber"] == i["delivery"]
                for r, i in zip(
                    [r for r in current if r["population"] == "terminal_recovery"][1:],
                    self.job["items"][1:],
                    strict=True,
                )
            )
        )
        tr.submit(api, self.job)
        api.upload.assert_called_once()
        api.create.assert_called_once()
        api.content.assert_called_once()
