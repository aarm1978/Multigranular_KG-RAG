"""R4.11 directed reconciliation and offline Batch regression checks."""
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from src.evaluation import publications_relation_batch as run

f = run.source


class RelationTests(unittest.TestCase):
    """Test projection and review boundaries independently of the private corpus."""

    def test_whole_witness_sides(self):
        """Never use an unknown endpoint or choose among split witnesses."""
        owners = dict(a="A", b="A", c="C")
        self.assertEqual(f.project([["c"], ["b", "a"]], owners), ("C", "A"))
        self.assertIsNone(f.project([["a", "c"], ["b"]], owners))
        with self.assertRaisesRegex(ValueError, "UNKNOWN_OCCURRENCE"):
            f.project([["a"], ["prior_hash"]], owners)

    def test_precedence(self):
        """Prior decisions and exact repeats cannot be promoted to fresh questions."""
        for status in ("removed", "held_review", "held_incident"):
            self.assertEqual(f.disposition({}, ("a", "b"), dict(status=status), [], [], set()), status)
        self.assertEqual(f.disposition({}, ("a", "a"), None, [], [], set()), "self_projection")
        self.assertEqual(f.disposition({}, ("a", "b"), None, [], [], {"b"}), "held_endpoint")
        self.assertEqual(f.disposition({}, ("a", "b"), None, [1], [], set()), "prior_pair_review")
        for n, expected in [(0, "prior_reading"), (1, "eligible")]:
            prior = [dict(status="abstain", additionalQuotes=n)]
            self.assertEqual(f.disposition({}, ("a", "b"), None, [], prior, set()), expected)

    def test_evidence_and_direction(self):
        """Native replay requires case-local evidence on both sides and directional signatures."""
        binding = dict(
            cases=dict(
                P1=dict(
                    internal=False,
                    sides=[["a"], ["b"]],
                    evidence=["O1Q1", "O2Q1"],
                    options=dict(forward=["D-27"], reverse=[]),
                )
            ),
            evidence=dict(O1Q1=dict(occurrenceID="a"), O2Q1=dict(occurrenceID="b")),
        )
        item = dict(
            case="P1",
            outcome="relation",
            explanation="release",
            signature="D-27",
            direction="forward",
            evidence=["O1Q1: release", "O2Q1"],
        )
        for change, reason in [
            ({}, None),
            ({"direction": "reverse"}, "INVALID_DIRECTION_OR_SIGNATURE"),
            ({"evidence": ["O1Q1"]}, "MISSING_ENDPOINT_SUPPORT"),
        ]:
            result = f.residual.validate(dict(items=[dict(item, **change)]), binding)
            self.assertEqual(result["items"][0]["reasons"], [reason] if reason else [])
            self.assertEqual(result["items"][0]["originalModelItem"], dict(item, **change))


@unittest.skipUnless(f.DEST.exists(), "requires ignored offline authority")
class PrivateTests(unittest.TestCase):
    """Check real cases and synthetic provider receipts in isolation."""

    def test_population(self):
        """Verify projections independently against R4.10, holds and support counts."""
        old = list(f.rows(f.DEST / "historical.jsonl"))
        incidences = {x["line"]: x["simulated"] for x in f.rows(f.identity.DEST / "typed-incidence.jsonl")}
        self.assertEqual({x["line"]: x["projected"] for x in old if x["changed"]}, incidences)
        self.assertEqual(len(set(tuple(x["projected"]) for x in old)), 221)
        self.assertTrue(
            all(x["projected"][0] != x["projected"][2] and not x["humanEvaluationTransferred"] for x in old)
        )
        log = list(f.rows(f.DEST / "claims.jsonl"))
        self.assertEqual(Counter(x["source"] for x in log), {"R4.5": 30, "R4.6": 5, "R4.6.1": 1, "R4.7": 23})
        cases = list(f.rows(f.DEST / "cases.jsonl"))
        keys = {tuple(x["key"]) for x in cases}
        self.assertEqual(len(keys), len(cases))
        expected = {tuple(sorted(v[::2])) for v in incidences.values()}
        expected.update(tuple(sorted(x["endpoints"])) for x in log if x["status"] == "eligible")
        self.assertEqual(keys, expected)
        self.assertEqual(len(keys), 36)
        self.assertFalse(any(a == b for a, b in keys))
        self.assertEqual([x["exactLine"] for x in log if x["status"] == "removed"], [103, 103])
        self.assertEqual(sum(x["status"] == "redundant_support" for x in log), 18)
        self.assertTrue(all(x["status"] == "eligible" for x in log if x["source"] == "R4.6"))
        self.assertEqual([x["status"] for x in log if x["source"] == "R4.6.1"], ["hold_split"])

    def test_mock_lifecycle(self):
        """Seal the exact bytes, submit once to a mock and replay synthetic valid abstentions."""
        plan = run.workload()
        n = len(plan.requests)
        api = Mock()
        api.listing.return_value = []
        api.upload.side_effect = lambda path: dict(id="file", filename=path.name, bytes=path.stat().st_size)
        api.create.side_effect = lambda fid, metadata: dict(
            id="batch",
            metadata=metadata,
            input_file_id=fid,
            endpoint="/v1/responses",
            status="in_progress",
            request_counts=dict(total=n, completed=0, failed=0),
        )
        with TemporaryDirectory() as tmp, patch.object(run, "DEST", Path(tmp)), patch.object(
            run, "workload", return_value=plan
        ), patch.object(run.batch, "client", return_value=api), patch(
            "socket.socket.connect", side_effect=AssertionError("offline")
        ):
            run.run("prepare")
            run.run("submit")
            run.run("submit")
            api.create.assert_called_once()
            ack = run.batch.acknowledgment(Path(tmp), run.replay.digest(plan.raw))
            api.retrieve.return_value = dict(
                ack,
                status="completed",
                output_file_id="output",
                request_counts=dict(total=n, completed=n, failed=0),
            )
            output = []
            for uid, binding in plan.bindings.items():
                items = [
                    dict(
                        case=k,
                        outcome="abstain",
                        direction=None,
                        signature=None,
                        explanation="Insufficient evidence",
                        evidence=[],
                    )
                    for k in binding["cases"]
                ]
                value = dict(type="output_text", text=json.dumps(dict(items=items)))
                body = dict(
                    status="completed",
                    id="resp" + uid,
                    usage=dict(total_tokens=15),
                    output=[dict(type="message", content=[value])],
                )
                output.append(dict(custom_id=uid, response=dict(status_code=200, body=body)))
            api.content.return_value = b"".join(f.w.live.encode(x) + b"\n" for x in reversed(output))
            result = run.run("collect")
            self.assertEqual(result, run.run("verify"))
            self.assertEqual(result["itemOutcomes"], {"abstain": 36})
            self.assertEqual(result["unresolvedCases"], 0)
            self.assertEqual(result["usage"]["total_tokens"], 15 * n)
