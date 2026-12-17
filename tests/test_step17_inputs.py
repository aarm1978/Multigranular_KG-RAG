"""Synthetic T1/T2 coverage for the offline Step 17 adapter."""
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from src.evaluation import step17_inputs as adapter
from src.evaluation.step17_inputs import sources
from src.evaluation.step17_inputs.evidence import Evidence, InvalidInput, canonical, safe, sha


class Inputs(TestCase):
    """Exercise real source contracts under an isolated, synthetic repository."""

    def put(self, name, value):
        """Create one explicitly named synthetic source."""
        p = self.root / name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(value if isinstance(value, bytes) else canonical(value))
        return p

    def setUp(self):
        """Use two equal pages, one paper and one owner with children per other family."""
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ev = Evidence(self.root)
        self.md = "data/raw/papers/markdowns/1/markdown/1_md.md"
        self.put(self.md, b"Body\r\nsome \t keywords\r\n")
        self.paper = dict(
            canonical_identifier=dict(scheme="doi", value="10.1234/test"),
            canonical_artifact_id="https://doi.org/10.1234/test",
            source_files=dict(markdown_path=self.md),
            identifiers=[
                dict(scheme="doi", value="10.1234/test"),
                dict(scheme="url", value="https://doi.org/10.1234/test"),
            ],
            bibliographic=dict(
                title="P",
                authors=[dict(display_name="B"), dict(display_name="A")],
                abstract="Supplement",
                abstract_source=dict(source_type="bibtex_explicit"),
            ),
            content=dict(
                explicit_keywords=[
                    dict(source_type="bibtex_explicit", value="some keywords"),
                    dict(source_type="bibtex_explicit", value="rain"),
                    dict(source_type="generated", value="omit"),
                ]
            ),
        )
        self.pages = []
        for key in ("a", "b"):
            name = "docs/" + key + ".mdx"
            data = f"---\npath: /{key}\nsidebar_position: 0\ngenerated_from_js: false\n---\nSame\n".encode()
            self.put("data/raw/documents/" + name, data)
            front, body = sources.hub.parse_front_matter(data.decode(), name)
            url = sources.hub.build_canonical_url("docs", name, "/" + key, None)
            self.pages.append(
                dict(
                    corpus_path=name,
                    source_path=name,
                    path="/" + key,
                    slug=None,
                    generated_from_js=False,
                    canonical_url=url,
                    page_key="hub-page:" + url,
                    front_matter=front,
                    content_mdx=body,
                    file_sha256=sha(data),
                    content_sha256=sha(body.encode()),
                )
            )
        self.base = "data/raw/coderepos/repo/"
        archive = dict(frozen_commit_sha="a" * 40, downloaded_at_epoch=1)
        url = "https://github.com/org/repo"
        meta = dict(id=1, full_name="org/repo", html_url=url, archived=False)
        self.put(self.base + "repo_metadata.json", meta)
        self.put(self.base + "archive_info.json", archive)
        contributors = [
            dict(login="z", type="Bot", id=4, contributions=0),
            dict(login="a", type="User", id=1),
        ]
        self.put(self.base + "contributors.json", contributors)
        manifest = []
        for name, data in [
            ("README.md", b"h\xc3\xa9\r\n"),
            ("absent.py", None),
            ("setup.py", b"pack()"),
            ("script.py", b"code"),
            ("blank.txt", b""),
            ("LICENSE", b"\xe9"),
            ("empty.ipynb", canonical(dict(cells=[]))),
            (
                "doc.ipynb",
                canonical(
                    dict(
                        cells=[
                            dict(cell_type="code", source="secret"),
                            dict(cell_type="markdown", source=["m", "d"], attachments="hidden"),
                            dict(cell_type="markdown", source="two"),
                        ]
                    )
                ),
            ),
        ]:
            if data is not None:
                self.put(self.base + "contents/" + name, data)
            manifest.append(dict(path=name, size_bytes=len(data or b""), downloaded=data is not None))
        self.put(self.base + "files_manifest.json", manifest)
        self.repo = dict(
            name="repo",
            repo_id=1,
            html_url=url,
            full_name="org/repo",
            archive=archive,
            files=sources.gh.build_files(manifest),
            contributors=sources.gh.build_contributors(contributors),
            provenance=dict(source_artifact=url + "/tree/" + "a" * 40),
            readme=dict(present=True, source_path="README.md", text="hé\n"),
        )
        self.dataset = "data/raw/datasets/resource/"
        inventory = [dict(file_path="payload.bin", checksum="hidden")]
        self.put(self.dataset + "file_inventory.json", inventory)
        self.put(
            self.dataset + "meta_dump.json",
            dict(
                spatial_coverage=dict(northlimit=0),
                additional_metadata=dict(
                    email="hidden", app_icon="data:image/png;base64,xx", service="https://declared"
                ),
            ),
        )
        self.put(self.dataset + "sys_meta_dump.json", dict(resource_id="resource"))
        self.put(self.dataset + "raw_metadata.xml", b"<root/>")
        self.put(self.dataset + "README", b"raw\r\n")
        self.resource = dict(
            resource_id="resource",
            title="River",
            files=inventory,
            system_metadata={},
            creators=[dict(name="C", email="hidden")],
            contributors=[],
            data_services=["inferred"],
            typed_relations=[
                dict(predicate_qname="x:a", target="one"),
                dict(predicate_qname="x:b", target="one"),
            ],
            geospatial_relations=[],
            relations_from_meta=[dict(relation_label="original", target="one")],
            documentation=dict(
                readme_files=[dict(source_file="README", readme_text_raw="raw\n", readme_char_count=4)]
            ),
        )
        self.pins = {}
        for family, key, rows in [
            ("publications", "publications", [self.paper]),
            ("github", "repos", [self.repo]),
            ("hydroshare", "", [self.resource]),
            ("ciroh_hub", "pages", self.pages),
        ]:
            path = self.put(
                "data/interim/" + family + ".json", {key: rows, "schema_version": "test"} if key else rows
            )
            self.pins[family] = (path.relative_to(self.root), key, sha(path.read_bytes()))
        self.expected = dict(
            publications=dict(primary=1),
            github=dict(primary=1, downloaded=7, inventory=8),
            hydroshare=dict(primary=1, readmes=1),
            ciroh_hub=dict(primary=2),
        )

    def run_fixture(self, run="v1"):
        """Replace only the roster locations, pins and acceptance counts."""
        with patch.object(adapter, "EXPECTED", self.expected), patch.object(
            adapter, "INVENTORIES", self.pins
        ):
            return adapter.build(run, self.root)

    def test_stream(self):
        """Check parentage, identity, actual UTF-8 accounting, rerun and preservation."""
        summary = self.run_fixture()
        self.assertEqual(summary["status"], "ready", summary)
        self.assertEqual((summary["artifacts"], summary["G"], summary["documents"]), (5, 4, 10))
        self.assertEqual(summary, self.run_fixture("v2"))
        with self.assertRaises(FileExistsError):
            self.run_fixture()
        folder = self.root / adapter.BASE / "v1"
        docs, manifest = [
            [json.loads(line) for line in (folder / name).read_bytes().splitlines()]
            for name in ("documents.jsonl", "manifest.jsonl")
        ]
        self.assertEqual(len({x["id"] for x in docs}), 10)
        for doc, entry in zip(docs, manifest, strict=True):
            self.assertEqual(set(doc), {"id", "title", "text"})
            self.assertEqual(
                doc["id"],
                sha(canonical([entry[k] for k in ("family", "identity", "revision", "kind", "child_path")])),
            )
            if entry["child_path"]:
                self.assertIn(
                    entry["parent_id"],
                    [x["id"] for x in manifest if x["family"] == entry["family"] and x["kind"] == "primary"],
                )
        for family, report in summary["families"].items():
            text = "".join(d["text"] for d, e in zip(docs, manifest) if e["family"] == family)
            self.assertEqual(report["volume"]["utf8_bytes"], len(text.encode()))
            self.assertEqual(report["volume"]["characters"], len(text))

    def test_github(self):
        """Keep ordered contributor profiles and one literal README, never inventory-only bytes."""
        counts = Counter()
        primary, *children = sources.github(self.repo, self.ev, counts)
        self.assertEqual([x["login"] for x in primary.fields["contributors"]], ["z", "a"])
        bodies = {x.path: x.body for x in children}
        self.assertEqual(
            bodies, {"README.md": "hé\n", "doc.ipynb": "md\n\ntwo", "LICENSE": "é", "setup.py": "pack()"}
        )
        self.assertEqual(next(d for d in children if d.path == "doc.ipynb").lineage["markdown_cells"], [1, 2])
        for key in (
            "empty",
            "notebook_without_markdown",
            "inventory_only",
            "standalone_program",
            "decode_fallback",
        ):
            self.assertEqual(counts[key], 1)
        self.assertNotIn("hé", adapter.render(primary, Counter())[0])
        self.assertIn("archived = false", adapter.render(primary, Counter())[0])

    def test_explicit(self):
        """Omit inferred links and private fields while preserving zero and both native predicates."""
        primary, child = sources.hydroshare(self.resource, self.ev, Counter())
        text = adapter.render(primary, Counter())[0]
        for token in ('"northlimit":0', "x:a", "x:b", "original", "https://declared", "payload.bin"):
            self.assertIn(token, text)
        for token in ("inferred", "hidden", "data:image", "CompositeResource"):
            self.assertNotIn(token, text)
        self.assertEqual(child.body, "raw\n")
        evidence = child.lineage["comparison"]
        self.assertNotEqual(evidence["physicalBytesSha256"], evidence["decodedTextSha256"])

    def test_paper(self):
        """Use only explicit supplemental blocks, retaining author order and original spacing."""
        (doc,) = sources.publication(self.paper, self.ev, Counter())
        self.assertEqual(doc.fields["abstract"], "Supplement")
        self.assertEqual(doc.fields["explicit_keywords"], ["rain"])
        self.assertEqual(doc.fields["authors"], ["B", "A"])
        self.assertNotIn("url", doc.fields)
        self.assertEqual(doc.body, "Body\nsome \t keywords\n")
        self.paper["bibliographic"]["abstract"] = "Body some keywords"
        self.assertNotIn(
            "abstract", sources.publication(self.paper, Evidence(self.root), Counter())[0].fields
        )

    def test_unsafe(self):
        """Disallow traversal, ambiguous spellings and filesystem aliases."""
        (self.root / "link").symlink_to(self.root / "data")
        for name in ("/x", "a/../x", "a//b", "./a", "link/file", "C:/x", "a\\b"):
            with self.assertRaises(InvalidInput):
                safe(self.root, name)

    def test_missing(self):
        """A missing acquisition cannot mark partial streams ready or leak paths."""
        (self.root / self.base / "contents/README.md").unlink()
        self.assertEqual(self.run_fixture(), dict(status="failed", category="missing_file"))

    def test_pins(self):
        """Detect conflicting historical pins and normalized page tampering."""
        self.ev.units[self.paper["canonical_artifact_id"], self.md] = ("bad", "bad")
        with self.assertRaisesRegex(InvalidInput, "byte_conflict"):
            sources.publication(self.paper, self.ev, Counter())
        self.pages[0]["content_mdx"] = "changed"
        with self.assertRaisesRegex(InvalidInput, "page_drift"):
            sources.page(self.pages[0], self.ev, Counter())
        self.put(str(self.pins["github"][0]), {})
        self.assertEqual(self.run_fixture()["category"], "pin_conflict")

    def test_unknown_format(self):
        """Surface unknown formats as review cases."""
        self.assertEqual(sources.file_body(Path("unknown.xyz"), b"x", {}, Counter()), ("", "unclassified"))

    def test_pinned_revisions(self):
        """Follow the historical manifest into unit hashes without relying on semantic membership."""
        from src.evaluation.step17_inputs import evidence

        data = (self.root / self.md).read_bytes()
        unit = dict(
            canonicalArtifactID=self.paper["canonical_artifact_id"],
            sourceFile=self.md,
            rawFileSha256=sha(data),
            canonicalTextSha256=sha(sources.canonical_text(data).encode()),
        )
        unit_file = Path("units.jsonl")
        unit_hash = sha(self.put(unit_file, unit).read_bytes())
        manifest = self.put(evidence.PACKAGE / "manifest.json", dict(inputHashes={str(unit_file): unit_hash}))
        with patch.object(evidence, "MANIFEST", sha(manifest.read_bytes())), patch.object(
            evidence, "PUBLICATION_UNITS", (unit_file,)
        ):
            self.ev.load()
            (doc,) = sources.publication(self.paper, self.ev, Counter())
            self.assertEqual(doc.lineage["source"]["historical_sha256"], sha(data))
            self.put(unit_file, dict(unit, rawFileSha256="changed"))
            with self.assertRaisesRegex(InvalidInput, "pin_conflict"):
                Evidence(self.root).load()

    def test_registration(self):
        """Retain a pending review disposition and reject partial child coverage."""
        docs = sources.github(self.repo, self.ev, Counter())
        with self.assertRaisesRegex(InvalidInput, "child_coverage"):
            adapter.check_children("github", self.repo, docs[:-1])
        with self.assertRaisesRegex(InvalidInput, "duplicate_source"):
            sources.github(self.repo, self.ev, Counter())
        self.expected["github"]["downloaded"] += 1
        self.assertEqual(self.run_fixture()["category"], "family_coverage")

    def test_invalid_notebook(self):
        """Malformed Markdown sources are failures, not silently excluded notebooks."""
        with self.assertRaisesRegex(InvalidInput, "invalid_cell"):
            sources.notebook(canonical(dict(cells=[dict(cell_type="markdown", source=[7])])))

    def test_readme_mismatch(self):
        """A changed physical README cannot pass through its historical projection."""
        self.put(self.dataset + "README", b"changed")
        self.assertEqual(self.run_fixture()["status"], "failed")
        self.repo["readme"]["text"] = "changed"
        with self.assertRaisesRegex(InvalidInput, "readme_drift"):
            sources.github(self.repo, self.ev, Counter())

    def test_literals(self):
        """Retain original tool templates and explicitly declared service endpoints."""
        xml = sources.ET.fromstring("<root><RequestUrlBase><value>a%0Ab</value></RequestUrlBase></root>")
        fields = sources.hydro_fields(self.resource, {"wms_url": "explicit"}, {}, xml)
        self.assertEqual(fields["tool_config"]["request_url_base"], "a%0Ab")
        self.assertEqual(fields["wms_url"], "explicit")
        self.assertNotIn("inferred", str(fields))

    def test_written_content(self):
        """A mutated interchange body fails readback even if its document ID is unchanged."""
        self.assertEqual(self.run_fixture()["status"], "ready")
        folder = self.root / adapter.BASE / "v1"
        stream = folder / "documents.jsonl"
        lines = stream.read_bytes().splitlines()
        ids = {json.loads(line)["id"] for line in lines}
        lines[0] = canonical(dict(json.loads(lines[0]), text="modified"))
        stream.write_bytes(b"\n".join(lines) + b"\n")
        with self.assertRaisesRegex(InvalidInput, "stream_content"):
            adapter.verify_streams(folder, ids)

    def test_selection_evidence(self):
        """A selected GitHub file pin independently binds the original physical bytes."""
        from src.evaluation.step17_inputs import evidence

        name = self.base + "contents/setup.py"
        pins = {str(p): h for f, (p, _, h) in self.pins.items() if f != "publications"}
        pins[name] = sha(b"pack()")
        owner = dict(family="github", ownerID="github:repo:1", sourceRecordSha256=sha(canonical(self.repo)))
        selection = self.put(
            evidence.QUEUE / "source-selection-manifest.json", dict(inputPins=pins, owners=[owner])
        )
        queue = self.put(
            evidence.QUEUE / "queue-manifest.json",
            dict(inputPins=pins, sourceSelectionSha256=sha(selection.read_bytes())),
        )
        with patch.object(evidence, "QUEUE_SHA", sha(queue.read_bytes())), patch.object(
            evidence, "INVENTORIES", self.pins
        ):
            self.assertEqual(self.run_fixture()["status"], "ready")
            self.put(name, b"fake()")
            self.assertEqual(self.run_fixture("v2")["category"], "byte_conflict")
