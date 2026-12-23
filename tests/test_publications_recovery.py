"""Offline recovery fixtures. No real credentials, transport, or historical writes."""
import json
from threading import Barrier, Lock
from types import SimpleNamespace
from unittest.mock import Mock
from unittest import TestCase, skipUnless
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from src.extraction.llm.publications import publications_recovery as run
from src.extraction.llm.publications import recovery_plan as plan


class RecoveryTest(TestCase):
    """Only temporary storage and transport doubles are allowed."""

    def setUp(self):
        """Disallow transport and redirect all private recovery writes."""
        self.tmp_path = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(run.BatchAPI, "request", side_effect=AssertionError("network")))
        for m in (run, plan):
            self.enterContext(patch.object(m, "OUT", self.tmp_path))
        self.enterContext(
            patch.dict("os.environ", {"OPENAI_API_KEY": "ambient", "ANDRES_API_KEY": "ambient"})
        )

    def test_personal_only(self):
        """Ignore lab and process credentials even when the file is missing."""
        path = self.tmp_path / ".env"
        for s in [
            None,
            "OPENAI_API_KEY=lab",
            "ANDRES_API_KEY=",
            "ANDRES_API_KEY=${OPENAI_API_KEY}",
            "ANDRES_API_KEY=x\nANDRES_API_KEY=y",
        ]:
            if s is not None:
                path.write_text(s)
            with self.assertRaises(ValueError):
                run.personal_key(path)
        path.write_text("OPENAI_API_KEY=lab\nexport ANDRES_API_KEY='personal-test' # fixture")
        self.assertTrue(run.personal_key(path) == "personal-test")

    def test_population(self):
        """Reject overlap, absent owners, duplicate corpus records and lost exceptions."""
        keys = [str(i + 1000) for i in range(216)]
        old = {k: dict(requests=1, accepted=1, exceptionRequestIDs=[]) for k in keys}
        old[keys[0]] = dict(requests=10678, accepted=10671, exceptionRequestIDs=list(range(7)))
        new = set(plan.su.PILOT_ARTIFACT_IDS)
        owners = keys + sorted(new)
        plan.reconcile(owners, old, new)
        for records in [owners[:-1], owners[:-1] + owners[:1]]:
            with self.assertRaises(ValueError):
                plan.reconcile(records, old, new)
        with self.assertRaises(ValueError):
            plan.reconcile(owners, old, new | {keys[0]})
        old[keys[0]]["exceptionRequestIDs"].pop()
        with self.assertRaises(ValueError):
            plan.reconcile(owners, old, new)

    def test_ambiguous_post_and_repeated_submit(self):
        """Never resubmit an acknowledged or uncertain mutation."""
        api = Mock()
        api.upload.return_value = {"id": "file"}
        api.create.return_value = {
            "id": "batch",
            "input_file_id": "file",
            "metadata": {"recovery": "one", "stage": self.tmp_path.name},
        }
        run.submit(api, self.tmp_path, "one")
        run.submit(api, self.tmp_path, "one")
        self.assertTrue(api.upload.call_count == api.create.call_count == 1)
        api.create.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            run.submit(api, self.tmp_path, "two")
        with self.assertRaisesRegex(ValueError, "UNCERTAIN_BATCH"):
            run.submit(api, self.tmp_path, "two")
        self.assertTrue(api.create.call_count == 2)
        api.upload.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            run.submit(api, self.tmp_path, "three")
        with self.assertRaisesRegex(ValueError, "UNCERTAIN_UPLOAD"):
            run.submit(api, self.tmp_path, "three")
        self.assertTrue(api.upload.call_count == 3)

    def test_completed_without_receipt_stops(self):
        """A missing receipt after completion never authorizes a replacement."""
        api = Mock()
        run.save(self.tmp_path / "result.json", {})
        with self.assertRaisesRegex(ValueError, "MISSING_SUBMISSION_EVIDENCE"):
            run.submit(api, self.tmp_path, "digest")
        api.upload.assert_not_called()
        api.create.assert_not_called()

    def test_return_coverage(self):
        """A partial or duplicate return cannot advance to extraction."""
        api = Mock()
        job = dict(digest="one", items=[dict(custom_id="x"), dict(custom_id="y")])
        api.upload.return_value = {"id": "file"}
        api.create.return_value = dict(
            id="batch", input_file_id="file", metadata=dict(recovery="one", stage=self.tmp_path.name)
        )
        run.submit(api, self.tmp_path, "one")
        api.retrieve.return_value = dict(api.create.return_value, status="completed", output_file_id="output")
        api.content.return_value = b'{"custom_id":"x"}\n'
        with self.assertRaisesRegex(ValueError, "INCOMPLETE_BATCH"):
            run.download(api, self.tmp_path, job)
        with self.assertRaises(ValueError):
            run.decode(b'{"x":1,"x":2}')

    def fixture(self, count):
        """Provide sealed local inputs without private dependencies."""
        folder = self.tmp_path / "classify"
        items = []
        for i in range(count):
            rid = str(i)
            body = {"model": run.MODEL, "input": rid}
            binding = dict(requestID=rid, requestBodySha256=run.sha(run.canonical_json(body)))
            digest = run.save(folder / "requests" / (rid + ".json"), dict(body=body, binding=binding))
            items.append(dict(id=rid, digest=digest))
        m = dict(requests=count, inputByteAllowance=1000, jobs=[dict(digest="shard", items=items)])
        run.sealed(folder / "manifest.json", m)
        paired = Mock()
        paired.usage_cost.return_value = dict(estimatedUSD=0.05)
        self.enterContext(patch.object(run, "associate", side_effect=lambda *args: dict(records=[])))
        return folder, m, SimpleNamespace(paired=paired)

    def test_live_cli_credential_and_workers(self):
        """The CLI ignores ambient credentials and forwards only the personal file value."""
        folder, m, a = self.fixture(1)
        self.enterContext(patch.object(run, "ROOT", self.tmp_path))
        self.enterContext(patch("sys.argv", ["recovery", "classify", "live"]))
        self.enterContext(patch.object(plan, "authorities", return_value=a))
        self.enterContext(patch.object(plan, "inventory"))
        self.enterContext(patch.object(run, "manifest_for", return_value=m))
        dispatch = self.enterContext(patch.object(run, "live"))
        with self.assertRaisesRegex(ValueError, "ANDRES_API_KEY"):
            run.main()
        dispatch.assert_not_called()
        (self.tmp_path / ".env").write_text("OPENAI_API_KEY=lab\nANDRES_API_KEY=personal-test")
        run.main()
        self.assertEqual(dispatch.call_args.args[0].key, "personal-test")
        self.assertEqual(dispatch.call_args.args[-1], 4)

    def test_workers_and_resume(self):
        """Block the first wave until all four workers arrive, then extend partial state."""
        folder, m, a = self.fixture(8)
        barrier = Barrier(4, timeout=5)
        lock = Lock()
        calls = []
        api = Mock()

        def respond(method, path, data):
            """Interrupt a second wave without issuing any retry."""
            rid = int(json.loads(data)["input"])
            with lock:
                calls.append(rid)
            if rid < 4:
                barrier.wait()
            if rid == 4:
                raise TimeoutError()
            return b'{"service_tier":"default","usage":{}}'

        api.request.side_effect = respond
        with self.assertRaises(TimeoutError):
            run.live(api, folder, m, a)
        self.assertEqual(sorted(calls[:4]), list(range(4)))
        previous = list(calls)
        with self.assertRaisesRegex(ValueError, "UNCERTAIN_LIVE_REQUEST"):
            run.live(api, folder, m, a)
        self.assertEqual(previous, calls)
        self.assertFalse((folder / "result.json").exists())

    def test_resume_received_and_held(self):
        """Recover durable responses without reissuing, and stop on invalid tiers."""
        folder, m, a = self.fixture(2)
        api = Mock()
        api.request.return_value = b'{"service_tier":"default","usage":{}}'
        original = run.save

        def interrupt(path, value):
            """Simulate interruption between receipt and association."""
            if path.parent.name == "outcomes":
                raise InterruptedError()
            return original(path, value)

        with patch.object(run, "save", side_effect=interrupt), self.assertRaises(InterruptedError):
            run.live(api, folder, m, a, 1)
        api.request.return_value = b'{"service_tier":"batch","usage":{}}'
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "CLASSIFICATION_HOLD"):
                run.live(api, folder, m, a, 1)
        self.assertEqual(api.request.call_count, 2)
        self.assertEqual(run.status(folder)["jobs"], {"associated": 1, "held": 1})
        self.assertFalse((folder / "result.json").exists())

    @skipUnless(plan.HINTS.exists(), "private Step 13 preparation required")
    def test_private_offline_plan(self):
        """Reproduce a historical request and exercise a synthetic recovery through native retry."""
        a = plan.authorities()
        units = plan.inventory(a)
        self.assertTrue(len(units) == 358)
        self.assertTrue(sum(u["requestEligible"] for u in units if u["paperID"] == "87-corrigendum") == 5)
        old = plan.D / "publication-classifier-full-population/v0.1"
        entry = plan.read(old / "manifest.json")["requests"][0]
        source = (
            plan.D / "publication-source-unit-extension/v0.2/publication-prospective-source-units.v0.2.jsonl"
        )
        with source.open() as f:
            sample = []
            for line in f:
                u = json.loads(line)
                if u["paperID"] != "1":
                    break
                sample.append(u)
        self.assertTrue(
            plan.classifier_builder(a, sample)([u for u in sample if u["sourceUnitID"] in entry["unitIDs"]])
            == plan.read(old / entry["bodyPath"])
        )
        m = run.prepare("classify", a)
        self.assertTrue(m["requests"] == 72 and len(m["jobs"]) == 1)
        folder = self.tmp_path / "classify"
        job = m["jobs"][0]
        self.assertEqual(run.manifest_for(folder), m)
        shard = folder / (job["digest"] + ".jsonl")
        data = shard.read_bytes()
        shard.write_bytes(data + b" ")
        with self.assertRaisesRegex(ValueError, "SHARD_DRIFT"):
            run.manifest_for(folder)
        shard.write_bytes(data)
        with self.assertRaises(FileNotFoundError):
            run.prepare("extract", a)
        api = Mock()
        responses = {}
        with self.assertRaisesRegex(ValueError, "CLASSIFICATION_LIVE_ONLY"):
            run.submit(api, folder, job["digest"])
        state = folder / job["digest"]
        state.mkdir()
        with self.assertRaisesRegex(ValueError, "CLASSIFIER_BATCH_STATE"):
            run.live(api, folder, m, a)
        state.rmdir()
        api.request.assert_not_called()
        for item in job["items"]:
            p = run.load_item(folder, item)
            self.assertTrue(p["body"]["model"] == plan.MODEL)
            rows = []
            for s in p["binding"]["sources"]:
                proposed = s["paperID"] == "87-corrigendum"
                rows.append(
                    dict(
                        sourceUnitID=s["sourceUnitID"],
                        classificationStatus="proposed" if proposed else "abstain",
                        categoryIDs=["B-P01", "B-P07", "B-P05"] if proposed else [],
                        reason="synthetic offline test",
                        scopeTriage="substantive",
                    )
                )
            body = dict(
                status="completed",
                model=plan.MODEL,
                service_tier="default",
                usage=dict(
                    input_tokens=1000, output_tokens=100, input_tokens_details=dict(cache_write_tokens=0)
                ),
                id=item["id"],
                output=[
                    dict(
                        type="message",
                        content=[dict(type="output_text", text=json.dumps(dict(records=rows)))],
                    )
                ],
            )
            responses[run.canonical_json(p["body"])] = run.canonical_json(body)

        def respond(method, path, data):
            """Reject any alteration of the prepared bytes."""
            self.assertEqual((method, path), ("POST", "/responses"))
            return responses[data]

        api.request.side_effect = respond
        run.live(api, folder, m, a)
        run.live(api, folder, m, a)
        self.assertEqual(api.request.call_count, 72)
        self.assertAlmostEqual(run.status(folder)["usagePricedUSD"], 72 * 0.003)
        with self.assertRaisesRegex(ValueError, "CLASSIFICATION_LIVE_ONLY"):
            run.submit(api, folder, job["digest"])
        self.assertTrue(run.status(folder)["results"] == {"associated": 72})
        extraction = run.prepare("extract", a)
        self.assertGreater(extraction["requests"], 5)
        self.assertEqual(run.manifest_for(self.tmp_path / "extract"), extraction)
        p = run.load_item(self.tmp_path / "extract", extraction["jobs"][0]["items"][0])
        self.assertTrue(p["request"]["sourcePublicationID"] == "87-corrigendum")
        self.assertTrue(p["body"]["max_output_tokens"] == 32768)
        label, result = run.process(
            a, "extract", p, dict(response=None, error=dict(code="batch_expired")), "test"
        )
        self.assertEqual(label, "nonexecution")
        self.assertFalse(result["retryEligible"])
        p = run.load_item(self.tmp_path / "extract", extraction["jobs"][0]["items"][0])
        failed = dict(
            status="incomplete",
            model=plan.MODEL,
            service_tier="batch",
            created_at=1700000000,
            incomplete_details={"reason": "max_output_tokens"},
            usage=dict(input_tokens=100, output_tokens=32768),
        )
        label, result = run.process(
            a, "extract", p, dict(response=dict(status_code=200, body=failed)), "test"
        )
        self.assertEqual(label, "retryEligible")
        self.assertTrue(result["retryEligible"])
