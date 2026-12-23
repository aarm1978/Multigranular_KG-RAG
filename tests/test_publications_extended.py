"""Source-local authority checks only. Never dispatch or construct graphs."""
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch
from tempfile import TemporaryDirectory

from src.evaluation import publications_extended as ext


def request(rid, unit="pub:10:sec:0001:unit:0001", suffix="pass-1", status="valid"):
    """Make a compact synthetic coverage record."""
    return dict(
        requestID=rid, paperID="10", sourceUnitID=unit, passIdentity=unit + "/" + suffix, status=status
    )


class Coverage(TestCase):
    """Protect the distinction between requests, units and owners."""

    def test_duplicate_id_and_duplicate_pass(self):
        """Neither a new delivery nor a renamed request is another semantic pass."""
        for other in (request("one", suffix="pass-2"), request("two")):
            with self.assertRaisesRegex(ValueError, "DUPLICATE_REQUEST_OR_PASS"):
                ext.summarize([request("one"), other])

    def test_terminal_and_partially_valid(self):
        """A partially valid response covers a pass. A terminal exception does not."""
        s = ext.summarize(
            [
                request("a", status="partially_valid"),
                request("b", suffix="pass-2", status="terminal_review"),
                request("c", unit="pub:10:sec:0002:unit:0001", status="terminal_review"),
            ]
        )
        self.assertEqual(s["processable"], 1)
        self.assertEqual(
            s["coverageDenominators"]["sourceUnitID"], dict(uniqueTotal=2, partial=1, uncovered=1)
        )
        self.assertEqual(s["coverage"]["paperID"]["10"]["exceptionRequestIDs"], ["b", "c"])

    def test_owner_drift(self):
        """Reject mismatched pass owners even for a unique ID."""
        with self.assertRaisesRegex(ValueError, "OWNER_UNIT_PASS"):
            ext.summarize([request("a", unit="pub:15:sec:0001:unit:0001")])

    def test_competing_receipt(self):
        """A newly discovered synchronous receipt requires explicit reconciliation."""
        with TemporaryDirectory() as directory, patch.object(ext, "OUT", Path(directory)):
            state = ext.OUT / "retry/live" / ext.retry.RID
            ext.save(state / "response.json", {})
            with patch.object(ext, "THIRD", ext.OUT / "third"):
                ext.save(ext.THIRD / "manifest.json", {})
                ext.save(ext.OUT / "retry/manifest.json", {})
                with patch.object(
                    ext.recovery,
                    "sealed",
                    return_value=dict(
                        requestID=ext.retry.RID,
                        originalOutcomeSha256=ext.retry.FIRST,
                        bodySha256=ext.retry.SECOND,
                        submissionNumber=3,
                        priorManifestSha256=ext.file_hash(ext.OUT / "retry/manifest.json"),
                    ),
                ), patch.object(ext, "THIRD_MANIFEST", ext.file_hash(ext.THIRD / "manifest.json")):
                    with self.assertRaisesRegex(ValueError, "TIMEOUT_STATE_DRIFT"):
                        ext.exceptional(None)


@skipUnless((ext.THIRD / "manifest.json").exists(), "requires private recovery evidence")
class ExceptionSelection(TestCase):
    """Use immutable local evidence and the unchanged semantic pipeline."""

    def test_actual_selection(self):
        """Verify the three distinct histories and projected attempt identity."""
        with patch("socket.socket.connect", side_effect=AssertionError("network")):
            native = ext.exceptional(ext.recovery.plan.authorities())
        result = native["productionResult"]
        selection = result["attemptSelection"]
        first, second, third = selection["attempts"]
        self.assertEqual([x["attemptNumber"] for x in selection["attempts"]], [1, 2, 3])
        self.assertEqual(
            first["providerFailure"]["providerResponse"]["incomplete_details"]["reason"], "max_output_tokens"
        )
        self.assertFalse(second["usageKnown"])
        self.assertNotIn("providerResponse", second)
        self.assertEqual(second["status"], "local_timeout_no_receipt_remote_outcome_unknown")
        self.assertEqual(selection["selectedAttemptNumber"], 3)
        self.assertEqual(third["validation"]["envelopeStatus"], "valid")
        self.assertEqual(sum(v["valid"] for v in third["validation"]["evidenceResults"]), 35)
        projection = result["acceptedSemanticProjection"]
        self.assertEqual(projection["selectedProviderAttempt"]["attemptNumber"], 3)
        self.assertEqual(result["unresolvedIdentitySidecar"]["selectedAttemptNumber"], 3)
        self.assertEqual((len(projection["acceptedNodes"]), len(projection["acceptedEdges"])), (122, 118))
        self.assertFalse(native["retryEligible"])

    def test_response_drift(self):
        """Reject a provider row whose checksummed evidence has changed."""
        with patch.object(ext, "THIRD_FILE", "0" * 64):
            job = ext.read(ext.THIRD / "manifest.json")["jobs"][0]
            with self.assertRaisesRegex(ValueError, "BATCH_BYTES"):
                list(ext.batch_rows(ext.THIRD, job))
