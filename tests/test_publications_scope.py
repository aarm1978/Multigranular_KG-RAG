"""Offline regression tests for scope-only binding and incremental precedence."""
from copy import deepcopy
import unittest

from src.evaluation import publications_scope as scope
from src.evaluation import publications_scope_order50 as graph


class ScopeTests(unittest.TestCase):
    def setUp(self):
        """Use an arbitrary request and a source-local candidate."""
        self.q = dict(
            sourceArtifactID="A",
            eligibleOperationalTargetIDs=["role"],
            deterministicEndpoints=[dict(nodeID="p", className="Paper", artifactID="A")],
        )
        self.edge = dict(
            candidateID="r",
            operationalRelationID="role",
            relationName="usesTool",
            relationScope="inter_source",
            source=dict(referenceType="deterministic_node", referenceID="p", artifactID="A"),
            target=dict(referenceType="candidate_node", referenceID="n", artifactID=None),
        )
        self.node = dict(candidateID="n", className="Tool", artifactScope="source_artifact")
        self.f = dict(
            stage="V8",
            code="RELATION_SCOPE_MISMATCH",
            severity="error",
            jsonPointer="/candidateEdges/0/relationScope",
            expected="intra_source",
            observed="inter_source",
        )
        self.result = dict(
            recordType="candidate_edge", recordID="r", candidateValidationStatus="rejected", findings=[self.f]
        )
        self.status = dict(
            recordType="candidate_node", findings=[], recordID="n", candidateValidationStatus="validated"
        )
        self.env = dict(candidateEdges=[self.edge], candidateNodes=[self.node])
        self.a = dict(
            parserResult=dict(
                parseStatus="parsed", parsedEnvelope=self.env, parsedDocument=deepcopy(self.env)
            ),
            validation=dict(recordResults=[self.status, self.result], globalFindings=[]),
        )

    def test_local(self):
        """Owner binding is independent of the relation name and preserves the input."""
        before = deepcopy(self.a)
        (edit,) = scope.changes(self.a, self.q)
        self.assertEqual((edit["authored"], edit["derived"]), ("inter_source", "intra_source"))
        self.assertEqual(self.a, before)

    def test_cross(self):
        """Two different authorized owners establish cross-source scope."""
        self.q["deterministicEndpoints"].append(dict(nodeID="z", className="Tool", artifactID="B"))
        self.edge.update(
            target=dict(referenceType="deterministic_node", referenceID="z", artifactID="B"),
            relationScope="intra_source",
        )
        self.a["parserResult"]["parsedDocument"] = deepcopy(self.env)
        self.f.update(expected="inter_source", observed="intra_source")
        (edit,) = scope.changes(self.a, self.q)
        self.assertEqual(
            (edit["sourceOwner"], edit["targetOwner"], edit["derived"]), ("A", "B", "inter_source")
        )

    def test_v7_and_other_findings(self):
        """A shared error code does not make a V7 finding eligible."""
        for findings in (
            [dict(self.f, stage="V7")],
            [dict(self.f, jsonPointer="/candidateEdges/0/source/artifactID")],
            [self.f, dict(self.f, code="INVALID_RANGE")],
            [dict(self.f, expected="inter_source")],
        ):
            self.result["findings"] = findings
            self.assertFalse(scope.changes(self.a, self.q))

    def test_identity_failures(self):
        """Fail closed on absence, ambiguity, unauthorized targets and owner conflicts."""
        for overrides in (
            dict(deterministicEndpoints=[]),
            dict(deterministicEndpoints=self.q["deterministicEndpoints"] * 2),
            dict(eligibleOperationalTargetIDs=[]),
        ):
            self.assertFalse(scope.changes(self.a, dict(self.q, **overrides)))
        self.edge["source"]["artifactID"] = "B"
        self.assertFalse(scope.changes(self.a, self.q))

    def test_candidate_failures(self):
        """Do not infer owner from provisional external candidates or inactive records."""
        for st in ("needs_review", "rejected", "superseded"):
            self.status["candidateValidationStatus"] = st
            self.assertFalse(scope.changes(self.a, self.q))
        self.status["candidateValidationStatus"] = "validated"
        self.env["candidateNodes"].append(self.node)
        self.assertFalse(scope.changes(self.a, self.q))
        self.env["candidateNodes"].pop()
        self.node["artifactScope"] = "external_artifact"
        self.assertFalse(scope.changes(self.a, self.q))

    def test_precedence(self):
        """Suppress only on exact directed pairs and retain unrelated generic edges."""

        def edge(i, t, r):
            """Build a directed edge."""
            return dict(
                id=i, source="p", target=t, relation=r, inventoryId="D-26" if r == "mentions" else "other"
            )

        old = [
            edge("a", "d", "usesDataset"),
            edge("step13:derived:b", "x", "mentions"),
            edge("step13:derived:c", "y", "mentions"),
        ]
        new = [
            edge("w", "d", "mentionsDataset"),
            edge("s", "x", "usesModel"),
            edge("u", "other", "mentionsDataset"),
        ]
        result = graph.dispositions(
            old, new, {"p"}, {"mentionsDataset": "usesDataset"}, {"usesModel", "mentionsDataset"}
        )
        self.assertEqual(result, ({"w": ["a"]}, {"step13:derived:b": ["s"]}))

    def test_collateral_change(self):
        """An unrelated attribute or edge change aborts reconciliation."""
        prior = dict(
            nodes=[dict(id="p", **{"class": "Paper"}), dict(id="d", **{"class": "DatasetResource"})],
            edges=[dict(id="e", source="p", target="d", relation="usesDataset")],
        )
        for kind, key, value in (
            ("nodes", "attributes", {"label": "changed"}),
            ("edges", "relation", "mentions"),
        ):
            after = deepcopy(prior)
            after[kind][0][key] = value
            with self.assertRaisesRegex(ValueError, "CHANGE"):
                graph.compare(prior, after, {}, set())


