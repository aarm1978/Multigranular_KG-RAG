"""Offline R4.3 integration with real native journals and synthetic Batch responses."""
import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.evaluation import publications_review_batch as r
from test_step14_queue_compatibility_pilot import payload, recommendation

p = r.production


class ReviewBatchTests(unittest.TestCase):
    """Exercise the durable controller across independent lock acquisitions."""

    def setUp(self):
        """Block sockets, prepare two distinct native requests and a fake transport."""
        for method in ("connect", "connect_ex"):
            guard = patch.object(socket.socket, method, side_effect=AssertionError("OFFLINE"))
            guard.start()
            self.addCleanup(guard.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        paired, self.native, pins = p.shared.infrastructure()
        self.J, self.record = r.controller(paired, self.native)
        self.records = {}
        entries = []
        self.lines = b""
        self.ids = []
        for uid in ("C01", "C02"):
            context = payload()
            binding = dict(
                unitID=uid, contextSha256=r.review.token(context), pairs={"P1": uid + "1", "P2": uid + "2"}
            )
            req = p.prepared(uid, context, binding)
            item, line = r.batch.input_line(req, 1, p.fingerprint)
            self.records[item["rid"]] = req
            self.ids.append(item["custom_id"])
            entries.append(
                dict(identity=item["identity"], customID=item["custom_id"], pairs=2, estimatedCostUSD=0.10)
            )
            self.lines += line
        self.data = p.encode(
            dict(
                requests=entries,
                generatorPins=pins,
                meaningfulSampleRequests=100,
                queuedTokenLimit=r.CAPACITY,
                batchSha256=p.sha(self.lines),
            )
        )
        self.api = Mock()
        self.api.count.return_value = {"input_tokens": 40}
        self.api.listing.return_value = []
        self.api.upload.side_effect = lambda path: dict(
            id="file1", filename=path.name, bytes=len(path.read_bytes())
        )
        self.api.create.side_effect = self.created

    def created(self, fid, metadata):
        """Echo the binding the provider is required to return."""
        self.remote = dict(
            id="batch1",
            input_file_id=fid,
            metadata=metadata,
            endpoint="/v1/responses",
            status="in_progress",
            request_counts=dict(total=2, completed=1, failed=0),
        )
        self.api.retrieve.return_value = self.remote
        return self.remote

    def log(self):
        """Reopen the same locked journal."""
        return self.J(self.root / "execution.jsonl", self.data, p.sha(self.data))

    def dispatch(self, log):
        """Count and submit via the injected transport."""
        r.count(log, self.api, self.records, self.native)
        r.submit(log, self.api, self.native)

    def row(self, i, invalid=False, incomplete=False):
        """Construct provider-shaped results with endpoint-local or foreign evidence."""
        value = recommendation()
        value["caseID"] = f"C0{i+1}"
        if invalid:
            value["assessments"][0]["evidenceIDs"] = ["foreign"]
        body = dict(
            id=f"resp_{i}",
            model="gpt-6.1-sol",
            status="incomplete" if incomplete else "completed",
            output=[dict(type="message", content=[dict(type="output_text", text=json.dumps(value))])],
            usage=dict(
                input_tokens=40,
                output_tokens=10,
                total_tokens=50,
                input_tokens_details=dict(cached_tokens=0, cache_write_tokens=0),
            ),
        )
        return dict(custom_id=self.ids[i], response=dict(status_code=200, body=body), error=None)

    def collect(self, log, items):
        """Retrieve a terminal snapshot and persist exact response bytes."""
        self.api.retrieve.return_value = dict(
            self.remote,
            status="completed",
            output_file_id="out",
            request_counts=dict(total=2, completed=2, failed=0),
        )
        self.api.content.return_value = b"".join(p.encode(x) + b"\n" for x in items)
        return r.batch.collect_once(log, self.api, r.process, self.record)

    def test_lifecycle(self):
        """Provider completion, validation and cost are independent."""
        with self.log() as log:
            self.dispatch(log)
            with self.assertRaises(BlockingIOError):
                with self.log():
                    pass
            r.remote(log, self.api)
            self.assertEqual(r.provider_status(log)["pending"], 1)
            self.api.content.assert_not_called()
            self.assertFalse(self.collect(log, [self.row(1, invalid=True), self.row(0)]))
        with self.log() as log:
            r.submit(log, self.api, self.native)
            result = r.finalize(log, self.records, self.record)
            self.assertEqual(result["provider"]["completed"], 2)
            self.assertEqual(+result["comparisons"], {"validated": 2, "invalid": 2})
            self.assertEqual(result["recommendations"]["same_entity_candidate"], 2)
            self.assertEqual(len(result["recommendations"]), 5)
            self.assertEqual(result["usage"]["total_tokens"], 100)
            self.assertAlmostEqual(result["accounting"]["actualUSD"], 0.00018)
            self.assertEqual(result, r.finalize(log, self.records, self.record))
            self.assertEqual(result["reserved"], 0)
            self.api.create.assert_called_once()
            (self.root / "job-000001-output_file_id.jsonl").write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "RESULT_FILE_HASH"):
                r.finalize(log, self.records, self.record)

    def test_missing_and_incomplete(self):
        """An incomplete result and absent wrapper both remain unresolved."""
        with self.log() as log:
            self.dispatch(log)
            self.assertTrue(self.collect(log, [self.row(0, incomplete=True)]))
            result = r.finalize(log, self.records, self.record)
            self.assertEqual(+result["comparisons"], {"incomplete": 2, "missing": 2})
            self.assertFalse(result["settled"])
            self.assertIsNone(result["accounting"]["actualUSD"])
            r.submit(log, self.api, self.native)
            self.api.create.assert_called_once()

    def test_duplicate_result(self):
        """Reject duplicates before recording any result."""
        with self.log() as log:
            self.dispatch(log)
            errors = self.collect(log, [self.row(0), self.row(0)])
            self.assertIn("DUPLICATE_CUSTOM_ID", errors[0]["reason"])
            self.assertFalse(log.receipts)

    def test_resume_count_and_capacity(self):
        """Only count missing requests and refuse partial capacity."""
        self.api.count.side_effect = [dict(input_tokens=10), TimeoutError(), dict(input_tokens=r.CAPACITY)]
        with self.log() as log:
            with self.assertRaises(TimeoutError):
                self.dispatch(log)
            with self.assertRaisesRegex(ValueError, "COUNT_FIRST"):
                r.submit(log, self.api, self.native)
        with self.log() as log:
            with self.assertRaisesRegex(ValueError, "QUEUE_CAPACITY"):
                self.dispatch(log)
            self.assertEqual(self.api.count.call_count, 3)
            self.api.upload.assert_not_called()

    def test_uncertain_create(self):
        """A lost acknowledgment requires an exact unique remote match."""
        self.api.create.side_effect = TimeoutError()
        with self.log() as log:
            with self.assertRaises(TimeoutError):
                self.dispatch(log)
        with self.log() as log:
            with self.assertRaisesRegex(ValueError, "UNCERTAIN_SUBMISSION"):
                r.submit(log, self.api, self.native)
            value = self.created(*self.api.create.call_args.args)
            self.api.listing.return_value = [value]
            r.submit(log, self.api, self.native)
            self.api.create.assert_called_once()
            self.api.upload.assert_called_once()

    def test_uncertain_upload(self):
        """Ambiguous file creation does not trigger another upload."""
        self.api.upload.side_effect = TimeoutError()
        with self.log() as log:
            with self.assertRaises(TimeoutError):
                self.dispatch(log)
        with self.log() as log:
            with self.assertRaisesRegex(ValueError, "UNCERTAIN_UPLOAD"):
                r.submit(log, self.api, self.native)
            self.api.upload.assert_called_once()
            self.api.create.assert_not_called()

    def test_rejection_terminal(self):
        """An explicit capacity rejection cannot trigger another creation."""
        self.api.create.side_effect = p.transport.CapacityRejected(
            429, dict(error=dict(code="token_limit_exceeded"))
        )
        with self.log() as log:
            with self.assertRaises(ValueError):
                self.dispatch(log)
        with self.log() as log:
            with self.assertRaisesRegex(ValueError, "REJECTED_STOP"):
                r.submit(log, self.api, self.native)
            self.api.create.assert_called_once()

    def test_foreign_batch_and_file_drift(self):
        """Pending foreign work and changed sealed inputs both block upload."""
        self.api.listing.return_value = [dict(id="foreign", status="in_progress")]
        with self.log() as log:
            with self.assertRaisesRegex(ValueError, "FOREIGN_ACTIVE"):
                self.dispatch(log)
            path = self.root / log.job("job-000001", "plan")["filename"]
            path.write_bytes(b"other")
            self.api.listing.return_value = []
            with self.assertRaises(ValueError):
                r.submit(log, self.api, self.native)
            self.api.upload.assert_not_called()

    def test_failed_response(self):
        """Do not mistake an unsuccessful HTTP envelope for a valid assessment."""
        with self.log() as log:
            self.dispatch(log)
            failed = self.row(0)
            failed["response"]["status_code"] = 500
            expired = dict(custom_id=self.ids[1], response=None, error=dict(code="batch_expired"))
            self.assertFalse(self.collect(log, [expired, failed]))
            result = r.finalize(log, self.records, self.record)
            self.assertEqual(result["requests"]["provider_error"], 2)
            self.assertEqual(sum(result["recommendations"].values()), 0)
            self.assertEqual(result["unresolvedComparisons"], 4)

    def test_key(self):
        """Only the literal repository key can construct the client."""
        with patch.object(r, "ROOT", self.root), patch.dict(
            os.environ, ANDRES_API_KEY="ambient", OPENAI_API_KEY="lab"
        ):
            path = self.root / ".env"
            path.write_text("OPENAI_API_KEY=other")
            with self.assertRaises(ValueError):
                r.client()
            path.write_text("ANDRES_API_KEY=personal\nOPENAI_API_KEY=other")
            self.assertEqual(r.client().key, "personal")
            path.write_text("ANDRES_API_KEY=personal\nANDRES_API_KEY=duplicate")
            with self.assertRaises(ValueError):
                r.client()

    @unittest.skipUnless((r.SOURCE / "manifest.json").is_file(), "private workload unavailable")
    def test_authority(self):
        """Check every authorized line and reject a changed parent digest."""
        records, entries = r.workload()
        self.assertEqual(len(records), 2185)
        self.assertEqual(sum(x["pairs"] for x in entries), 7229)
        with patch.object(r, "PARENT", "0" * 64), self.assertRaises(ValueError):
            r.workload()
