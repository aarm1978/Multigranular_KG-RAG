"""Offline R4.4.1 dispatch, interruption and native contextual validation."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from src.evaluation import publications_contextual_batch as r
from test_step14_alignment_workflow import fixture


class ContextualBatchTests(unittest.TestCase):
    """Exercise real recovery state transitions with a synthetic provider."""

    def setUp(self):
        """Prepare two distinct contextual units with one identical provider body."""
        block = patch("socket.socket.connect", side_effect=AssertionError("network disabled"))
        block.start()
        self.addCleanup(block.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        body, value = fixture()
        body, aliases = r.workflow.clean_body(body)
        self.value = r.workflow.resolve_output(value, {v: k for k, v in aliases.items()})
        self.requests = {u: dict(custom_id=u, method="POST", url="/v1/responses", body=body) for u in "AB"}
        self.aliases = {u: {a: u + v for a, v in aliases.items()} for u in "AB"}
        raw = b"".join(r.workflow.live.encode(x) + b"\n" for x in self.requests.values())
        self.digest = r.recovery.sha(raw)
        r.recovery.save(self.root / (self.digest + ".jsonl"), raw)
        self.api = Mock()
        self.api.listing.return_value = []
        self.api.upload.side_effect = lambda path: dict(
            id="file", filename=path.name, bytes=path.stat().st_size
        )
        self.api.create.side_effect = lambda fid, metadata: dict(
            id="batch",
            metadata=metadata,
            input_file_id=fid,
            endpoint="/v1/responses",
            status="in_progress",
            request_counts=dict(total=2, completed=0, failed=0),
        )

    def row(self, uid, value=None):
        """Return a provider envelope with native usage."""
        body = dict(
            id="resp" + uid,
            status="completed",
            usage=dict(input_tokens=10, output_tokens=5, total_tokens=15),
            output=[
                dict(
                    type="message",
                    content=[
                        dict(type="output_text", text=json.dumps(self.value if value is None else value))
                    ],
                )
            ],
        )
        return dict(custom_id=uid, response=dict(status_code=200, body=body))

    def finish(self, *rows):
        """Mock a terminal provider file and collect it."""
        ack = r.submit(self.root, self.digest, self.api)
        self.api.retrieve.return_value = dict(
            ack,
            status="completed",
            output_file_id="output",
            request_counts=dict(total=2, completed=2, failed=0),
        )
        self.api.content.return_value = b"".join(r.workflow.live.encode(row) + b"\n" for row in rows)
        return r.collect(self.root, self.digest, self.requests, self.aliases, self.api)

    def test_independent_resolution_and_replay(self):
        """Keep both bindings, even when identical bodies arrive out of order."""
        ack = r.submit(self.root, self.digest, self.api)
        self.assertEqual(r.progress(ack, 2)["pending"], 2)
        result = self.finish(self.row("B"), self.row("A"))
        self.api.create.assert_called_once()
        self.api.upload.assert_called_once()
        self.assertEqual(result["usage"]["total_tokens"], 30)
        self.assertEqual(result["validation"], {"validated_hypotheses_only": 2})
        self.assertEqual(r.collect(self.root, self.digest, self.requests, self.aliases), result)
        for uid, bindings in self.aliases.items():
            path = self.root / "results/execution" / f"{uid}.resolved-hypotheses.json"
            self.assertEqual(r.read(path), r.workflow.resolve_output(self.value, bindings))
        path.write_text("{}")
        with self.assertRaisesRegex(ValueError, "RESULT_DRIFT"):
            r.collect(self.root, self.digest, self.requests, self.aliases)

    def test_invalid_and_missing(self):
        """Provider completion is independent of evidence validation and missing rows."""
        self.value["typedRelations"][0]["evidenceIDs"] = ["foreign"]
        report = self.finish(self.row("A"))
        self.assertEqual(report["validation"], {"invalid_or_incomplete": 1, "missing": 1})
        self.assertEqual(report["usage"]["input_tokens"], 10)
        self.assertTrue((self.root / "results/execution/A.validation.json").exists())

    def test_duplicate_custom_id(self):
        """Never overwrite a first row."""
        with self.assertRaisesRegex(ValueError, "DUPLICATE_CUSTOM_ID"):
            self.finish(self.row("A"), self.row("A"))

    def test_interrupted_posts(self):
        """Neither ambiguous POST can be repeated."""
        for operation in ("upload", "create"):
            root = self.root / operation
            name = self.digest + ".jsonl"
            r.recovery.save(root / name, (self.root / name).read_bytes())
            api = Mock()
            api.listing.return_value = []
            api.upload.side_effect = self.api.upload.side_effect
            method = getattr(api, operation)
            method.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                r.submit(root, self.digest, api)
            with self.assertRaisesRegex(ValueError, "UNCERTAIN"):
                r.submit(root, self.digest, api)
            method.assert_called_once()

    def test_file_only_credentials(self):
        """Ignore ambient keys and unrelated repository credentials."""
        with patch.object(r, "ROOT", self.root), patch.dict(
            os.environ, ANDRES_API_KEY="ambient"
        ), patch.object(r.recovery, "BatchAPI") as client:
            path = self.root / ".env"
            path.write_text("OPENAI_API_KEY=other\n")
            with self.assertRaises(ValueError):
                r.client()
            path.write_text("ANDRES_API_KEY=personal\n")
            r.client()
            client.assert_called_once_with("personal")

    def test_capacity_and_duplicate_guard(self):
        """Refuse insufficient local headroom and previously recorded remote jobs."""
        with patch.dict(r.recovery.LIMITS, operational=100), self.assertRaisesRegex(
            ValueError, "LOCAL_CAPACITY"
        ):
            r.capacity(101, 2, 50)
        self.api.listing.return_value = [dict(status="completed", metadata=dict(recovery=self.digest))]
        with self.assertRaisesRegex(ValueError, "REMOTE_DUPLICATE"):
            r.submit(self.root, self.digest, self.api)
        self.api.upload.assert_not_called()

    @unittest.skipUnless((r.source.DEST / "manifest.json").exists(), "private R4.4 authority absent")
    def test_prepared_file(self):
        """Verify the actual pinned bytes through a single mock upload."""
        requests, aliases, raw, _ = r.workload()
        self.assertEqual(len(requests), 204)
        self.assertEqual(len({r.source.token(x["body"]) for x in requests.values()}), 201)
        for i, j in [(24, 27), (30, 31), (32, 33)]:
            a, b = (f"R44-W{x:05}" for x in (i, j))
            self.assertEqual(requests[a]["body"], requests[b]["body"])
            self.assertNotEqual(aliases[a], aliases[b])
        r.recovery.save(self.root / (r.INPUT + ".jsonl"), raw)
        r.submit(self.root, r.INPUT, self.api)
        self.api.create.assert_called_once()
        self.assertEqual(self.api.upload.call_args.args[0].read_bytes(), raw)

    def test_resume_collection(self):
        """Reuse a sealed output after interruption downloading the separate error file."""
        ack = r.submit(self.root, self.digest, self.api)
        self.api.retrieve.return_value = dict(ack, request_counts=dict(total=2, completed=1, failed=0))
        r.snapshot(self.root, self.digest, self.api)
        self.assertEqual(r.progress(r.snapshot(self.root, self.digest), 2)["pending"], 1)
        self.api.retrieve.return_value = dict(
            ack,
            status="completed",
            output_file_id="out",
            error_file_id="err",
            request_counts=dict(total=2, completed=1, failed=1),
        )
        self.api.content.side_effect = [
            r.workflow.live.encode(self.row("A")),
            TimeoutError(),
            r.workflow.live.encode(dict(custom_id="B", error=dict(code="failed"))),
        ]
        with self.assertRaises(TimeoutError):
            r.collect(self.root, self.digest, self.requests, self.aliases, self.api)
        summary = r.collect(self.root, self.digest, self.requests, self.aliases, self.api)
        self.assertEqual(summary["validation"], {"validated_hypotheses_only": 1, "provider_error": 1})
        self.assertEqual([c.args[0] for c in self.api.content.call_args_list], ["out", "err", "err"])
        self.assertEqual(summary, r.collect(self.root, self.digest, self.requests, self.aliases))
