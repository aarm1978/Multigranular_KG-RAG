"""Bounded, offline v2 to source-navigation transition and Neo4j-only readback tests."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from src.assembly import navigation, neo4j_import as loader, neo4j_readback as rb
from src.assembly.neo4j_properties import MANIFEST, NAVIGATION, properties, serialized
from src.assembly.neo4j_readback import PAGE, PAPER, Readback, digest, recover
from tests.test_step15_neo4j import Package, Session, local, support


class UpgradeSession(Session):
    """Extend the offline transaction substitute with exact MATCH and patch semantics."""

    def run(self, query, rows=None):
        """Update only matching physical objects. Simulate no implicit creates."""
        if query.startswith("UNWIND $rows AS row MATCH") and "MERGE" not in query:
            kind = "edges" if "-[r:" in query else "nodes"
            changed = " += row.changes" in query
            if changed:
                self.writes.append(query)
            result = []
            for row in rows:
                old = self.stored[kind].get(row["id"])
                if (
                    old is None
                    or kind == "edges"
                    and (old["source"], old["target"]) != (row["source"], row["target"])
                ):
                    continue
                if changed:
                    assert (
                        not {"id", "recordJson", "source", "relation", "target", "class"}
                        & row["changes"].keys()
                    )
                    old["props"].update(row["changes"])
                result.append(old)
            return result
        return super().run(query, rows)


def derivative(old):
    """Two entities share a span, a source assertion is added, another gets extra evidence."""
    target = deepcopy(old)
    nodes, edges = target.data["nodes"], target.data["edges"]
    text = "A literal passage"
    h = digest(text)
    document = ["ciroh_hub", PAGE, "https://hub.example/", h, h]
    span = [document, 0, len(text), h]
    evidence = dict(evidenceText=text, evidenceHash=h, sourceArtifactID=PAGE, authorityTextSha256=h)
    root = dict(family="ciroh_hub", retained=PAGE, original=PAGE, artifact=document[2], revision=h)
    delta = []
    for key in (PAPER, "d"):
        records = navigation.bridge(key, PAGE, root, span, evidence)
        delta.append(
            dict(
                records=records, proof=dict(entity=key, owner=PAGE, span=span, evidence=evidence, source=root)
            )
        )
        nodes[records[0]["id"]] = records[0]
        for edge in records[1:]:
            edges[edge["id"]] = edge
    for kind, key, entry in navigation.supports(delta, "a" * 64):
        target.support.setdefault((kind, key), []).append(entry)
    edges["new"] = dict(id="new", source=PAGE, relation="mentions", target="a", inventoryId="D-26")
    for key, disposition in (("new", "added"), ("edge0", "reused")):
        edge = edges[key]
        owner = edge["source"]
        text = "assertion " + key
        item = dict(evidenceText=text, evidenceHash=digest(text), sourceArtifactID=owner)
        doc = ["ciroh_hub", owner, "url", h, h]
        binding = dict(evidence=[item], originalOwner=owner, spans=[[doc, 1, len(text) + 1, digest(text)]])
        row = dict(
            edgeID=key,
            source=owner,
            target=edge["target"],
            relation=edge["relation"],
            rule="test",
            disposition=disposition,
            family="ciroh_hub",
            support=binding,
        )
        target.support.setdefault(("edges", key), []).append(support("source_link", row))
    return target


class Upgrade(TestCase):
    """Verify restart gates and in-place writes with synthetic packages."""

    def setUp(self):
        """Start with a complete v2 projection, including a connected and isolated entity."""
        self.enterContext(redirect_stdout(StringIO()))
        self.old = Package()
        for key, cls in ((PAGE, "DocumentationPage"), (PAPER, "Paper")):
            self.old.data["nodes"][key] = {"id": key, "class": cls}
            self.old.support["nodes", key] = [local("ciroh_hub")]
        self.ids = {k: set(v) for k, v in self.old.data.items()}
        self.target = derivative(self.old)
        self.session = UpgradeSession(cypher25=True)
        loader.run(self.session, self.old, self.old.data, "import")
        self.session.writes.clear()

    def upgrade(self):
        """Use the production preflight and write transactions."""
        return loader.upgrade(self.session, self.old, self.target, self.target.data, self.ids)

    def test_upgrade_and_noop(self):
        """Preserve inherited object identities and verify all stored target fields."""
        old_objects = {k: dict(v) for k, v in self.session.stored.items()}
        result = self.upgrade()
        self.assertEqual(result, dict(added=dict(nodes=1, edges=4), updated=dict(nodes=7, edges=5)))
        for kind, items in old_objects.items():
            for k, v in items.items():
                self.assertIs(v, self.session.stored[kind][k])
        edge = self.session.stored["edges"]["edge0"]["props"]
        self.assertEqual(edge["supportRoutes"], ["deterministic", "typed", "source_link"])
        self.assertEqual(edge["evidenceTexts"], ["own evidence", "cited", "assertion edge0"])
        self.assertEqual(edge["assemblyManifestSha256"], NAVIGATION.manifest)
        self.assertEqual(json.loads(edge["assemblyRef"]), [str(NAVIGATION.path), "edges", "edge0"])
        self.assertEqual(
            properties(self.old, "nodes", self.old.data["nodes"]["a"])["assemblyManifestSha256"], MANIFEST
        )
        self.session.writes.clear()
        self.assertEqual(self.upgrade(), dict(added=dict(nodes=0, edges=0), updated=dict(nodes=0, edges=0)))
        self.assertFalse(self.session.writes)
        loader.inspect_graph(self.session, self.target, self.target.data, True, NAVIGATION)

    def test_interrupted_restart(self):
        """Interrupt committed batches and rerun with both versions present."""
        execute = self.session.execute_write
        calls = []

        def interrupt(fn, *args):
            """Stop after the new node and the first inherited node."""
            if len(calls) == 2:
                raise InterruptedError()
            calls.append(fn)
            return execute(fn, *args)

        with patch.object(loader, "BATCH_ROWS", 1), patch.object(self.session, "execute_write", interrupt):
            with self.assertRaises(InterruptedError):
                self.upgrade()
        self.assertEqual(calls, [loader.write_batch, loader.update_batch])
        self.assertEqual(self.upgrade(), dict(added=dict(nodes=0, edges=4), updated=dict(nodes=6, edges=5)))
        loader.inspect_graph(self.session, self.target, self.target.data, True, NAVIGATION)

    def test_preflight_failures(self):
        """Missing v2, mixed properties, changed endpoints and foreign data all precede DDL."""
        before = deepcopy(self.session.stored)
        for change in (
            lambda s: s["nodes"].pop("d"),
            lambda s: s["edges"].pop("edge1"),
            lambda s: s["nodes"].update(foreign=s["nodes"]["a"]),
            lambda s: s["edges"]["edge1"].update(source="c"),
            lambda s: s["nodes"]["a"]["props"].update(assemblyManifestSha256="foreign"),
            lambda s: s["edges"]["edge0"]["props"].update(assemblyManifestSha256=NAVIGATION.manifest),
            lambda s: s["edges"]["edge0"]["props"].update(supportCount=0),
        ):
            self.session.stored = deepcopy(before)
            change(self.session.stored)
            with self.assertRaises(loader.ImportFailure):
                self.upgrade()
            self.assertFalse(self.session.writes)

    def test_navigation_pin_before_driver(self):
        """Both target actions reject a v2 manifest at the navigation path."""
        for action in ("upgrade", "verify-navigation"):
            with patch("sys.argv", ["test", action]), patch.object(
                loader, "sha256_file", return_value=MANIFEST
            ) as hash_file, patch.object(loader.GraphDatabase, "driver") as driver:
                with self.assertRaisesRegex(SystemExit, "manifest mismatch"):
                    loader.main()
                hash_file.assert_called_once_with(NAVIGATION.path / "manifest.json")
                driver.assert_not_called()

    def test_partial_edge_restart(self):
        """An exact target relationship may already exist, but cannot carry v2 metadata."""
        tokens, batch = next(
            loader.batches(
                self.target, self.target.data, "edges", set(self.target.data["edges"]) - {"new"}, NAVIGATION
            )
        )
        self.session.execute_write(loader.write_batch, "edges", tokens, batch)
        props = self.session.stored["edges"]["new"]["props"]
        props["assemblyManifestSha256"] = MANIFEST
        with self.assertRaisesRegex(loader.ImportFailure, "New ID"):
            self.upgrade()
        props["assemblyManifestSha256"] = NAVIGATION.manifest
        self.assertEqual(self.upgrade()["added"], dict(nodes=1, edges=3))

    def test_retry_and_conflict_after_preflight(self):
        """Never re-create a lost inherited record or overwrite drift within a batch."""
        tokens, batch = next(
            loader.batches(
                self.target, self.target.data, "nodes", set(self.target.data["nodes"]) - {"a"}, NAVIGATION
            )
        )
        args = (loader.update_batch, "nodes", tokens, batch, self.old, self.target.data)
        self.session.execute_write(*args)
        writes = list(self.session.writes)
        self.session.execute_write(*args)
        self.assertEqual(self.session.writes, writes)
        self.session.stored["nodes"]["a"]["props"]["recordJson"] = "wrong"
        with self.assertRaises(loader.ImportFailure):
            self.session.execute_write(*args)
        del self.session.stored["nodes"]["a"]
        with self.assertRaises(loader.ImportFailure):
            self.session.execute_write(*args)
        self.assertNotIn("a", self.session.stored["nodes"])

    def test_neo4j_only(self):
        """Recover all three roles from materialized records with no package access."""
        self.upgrade()
        check = Readback()
        with patch.object(Package, "lookup", side_effect=AssertionError), patch(
            "builtins.open", side_effect=AssertionError
        ):
            for kind, records in self.session.stored.items():
                for actual in records.values():
                    actual["props"].pop("assemblyRef")
                    check.observe(kind, actual)
            owner_edge = next(
                e
                for e in self.session.stored["edges"].values()
                if e["predicate"] == "hasEvidence" and e["source"] == PAGE
            )
            decoded = list(recover(owner_edge["props"]))
            self.assertEqual([s["record"]["entity"] for s, _, _ in decoded], [PAPER, "d"])
            self.assertEqual([r for _, r, _ in decoded], ["document_owner"] * 2)
            self.assertEqual([e["evidenceText"] for _, _, e in decoded], ["A literal passage"] * 2)
            self.assertEqual(check.proofs["fragment"], check.proofs["document_owner"])
            self.assertEqual(check.proofs["fragment"], check.proofs["entity_occurrence"])
            self.assertEqual(check.links, {"added": 1, "reused": 1})
            self.assertEqual(len(check.bridges), 2)
            with patch.object(rb, "EXPECTED_BINDINGS", {"bridged": 2}), patch.object(
                rb, "EXPECTED_LINKS", dict(added=1, reused=1)
            ):
                self.assertTrue(check.finish()["hubPaperBridge"])
            owner_edge["props"]["evidenceTexts"].pop()
            with self.assertRaisesRegex(ValueError, "MULTIPLICITY"):
                Readback().observe("edges", owner_edge)

    def test_wrong_association(self):
        """Reject altered endpoints and a broken shared-span role, even with matching text."""
        self.upgrade()
        edge = self.session.stored["edges"]["new"]
        edge["target"] = "d"
        with self.assertRaisesRegex(ValueError, "SOURCE_LINK_ENDPOINTS"):
            Readback().observe("edges", edge)
        audit = Readback()
        for actual in self.session.stored["nodes"].values():
            audit.observe("nodes", actual)
        with self.assertRaisesRegex(ValueError, "UNPAIRED_PROOF"):
            audit.finish()

    def test_independent_verification(self):
        """Use the read-only command path with real witness rows and a shared span."""
        self.upgrade()
        self.session.writes.clear()
        physical = self.session.stored["edges"]
        links = {edge["source"]: key for key, edge in physical.items() if edge["predicate"] == "hasEvidence"}
        rows = [
            dict(
                status="inventory",
                entity=PAGE,
                source=dict(artifact="https://hub.example/", original=PAGE, family="ciroh_hub"),
            )
        ]
        for key in (PAPER, "d"):
            rows.append(
                dict(status="bridged", entity=key, owner=PAGE, path=[[links[key], None], [links[PAGE], None]])
            )
        rows.append(dict(status="inherited", entity="a", owner=PAGE, path=[["new", 1]]))
        rows.append(
            dict(status="canonical", entity="step14-canonical:g", via=[dict(member=k, edge=k) for k in "ab"])
        )
        with TemporaryDirectory() as tmp, patch.object(
            rb, "EXPECTED_BINDINGS", dict(inventory=1, bridged=2, inherited=1, canonical=1)
        ), patch.object(rb, "EXPECTED_LINKS", dict(added=1, reused=1)):
            self.target.root = Path(tmp)
            ledger = self.target.root / "bindings.jsonl"
            ledger.write_text("".join(serialized(r) + "\n" for r in rows))
            result = loader.run(self.session, self.target, self.target.data, "verify-navigation")
            self.assertEqual(result["graphPaths"], 3)
            self.assertTrue(result["hubPaperBridge"])
            rows[1]["path"][0][0] = links["d"]
            ledger.write_text("".join(serialized(r) + "\n" for r in rows))
            with self.assertRaisesRegex(ValueError, "DOCUMENTARY_HOP"):
                loader.run(self.session, self.target, self.target.data, "verify-navigation")
            self.assertFalse(self.session.writes)
