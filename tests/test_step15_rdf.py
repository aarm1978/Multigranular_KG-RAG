"""Short RDF-only Step 15 contracts with the frozen TBox and a tiny synthetic assembly."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from rdflib import Dataset, Literal, Namespace, RDF, URIRef, XSD

from src.assembly import rdf
from src.assembly.rdf_terms import DATA, META, M, TBOX, Terms, identity, child
from src.assembly.rdf_verify import blocks, check_record

C = Namespace("https://w3id.org/ciroh/ontology#")
TEXT = 'Δ 💧 "quoted"\r\nsecond line\t\\u1234'
FILE = "file:/α #%"
AUTH = dict(file="proof.jsonl", line=1, sha256="a" * 64)


def proof(entity, role):
    """Give two entities one literal occurrence without merging their proof roles."""
    return dict(
        route="navigation",
        role=role,
        authority=AUTH,
        record=dict(
            entity=entity,
            owner="owner",
            span=[["hub", "owner", "revision"], 0, len(TEXT), "digest"],
            source=dict(artifact="owner", revision="revision"),
            evidence=dict(evidenceText=TEXT, evidenceHash="digest"),
        ),
    )


class Fixture:
    """Supply ordered direct witnesses without any access to corpus documents."""

    def graph(self):
        """Include two physically distinct assertions and a canonical member."""
        return dict(
            nodes=[
                {
                    "id": FILE,
                    "class": "File",
                    "inventoryId": "A-C02",
                    "attributes": dict(downloaded=False, optional=None, sourceArtifact="outside domain"),
                },
                {
                    "id": "v",
                    "class": "Variable",
                    "inventoryId": "A-DOM04",
                    "attributes": dict(value="outside domain"),
                },
                {"id": "canonical", "class": "Variable", "preferredLabel": "Δ"},
                {"id": "owner", "class": "Repository"},
                {
                    "id": "span",
                    "class": "EvidenceSpan",
                    "attributes": dict(evidenceText=TEXT, sourceArtifact="owner", version=[None, 1]),
                },
            ],
            edges=[
                dict(id=e, relation="hasEvidence", inventoryId="PROV-R1", source=s, target="span")
                for e, s in (("a", FILE), ("b", FILE), ("c", "v"), ("d", "owner"))
            ]
            + [dict(id="m", source="v", target="canonical", relation="consolidatesTo", inventoryId="D-16")],
        )

    def lookup(self, kind, key):
        """Include identical support rows, paired roles and repeated quotes."""
        if key in ("a", "b", "c"):
            return [proof("v" if key == "c" else FILE, "entity_occurrence")] * 2
        if key in ("d", "span"):
            return [proof(e, "fragment" if key == "span" else "document_owner") for e in (FILE, "v")]
        if key == "canonical":
            return [dict(route="canonical", record=dict(members=["v"]), authority=AUTH, members=dict(v=[]))]
        if key == "m":
            return [dict(route="membership", record=dict(members=["v"]), authority=AUTH)]
        return [
            dict(
                route="deterministic",
                family="hub",
                authority=AUTH,
                record=dict(
                    evidence=dict(evidenceText="", sourceLocation=None),
                    attributes=dict(sourceDeclarations=[dict(evidenceText=TEXT)] * 2),
                ),
            )
        ]


class Export(TestCase):
    """Exercise real RDF parsers and reject semantic drift despite valid JSON."""

    @classmethod
    def setUpClass(cls):
        """Build one short package with only the input adapter substituted."""
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name) / "rdf"
        pin = Path(cls.tmp.name) / "manifest.json"
        pin.write_bytes(b"{}")
        navigation = patch.object(
            rdf, "NAVIGATION", type(rdf.NAVIGATION)(pin.parent, rdf.sha(pin), "fixture")
        )
        navigation.start()
        cls.addClassCleanup(navigation.stop)
        cls.terms = Terms()
        cls.fixture = Fixture()
        with patch.object(rdf, "Assembly") as assembly:
            assembly.return_value.__enter__.return_value = cls.fixture
            cls.counts = rdf.run(False, cls.root)
        cls.text = (cls.root / rdf.DATASET).read_text()
        cls.dataset = Dataset()
        cls.dataset.parse(data=cls.text, format="nquads")

    def test_package(self):
        """Verify counts, byte-stability, TBox preservation and fresh output enforcement."""
        self.assertEqual((self.root / TBOX.name).read_bytes(), TBOX.read_bytes())
        with patch.object(rdf, "Assembly") as assembly:
            assembly.return_value.__enter__.return_value = self.fixture
            self.assertEqual(rdf.run(True, self.root), self.counts)
            with self.assertRaises(FileExistsError):
                rdf.run(False, self.root)
            other = self.root.parent / "second"
            rdf.run(False, other)
            self.assertEqual((other / rdf.DATASET).read_bytes(), (self.root / rdf.DATASET).read_bytes())
            path = other / rdf.DATASET
            path.write_text(self.text.replace(f'<{M.evidenceText}> "', f'<{M.evidenceText}> "modified', 1))
            (other / "manifest.json").write_text(rdf.serialized(rdf.manifest(other)) + "\n")
            with self.assertRaisesRegex(ValueError, "RDF_MISMATCH"):
                rdf.run(True, other)
        self.assertEqual(
            (self.counts["nodes"], self.counts["edges"], self.counts["quads"]),
            (5, 5, len(list(self.dataset.quads()))),
        )

    def test_terms(self):
        """Read actual types, domains, aliases and typed values without JSON."""
        data = self.dataset.graph(DATA)
        f = identity("nodes", FILE)
        self.assertIn((f, RDF.type, URIRef("https://schema.org/MediaObject")), data)
        self.assertIn((f, C.downloaded, Literal(False)), data)
        self.assertNotIn((f, C.sourceArtifact, None), data)
        v = identity("nodes", "v")
        self.assertIn((v, RDF.type, C.Variable), data)
        self.assertNotIn((v, C.value, None), data)
        self.assertIn(
            (v, C.consolidatesTo, identity("nodes", "canonical")), self.dataset.graph(identity("edges", "m"))
        )
        self.assertEqual(
            self.terms.predicate(dict(inventoryId="D-05", relation="referencesDataset")), C.referencesDataset
        )
        span = identity("nodes", "span")
        self.assertIn((span, C.evidenceText, Literal(TEXT, datatype=XSD.string)), data)
        self.assertIn((span, C.version, Literal("[null,1]", datatype=XSD.string)), data)

    def test_sparql_readback(self):
        """Use RDF alone to join predicate, graph, proof, owner, ordinal and literal."""
        rows = list(
            self.dataset.query(
                """
          PREFIX m: <urn:ciroh:kg:meta:>
          SELECT ?g ?s ?n ?role ?text ?entity WHERE {
            GRAPH ?g { ?s <https://w3id.org/ciroh/ontology#hasEvidence> ?span }
            GRAPH <urn:ciroh:kg:metadata> {
              ?g m:support ?proof .
              ?proof m:ordinal ?n ; m:entity ?entity ; m:evidence ?e .
              ?e m:role ?role ; m:evidenceText ?text .
            }
          }"""
            )
        )
        self.assertEqual(len(rows), 8)
        self.assertEqual({str(r.text) for r in rows}, {TEXT})
        self.assertEqual(
            {(r.g, int(r.n)) for r in rows if r.s == identity("nodes", FILE)},
            {(identity("edges", k), i) for k in ("a", "b") for i in range(2)},
        )
        self.assertEqual(
            {r.entity for r in rows if str(r.role) == "document_owner"},
            {identity("nodes", FILE), identity("nodes", "v")},
        )
        meta = self.dataset.graph(META)
        f = identity("nodes", FILE)
        self.assertIsNone(json.loads(meta.value(f, M.recordJson))["attributes"]["optional"])
        support = child(f, "s", 0)
        self.assertEqual(
            json.loads(meta.value(support, M.supportJson)), self.fixture.lookup("nodes", FILE)[0]
        )
        self.assertEqual(len(list(meta.objects(support, M.evidence))), 3)
        self.assertEqual(meta.value(child(support, "e", 0), M.evidenceText), Literal(""))

    def test_reject_quad_drift(self):
        """Change only a physical term or association and leave all payloads intact."""
        parsed = list(blocks(io.StringIO(self.text)))
        for index, predicate in [
            (0, RDF.type),
            (0, C.downloaded),
            (0, M.valueJson),
            (5, C.hasEvidence),
            (5, M.support),
            (5, M.role),
            (5, M.evidenceText),
            (5, M.entity),
        ]:
            kind = "nodes" if index < 5 else "edges"
            row = self.fixture.graph()[kind][index % 5]
            original = parsed[index]
            target = next(q for q in original if q[1] == predicate)
            extra = (target[0], predicate, Literal("foreign"), target[3])
            for block in (original - {target}, original | {extra}, original - {target} | {extra}):
                with self.subTest(predicate=predicate), self.assertRaises(ValueError):
                    check_record(block, self.terms, kind, row, self.fixture.lookup(kind, row["id"]))

    def test_citations_and_paired_evidence(self):
        """Keep separate quote ranges, review roles, document coordinates and owner bindings."""
        quote = dict(evidenceText=TEXT)
        citation = dict(original="context", representative="member", evidence=quote, start=0, end=1)
        span = [["hub", "doc", "rev"], 5, 5 + len(TEXT), "hash"]
        entries = [
            dict(
                route="typed",
                record={},
                authority=AUTH,
                citations=[citation],
                decisions=[dict(citations={"review": citation})],
            ),
            dict(
                route="derived",
                record=dict(evidence=[dict(discourseEvidence=quote, entityEvidence=quote)]),
                spans=[dict(discourse=span, entity=span)],
                authority=AUTH,
            ),
            dict(
                route="source_link",
                authority=AUTH,
                record=dict(
                    source="owner",
                    target="v",
                    support=dict(originalOwner="doc", evidence=[quote], spans=[span]),
                ),
            ),
        ]
        row = self.fixture.graph()["edges"][0]
        data = "".join(rdf.line(*q) for q in rdf.quads(self.terms, "edges", row, entries))
        parsed = next(blocks(io.StringIO(data + "# end\n")))
        typed, derived, link = [child(identity("edges", "a"), "s", i) for i in range(3)]
        self.assertIn((typed, M.reviewEvidence, child(typed, "r", 0), META), parsed)
        self.assertIn((child(typed, "e", 0), M.citedOccurrence, Literal("context"), META), parsed)
        self.assertIn((child(link, "e", 0), M.documentId, Literal("doc"), META), parsed)
        for i, role in enumerate(("discourse", "entity")):
            self.assertIn((child(derived, "e", i), M.role, Literal(role), META), parsed)
        check_record(parsed, self.terms, "edges", row, entries)

    def test_record_boundaries(self):
        """Detect missing, extra and duplicated content without a manifest comparison."""
        path = self.root.parent / "drift.nq"
        first, rest = self.text.split("# end\n", 1)
        with patch.object(rdf, "Terms", return_value=self.terms):
            for text, reason in (
                (rest, "RDF_MISMATCH"),
                (self.text + first + "# end\n", "EXTRA_RECORD"),
                (first.splitlines()[0] + "\n" + self.text, "INVALID_QUAD_LINE"),
                (self.text.removesuffix("# end\n"), "UNTERMINATED_RECORD"),
            ):
                path.write_text(text)
                with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                    rdf.process(self.fixture, path, True)
