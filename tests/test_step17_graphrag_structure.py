"""Focused Step 17.3 mapping, integrity and aggregate contracts without private inputs."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.evaluation import step17_graphrag_structure as study


def entity(uid, title, **fields):
    """Make a synthetic entity with conspicuous excluded values."""
    return dict(
        id=uid,
        title=title,
        type="Classification",
        human_readable_id=40,
        degree=99,
        frequency=12,
        text_unit_ids=["unit"],
        **fields
    )


def edge(uid, source, target):
    """Leave native relationship descriptions untyped."""
    return dict(id=uid, source=source, target=target, description="free text", weight=7, combined_degree=8)


class MappingTests(unittest.TestCase):
    def test_exclusions_and_missing(self):
        """Count only populated titles and descriptions, retaining all isolated nodes."""
        nodes = [
            entity("1", "A", description="  "),
            entity("2", " B ", description=None),
            entity("3", "  ", description=[]),
            entity("4", "D", extra="ignored"),
        ]
        row = study.measure(nodes, [])
        self.assertEqual(row["totalInformativeAttributes"], 3)
        self.assertEqual(row["informationDensity"], 0.75)
        self.assertEqual(row["integrity"]["isolatedNodes"], 4)

    def test_populated_values(self):
        """Reuse the accepted handling of false, zero and populated containers."""
        nodes = [
            entity(str(i), str(i), description=value)
            for i, value in enumerate([False, 0, ["a", "b"], {}, None])
        ]
        self.assertEqual(study.measure(nodes, [])["totalInformativeAttributes"], 8)

    def test_instances(self):
        """Retain parallel and reciprocal rows and count a loop only once."""
        nodes = [entity("x", "B"), entity("y", "A"), entity("z", "C")]
        edges = [edge("1", "A", "B"), edge("2", "B", "A"), edge("3", "A", "B"), edge("4", "B", "B")]
        row = study.measure(nodes, edges)
        self.assertEqual(row["integrity"], dict(isolatedNodes=1, selfLoops=1, reciprocalEndpointPairs=1))
        self.assertEqual(row["totalIncidentEdgeOccurrences"], 7)
        self.assertEqual(row["edges"], 4)
        self.assertEqual(row["informationDensity"], 3.333333)
        self.assertIsNone(row["relationalRichness"])
        self.assertEqual(row["relationalRichnessReason"], "no_discrete_native_relationship_types")
        self.assertEqual(row, study.measure(reversed(nodes), reversed(edges)))

    def test_round_after_sum(self):
        """Avoid adding two rounded component means."""
        nodes = [entity("x", "A", description="text"), entity("y", "B"), entity("z", "C")]
        row = study.measure(nodes, [edge("1", "B", "B")])
        self.assertEqual(row["averageInformativeAttributesPerNode"], 1.333333)
        self.assertEqual(row["averageIncidentEdgesPerNode"], 0.333333)
        self.assertEqual(row["informationDensity"], 1.666667)

    def test_invalid_identity(self):
        """Do not let a duplicate or empty key silently overwrite an entity or relationship."""
        for bad in [entity("x", "B"), entity("y", "A"), entity(None, "C"), entity(" ", "D")]:
            with self.assertRaises(ValueError):
                study.measure([entity("x", "A"), bad], [])
        with self.assertRaises(ValueError):
            study.measure([entity("x", "A")], [edge("1", "A", "A")] * 2)

    def test_exact_endpoint(self):
        """Neither IDs nor trimmed or case-folded titles can substitute for exact titles."""
        for bad in ("x", "a", "A ", None, ""):
            for a, b in ((bad, "A"), ("A", bad)):
                with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "endpoint"):
                    study.measure([entity("x", "A")], [edge("1", a, b)])


class EvidenceTests(unittest.TestCase):
    def test_drift(self):
        """Reject modified files and state before opening Parquet."""
        with TemporaryDirectory() as folder:
            root = Path(folder) / "checkpoint"
            root.mkdir()
            (root / "test").write_bytes(b"bound")
            state = root.parent / "state.sqlite"
            state.write_bytes(b"state")
            manifest = dict(
                workflow="finalize_graph",
                files={"test": study.metrics.sha256_file(root / "test")},
                state_sha256=study.metrics.sha256_file(state),
            )
            (root / "manifest.json").write_text(json.dumps(manifest))
            with patch.object(study, "MANIFEST_SHA", study.metrics.sha256_file(root / "manifest.json")):
                state.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "state"):
                    study.authenticate(root)
                (root / "test").write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "checkpoint"):
                    study.authenticate(root)

    def test_repeated_units(self):
        """Keep identical text-unit IDs in distinct documents and reject a changed parent link."""
        docs = [dict(id=d, parent_id=None, family="test") for d in ("d1", "d2")]
        occurrences = [
            dict(
                document=d["id"],
                parent=d["id"],
                occurrence=d["id"] + ":0",
                position=i,
                family="test",
                unit_id="u",
                tokens=4,
            )
            for i, d in enumerate(docs)
        ]
        units = [dict(id="u", document_id=d["id"], n_tokens=4) for d in docs]
        tables = {"text_units": units, "documents": [dict(id=d["id"], text_unit_ids=["u"]) for d in docs]}
        result = dict(
            coverage=dict(documents=2, parents=2, occurrences=2, distinct_ids=1),
            status="ok",
            completed_units=2,
            unresolved=0,
            ambiguous_unresolved=0,
        )
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "manifest.jsonl").write_text("\n".join(map(json.dumps, docs)))
            (root / "occurrences.json").write_text(json.dumps(occurrences))
            (root / "population.json").write_text(
                json.dumps(dict(documents=2, families={"test": {"population": {"parents": 2}}}))
            )
            with patch.object(study, "BASE", root), patch.object(study, "FAMILIES", ["test"]), patch.object(
                study, "rows", side_effect=lambda root, name, cols: tables[name]
            ):
                scope, ids = study.coverage(root, result)
                self.assertEqual((scope["occurrences"], ids), (2, {"u"}))
                units[0]["document_id"] = "d2"
                with self.assertRaisesRegex(ValueError, "unit binding"):
                    study.coverage(root, result)

    def test_publication(self):
        """Match the accepted full row, unavailable RR and both reproducible files."""
        raw = (study.OUT / "results.json").read_bytes()
        report = json.loads(raw)
        self.assertEqual(raw, study.encode(report))
        self.assertEqual(
            report["provenance"]["implementationSha256"], study.metrics.sha256_file(Path(study.__file__))
        )
        full = study.accepted.sources()[0][70]["views"]["full"]
        self.assertEqual(report["order70Full"], {k: full[k] for k in study.MEASURES})
        text = study.markdown(report)
        self.assertIn("N/A — no discrete native relationship types", text)
        self.assertEqual(text.encode(), (study.OUT / "README.md").read_bytes())
        report["graphRAG"]["relationalRichness"] = 0
        with self.assertRaisesRegex(ValueError, "RR scope"):
            study.markdown(report)
