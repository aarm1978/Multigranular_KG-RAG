"""Small offline contracts for the final assembled trajectory consumer."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from src.assembly import INDEX, VERSION
from src.assembly.documentary import BASE, PARENT
from src.evaluation import step16_order70 as order
from src.evaluation.step16_order70 import dedup, metrics, prod, sha


def write(path: Path, value) -> Path:
    """Create one synthetic authority or graph file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    (dedup.emit if path.suffix == ".jsonl" else prod.save)(path, value)
    return path


def manifest(root: Path, inputs: dict, **metadata) -> str:
    """Pin a miniature package with the production file layout."""
    outputs = {str(p.relative_to(root)): sha(p) for p in root.rglob("*") if p.is_file()}
    return sha(write(root / "manifest.json", dict(inputHashes=inputs, outputHashes=outputs, **metadata)))


def node(key: str, cls: str = "Tool") -> dict:
    """Create a representative or canonical."""
    return {"id": key, "class": cls}


def edge(key: str, source: str, target: str, relation: str = "consolidatesTo") -> dict:
    """Create a directed graph record."""
    return dict(id=key, source=source, target=target, relation=relation)


def identities() -> tuple[dict, dict, list]:
    """Two same-class groups, a held pair and independent representatives."""
    nodes = [node(k) for k in "abcdef"] + [
        node("w", "Workflow"),
        node("p", "Paper"),
        dict(node("f1", "File"), inventoryId="A-C02"),
    ]
    nodes.extend(
        node(cls, cls)
        for cls in (
            "Algorithm",
            "AgentBasedModel",
            "ConceptualModel",
            "MLModel",
            "ProcessBasedModel",
            "StatisticalModel",
        )
    )
    groups = [
        dict(group="one", members=["a", "b"], disposition="materialized", canonical="G"),
        dict(group="two", members=["c", "d"], disposition="materialized", canonical="H"),
        dict(group="hold", members=["e", "f"], disposition="held"),
    ]
    aligned = dict(
        nodes=nodes + [node("G"), node("H")], edges=[edge(k, k, group) for k, group in zip("abcd", "GGHH")]
    )
    return dict(nodes=nodes, edges=[]), aligned, groups


