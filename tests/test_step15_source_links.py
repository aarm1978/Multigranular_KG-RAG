"""Short, offline Step 15 source-link policy and additive assembly contracts."""
from __future__ import annotations

from contextlib import closing
from copy import deepcopy
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import zlib

import yaml

from src.assembly import Assembly, INDEX, VERSION
from src.assembly import source_links as links
from src.assembly.source_policy import HUB, declarations, make_tool_id, occurrence, plan, reference, token
from src.evaluation.step14_extraction_duplicates import digest, Sources
from src.evaluation.step14_identity_preview import encoded, sha


def fixture():
    """Include a connected target and a v2 triple with a non-derived ID."""
    nodes = [
        {"id": k, "class": v}
        for k, v in (("owner", "Repository"), ("a", "Tool"), ("b", "Tool"), ("c", "Tool"), ("other", "Paper"))
    ]
    edges = [
        dict(id="other-edge", source="other", target="a", relation="mentionsTool", inventoryId="C-P31"),
        dict(id="existing", source="owner", target="b", relation="mentionsTool", inventoryId="C-C22"),
        dict(id="strong", source="owner", target="c", relation="usesTool", inventoryId="C-C11"),
    ]
    return dict(nodes=nodes, edges=edges)


def candidate(target, text="quoted tool"):
    """Make one already bound occurrence."""
    return dict(
        family="github",
        source="owner",
        target=target,
        targetClass="Tool",
        inventoryId="C-C22",
        support=dict(evidence=[dict(evidenceText=text)]),
    )


