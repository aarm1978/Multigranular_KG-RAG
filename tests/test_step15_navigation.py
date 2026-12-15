"""Tiny offline navigation fixtures. No historical graph build or service is needed."""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import zlib

import yaml

from src.assembly import Assembly, INDEX, VERSION
from src.assembly import navigation as nav
from src.assembly.documentary import BASE, PARENT, Documents
from src.evaluation.step14_extraction_duplicates import digest
from src.evaluation.step14_identity_preview import encoded, sha


def fragment(start=1, revision="r", owner="page"):
    """Represent the same quote at different verified source coordinates."""
    root = dict(
        original=owner, retained=owner, family="ciroh_hub", artifact="https://hub/" + owner, revision=revision
    )
    span = [["ciroh_hub", owner, root["artifact"], revision, revision], start, start + 4, digest("Text")]
    evidence = dict(
        sourceArtifactID=owner, evidenceText="Text", evidenceHash=span[-1], authorityTextSha256=revision
    )
    return root, span, evidence


def edge(key, source, target, relation):
    """Make one miniature directed record."""
    return dict(id=key, source=source, target=target, relation=relation)


class Navigation(TestCase):
    """Check exact provenance semantics separately from ordinary connectivity."""

    def test_span_identity(self):
        """Only the document, revision, coordinates and hash determine fragment identity."""
        node, a, b = nav.bridge("paper", "page", *fragment())
        self.assertEqual(node, nav.bridge("another", "page", *fragment())[0])
        self.assertEqual(node["attributes"]["sourceArtifact"], "https://hub/page")
        self.assertEqual([a["source"], b["source"]], ["paper", "page"])
        self.assertTrue(all(e["target"] == node["id"] and e["inventoryId"] == "PROV-R1" for e in (a, b)))
        for item in (fragment(2), fragment(revision="r2"), fragment(owner="other")):
            self.assertNotEqual(node["id"], nav.bridge("paper", item[0]["retained"], *item)[0]["id"])

    def test_false_binding(self):
        """Equal text never repairs owner, revision or quote drift."""
        root, span, e = fragment()
        for args in [
            (dict(root, revision="old"), span, e),
            (root, span, dict(e, sourceArtifactID="other")),
            (root, span, dict(e, evidenceText="Fake")),
            (root, span, dict(e, authorityTextSha256="x")),
        ]:
            with self.assertRaises(ValueError):
                nav.bridge("paper", "page", *args)
        with self.assertRaisesRegex(ValueError, "BRIDGE_OWNER_DRIFT"):
            nav.bridge("paper", "other", root, span, e)

    def test_walk(self):
        """Reject unrelated semantic walks, unrelated roots and mixed-owner structural hops."""
        edges = {
            e["id"]: e
            for e in [
                edge("a", "page", "procedure", "hasProcedure"),
                edge("b", "procedure", "step", "hasStep"),
                edge("c", "step", "tool", "usesTool"),
                edge("d", "other", "tool", "mentions"),
                edge("e", "procedure", "x", "hasStep"),
            ]
        }
        paths = nav.forest(
            edges,
            {"page": {}, "other": {}},
            [
                (*t, False)
                for t in [
                    ("page", "a", 1),
                    ("page", "b", 2),
                    ("page", "c", 3),
                    ("other", "d", 4),
                    ("other", "e", 5),
                ]
            ],
        )
        self.assertNotIn(("tool", "page"), paths)
        self.assertNotIn(("x", "page"), paths)
        self.assertEqual(paths["step", "page"], [["b", 2], ["a", 1]])
        nav.walk("step", "page", paths["step", "page"], edges)
        with self.assertRaisesRegex(ValueError, "WRONG_WITNESS"):
            nav.walk("step", "other", paths["step", "page"], edges)

    def test_wrong_revision_on_witness(self):
        """An edge cannot certify a path for a different source revision."""
        root, span, _ = fragment()
        docs = Documents.__new__(Documents)
        docs.roots = {"page": root}
        docs.alias = {("ciroh_hub", "page"): "page"}
        entry = dict(route="native", spans=[span])
        self.assertEqual(docs.edge_owners(entry), {"page"})
        root["revision"] = "new"
        with self.assertRaisesRegex(ValueError, "WRONG_DOCUMENT_REVISION"):
            docs.edge_owners(entry)

    def test_no_blanket_materialization(self):
        """A covered occurrence needs no additional resources even with several quotes."""
        root, span, ev = fragment()
        docs = SimpleNamespace(
            roots={"page": root},
            reps={"paper": "paper"},
            native=lambda s: [("page", span, ev), ("page", *fragment(5)[1:])],
        )
        graph = dict(nodes=[dict(id="paper")], edges=[edge("ref", "page", "paper", "referencePublication")])
        audit = []
        with patch.object(nav, "rows", return_value=[(1, "paper", dict(route="native", original="paper"))]):
            additions, delta, counts = nav.derive(
                None, graph, docs, {("paper", "page"): [["ref", 2]]}, audit.append
            )
        self.assertFalse(additions or delta)
        self.assertEqual(counts, {"inherited": 1})
        self.assertEqual(audit[0]["owner"], "page")

    def test_missing_proof(self):
        """A failed textual declaration cannot fall back to structured authority."""
        record = dict(
            route="deterministic",
            original="stub",
            authority=dict(jsonPointer="/nodes/2"),
            record=dict(
                evidence=dict(sourceLocation="a", extractionMethod="deterministic"),
                attributes=dict(sourceDeclarations=[dict(sourceArtifact="a", lineStart=1, lineEnd=1)]),
            ),
        )
        docs = SimpleNamespace(
            roots={"paper": dict(family="publications", artifact="a", revision="a.md")},
            reps={"stub": "stub"},
            deterministic=lambda s: {"paper"},
            sources=SimpleNamespace(units={}),
        )
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE support(kind TEXT,id TEXT,payload BLOB)")
        db.execute("INSERT INTO support VALUES('nodes','stub',?)", (zlib.compress(encoded(record)),))
        audit = []
        _, delta, counts = nav.derive(
            SimpleNamespace(db=db), dict(nodes=[dict(id="stub")], edges=[]), docs, {}, audit.append
        )
        self.assertFalse(delta)
        self.assertEqual(counts["unresolved"], 1)
        self.assertEqual(audit[0]["cause"], "NO_VERIFIABLE_PASSAGE")

    def test_canonical(self):
        """Require all real members, including authority-only members."""
        base = SimpleNamespace(_records=lambda k, i: [dict(route="membership", canonical="c", member=i)])
        args = (base, "c", dict(record=dict(members=["x", "y"])), {("x", "c"): "x", ("y", "c"): "y"})
        self.assertEqual(len(nav.canonical(*args, {"x", "y"})["via"]), 2)
        with self.assertRaisesRegex(ValueError, "UNBOUND_MEMBER"):
            nav.canonical(*args, {"x"})

    def test_structured_authorities(self):
        """A vocabulary and the structured null-name case never acquire a fabricated quote."""
        base = SimpleNamespace()
        docs = SimpleNamespace(
            roots={"r": dict(family="hydroshare")},
            reps={"v": "v", "p": "p"},
            sources=None,
            pin=None,
            deterministic=lambda s: {"r"},
        )
        locator = dict(source=dict(state="null", value=None))
        records = [
            (1, "v", dict(route="vocabulary", record={}, original="v", vocabulary=dict(file="authority"))),
            (2, "p", dict(route="deterministic", original="p", locator=locator)),
        ]
        audit = []
        with patch.object(nav, "rows", return_value=records), patch.object(nav.provenance, "native"):
            added, delta, counts = nav.derive(
                base,
                dict(edges=[edge("creator", "r", "p", "hasCreator")], nodes=[dict(id="v"), dict(id="p")]),
                docs,
                {("p", "r"): [["creator", 2]]},
                audit.append,
            )
        self.assertFalse(added or delta)
        self.assertEqual(counts, dict(vocabulary=1, structured=1, inherited=1))
        self.assertEqual(audit[1]["authority"], locator)

    def test_declaring_papers(self):
        """An externally referenced Paper is never its own curated source."""
        docs = Documents.__new__(Documents)
        docs.alias = {("publications", "a"): "p", ("publications", "b"): "q"}
        docs.roots = {"p": dict(revision="v"), "q": dict(revision="v")}
        docs.reps = {"p": "p", "q": "q"}
        s = dict(
            family="publications",
            declaringPapers={"a": "p", "b": "q"},
            record=dict(
                id="external",
                evidence=dict(sourceArtifact="a"),
                attributes=dict(sourceDeclarations=[dict(sourceArtifact="b")]),
            ),
        )
        self.assertEqual(docs.deterministic(s), {"p", "q"})
        s["declaringPapers"]["b"] = "p"
        with self.assertRaisesRegex(ValueError, "DECLARING_PAPER"):
            docs.deterministic(s)

    def test_package(self):
        """A connected Paper lacks its real owner. Verify additive replay and tamper detection."""
        root, span, ev = fragment()
        docs = SimpleNamespace(
            roots={"page": root},
            reps={"page": "page", "paper": "paper", "other": "other"},
            deterministic=lambda s: {"page"},
            native=lambda s: [("page", span, ev)],
            edge_owners=lambda s: set(),
        )
        prior = dict(source="page", target="paper", reason="NO_PUBLICATION_LINK_DOI_OR_CITATION")
        graph = dict(
            nodes=[
                {"id": "page", "class": "DocumentationPage"},
                {"id": "paper", "class": "Paper"},
                {"id": "other", "class": "Paper"},
            ],
            edges=[dict(edge("e", "other", "paper", "cites"), inventoryId="C-P21")],
        )
        signatures = nav.Signatures(yaml.safe_load(nav.SPEC.read_bytes()))
        with TemporaryDirectory() as tmp:
            parent = Path(tmp)
            child = parent / "child"
            child.mkdir()
            db = sqlite3.connect(parent / INDEX)
            db.execute("CREATE TABLE support(kind TEXT,id TEXT,payload BLOB)")
            for key in ("page", "other", "paper", "e"):
                record = dict(original=key, route="deterministic" if key == "page" else "native")
                db.execute(
                    "INSERT INTO support VALUES(?,?,?)",
                    ("edges" if key == "e" else "nodes", key, zlib.compress(encoded(record))),
                )
            db.commit()
            db.close()
            (parent / "snapshot.json").write_bytes(encoded(graph))
            (parent / "summary.json").write_bytes(
                encoded(dict(complete=True, unresolved=0, unresolvedRecords=[prior]))
            )
            (parent / "edge-delta.jsonl").write_bytes(encoded(prior))
            hashes = {
                name: sha(parent / name)
                for name in ("snapshot.json", "summary.json", "edge-delta.jsonl", INDEX)
            }
            (parent / "manifest.json").write_bytes(
                encoded(
                    dict(
                        version=VERSION,
                        complete=True,
                        outputHashes=hashes,
                        inheritedGraphSha256=hashes["snapshot.json"],
                    )
                )
            )
            pin = SimpleNamespace(used={str(BASE / "manifest.json"): PARENT})
            with patch.object(nav, "BASE", parent), patch.object(
                nav, "Documents", return_value=docs
            ), Assembly(parent) as base:

                def replay(build=False):
                    """Replay against an untouched copy of the miniature parent."""
                    return nav.package(child, base, pin, deepcopy(graph), signatures, build)

                summary = replay(True)
                self.assertEqual(summary, replay())
                self.assertEqual((summary["addedSpans"], summary["addedLinks"]), (1, 3))
                self.assertEqual(summary["inheritedSemanticHolds"], [prior])
                self.assertEqual(base.graph(), graph)
                with Assembly(child) as package:
                    data = package.graph()
                    self.assertEqual(data["edges"][0], graph["edges"][0])
                    self.assertEqual({e["relation"] for e in data["edges"][1:]}, {"hasEvidence"})
                    self.assertEqual(len(package.lookup("nodes", data["nodes"][-1]["id"])), 2)
                original = (child / nav.AUDIT).read_bytes()
                (child / nav.AUDIT).write_bytes(b"")
                with self.assertRaisesRegex(ValueError, "BINDING_DRIFT"):
                    replay()
                (child / nav.AUDIT).write_bytes(original)
                data["edges"][1]["source"] = "page"
                (child / "snapshot.json").write_bytes(encoded(data))
                manifest = json.loads((child / "manifest.json").read_bytes())
                manifest["outputHashes"]["snapshot.json"] = sha(child / "snapshot.json")
                (child / "manifest.json").write_bytes(encoded(manifest))
                with self.assertRaisesRegex(ValueError, "RECORD_DRIFT"):
                    replay()
