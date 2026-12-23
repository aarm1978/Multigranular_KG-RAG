"""Offline tests of the extended Order 50 input boundary."""
import io
import json
import unittest

from src.evaluation import publications_order50 as order


class Order50Tests(unittest.TestCase):
    def setUp(self):
        """Model two independent owners and an accepted empty projection."""
        papers = [
            dict(
                id=k,
                curationStatus="curated",
                internalLineage=dict(localPaperId=k),
                attributes=dict(canonicalArtifactId=k),
                evidence=dict(sourceArtifact=k),
                inventoryId="test",
                **{"class": "Paper"}
            )
            for k in ("87", "87-corrigendum")
        ]
        self.snapshot = order.base.Snapshot(dict(nodes=papers, edges=[]), order.Provenance(io.BytesIO()))
        self.ledger = io.BytesIO()
        self.row = dict(
            paperID="87-corrigendum",
            population="recovery",
            requestID="r",
            passIdentity="a",
            recordSha256="rec",
            projectionSha256="p",
            sidecarSha256="s",
            status="partially_valid",
            nodes=0,
            edges=0,
            unresolved=1,
            path="outcome",
            selectedAttemptNumber=1,
        )
        self.p = dict(
            requestID="r",
            sourceArtifactID="87-corrigendum",
            acceptanceStatus="production_accepted",
            acceptedNodes=[],
            acceptedEdges=[],
            acceptedSemanticProjectionHash="p",
        )
        self.item = (self.row, self.p, dict(records=[{}], unresolvedIdentitySidecarHash="s"))

    def consume(self, *items):
        """Pass a synthetic stream through the native adapter."""
        return order.consume(self.snapshot, {"r": self.row}, items, self.ledger)

    def test_empty_corrigendum(self):
        """Zero yield and unresolved records count without creating graph objects."""
        counts = self.consume(self.item)
        self.assertEqual(counts["recovery"]["unresolved"], 1)
        self.assertEqual(json.loads(self.ledger.getvalue())["ownerGraphID"], "87-corrigendum")
        self.assertEqual(len(self.snapshot.finish()["nodes"]), 2)

    def test_owner(self):
        """A parent paper cannot stand in for its correction."""
        self.p["sourceArtifactID"] = "87"
        with self.assertRaisesRegex(ValueError, "OWNER_DRIFT"):
            self.consume(self.item)

    def test_missing_and_repeat(self):
        """Even an empty result may be consumed only once."""
        with self.assertRaisesRegex(ValueError, "MISSING_SELECTION"):
            self.consume()
        with self.assertRaisesRegex(ValueError, "UNEXPECTED_SELECTION"):
            self.consume(self.item, self.item)

    def test_terminal_and_duplicate(self):
        """Exclude terminal results and reject duplicate logical passes."""
        terminal = dict(requestID="t", status="terminal_review", passIdentity="b")
        self.assertEqual(order.index([self.row, terminal]), ({"r": self.row}, [terminal]))
        for duplicate in (dict(self.row, requestID="x"), dict(self.row, passIdentity="x")):
            with self.assertRaisesRegex(ValueError, "DUPLICATE_REQUEST"):
                order.index([self.row, duplicate])

    def test_binding(self):
        """Reject mismatched sidecar provenance."""
        self.item[2]["unresolvedIdentitySidecarHash"] = "other"
        with self.assertRaisesRegex(ValueError, "SELECTION_DRIFT"):
            self.consume(self.item)

    def test_historical_subsequence(self):
        """Interleaved additions must leave the historical hash reproducible."""
        stream = io.BytesIO()
        writer = order.Provenance(stream)
        writer.write("a")
        writer.historical = False
        writer.write("b")
        writer.historical = True
        writer.write("c")
        self.assertEqual(writer.original.hexdigest(), order.digest(b"ac"))
        self.assertEqual(stream.getvalue(), b"abc")
