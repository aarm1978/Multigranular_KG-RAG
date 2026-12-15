"""Offline declaration-only publication dependencies, with strict input hashing."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from src.assembly import documentary as doc
from src.assembly.navigation import bridge, declaration_span
from src.evaluation.step14_extraction_duplicates import digest
from src.evaluation.step14_identity_preview import encoded, sha


class PublicationPins(TestCase):
    """Exercise actual Pins, Documents and Sources with no inherited Markdown consumption."""

    def setUp(self):
        """Use CRLF so the raw and canonical hashes are distinct."""
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.md = folder / "paper.md"
        self.md.write_bytes(b"Header\r\nA citation.\r\n")
        self.name = str(self.md)
        self.artifact = "https://doi.org/10.1234/test"
        self.unit = dict(
            sourceUnitID="u",
            textHash=digest("A citation."),
            text="A citation.",
            sourceFile=self.name,
            canonicalArtifactID=self.artifact,
            rawFileSha256=sha(self.md),
            canonicalTextSha256=digest("Header\nA citation.\n"),
            startOffsetInDocument=7,
            endOffsetInDocument=18,
        )
        self.units = folder / "units.jsonl"
        self.units.write_bytes(encoded(self.unit) + b"\n")
        self.declaration = dict(
            sourceArtifact=self.artifact, lineStart=2, lineEnd=2, evidenceText="A citation."
        )
        self.support = dict(record=dict(attributes=dict(sourceDeclarations=[self.declaration])))
        item = dict(
            canonical_identifier=dict(scheme="doi", value="10.1234/test"),
            canonical_artifact_id=self.artifact,
            source_files=dict(markdown_path=self.name),
        )
        self.owner = doc.identity("publications", item, {})[0]
        corpus = folder / "corpus.json"
        corpus.write_bytes(encoded(dict(publications=[item])))
        mapping = folder / "mapping.jsonl"
        mapping.write_bytes(encoded(dict(original=self.owner, representative=self.owner)))
        record = {
            "class": "Paper",
            "curationStatus": "curated",
            "evidence": {"sourceArtifact": self.artifact},
            "internalLineage": {"markdownPath": self.name},
        }
        authority = folder / "nodes.json"
        authority.write_bytes(encoded(record))
        entry = dict(
            route="deterministic",
            family="publications",
            original=self.owner,
            record=record,
            authority=dict(file=str(authority), sha256=sha(authority)),
        )
        parent = folder / "parent"
        parent.mkdir()
        manifest = dict(inputHashes={}, outputHashes={})
        (parent / "manifest.json").write_bytes(encoded(manifest))
        self.base = SimpleNamespace(manifest=manifest, lookup=lambda kind, key: [entry])
        self.inputs = {str(p): sha(p) for p in (authority, mapping, self.units)}
        self.package = folder / "manifest.json"
        self.enterContext(
            patch.multiple(
                doc,
                BASE=parent,
                PARENT=sha(parent / "manifest.json"),
                PACKAGE=folder,
                MAPPING=mapping,
                INVENTORIES={"publications": (corpus, "publications", sha(corpus))},
            )
        )
        self.enterContext(
            patch("src.evaluation.step14_extraction_duplicates.PUBLICATION_UNITS", [self.units])
        )

    def load(self):
        """Trust only the test manifests and the inventories they hash."""
        self.package.write_bytes(encoded(dict(inputHashes=self.inputs)))
        with patch.object(doc, "MANIFEST", sha(self.package)):
            self.pin = doc.Pins(self.base)
            self.docs = doc.Documents(self.base, self.pin)
        self.root = self.docs.roots[self.owner]

    def resolve(self):
        """Resolve the exact declaring Paper and frozen line interval."""
        return declaration_span(self.support, self.root, self.docs)

    def test_declaration_only(self):
        """Registration precedes use, and only consumed files enter manifest inputHashes."""
        self.load()
        self.assertNotIn(self.name, self.inputs)
        self.assertNotIn(self.name, self.pin.used)
        self.assertEqual(self.root["rawFileSha256"], self.unit["rawFileSha256"])
        self.assertEqual(self.pin.expected[self.name], self.root["rawFileSha256"])
        span, evidence = self.resolve()
        self.assertEqual(span[1:3], [7, 18])
        node, entity, owner = bridge("stub", self.owner, self.root, span, evidence)
        self.assertEqual(node["attributes"]["evidenceText"], "A citation.")
        self.assertEqual((entity["source"], owner["source"]), ("stub", self.owner))
        self.assertEqual(self.pin.used[self.name], self.unit["rawFileSha256"])
        self.assertEqual(self.pin.used[str(self.units)], sha(self.units))
        self.declaration["lineStart"] = self.declaration["lineEnd"] = 1
        self.assertIsNone(self.resolve())

    def test_missing_exact_authority(self):
        """Neither a different artifact nor a different path authorizes the declaration."""
        for change in (dict(canonicalArtifactID="other"), dict(sourceFile="other.md")):
            with self.subTest(change=change):
                self.units.write_bytes(encoded(dict(self.unit, **change)))
                self.inputs[str(self.units)] = sha(self.units)
                self.load()
                self.assertNotIn(self.name, self.pin.expected)
                self.assertIsNone(self.resolve())

    def test_inventory_drift(self):
        """Changes to the authority must fail before registration."""
        self.units.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "INPUT_HASH_DRIFT"):
            self.load()

    def test_prior_conflict(self):
        """An inventory cannot overwrite a conflicting historical pin."""
        self.inputs[self.name] = digest("prior")
        with self.assertRaisesRegex(ValueError, "PIN_CONFLICT"):
            self.load()
        self.assertEqual(self.pin.expected[self.name], digest("prior"))

    def test_competing_revisions(self):
        """Reject multiple raw or canonical digests for a single artifact and path."""
        for field in ("rawFileSha256", "canonicalTextSha256"):
            with self.subTest(field=field):
                other = dict(self.unit, sourceUnitID="another", **{field: digest("other")})
                self.units.write_bytes(encoded(self.unit) + b"\n" + encoded(other))
                self.inputs[str(self.units)] = sha(self.units)
                with self.assertRaisesRegex(ValueError, "AMBIGUOUS_PUBLICATION_REVISION"):
                    self.load()
                self.assertNotIn(self.name, self.pin.expected)

    def test_changed_bytes(self):
        """Even changes preserving canonical text must fail raw-byte verification."""
        self.md.write_bytes(b"Header\nA citation.\n")
        self.load()
        with self.assertRaisesRegex(ValueError, "INPUT_HASH_DRIFT"):
            self.resolve()
        self.assertNotIn(self.name, self.pin.used)

    def test_canonical_drift(self):
        """A matching raw pin cannot replace a required canonical check."""
        self.units.write_bytes(encoded(dict(self.unit, canonicalTextSha256=digest("wrong"))))
        self.inputs[str(self.units)] = sha(self.units)
        self.load()
        with self.assertRaisesRegex(ValueError, "DOCUMENT_REVISION_DRIFT"):
            self.resolve()
