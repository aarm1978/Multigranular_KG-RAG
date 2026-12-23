"""Focused offline regressions for the graph-only extension."""
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.evaluation import publications_order55 as stage


class Units(stage.dup.Sources):
    """Keep native coordinate checks while supplying a minimal document."""

    def __init__(self):
        self.text = "Use X. Use X."

    def publication_unit(self, unit, text_hash):
        """Two unit aliases can point to the same original span."""
        return (
            dict(
                startOffsetInDocument=7 if unit == "later" else 0,
                canonicalArtifactID="paper",
                sourceFile="doc",
                rawFileSha256="raw",
                canonicalTextSha256="canonical",
            ),
            self.text,
        )


def native(key, unit="earlier", offset=0):
    """Construct one source-bound literal, varying request and evidence aliases."""
    text = "Use X."
    evidence = dict(
        evidenceSpanID=key,
        evidenceText=text,
        evidenceHash=stage.dup.digest(text),
        valid=True,
        sourceUnitID=unit,
        sourceUnitTextHash="revision",
        sourceArtifactID="paper",
        canonicalPaperID="paper",
        startOffsetInUnit=0,
        endOffsetInUnit=len(text),
        startOffsetInDocument=offset,
        endOffsetInDocument=offset + len(text),
    )
    n = dict(
        candidate=dict(candidateID=key, label="X", evidenceSpanIDs=[key]), evidenceOccurrences=[evidence]
    )
    return dict(
        kind="nodes",
        graphID=key,
        nativeRecord=n,
        nativeRecordSha256=stage.prep.token(n),
        provenance=dict(family="publications"),
    )


class Order55Tests(unittest.TestCase):
    def census(self, records, declarations):
        """Apply the unchanged historical fingerprint and census."""
        nodes = [
            {"id": r["graphID"], "class": "Tool", "inventoryId": "A-DOM02", "attributes": {"label": "X"}}
            for r in records
        ]
        with TemporaryDirectory() as d:
            p = Path(d) / "native.jsonl"
            stage.emit(p, records)
            return stage.dup.census(
                dict(nodes=nodes, edges=[]), p, defaultdict(set), Units(), dict(node_targets=[]), declarations
            )

    def test_mixed_representative_change(self):
        """Document offsets collapse aliases and distinguish a repeated literal elsewhere."""
        records = [native("z"), native("b"), native("a", "alias"), native("c", "later", 7)]
        reps, blocks, refs, _ = self.census(records, dict.fromkeys("zbac", ["same"]))
        self.assertEqual(list(blocks.values()), [["a", "b", "z"]])
        self.assertEqual(reps, dict(a="a", b="a", z="a", c="c"))
        self.assertEqual(refs["a"], [3])
        (link,) = stage.lineage(dict(b="b", z="b"), reps)
        self.assertTrue(link["representativeChanged"] and link["membershipChanged"])
        self.assertEqual(link["addedMembers"], ["a"])
        self.assertEqual(link["newRepresentatives"], ["a"])

    def test_stable_representative_and_split(self):
        """Separate membership changes from changes in retained IDs."""
        (link,) = stage.lineage({"a": "a"}, {"a": "a", "z": "a"})
        self.assertFalse(link["representativeChanged"])
        self.assertTrue(link["membershipChanged"])
        (split,) = stage.lineage({"a": "a", "z": "a"}, {"a": "a", "z": "z"})
        self.assertEqual(split["newRepresentatives"], ["a", "z"])

    def test_document_coordinate_drift(self):
        """An identical literal at an inconsistent unit offset fails closed."""
        with self.assertRaisesRegex(ValueError, "PUBLICATION_SPAN_DRIFT"):
            self.census([native("x", "earlier", 7)], {})

    def test_declarations(self):
        """Identifiers, versions and declaration completeness remain material."""
        r = dict(
            labels=["X"],
            versions={},
            granularity="unit",
            declaredExistingNodeIDs=[],
            identifierDeclarations=[],
        )
        first = stage.declaration(r)
        second = stage.declaration(dict(r, versions={"version": "2"}))
        self.assertFalse(self.census([native("a"), native("b")], dict(a=first, b=second))[1])
        del r["declaredExistingNodeIDs"]
        with self.assertRaises(KeyError):
            stage.declaration(r)

    def test_assertion_provenance(self):
        """Retain all witnesses and the surviving stronger assertion after redirection."""

        def edge(k, target, role):
            """Construct a paper relation."""
            return dict(id=k, source="p", target=target, relation=role, inventoryId="role")

        edges = [edge("x", "t", "usesModel"), edge("y", "u", "usesModel"), edge("z", "u", "mentionsModel")]
        nodes = {k: {"class": "Paper" if k == "p" else "MLModel"} for k in "ptu"}
        sig = stage.dup.Signatures.__new__(stage.dup.Signatures)
        with patch.object(sig, "valid", return_value=True):
            kept, ledger, _ = stage.dup.project_edges(
                edges,
                dict(p="p", t="t", u="t"),
                nodes,
                sig,
                dict(stronger_role_relations=["usesModel"], specialized_subproperties=[]),
                dict(
                    global_rules=dict(
                        use_mention_reference_precedence=dict(usesModel="supersedes mentionsModel")
                    )
                ),
            )
        self.assertEqual(kept, [edges[0]])
        records = {r["original"]: r for r in ledger}
        self.assertEqual(records["y"]["retainedEdge"], "x")
        self.assertTrue(records["y"]["redirected"])
        self.assertEqual(records["z"]["suppressedBy"], [("p", "usesModel", "t")])
        with self.assertRaisesRegex(ValueError, "ASSERTION_LEDGER_GAP"):
            stage.reconcile_edges(Path("."), ledger, {})
        # Frozen mappings serialize native suppression triples as arrays.
        with TemporaryDirectory() as d, patch.object(stage, "HIST", Path(d)), patch.object(
            stage, "SOURCE", Path(d)
        ):
            root = Path(d)
            (root / "graph").mkdir()
            stage.emit(root / "graph/assertion-mapping.jsonl", ledger)
            stage.base.save(root / "scope-delta.json", dict(replacedBy={}, added=[], suppressed=[]))
            refs = {r["original"]: dict(nativeLine=i) for i, r in enumerate(ledger, 1)}
            summary = stage.reconcile_edges(root, ledger, refs)
            self.assertEqual(summary["historicalChanged"], 0)
            saved = list(stage.rows(root / "assertion-mapping.jsonl"))
            self.assertEqual([r["provenance"] for r in saved], list(refs.values()))


