"""Offline final-attempt tests with authentic input and synthetic response fixtures only."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from src.extraction.llm.publications import publications_recovery as run
from src.extraction.llm.publications import recovery_retry as retry


class DispatchGuardTest(TestCase):
    """Reject any other body and prevent retry submission through Batch."""

    def test_transport(self):
        """Fail before connection or upload even if called outside the CLI."""
        with patch.object(retry, "HTTPSConnection") as connection:
            with self.assertRaisesRegex(ValueError, "UNAUTHORIZED_PROVIDER_BODY"):
                retry.post("fixture", b"{}")
            connection.assert_not_called()
        api = Mock()
        with self.assertRaisesRegex(ValueError, "RETRY_LIVE_ONLY"):
            run.submit(api, Path("retry"), "fixture")
        api.upload.assert_not_called()


@skipUnless((run.OUT / "extract/result.json").exists(), "private recovery result required")
class FinalAttemptTest(TestCase):
    """Run the exact recovery workflow under temporary storage with no external calls."""

    @classmethod
    def setUpClass(cls):
        """Verify the private parent once without modifying its contents."""
        cls.a = run.plan.authorities()
        cls.original = run.read(run.OUT / "extract/requests" / (retry.RID + ".json"))
        cls.p = run.retry_bundle(run.OUT / "retry")

    def setUp(self):
        """Capture all transport calls and redirect only retry writes."""
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(run, "OUT", root))
        self.enterContext(patch.object(run, "retry_bundle", return_value=self.p))
        self.connection = self.enterContext(patch.object(retry, "HTTPSConnection"))
        self.response = self.connection.return_value.getresponse.return_value
        self.response.status = 200
        self.folder = root / "retry"
        run.save(root / "source.json", {"fixture": True})
        self.m = run.prepare_retry(self.folder)
        document = {name: [] for name in self.p["schema"]["required"]}
        self.body = dict(
            id="synthetic",
            created_at=1700000000,
            model=run.MODEL,
            status="completed",
            max_output_tokens=128000,
            service_tier="default",
            usage=dict(input_tokens=1000, output_tokens=100, total_tokens=1100),
            output=[
                dict(
                    type="message",
                    content=[dict(type="output_text", text=run.canonical_json(document).decode())],
                )
            ],
        )
        self.response.read.return_value = run.canonical_json(self.body)

    def dispatch(self):
        """Submit to the HTTPS double only."""
        run.retry_live(self.folder, self.m, self.a, "fixture")

    def result(self):
        """Read the normal downstream outcome and digest."""
        result = run.sealed(self.folder / "result.json")
        return run.outcome(self.folder, retry.RID, result["outcomes"][retry.RID])

    def test_only_budget_changes(self):
        """Reject model, input, reasoning, schema, target or second budget changes."""
        self.assertEqual(self.p["body"], dict(self.original["body"], max_output_tokens=128000))
        for key in ("schema", "providerInput", "request"):
            self.assertEqual(self.p[key], self.original[key])
        for key in ("input", "model", "reasoning", "text", "max_output_tokens", "store"):
            with self.subTest(key=key):
                bad = deepcopy(self.p)
                bad["body"][key] = None
                with self.assertRaisesRegex(ValueError, "UNAUTHORIZED_PROVIDER_BODY"):
                    retry.process(self.a, bad, self.body)
        bad = deepcopy(self.p)
        bad["request"]["eligibleOperationalTargetIDs"] = []
        with self.assertRaisesRegex(ValueError, "RETRY_BUNDLE_DRIFT"):
            retry.process(self.a, bad, self.body)
        self.connection.assert_not_called()

    def test_success_and_resumption(self):
        """Exercise native parsing, metadata binding, projection and general policy isolation."""
        self.dispatch()
        self.dispatch()
        self.connection.assert_called_once_with("api.openai.com", timeout=1800)
        client = self.connection.return_value
        client.request.assert_called_once()
        self.assertEqual(client.request.call_args.args[2], run.canonical_json(self.p["body"]))
        outcome = self.result()
        self.assertTrue(outcome["processable"])
        self.assertFalse(outcome["retryEligible"])
        result = outcome["productionResult"]
        first, second = result["attemptSelection"]["attempts"]
        self.assertEqual(first, self.p["first"])
        self.assertEqual([first["maxOutputTokens"], second["maxOutputTokens"]], [32768, 128000])
        self.assertEqual(result["attemptSelection"]["selectedAttemptNumber"], 2)
        self.assertIn("acceptedSemanticProjection", result)
        delivery = outcome["delivery"]
        self.assertEqual(delivery["providerMetadata"]["requestSettings"]["maxOutputTokens"], 128000)
        self.assertEqual(delivery["pricing"], run.base.PRICING)
        policy = run.base.acceptance
        with self.assertRaises(policy.ProductionAcceptanceError):
            policy.run_attempt_controller(lambda n: (first, second)[n - 1])

    def test_exhausted(self):
        """A second truncated response is terminal, including on resume."""
        self.body.update(status="incomplete", incomplete_details={"reason": "max_output_tokens"}, output=[])
        self.response.read.return_value = run.canonical_json(self.body)
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "FINAL_ATTEMPT_HELD"):
                self.dispatch()
        self.connection.assert_called_once()
        outcome = self.result()
        self.assertFalse(outcome["retryEligible"])
        self.assertEqual(
            outcome["productionResult"]["attemptSelection"]["selectionDisposition"],
            "retry_exhausted_processing_failure",
        )

    def test_uncertain(self):
        """Intent without a receipt never permits another POST."""
        self.connection.return_value.getresponse.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.dispatch()
        with self.assertRaisesRegex(ValueError, "UNCERTAIN_RETRY_RECONCILE"):
            self.dispatch()
        self.connection.assert_called_once()

    def test_batch_collision(self):
        """Legacy Batch evidence blocks synchronous dispatch."""
        run.save(self.folder / "legacy-shard" / "create-intent.json", {})
        with self.assertRaisesRegex(ValueError, "RETRY_BATCH_STATE"):
            self.dispatch()
        self.connection.assert_not_called()
