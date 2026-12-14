"""Short offline assembly contracts using miniature, temporary, hash-pinned files."""
from contextlib import chdir
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import yaml

from src.assembly import Assembly, ROOT, provenance
from src.assembly import step15 as step
from src.evaluation import materialize_step13_relationships as historical
from src.evaluation.step14_extraction_duplicates import PUBLICATION_UNITS, digest
from src.evaluation.step14_identity_preview import sha
from src.evaluation.step14_semantic_candidates import token

d, prod = step.d, step.prod


def write(path, value):
    """Save one synthetic JSON or JSONL input."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    (d.emit if path.suffix == ".jsonl" else prod.save)(path, value)
    return path


def package(root, inputs, **extra):
    """Pin files relative to the same boundaries as production."""
    return write(
        root / "manifest.json",
        dict(
            inputHashes={str(p): sha(p) for p in inputs},
            outputHashes={str(p.relative_to(root)): sha(p) for p in root.rglob("*") if p.is_file()},
            **extra,
        ),
    )


def publication():
    """Provide one real source-unit binding for the shared Sources reader."""
    text = "Alpha contains Beta"
    document = Path("test.md")
    document.write_text(text)
    unit = dict(
        sourceFile=str(document),
        rawFileSha256=sha(document),
        text=text,
        textHash=digest(text),
        canonicalTextSha256=digest(text),
        canonicalArtifactID="paper",
        startOffsetInDocument=0,
        endOffsetInDocument=len(text),
        sourceUnitID="unit",
    )
    write(PUBLICATION_UNITS[0], [unit])
    write(PUBLICATION_UNITS[1], [])

    def span(start, end):
        """Build absolute and relative offsets with literal digests."""
        return dict(
            sourceUnitID="unit",
            sourceUnitTextHash=digest(text),
            valid=True,
            sourceArtifactID="paper",
            canonicalPaperID="paper",
            startOffsetInDocument=start,
            endOffsetInDocument=end,
            startOffsetInUnit=start,
            endOffsetInUnit=end,
            evidenceText=text[start:end],
            evidenceHash=digest(text[start:end]),
        )

    return document, span(0, 5), span(15, 19), span(0, 19)


def fixture(missing=False, bad_quote=False, alias_case=None, bad_context=False):
    """Build a tiny inherited graph, with duplicate and suppressed originals and one reused edge."""
    doc, alpha, beta, assertion = publication()
    frames = Path("frames")
    align = d.ROOT / "alignment"
    graph = d.ROOT / "graph"
    evidence = dict(sourceArtifact="paper", sourceLocation="ref[1]", evidenceText="citation")
    paper = {"id": "p", "class": "Paper", "curationStatus": "curated", "evidence": evidence}
    stub = {
        "id": "stub",
        "class": "Tool",
        "curationStatus": "referenced",
        "evidence": evidence,
        "attributes": {"sourceDeclarations": [dict(evidence, phaseAField="references[1]")]},
    }
    nodes = [paper, stub] + [{"id": o, "class": "Tool", "attributes": {"label": o}} for o in "abcd"]
    edge = dict(id="e", source="a", target="b", relation="hasComponent", inventoryId="C-P34")
    mention = dict(id="derived", source="p", target="a", relation="mentions", inventoryId="D-26")
    deterministic = dict(
        id="det", source="p", target="b", relation="mentionsTool", inventoryId="C-P31", evidence=evidence
    )
    edges = [edge, mention, deterministic]
    component = write("component.json", dict(nodes=[paper, stub], edges=[deterministic]))
    write(
        d.BASE,
        dict(
            input=dict(
                cumulativeProvenance=dict(
                    components=[dict(label="publications", path=str(component), sha256=sha(component))]
                )
            )
        ),
    )
    pr = dict(family="publications")
    originals = nodes + [dict(nodes[2], id="copy")]
    old_edges = edges + [dict(edge, id="duplicate", source="copy"), dict(mention, id="weak", target="b")]
    native = []
    for oid, span in zip(
        ("a", "b", "c", "d", "copy", "e", "duplicate"),
        (alpha, beta, alpha, beta, alpha, assertion, assertion),
        strict=True,
    ):
        record = dict(evidenceOccurrences=[] if missing and oid == "duplicate" else [span])
        native.append(
            dict(
                graphID=oid,
                kind="edges" if oid in ("e", "duplicate") else "nodes",
                provenance=pr,
                nativeRecord=record,
                nativeRecordSha256=token(record),
            )
        )
    extra_mappings, extra_rows = [], []
    if alias_case:
        # The original p -> copy projects to p -> a. Neither ID is the calculated alias.
        for oid in ["existing", "other"] if alias_case == "ambiguous" else ["existing"]:
            old_edges.append(dict(mention, id=oid, target="copy"))
            extra_mappings.append(
                dict(
                    original=oid,
                    retainedEdge="derived",
                    disposition="duplicate_triple",
                    projected=["p", "mentions", "a"],
                )
            )
            native.append(dict(native[-1], graphID=oid))
        native.append(dict(native[-1], graphID="weak"))
        stream = StringIO()
        producer = historical.Consumer(
            dict(nodes=originals, edges=old_edges),
            yaml.safe_load(step.SPEC.read_bytes()),
            dict(stronger_role_relations=[], specialized_subproperties=[]),
            stream,
        )
        producer.emit("D26-Paper", "D-26", "p", "copy", [alpha], pr)
        producer.emit("D26-Paper", "D-26", "p", "b", [beta], pr)
        extra_rows = [json.loads(line) for line in stream.getvalue().splitlines()]
        if alias_case == "unknown":
            extra_rows[0]["edgeID"] = "unknown"
        if alias_case == "absent_emitted":
            extra_rows[0]["disposition"] = "emitted"
    old_man = write("original/manifest.json", dict(inputHashes={}))
    old = write(
        "original/snapshot.json", dict(nodes=originals, edges=old_edges, authorityManifestSha256=sha(old_man))
    )
    sidecar = write("original/native.jsonl", native)
    deriv = write(
        "original/derived.jsonl",
        [
            dict(
                rule="D26-Paper",
                derivationVersion=historical.VERSION,
                edgeID="derived",
                disposition="emitted",
                evidence=[alpha],
                provenance=pr,
            )
        ]
        + extra_rows,
    )
    version = historical.AUTHORITY
    write(graph / "snapshot.json", dict(nodes=nodes, edges=edges))
    write(
        graph / "node-mapping.jsonl",
        [
            dict(
                original=n["id"],
                representative="a" if n["id"] == "copy" else n["id"],
                ontologyClass=n["class"],
                nativeLines=[i for i, v in enumerate(native, 1) if v["graphID"] == n["id"]],
            )
            for n in originals
        ],
    )
    write(
        graph / "assertion-mapping.jsonl",
        [
            dict(
                original=e["id"],
                retainedEdge=e["id"],
                disposition="retained",
                projected=[e["source"], e["relation"], e["target"]],
            )
            for e in edges
        ]
        + [
            dict(
                original="duplicate",
                retainedEdge="e",
                disposition="duplicate_triple",
                projected=["a", "hasComponent", "b"],
            ),
            dict(
                original="weak",
                retainedEdge=None,
                projected=["p", "mentions", "b"],
                disposition="precedence_suppressed",
                suppressedBy=[["p", "mentionsTool", "b"]],
            ),
        ]
        + extra_mappings,
    )

    candidates = d.CANDIDATES / "occurrences.jsonl"
    occurrences, members, bindings = [], [], {}
    for i, (oid, e) in enumerate(zip("abcd", [alpha, beta, alpha, beta]), 1):
        occurrence = dict(occurrenceID=oid, evidenceReferences=[e])
        occurrences.append(occurrence)
        source = dict(file=str(candidates), line=i, recordSha256=token(occurrence))
        pointer = "/evidenceReferences/0"
        members.append(
            dict(
                occurrenceID=oid,
                originalReference=source,
                evidencePointers=[dict(jsonPointer=pointer, recordSha256=token(e))],
            )
        )
        bindings[oid] = dict(
            occurrenceID=oid,
            source=source,
            quote=dict(
                quoteStart=0,
                quoteEnd=len(e["evidenceText"]),
                literalExcerpt=e["evidenceText"],
                fullQuoteSha256=e["evidenceHash"],
                reference=dict(jsonPointer=pointer, evidenceRecordSha256=token(e)),
            ),
        )
    # These context-only records are neither members nor directed witnesses.
    for oid in ("stub", "p"):
        occurrence = dict(occurrenceID=oid, evidenceReferences=[alpha])
        occurrences.append(occurrence)
        source = dict(file=str(candidates), line=len(occurrences), recordSha256=token(occurrence))
        bindings[oid] = dict(bindings["a"], occurrenceID=oid, source=source)
    write(candidates, occurrences)
    write(align / "occurrence-provenance.jsonl", members)
    decisions = write("decisions.jsonl", [dict(occurrenceIDs=["c", "d"])])
    group = dict(
        groupID="g",
        occurrenceIDs=["c", "d"],
        authority="automatic_prediction",
        decisionEvidence=[dict(file=str(decisions), line=1)],
    )
    write(frames / d.AUTO, [group])
    write(frames / d.HIST, [])
    write(
        align / d.AUTO,
        [
            dict(
                group,
                sourceRecords=[dict(groupID="g", recordSha256=token(group), originalMembers=["c", "d"])],
            )
        ],
    )
    for name in (
        d.HIST,
        "historical-projections.jsonl",
        "identity-dispositions.jsonl",
        "relation-dispositions.jsonl",
    ):
        write(align / name, [])
    raw = write("response.json", {})
    if bad_quote:
        bindings["a"]["quote"]["literalExcerpt"] = "other"
    if bad_context:
        bindings["stub"]["source"]["line"] += 1
    binding = write("binding.json", dict(evidence=bindings))
    support = dict(
        signature="C-P34",
        citedEndpoints=[["a"], ["b"]],
        projectedCitedOccurrences=[["a"], ["b"]],
        evidence=[dict(alias=o, binding=bindings[o]) for o in ("a", "b", "stub")],
        sourceBinding=str(binding),
        rawResponse=str(raw),
    )
    write(align / d.REL, [dict(subject="a", predicate="hasComponent", object="b", support=[support])])
    final = package(frames, [raw, binding, decisions])
    dedup = package(
        d.ROOT,
        [final, candidates, component, d.BASE, doc, *PUBLICATION_UNITS, old, sidecar, deriv, version],
        originalProvenance=dict(
            frames=str(frames), snapshot=str(old), native=str(sidecar), derivations=str(deriv)
        ),
    )
    write(
        prod.ROOT / "groups.jsonl",
        [
            dict(
                group="g",
                canonical="G",
                members=["c", "d"],
                disposition="materialized",
                authority=group["authority"],
                source=dict(file=str(align / d.AUTO), line=1),
            )
        ],
    )
    write(
        prod.ROOT / "relations.jsonl",
        [
            dict(
                triple=["a", "hasComponent", "b"],
                disposition="materialized",
                edge="e",
                source=dict(file=str(align / d.REL), line=1),
            )
        ],
    )
    write(
        prod.ROOT / "quality-decisions.jsonl",
        [
            dict(
                target="g",
                disposition="refine_preferred_label",
                affected=["g"],
                citations={
                    "E2": dict(
                        occurrence="p",
                        source=bindings["p"]["source"],
                        pointer=pointer,
                        evidenceRecordSha256=token(alpha),
                        start=0,
                        end=5,
                    ),
                    "E1": dict(
                        occurrence="c",
                        source=bindings["c"]["source"],
                        pointer=pointer,
                        evidenceRecordSha256=token(alpha),
                        start=0,
                        end=5,
                    ),
                },
                finding=dict(proposedPreferredLabel="Canonical"),
            )
        ],
    )
    nodes.append({"id": "G", "class": "Tool", "preferredLabel": "Canonical"})
    edges.extend(
        dict(id=o + "G", source=o, target="G", relation="consolidatesTo", inventoryId="D-16") for o in "cd"
    )
    write(prod.ROOT / "snapshot.json", dict(nodes=nodes, edges=edges))
    return sha(package(prod.ROOT, [dedup, step.SPEC]))


class AssemblyTests(TestCase):
    """Exercise the public build and lookup boundary without using any corpus data."""

    def setUp(self):
        """Isolate every synthetic package and retain the real ontology signatures."""
        spec = step.SPEC.read_bytes()
        authority = historical.AUTHORITY.read_bytes()
        self.enterContext(chdir(self.enterContext(TemporaryDirectory())))
        step.SPEC.parent.mkdir(parents=True)
        step.SPEC.write_bytes(spec)
        historical.AUTHORITY.parent.mkdir(parents=True)
        historical.AUTHORITY.write_bytes(authority)

    def test_historical_duplicate_derivation(self):
        """Join the producer's calculated ID before projecting, preserving suppressed history separately."""
        with patch.object(step, "CHECKPOINT", fixture(alias_case="duplicate")):
            before = (prod.ROOT / "snapshot.json").read_bytes()
            _, duplicate, suppressed = d.rows(Path("original/derived.jsonl"))
            self.assertEqual(duplicate["disposition"], "duplicate")
            self.assertNotIn(
                duplicate["edgeID"], {e["id"] for e in prod.load(Path("original/snapshot.json"))["edges"]}
            )
            self.assertTrue(step.build()["complete"])
        self.assertEqual((ROOT / "snapshot.json").read_bytes(), before)
        with Assembly() as reader:
            native, emitted, additional = reader.lookup("edges", "derived")
            self.assertEqual((native["route"], native["original"]), ("native", "existing"))
            self.assertEqual(emitted["record"]["disposition"], "emitted")
            self.assertEqual(additional["record"], duplicate)
            self.assertEqual(
                additional["binding"],
                dict(
                    calculatedEdgeID=duplicate["edgeID"], originalEdgeID="existing", retainedEdgeID="derived"
                ),
            )
            self.assertEqual(additional["mapping"], native["mapping"])
            self.assertEqual([s["route"] for s in reader.lookup("edges", "det")], ["deterministic"])
            prior, archived = reader.lookup("suppressed", "weak")
            self.assertEqual(prior["mapping"]["disposition"], "precedence_suppressed")
            self.assertEqual(archived["record"], suppressed)
            self.assertIsNone(archived["binding"]["retainedEdgeID"])

    def assert_binding_failure(self, case, cause):
        """Confirm that an unresolved ledger ID blocks publication as complete."""
        with patch.object(step, "CHECKPOINT", fixture(alias_case=case)):
            self.assertFalse(step.build()["complete"])
        (problem,) = d.rows(ROOT / "unresolved.jsonl")
        self.assertIn(cause, problem["cause"])

    def test_unknown_duplicate_alias(self):
        """Reject unbound IDs."""
        self.assert_binding_failure("unknown", "UNKNOWN_DUPLICATE_ALIAS")

    def test_ambiguous_duplicate_alias(self):
        """Even two originals projecting to one edge cannot establish a unique binding."""
        self.assert_binding_failure("ambiguous", "AMBIGUOUS_DUPLICATE_ALIAS")

    def test_absent_emitted_edge(self):
        """Never apply alias resolution to a missing emitted edge."""
        self.assert_binding_failure("absent_emitted", "MISSING_EMITTED_EDGE")

    def test_round_trip(self):
        """Preserve all graph bytes and find all independent original supports."""
        with patch.object(step, "CHECKPOINT", fixture()):
            summary = step.build()
            self.assertTrue(summary["complete"])
            self.assertEqual(summary["resolved"], {"nodes": 7, "edges": 5})
            with self.assertRaisesRegex(ValueError, "FRESH_OUTPUT"):
                step.build()
        self.assertEqual((ROOT / "snapshot.json").read_bytes(), (prod.ROOT / "snapshot.json").read_bytes())
        with Assembly() as package_reader:
            self.assertEqual(package_reader.graph(), prod.load(prod.ROOT / "snapshot.json"))
            lookup = package_reader.lookup
            self.assertEqual([s["original"] for s in lookup("nodes", "a")], ["a", "copy"])
            self.assertEqual(lookup("nodes", "stub")[0]["declaringPapers"], {"paper": "p"})
            self.assertEqual(lookup("edges", "det")[0]["route"], "deterministic")
            self.assertEqual(lookup("edges", "derived")[0]["route"], "derived")
            supports = lookup("edges", "e")
            self.assertEqual([s["route"] for s in supports], ["native", "native", "typed"])
            self.assertEqual(supports[0]["spans"][0][1:3], [0, 19])
            self.assertEqual([c["original"] for c in supports[2]["citations"]], ["a", "b", "stub"])
            (link,) = lookup("edges", "cG")
            self.assertEqual(link["route"], "membership")
            self.assertEqual(link["frame"]["groupID"], "g")
            self.assertNotIn("members", link)
            label, group = lookup("nodes", "G")
            self.assertEqual(label["citations"]["E2"]["original"], "p")
            self.assertEqual(supports[2]["frame"]["support"][0]["projectedCitedOccurrences"], [["a"], ["b"]])
            self.assertEqual(label["route"], "label")
            self.assertEqual(label["citations"]["E1"]["original"], "c")
            self.assertEqual(set(group["members"]), {"c", "d"})
            with self.assertRaises(KeyError):
                lookup("edges", "weak")
        (ROOT / "snapshot.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "OUTPUT_DRIFT"):
            Assembly()

    def test_missing_extra_assertion_support(self):
        """An endpoint, another original and a typed decision cannot replace missing evidence."""
        with patch.object(step, "CHECKPOINT", fixture(missing=True)):
            self.assertFalse(step.build()["complete"])
        (problem,) = d.rows(ROOT / "unresolved.jsonl")
        self.assertEqual((problem["id"], problem["original"]), ("e", "duplicate"))
        self.assertIn("MISSING_NATIVE_EVIDENCE", problem["cause"])
        with self.assertRaisesRegex(ValueError, "INCOMPLETE"):
            Assembly()

    def test_unresolved_reused_prediction(self):
        """A valid native assertion cannot mask an altered directed witness."""
        with patch.object(step, "CHECKPOINT", fixture(bad_quote=True)):
            self.assertFalse(step.build()["complete"])
        (problem,) = d.rows(ROOT / "unresolved.jsonl")
        self.assertEqual(problem["id"], "e")
        self.assertIn("CITATION_TEXT_DRIFT", problem["cause"])

    def test_invalid_context_pointer(self):
        """A context-only citation still requires the exact pinned record location."""
        with patch.object(step, "CHECKPOINT", fixture(bad_context=True)):
            self.assertFalse(step.build()["complete"])
        (problem,) = d.rows(ROOT / "unresolved.jsonl")
        self.assertIn("CITATION_SOURCE_DRIFT", problem["cause"])

    def test_null_creator_locator(self):
        """The raw JSON omission, empty XML element and Phase A null remain distinct."""
        resource = provenance.RESOURCE
        raw = Path("data/raw/datasets") / resource
        item = dict(creator_order=14, organization="Team")
        write(raw / "meta_dump.json", dict(creators=[{}] * 13 + [item]))
        (raw / "raw_metadata.xml").write_text(
            '<root><dc:creator xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:h="https://www.hydroshare.org/terms/">'
            '<Description xmlns="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><h:creatorOrder>14</h:creatorOrder>'
            "<h:organization>Team</h:organization><h:name/></Description></dc:creator></root>"
        )
        evidence = provenance.hydro.make_evidence(resource, None, "creators[13]").to_dict()
        person = {
            "id": provenance.PERSON,
            "class": "Person",
            "inventoryId": "A-AG01",
            "attributes": {"identifierRegime": "name-key"},
            "evidence": evidence,
        }
        edge = dict(
            id=provenance.CREATOR_EDGE,
            source=resource,
            target=provenance.PERSON,
            relation="hasCreator",
            inventoryId="C-D03",
            attributes=dict(creatorOrder=14),
            evidence=evidence,
        )

        def resolve(record, creator):
            """Bind synthetic bytes to a test-only digest."""
            corpus = provenance.CORPUS
            corpus.parent.mkdir(parents=True, exist_ok=True)
            corpus.write_text(json.dumps([dict(resource_id=resource, creators=[{}] * 13 + [creator])]))
            pin = step.Inputs.__new__(step.Inputs)
            pin.expected, pin.used = {}, {}
            with patch.object(provenance, "CORPUS_SHA", sha(corpus)):
                return provenance.deterministic(record, "hydroshare", {}, pin)

        for record in (person, edge):
            result = resolve(record, dict(item, name=None))
            self.assertEqual(result["record"]["evidence"]["evidenceText"], "")
            locator = result["locator"]
            self.assertEqual(
                [locator[k]["state"] for k in ("source", "rawMetadata", "rawXML")],
                ["null", "absent", "empty_element"],
            )
        for invalid in (item, dict(item, name="")):
            with self.assertRaisesRegex(ValueError, "CREATOR_DECLARATION_DRIFT"):
                resolve(person, invalid)
        with self.assertRaisesRegex(ValueError, "CREATOR_RECORD_DRIFT"):
            resolve(
                dict(edge, evidence=dict(evidence, sourceLocation=resource + ":creators[12]")),
                dict(item, name=None),
            )
        with self.assertRaisesRegex(ValueError, "MISSING_DETERMINISTIC_EVIDENCE"):
            resolve(dict(person, id="other"), dict(item, name=None))

    def test_missing_document(self):
        """Report connected, canonical and derived IDs when source bytes disappear."""
        with patch.object(step, "CHECKPOINT", fixture()):
            Path("test.md").unlink()
            self.assertFalse(step.build()["complete"])
        ids = {r["id"] for r in d.rows(ROOT / "unresolved.jsonl")}
        self.assertTrue({"a", "e", "G", "derived", "cG"} <= ids)

    def test_pin_drift(self):
        """A changed mapping fails before a package is published."""
        with patch.object(step, "CHECKPOINT", fixture()):
            (d.ROOT / "graph/node-mapping.jsonl").write_text("")
            with self.assertRaisesRegex(ValueError, "INPUT_HASH_DRIFT"):
                step.build()
        self.assertFalse(ROOT.exists())

    def test_signatures_and_endpoints(self):
        """Reject missing endpoints and predicate drift independently."""
        sig = step.Signatures(yaml.safe_load(step.SPEC.read_bytes()))
        graph = dict(
            nodes=[{"id": "a", "class": "Tool"}],
            edges=[dict(id="e", source="a", target="b", inventoryId="C-P34", relation="bad")],
        )
        with self.assertRaisesRegex(ValueError, "does not resolve"):
            step.validate(graph, sig)
        graph["edges"][0]["target"] = "a"
        with self.assertRaisesRegex(ValueError, "SIGNATURE"):
            step.validate(graph, sig)

    def test_owner_and_construction_input(self):
        """Check the original request and source coordinates for each owner family."""
        publication()
        quote = "Beta"
        revision = digest(quote)
        evidence = dict(
            sourceUnitID="unit",
            evidenceText=quote,
            evidenceHash=revision,
            startOffsetInAuthority=10,
            endOffsetInAuthority=14,
            authorityTextSha256=revision,
        )
        unit = dict(sourceUnitID="unit", text=quote, startOffsetInAuthority=10, authorityTextSha256=revision)
        request = dict(owner=dict(endpointID="owner"), sourceUnits=[unit])
        cases = dict(
            github=dict(frozenCommitSha="commit", path="README.md"),
            hydroshare=dict(snapshotID="snapshot", sourceField="abstract"),
            ciroh_hub=dict(canonical_url="https://example.org/", content_sha256=revision),
        )
        for family, fields in cases.items():
            e = dict(evidence, artifactFamily=family, **fields)
            assertion = dict(boundEvidence=[e])
            view = dict(
                projectionSha256="projection",
                derivedConstructionInput=dict(assertions=[assertion]),
                originalReplay=dict(requestResult=dict(request=request)),
            )
            owner = write(
                f"{family}.json", dict(groupReports=[dict(requestID="r", nativeValidationView=view)])
            )
            pr = dict(path=str(owner), sha256=sha(owner), family=family, requestID="r")
            sources = step.Sources(lambda path, expected=None: path)
            row = dict(nativeRecord=assertion, nativeRecordSha256=token(assertion), provenance=pr)
            result = provenance.native(row, sources, None)
            self.assertEqual(result["spans"][0][1:3], [10, 14])
            part = dict(assertion=assertion, requestID="r", requiredAcceptedProjectionSha256="projection")
            derived = dict(
                derivationVersion="v",
                disposition="emitted",
                rule="D26-" + family,
                evidence=[e],
                provenance=dict(ownerReportSha256=sha(owner), constructionInputs=[part]),
            )
            self.assertEqual(
                provenance.derived(derived, sources, {sha(owner): str(owner)}, "v")["spans"], result["spans"]
            )
            with self.assertRaisesRegex(ValueError, "AUTHORITY_SPAN_DRIFT"):
                sources.span(dict(e, startOffsetInAuthority=11), pr)

    def test_discourse_pair(self):
        """Keep the paired construction evidence rather than flattening the two roles."""
        _, alpha, _, sentence = publication()
        pr = dict(family="publications")
        row = dict(
            derivationVersion="v",
            disposition="emitted",
            rule="D26-discourse",
            evidence=[dict(discourseEvidence=sentence, entityEvidence=alpha)],
            provenance=dict(discourse=pr, entity=pr),
        )
        sources = step.Sources(lambda path, expected=None: path)
        (pair,) = provenance.derived(row, sources, {}, "v")["spans"]
        self.assertEqual(pair["discourse"][1:3], [0, 19])
        self.assertEqual(pair["entity"][1:3], [0, 5])

    def test_vocabulary_authority(self):
        """Check the saved scheme without calling the historical seed generator."""
        purpose = provenance.purposes
        key, label, definition = purpose.CATEGORIES[0]
        scheme = dict(contractID=purpose.CONTRACT, schemeID=purpose.SCHEME, schemeVersion=purpose.VERSION)
        seed = dict(scheme, categoryKey=key, label=label, definition=definition, nodeID="seed")
        path = write("src/extraction/llm/coderepos/purpose_validation.py", seed)
        pin = step.Inputs.__new__(step.Inputs)
        pin.expected = {str(path): sha(path)}
        pin.used = {}
        row = dict(
            kind="nodes",
            graphID="seed",
            nativeRecord=seed,
            nativeRecordSha256=token(seed),
            provenance=dict(scheme, origin="controlled_vocabulary_seed", authority=str(path)),
        )
        result = provenance.native(row, None, pin)
        self.assertEqual(result["vocabulary"]["sha256"], sha(path))
        self.assertNotIn("spans", result)
        row["provenance"]["schemeVersion"] = "wrong"
        with self.assertRaisesRegex(ValueError, "VOCABULARY_DRIFT"):
            provenance.native(row, None, pin)