@unittest.skipUnless((graph.DEST / "manifest.json").is_file(), "Private R2.1 authorities unavailable")
class PublishedTests(unittest.TestCase):
    """Check the published amendment without loading the full graph."""

    def test_provenance(self):
        """Every published change must reconcile to a new active or separately suppressed occurrence."""
        graph.old.check(scope.DEST / "manifest.json", graph.PUBLICATIONS)
        delta = scope.read(graph.DEST / "scope-delta.json")
        ids = set()
        for row in scope.rows_for(scope.DEST):
            if row["population"] != "scope_normalized":
                continue
            product = scope.amended(scope.DEST, row)
            selection = product["attemptSelection"]
            (attempt,) = selection["attempts"]
            parser = attempt["parserResult"]
            original = {x["candidateID"]: x for x in parser["parsedDocument"]["candidateEdges"]}
            accepted = {x["candidateID"]: x for x in product["acceptedSemanticProjection"]["acceptedEdges"]}
            for edit in selection["changes"]:
                cid = edit["candidateID"]
                self.assertEqual(original[cid]["relationScope"], edit["authored"])
                self.assertEqual(accepted[cid]["candidate"]["relationScope"], edit["derived"])
                self.assertNotEqual(edit["authored"], edit["derived"])
                ids.add(accepted[cid]["edgeID"])
        suppressed = {x["assertion"]["id"] for x in delta["suppressed"]}
        self.assertTrue(ids)
        self.assertFalse(suppressed.intersection(delta["added"]))
        self.assertEqual(ids, suppressed.union(delta["added"]))
        self.assertEqual(set(delta["retiredDerivations"]), set(delta["replacedBy"]))
        for item in delta["suppressed"]:
            self.assertTrue(item["blockedBy"])
            self.assertEqual(item["native"]["nativeRecord"]["relationName"], item["assertion"]["relation"])
            self.assertTrue(item["native"]["nativeRecord"]["evidenceOccurrences"])