class SourceLinks(TestCase):
    """Exercise only local policy and temporary miniature packages."""

    @classmethod
    def setUpClass(cls):
        """Use real inventory signatures and the frozen publication precedence table."""
        cls.signatures = links.Signatures(yaml.safe_load(links.SPEC.read_bytes()))
        cls.weaker = links._precedence_map(yaml.safe_load(links.PUBLICATIONS.read_bytes()))

    def test_degree_precedence_and_multiple_supports(self):
        """Retain unrelated adjacency, exact reuse and separate suppressed evidence."""
        graph = fixture()
        records = [candidate("a"), candidate("a", "again"), candidate("b"), candidate("c")]
        result = plan(graph, records, self.signatures, self.weaker)
        self.assertEqual(result, plan(graph, records[::-1], self.signatures, self.weaker))
        added, delta, stats = result
        self.assertEqual(graph, fixture())
        self.assertEqual([e["target"] for e in added], ["a"])
        self.assertEqual([r.get("edgeID") for r in delta], [added[0]["id"]] * 2 + ["existing", None])
        self.assertEqual(delta[-1]["blockedBy"], ["strong"])
        self.assertEqual(stats["isolatesBefore"], 0)
        self.assertEqual(stats["byRule"]["github:Tool:C-C22"], {"added": 1, "reused": 2, "suppressed": 1})

    def test_reference_identifiers(self):
        """Check URL type and binding, including a misleading nearby URL."""
        repo = "https://github.com/team/project"
        dataset = "https://www.hydroshare.org/resource/" + "a" * 32 + "/"
        for family, cls, identifier, expected in [
            (HUB, "Repository", repo, "C-DC14"),
            (HUB, "Repository", "https://github.com/team", None),
            (HUB, "DatasetResource", dataset, "C-DC15"),
            (HUB, "DatasetResource", "https://example.org/a", None),
            ("github", "DatasetResource", "10.1234/data", "C-C19"),
            ("github", "DatasetResource", "a" * 32, None),
            ("github", "Repository", repo, "C-C27"),
        ]:
            c = {"class": cls, "exactIdentifier": identifier, "label": "absent"}
            self.assertEqual(reference(family, c, [identifier]), expected)
            with self.assertRaisesRegex(ValueError, "UNBOUND_IDENTIFIER"):
                reference(family, c, ["unrelated link"])
        c = {"class": "Repository", "label": "river-kit"}
        self.assertIsNone(reference("github", c, ["See " + repo]))
        self.assertEqual(reference("github", c, ["The river-kit repository."]), "C-C27")
        self.assertIsNone(reference(HUB, c, ["The river-kit repository."]))
        self.assertEqual(reference(HUB, c, [f"[river-kit]({repo})"]), "C-DC14")
        self.assertIsNone(reference(HUB, c, [f"[other]({repo})"]))

    def test_held_reference_and_reverse_precedence(self):
        """Do not release a prior hold or transfer evidence to its blocker."""
        graph = fixture()
        graph["nodes"].append({"id": "d", "class": "DatasetResource"})
        record = dict(candidate("d"), inventoryId="C-C19", fallback="D-26", targetClass="DatasetResource")
        record["support"]["prior"] = [
            dict(samePair=True, relation="referencesDataset", decision=dict(disposition="held"))
        ]
        added, delta, _ = plan(graph, [record], self.signatures, self.weaker)
        self.assertEqual(added[0]["relation"], "mentions")
        self.assertEqual(delta[0]["withheld"], "C-C19")
        graph["edges"].append(
            dict(id="reverse", source="d", relation="generatedBy", target="owner", inventoryId="D-17")
        )
        added, delta, _ = plan(graph, [record], self.signatures, self.weaker)
        self.assertFalse(added)
        self.assertEqual(delta[0]["blockedBy"], ["reverse"])
        self.assertFalse(list(links.supports(delta, "hash")))

    def test_failures(self):
        """Fail closed on missing evidence, bad direction and invalid generic Paper mentions."""
        for record, reason in [
            (candidate("a", ""), "EMPTY_SOURCE_EVIDENCE"),
            (dict(candidate("a"), source="other"), "SOURCE_SIGNATURE"),
            (dict(candidate("other"), inventoryId="D-26", targetClass="Paper"), "SOURCE_SIGNATURE"),
        ]:
            with self.assertRaisesRegex(ValueError, reason):
                plan(fixture(), [record], self.signatures, self.weaker)

    def test_unresolved_is_independent_of_degree(self):
        """Withhold the uncited Paper even when an unrelated relationship exists."""
        graph = fixture()
        graph["nodes"].append({"id": "page", "class": "DocumentationPage"})
        c = dict(
            candidate("other", "Added link to an academic paper"),
            family=HUB,
            source="page",
            targetClass="Paper",
            inventoryId="C-DC26",
            reason="NO_PUBLICATION_LINK_DOI_OR_CITATION",
        )
        added, delta, stats = plan(graph, [c], self.signatures, self.weaker)
        self.assertEqual(added, [])
        self.assertEqual(stats["unresolvedRecords"][0]["target"], "other")
        self.assertEqual(stats["withoutDirectPolicySupport"], [["page", "other"]])
        self.assertNotIn("other", stats["remainingIsolates"])
        self.assertFalse(list(links.supports(delta, "hash")))

    def test_native_binding(self):
        """Validate the actual span resolver, original owner mapping and accepted projection."""
        quote = "streamflow"
        h = digest(quote)
        ev = dict(
            evidenceText=quote,
            evidenceHash=h,
            sourceUnitID="unit",
            authorityTextSha256=h,
            sourceField="abstract",
            snapshotID="v",
            startOffsetInAuthority=0,
            endOffsetInAuthority=len(quote),
        )
        c = {"class": "Variable", "inventoryId": "A-DOM04"}
        native = dict(
            originalCandidate=c,
            sourceLocalCandidateID="v",
            candidateID="n",
            boundEvidence=[ev],
            resolvedEndpoint=dict(c, endpointID="v", identityScope="source_local_no_global_equivalence"),
        )
        req = dict(
            owner=dict(endpointID="source"),
            sourceUnits=[dict(sourceUnitID="unit", text=quote, authorityTextSha256=h)],
        )
        view = dict(
            decisions=[],
            projection=dict(nodes=[native]),
            originalReplay=dict(requestResult=dict(request=req), validationResult=dict(candidateChecks=[])),
        )
        pr = dict(family="hydroshare", path="owner", sha256="hash", requestID="request")
        row = dict(nativeRecord=native, nativeRecordSha256=token(native), graphID="v", provenance=pr)
        with patch("src.evaluation.step14_extraction_duplicates.PUBLICATION_UNITS", []):
            sources = Sources(None)
        with patch.object(sources, "owner", return_value={"request": view}):
            entry = dict(original="v", authority={}, mapping={}, record=row, spans=[sources.span(ev, pr)])
            args = (
                entry,
                sources,
                {"hydroshare": {"entities": ["A-DOM04"]}},
                {"source": "resource", "v": "kept"},
                "kept",
            )
            result = occurrence(*args)
            self.assertEqual(
                (result["source"], result["target"], result["inventoryId"]), ("resource", "kept", "D-26")
            )
            req["sourceUnits"][0]["text"] = "wrong"
            with self.assertRaisesRegex(ValueError, "AUTHORITY_SPAN_DRIFT"):
                occurrence(*args)

    def test_n10(self):
        """Keep every declaring Paper and DOI even when one Paper declares twice."""
        doi = "10.5281/zenodo.123"
        oid = make_tool_id(doi)
        ds = [
            dict(
                doi=doi,
                sourceArtifact=k,
                evidenceText="Software https://doi.org/" + doi.upper(),
                phaseAField="field" + str(i),
            )
            for i, k in enumerate(["one", "one", "two"])
        ]
        attrs = dict(
            doi=doi, canonicalArtifactId="https://doi.org/" + doi, referenceStub=True, sourceDeclarations=ds
        )
        node = {
            "class": "Tool",
            "id": oid,
            "inventoryId": "A-DOM02",
            "attributes": attrs,
            "identityRegime": "software_doi",
            "curationStatus": "referenced",
        }
        papers = {"one": "p1", "two": "p2"}
        entry = dict(original=oid, record=node, mapping={}, authority={}, declaringPapers=papers)
        args = (entry, {oid: "tool", "p1": "a", "p2": "b"}, "tool", papers)
        records = list(declarations(*args))
        self.assertEqual([r["source"] for r in records], ["a", "a", "b"])
        self.assertEqual([r["support"]["evidence"][0] for r in records], ds)
        graph = dict(
            nodes=[{"id": k, "class": "Paper"} for k in "ab"] + [{"id": "tool", "class": "Tool"}],
            edges=[dict(id="use", source="b", target="tool", relation="usesTool", inventoryId="C-P15")],
        )
        added, delta, _ = plan(graph, records, self.signatures, self.weaker)
        self.assertEqual([e["relation"] for e in added], ["mentionsTool"])
        self.assertEqual(delta[-1]["blockedBy"], ["use"])
        ds[1]["evidenceText"] += "4"
        with self.assertRaisesRegex(ValueError, "DECLARATION_DRIFT"):
            list(declarations(*args))

    def test_integrity(self):
        """Verify every inherited payload, reused lookup, graph record and delta pin."""
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "child"
            out.mkdir()
            graph = fixture()
            (root / "snapshot.json").write_bytes(encoded(graph))
            with closing(sqlite3.connect(root / INDEX)) as db, db:
                db.execute("CREATE TABLE support(kind TEXT,id TEXT,payload BLOB)")
                for node in graph["nodes"]:
                    entry = dict(route="native", original=node["id"], authority={})
                    db.execute(
                        "INSERT INTO support VALUES ('nodes',?,?)",
                        (node["id"], zlib.compress(encoded(entry))),
                    )
                for kind in ("edges", "suppressed"):
                    db.execute(
                        "INSERT INTO support VALUES (?, 'existing', ?)",
                        (kind, zlib.compress(encoded(dict(route="native")))),
                    )
            summary = dict(complete=True, unresolved=0)
            (root / "summary.json").write_bytes(encoded(summary))
            hashes = {k: sha(root / k) for k in ("snapshot.json", "summary.json", INDEX)}
            manifest = dict(
                version=VERSION,
                complete=True,
                inheritedGraphSha256=hashes["snapshot.json"],
                outputHashes=hashes,
            )
            (root / "manifest.json").write_bytes(encoded(manifest))
            inputs = {str(links.PACKAGE / "manifest.json"): links.MANIFEST}
            with Assembly(root) as base:
                added, delta, _ = plan(graph, [candidate("a"), candidate("b")], self.signatures, self.weaker)
                for r in delta:
                    r["support"].update(original=r["target"], originalOwner=r["source"], authority={})
                graph["edges"].extend(added)
                args = (out, base, graph, delta, summary, inputs)
                links.write(*args)
                links.check(*args)
                self.assertEqual(base.graph(), fixture())
                with Assembly(out) as child:
                    self.assertEqual(
                        [r["route"] for r in child.lookup("edges", "existing")], ["native", "source_link"]
                    )
                wrong = deepcopy(graph)
                wrong["edges"][0]["id"] = "changed"
                with self.assertRaisesRegex(ValueError, "GRAPH_PRESERVATION"):
                    links.check(out, base, wrong, delta, summary, inputs)
                (out / links.DELTA).write_bytes(b"")
                with self.assertRaisesRegex(ValueError, "SOURCE_LINK_DRIFT"):
                    links.check(*args)
