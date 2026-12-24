"""Small offline tests of the R6 adapter boundaries."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from src.assembly import recovery_representation as rep
from src.evaluation import recovery_evaluation as ev, recovery_structure as st


class RecoveryContracts(TestCase):
    """Exercise only synthetic data and local, sealed aggregate reports."""

    def test_pooled_integer_counts(self):
        """Unmapped and outside-class representatives affect different denominators."""
        data = st.reductions(Counter(Tool=9, Workflow=1, Paper=10), Counter(Tool=6, Paper=2))
        self.assertEqual(data["pooledCR"], st.ratio(10, 6))
        self.assertEqual(data["globalCR"], st.ratio(20, 8))
        self.assertEqual(data["populationSharePercent"], 50)
        self.assertEqual(data["reductionSharePercent"], 75)
        with self.assertRaises(ValueError):
            st.reductions(Counter(Tool=2), Counter(Algorithm=1))

    def test_d16_all_routes(self):
        """Holds and unmapped observations retain one referent each."""
        base = dict(a="Tool", b="Tool", c="Tool", d="Tool", e="Tool", f="Tool")
        groups = [
            dict(
                members=["a", "b"],
                canonical="x",
                disposition="materialized",
                authority="automatic_prediction",
            ),
            dict(
                members=["c", "d"],
                canonical="y",
                disposition="materialized",
                authority="researcher_production",
            ),
            dict(members=["e"], disposition="held"),
        ]
        graph = dict(
            nodes=[{"id": i, "class": "Tool"} for i in [*base, "x", "y"]],
            edges=[dict(relation="consolidatesTo", source=i, target=c) for i, c in zip("abcd", "xxyy")],
        )
        saved, stats = st.logical.verify_identities(graph, base, groups, set())
        self.assertEqual((saved["Tool"], stats["unmappedRepresentatives"]), (2, 2))
        graph["edges"][0]["target"] = "y"
        with self.assertRaises(ValueError):
            st.logical.verify_identities(graph, base, groups, set())

    def test_publication_is_immutable(self):
        """Both build and verify refuse to replace drifted artifacts."""
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "value"
            st.publish(path, dict(a=1), False)
            st.publish(path, dict(a=1), True)
            for check in [False, True]:
                with self.assertRaises(ValueError):
                    st.publish(path, dict(a=2), check)

    def test_rdf_inputs(self):
        """The OWL authority stays pinned while the graph authority changes."""
        with patch.object(
            st, "parents", return_value={str(rep.TARGET.path / "manifest.json"): rep.TARGET.manifest}
        ):
            inputs = rep.rdf_inputs()
        self.assertNotIn(str(rep.prop.NAVIGATION.path / "manifest.json"), inputs)
        self.assertIn(rep.TARGET.manifest, inputs.values())
        self.assertEqual(inputs[str(rep.rdf.TBOX)], rep.rdf.PINS[str(rep.rdf.TBOX)])
        self.assertNotEqual(rep.RDF, rep.rdf.ROOT)

    def test_nonadditive_transition(self):
        """A surviving assertion ID can also change endpoints."""
        self.assertEqual(
            rep.difference(dict(retired=1, e=2, f=3), dict(added=1, e=4, f=3)),
            dict(retired=["retired"], added=["added"], changed=["e"]),
        )

    def test_no_connection_without_explicit_target(self):
        """No process default or credential file can authorize the historical DB."""
        with patch.object(rep.neo.GraphDatabase, "driver") as connect:
            for execute, name in [(False, rep.DATABASE), (True, rep.neo.DATABASE)]:
                with patch.dict(rep.os.environ, NEO4J_DB=name), self.assertRaises(ValueError):
                    rep.terminal(execute, True)
            connect.assert_not_called()

    def test_alias_and_foreign_record(self):
        """Both the actual database name and full preflight precede schema writes."""
        session = Mock()
        result = {}
        session.run.return_value.single.return_value = result
        with patch.object(rep.neo, "schema") as schema:
            result["name"] = rep.neo.DATABASE
            with self.assertRaises(ValueError):
                rep.transition(session, None, {}, True)
            session.execute_read.assert_not_called()
            result["name"] = rep.DATABASE
            session.execute_read.side_effect = rep.neo.ImportFailure("foreign")
            with self.assertRaises(rep.neo.ImportFailure):
                rep.transition(session, None, {}, True)
            schema.assert_not_called()
            session.execute_write.assert_not_called()

    def test_resume_and_verify(self):
        """Resume passes the exact staging stamp and existing IDs to both batch streams."""
        session = Mock()
        session.run.return_value.single.return_value = {"name": rep.DATABASE}
        existing = dict(nodes={"a"}, edges={"b"})
        session.execute_read.side_effect = [existing, {"ok": True}]
        with patch.object(rep.neo, "schema"), patch.object(rep, "expectations"), patch.object(
            rep.neo, "batches", return_value=[]
        ) as batches:
            self.assertEqual(rep.transition(session, None, {}, True), {"ok": True})
            self.assertEqual(
                [c.args[-2:] for c in batches.call_args_list], [(existing[k], rep.TARGET) for k in existing]
            )
            session.execute_read.assert_called_with(rep.neo.verify_target, None, {})

    def test_evidence_and_record_drift(self):
        """Separate moved provenance from changed literal evidence and reversed triples."""
        edge = dict(source="a", target="b")
        s = dict(route="deterministic", authority="old", record=dict(evidence={"text": "a"}))
        self.assertEqual(ev.status(edge, edge, [s], [dict(s, authority="new")]), "bindings")
        self.assertEqual(
            ev.status(edge, edge, [s], [dict(s, record=dict(evidence={"text": "b"}))]), "evidence"
        )
        self.assertEqual(ev.status(edge, dict(source="b", target="a"), [s], [s]), "record")

    def test_parallel_citations_and_memberships(self):
        """An unchanged pair count cannot mask new citations or changed membership evidence."""
        item = dict(case="1", logical=["p", "d"], assertions=["u"], citations=[])
        bundle = dict(pairs={"FR-04": [item]}, edges={"u": dict(identityAssertions=["m"])})
        search = SimpleNamespace(
            key=lambda i: "d" if i == "d0" else i,
            members={"d0": ("d", "m")},
            private={k: ([dict(key=["p", "d"])] if k == "FR-04" else []) for k in ev.doc.RELATIONS},
            edges={"m": {}},
            support=lambda *_: [],
        )
        graph = dict(
            edges=[dict(id="u", source="p", target="d0", relation="usesDataset", inventoryId="C-P20")]
        )

        def check(affected):
            """Compare all available assertions under one logical key."""
            return ev.documentary(bundle, search, graph, affected)["pairs"][0]["disposition"]

        self.assertEqual(check(set()), "unchanged")
        self.assertEqual(check({"m"}), "evidenceOrIdentity")
        graph["edges"].append(
            dict(id="r", relation="referencesDataset", inventoryId="C-P29", source="p", target="d0")
        )
        self.assertEqual(check(set()), "alternatives")

    def test_review_witness_key(self):
        """A new logical key does not inherit a prior classification."""
        w = dict(key=["a", "b"], assertions=["p"])
        delta = ev.witnesses([w], [dict(w, key=["a", "c"])], set())
        self.assertEqual(delta, dict(added=[("a", "c")], removed=[("a", "b")], changed=[]))
        self.assertEqual(ev.witnesses([w], [w], {"p"})["changed"], [("a", "b")])

    def test_competency_replay(self):
        """A changed witness stays in review and a branch count mismatch stops publication."""
        prior = dict(questions=[dict(id="E-01", examples={"chain": ["before"]}), dict(id="E-15")])
        offline = dict(inputs={}, competencyChecks={"E-01": {"chainPaths": 2}}, changedExamples={})
        rows = [
            dict(
                id="E-01",
                examples={"chain": ["after"]},
                execution="ok",
                counts={"chainPaths": 2},
                outcome="partial",
            ),
            dict(id="E-15", execution="excluded"),
        ]
        with (
            patch.object(ev, "historical", return_value=({}, prior, None, None)),
            patch.object(st, "load", return_value=offline),
            patch.object(rep, "target_counts", return_value={}),
            patch.object(ev.cq, "evaluate", return_value=rows),
            patch.object(st, "publish") as save,
            patch.object(st, "sha", return_value="proof"),
        ):
            self.assertEqual(ev.competency(None)["review"], ["E-01"])
            rows[0]["counts"]["chainPaths"] = 1
            with self.assertRaisesRegex(ValueError, "PATH_CROSSCHECK"):
                ev.competency(None)
            save.assert_called_once()
        self.assertEqual(ev.cq.DATABASE, rep.neo.DATABASE)

    def test_sealed_aggregate(self):
        """Reconcile the published ratios and counts independently from all class rows."""
        report = st.load(st.OUT / "structure.json")
        for view, summary in report["consolidation"].items():
            for key, classes in (("globalCR", summary["byClass"]), ("pooledCR", st.logical.EIGHT)):
                totals = summary[key]
                for field in ["baseline", "logical", "reduction"]:
                    self.assertEqual(totals[field], sum(summary["byClass"][k][field] for k in classes))
                self.assertEqual(totals["cr"], round(totals["logical"] / totals["baseline"], 6))
            for order in ("60", "70"):
                self.assertEqual(report["stages"][order][view]["globalCR"], summary["globalCR"])
        self.assertIsNone(report["comparison"]["frozenGraphRAG"]["relationalRichness"])