@unittest.skipUnless((stage.DEST / "manifest.json").exists(), "requires private extended Order 55")
class PublishedGraphTests(unittest.TestCase):
    """Independently join the serialized node, block and assertion ledgers to both graphs."""

    def test_graph_and_provenance(self):
        """Verify the original-to-retained crosswalk, exact triples and every source locator."""
        root = stage.DEST / "graph"
        source = stage.read(stage.SOURCE / "snapshot.json")
        target = stage.read(root / "snapshot.json")
        reps = {r["original"]: r["representative"] for r in stage.rows(root / "node-mapping.jsonl")}
        self.assertEqual(len(reps), len(source["nodes"]))
        self.assertEqual(target["nodes"], [n for n in source["nodes"] if reps[n["id"]] == n["id"]])
        originals = defaultdict(list)
        for k, v in reps.items():
            originals[v].append(k)
        for b in stage.rows(root / "duplicate-blocks.jsonl"):
            ids = originals.pop(b["representative"])
            self.assertEqual(sorted(ids), b["originals"])
            self.assertEqual(min(ids), b["representative"])
        self.assertTrue(all(len(v) == 1 for v in originals.values()))
        del originals
        output = {e["id"]: (e["source"], e["relation"], e["target"]) for e in target["edges"]}
        triples = set(output.values())
        self.assertEqual(len(output), len(triples))
        edges = {e["id"]: e for e in source["edges"]}
        del source, target
        native = {
            i: r["graphID"]
            for i, r in enumerate(stage.rows(stage.SOURCE / stage.base.NATIVE), 1)
            if r["kind"] == "edges"
        }
        derived = {i: r["edgeID"] for i, r in enumerate(stage.rows(stage.SOURCE / stage.base.DERIVED), 1)}
        retained = set()
        for r in stage.rows(root / "assertion-mapping.jsonl"):
            k = r["original"]
            edge = edges.pop(k)
            triple = (reps[edge["source"]], edge["relation"], reps[edge["target"]])
            self.assertEqual(triple, tuple(r["projected"]))
            ref = r["provenance"]
            if "nativeLine" in ref:
                self.assertEqual(native.pop(ref["nativeLine"]), k)
            elif "derivationLine" in ref:
                self.assertEqual(derived.pop(ref["derivationLine"]), k)
            else:
                self.assertEqual(ref["original"], k)
                self.assertTrue(Path(ref["component"]).is_file())
            if r["disposition"] == "precedence_suppressed":
                self.assertNotIn(triple, triples)
                self.assertTrue(r["suppressedBy"] and all(tuple(b) in triples for b in r["suppressedBy"]))
            else:
                self.assertEqual(output[r["retainedEdge"]], triple)
                if r["disposition"] == "retained":
                    retained.add(k)
        self.assertFalse(edges or native or derived)
        self.assertEqual(retained, output.keys())

    def test_historical_delta(self):
        """Every historical representative and assertion change has a traceable successor."""
        root = stage.DEST / "graph"
        previous = {
            r["original"]: r["representative"] for r in stage.rows(stage.HIST / "graph/node-mapping.jsonl")
        }
        current = {r["original"]: r["representative"] for r in stage.rows(root / "node-mapping.jsonl")}
        links = {r["oldRepresentative"]: r for r in stage.rows(root / "historical-representatives.jsonl")}
        self.assertEqual(set(previous.values()), links.keys())
        for k, v in previous.items():
            self.assertIn(current[k], links[v]["newRepresentatives"])
        del previous, current, links
        changes = {r["original"]: r for r in stage.rows(root / "historical-assertion-changes.jsonl")}
        scope = stage.read(root / "scope-dispositions.json")
        for k, r in changes.items():
            self.assertNotEqual(r["before"], r["after"])
            if r["after"] is None:
                self.assertIn(k, scope["replacements"])
        self.assertTrue(all(r["disposition"] == "retained" for r in scope["active"]))
        self.assertTrue(
            all(r["disposition"] == "retained" for s in scope["suppressedAtOrder50"] for r in s["blockedBy"])
        )