class Order70(TestCase):
    """Use actual metric, manifest and read-only Assembly interfaces."""

    def test_membership_drift(self):
        """Totals alone cannot detect substitutions and duplicate sources."""
        before, aligned, groups = identities()
        for change in ("swap", "held", "duplicate", "canonical", "class", "baseline", "missing", "extra"):
            with self.subTest(change=change), self.assertRaises(ValueError):
                graph = deepcopy(aligned)
                edges = graph["edges"]
                if change == "swap":
                    edges[0]["target"], edges[2]["target"] = "H", "G"
                elif change == "held":
                    edges[0]["source"] = "e"
                elif change == "duplicate":
                    edges[0]["source"] = "b"
                elif change == "canonical":
                    graph["nodes"][-1]["id"] = "I"
                    edges[2]["target"] = edges[3]["target"] = "I"
                elif change == "class":
                    graph["nodes"][-1]["class"] = "Workflow"
                elif change == "baseline":
                    graph["nodes"][4]["id"] = "substitute"
                elif change == "missing":
                    edges.pop()
                else:
                    edges.append(edge("new", "f", "G"))
                order.verify_identities(graph, order.classes(before), groups, set())

    def fixture(self) -> None:
        """Prepare miniature historical inputs and a hash-pinned navigation package."""
        root = Path(self.enterContext(TemporaryDirectory()))
        history = root / "metrics"
        production, source, v2, nav = (root / k for k in ("prod", "source", "v2", "nav"))
        before, aligned, groups = identities()
        src = write(source / "graph/snapshot.json", before)
        old = write(production / "snapshot.json", aligned)
        write(production / "groups.jsonl", groups)
        baseline = prod.measure(before, src, 55)
        saved = []
        early = {}
        for n in (10, 20, 30, 40, 50):
            row = dict(baseline, label=f"order{n}", displayName=f"Saved {n}", trajectoryOrder=n)
            early[n] = sha(metrics.write_snapshot_record(row, history / "snapshots"))
            saved.append(row)
        saved.extend([baseline, prod.measure(aligned, old, 60)])
        # Keep the synthetic physical Order 60 ratios to catch copying by the consumer.
        for record in saved[-2:]:
            metrics.write_snapshot_record(record, production)
            metrics.write_snapshot_record(record, history / "snapshots")
        suffix = (
            "\n## Order-50 frozen-scope interpretation\nFrozen note\n"
            "## Orders 55 and 60\nHistorical interpretation\n"
            "## Consolidation within the embedding-discovery classes\n| Eight classes combined | 13 | 11 |\n"
        )
        (history / "trajectory.md").write_text(metrics.render_trajectory_markdown(saved) + suffix)
        checkpoint = manifest(production, {str(source / "manifest.json"): manifest(source, {})})
        v2pin = manifest(v2, {str(production / "manifest.json"): checkpoint})
        span = node("s", "EvidenceSpan")
        span["attributes"] = dict(evidenceText="text", sourceArtifact="excluded")
        link = edge("link", "p", "a", "mentions")
        bridges = [edge("ev" + k, k, "s", "hasEvidence") for k in ("p", "a", "f1")]
        self.graph = dict(nodes=aligned["nodes"] + [span], edges=aligned["edges"] + [link, *bridges])
        write(nav / "snapshot.json", self.graph)
        write(
            nav / "edge-delta.jsonl", [dict(link, edgeID="link", disposition=d) for d in ("added", "reused")]
        )
        write(nav / "provenance-delta.jsonl", [dict(records=[span, e, bridges[0]]) for e in bridges[1:]])
        write(
            nav / "summary.json",
            dict(
                complete=True,
                unresolved=0,
                authorityOnly=86,
                inheritedSemanticHolds=[dict(reason="NO_PUBLICATION_LINK_DOI_OR_CITATION")],
            ),
        )
        (nav / INDEX).touch()
        (nav / "bindings.jsonl").touch()
        digest = manifest(
            nav,
            {str(v2 / "manifest.json"): v2pin, str(BASE / "manifest.json"): PARENT},
            version=VERSION,
            derivative="study2-source-navigation/1",
            complete=True,
        )
        self.enterContext(patch.object(prod, "ROOT", production))
        self.enterContext(patch.object(dedup, "ROOT", source))
        self.enterContext(
            patch.multiple(
                order,
                OUTPUT=root / "out",
                RESULTS=history,
                CHECKPOINT=checkpoint,
                NAVIGATION=replace(order.NAVIGATION, path=nav, manifest=digest),
                V2=replace(order.V2, path=v2, manifest=v2pin),
                EARLY=early,
                ADDITIONS=(1, 1, 3),
            )
        )

    def test_preview(self):
        """Compare physical and logical views, history, provenance and output boundary."""
        self.fixture()
        original = {p: sha(p) for p in order.RESULTS.rglob("*") if p.is_file()}
        with patch.object(order, "Assembly", wraps=order.Assembly) as reader, patch.object(
            metrics, "build_results_record", wraps=metrics.build_results_record
        ) as measure:
            order.run()
            reader.assert_called_once_with(order.NAVIGATION.path)
            self.assertEqual(measure.call_count, 1)
        record = prod.load(order.OUTPUT / "step16_final_assembled.json")
        self.assertEqual((record["label"], record["trajectoryOrder"]), ("step16_final_assembled", 70))
        self.assertIn("unmapped Order 55", record["methodology"]["consolidationRatioDefinition"])
        for name, n, edges in [("full", 15, 8), ("fileInventoryExcluded", 14, 7)]:
            variant = record["variants"][name]
            self.assertEqual(variant["counts"], dict(nodes=n + 3, edges=edges))
            cr = variant["metrics"]["consolidation"]
            self.assertEqual(cr["stage"], "after_assembly")
            self.assertEqual(cr["global"], metrics.make_ratio_record(n - 2, n))
            self.assertEqual(cr["perEntityType"]["Tool"], metrics.make_ratio_record(4, 6))
            self.assertEqual(cr["eightClassesCombined"]["ratio"], 0.846154)
            self.assertEqual(cr["eightClassesCombined"]["totalEntityMentions"], 13)
            span = cr["perEntityType"]["EvidenceSpan"]
            self.assertIsNone(span["ratio"])
            self.assertIn("Order 55", span["notApplicableReason"])
            physical = variant["metrics"]["byEntityType"]["EvidenceSpan"]
            self.assertEqual(physical["informationDensity"]["totalInformativeAttributes"], 1)
            self.assertEqual(physical["informationDensity"]["totalIncidentEdgeOccurrences"], edges - 5)
            self.assertEqual(physical["relationalRichness"]["totalPerNodeDistinctRelationTypes"], 1)
        summary = prod.load(order.OUTPUT / "summary.json")
        delta = summary["assemblyAdditions"]
        self.assertEqual(delta["provenanceOnly"], dict(EvidenceSpan=1, hasEvidence=3))
        self.assertEqual(
            (delta["edges"], delta["sourceLinkEdges"], delta["authorityOnlyBindings"]), (4, 1, 86)
        )
        self.assertEqual(delta["inheritedSemanticHolds"][0]["reason"], "NO_PUBLICATION_LINK_DOI_OR_CITATION")
        self.assertEqual(
            summary["inputHashes"][str(prod.ROOT / "groups.jsonl")], sha(prod.ROOT / "groups.jsonl")
        )
        self.assertIn("src/evaluation/step16_order70.py", summary["implementation"]["hashes"])
        text = (order.OUTPUT / "trajectory.md").read_text()
        self.assertEqual(text.count("Final assembled KG"), 3)
        for n in order.EARLY:
            self.assertEqual(text.count(f"Saved {n}"), 3)
        for part in ("Frozen note", "Historical interpretation", "| Eight classes combined | 13 | 11 |"):
            self.assertIn(part, text)
        self.assertEqual(original, {p: sha(p) for p in order.RESULTS.rglob("*") if p.is_file()})
        with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS"):
            order.run()

    def test_pin_drift(self):
        """Reject wrong manifest, authority, saved record and delta hashes before publishing."""
        self.fixture()
        for path in (
            order.NAVIGATION.path / "manifest.json",
            order.V2.path / "manifest.json",
            prod.ROOT / "manifest.json",
            dedup.ROOT / "manifest.json",
            prod.ROOT / "groups.jsonl",
            dedup.ROOT / "graph/snapshot.json",
            order.RESULTS / "snapshots/order50.json",
            order.RESULTS / "snapshots/step14_exact_deduplicated.json",
            order.RESULTS / "snapshots/step14_materialized.json",
            order.NAVIGATION.path / "edge-delta.jsonl",
        ):
            with self.subTest(path=path):
                original = path.read_bytes()
                path.write_bytes(original + b" ")
                with self.assertRaisesRegex(ValueError, "DRIFT"):
                    order.run()
                self.assertFalse(order.OUTPUT.exists())
                path.write_bytes(original)

    def test_delta_substitution(self):
        """Equal edge counts cannot hide a substituted addition."""
        self.fixture()
        self.graph["edges"][-1]["id"] = "unknown"
        with self.assertRaisesRegex(ValueError, "EDGE_DRIFT"):
            order.additions(self.graph, set("abcd"), order.NAVIGATION.path)
