# Step 15 offline assembly

## Step 15 CLOSED / ACCEPTED (2026-12-14)

The final assembly is [source-navigation/v1](study2_step15_navigation.md) at `var/study2_step15/source-navigation/v1/`. The operational Neo4j database `multigranularkg` and the [interoperable RDF representation](study2_step15_rdf.md) at `var/study2_step15/rdf/v1/` both preserve its 203,603 nodes and 332,490 directed edges.

Navigation closed with zero unresolved bindings, 204,455 documentary paths including 150 bridges, and 1,657 canonicals reached through members. The 86 authority-only cases comprise 78 metadata, six vocabulary and two configuration bindings. The Hub Paper’s EvidenceSpan bridge establishes documentary access while preserving `NO_PUBLICATION_LINK_DOI_OR_CITATION`. Both representations retain the recorded evidence and its associations for independent readback. Full source documents remain in the separate corpus.

The [versioned Neo4j upgrade](study2_step15_neo4j.md) supports one pinned transition from assembly/v2 to source-navigation/v1. It checks inherited records, resumes exact old/target mixtures, adds 58 nodes and 745 relationships and updates provenance in place. A completed rerun writes nothing. New corpus versions still require explicit preparation and validation. General automatic reingestion is outside this capability.

The final assembly manifest pin and its recorded output hashes follow.

| File | SHA-256 |
|---|---|
| `manifest.json` | `51a8e054c7d8acc62c833fb7269772badacd00c0a9102731add7dd3b4630dbe3` |
| `bindings.jsonl` | `2f6928791c6aff6e1de53cc7eb51877dba88cfb8034f264729579fe15c0d9bb3` |
| `edge-delta.jsonl` | `f6f242d55f602d582a4213a1ffb18132e2fdac464679c7dffd63cc686776dc35` |
| `provenance-delta.jsonl` | `0322dd3a9f5fb782fdf7eca485c52749df05a66a01a3fbdc18742875e35a26d9` |
| `provenance.sqlite3` | `913c105135a35ea1f05a370c9f3e75fa171e9362cdae8e99c7e25403c278c307` |
| `snapshot.json` | `f246e3a5ff8cf0652b8e70ac09210da9ba1bf58181f58b9513d1ffd0b934704b` |
| `summary.json` | `d268a45e85a76f144ca8b07673bb0b92868e8e9e2e5a97035eef2ac3247e3ab7` |

## Historical assembly attempts

Preserve the failed assembly/v1 and the accepted assembly/v2 baseline (203,545 nodes, 331,745 edges and zero unresolved records). Both use assembly format 1. The rebuild and lookup instructions below describe that historical baseline before source-links/v1 and source-navigation/v1.

The input is the accepted Step 14 production derivative at `3f857c409af47328b55198f0d77d5ea0e3ae5ccf`. The assembler checks the production manifest against its frozen SHA-256 and follows the pins for the files it consumes. It uses ontology v0.1.9, the [evidence policy in §§3.4–3.5](ontology_formalization.md#34-provenance-first-scope-of-the-evidence-constraint) and the [source-local mapping contract](study2_step14_extraction_deduplication.md). It makes no semantic decisions, provider calls, backend writes or measurements.

## Independent offline rebuild

Run from the repository root in the existing `multigranular-kg` micromamba environment. Keep the local Step 14 materialized, deduplicated and original alignment packages, referenced decisions, bindings and candidate records, Step 13 v3/v4 manifests and sidecars, owner reports, publication units and raw documents, and the four deterministic component files at their pinned paths. Allow space for the snapshot and compressed support index. The destination must be absent.

```bash
micromamba activate multigranular-kg
python -m src.assembly.step15 build --output var/study2_step15/assembly/replay/
```

Use a fresh ignored directory under `var/` for any separately authorized rebuild. Import uses the existing accepted package.

- `snapshot.json` is byte-identical to the accepted graph. Graph checks cover the source derivative, endpoints, IDs and signatures.
- `provenance.sqlite3` stores original support records and resolved locations by graph collection and ID. No database service is required.
- `manifest.json` records the package version, ontology version, consumed input hashes and output hashes. Mapping and disposition ledgers remain at their original hash-pinned paths. Suppressed and withheld decisions contribute no assertion evidence.
- `summary.json` gives coverage and support counts. A record-level resolution failure produces `unresolved.jsonl` with IDs and causes, sets `complete=false` and exits nonzero. Structural or required package input failures abort publication. A complete package records successful assembly checks only. Step 15 remains open.

## Consumer interface

```python
from pathlib import Path
from src.assembly import Assembly

with Assembly(Path("var/study2_step15/assembly/v2")) as package:
    graph = package.graph()
    node_support = package.lookup("nodes", graph["nodes"][0]["id"])
    edge_support = package.lookup("edges", graph["edges"][0]["id"])
```

Open once per run. The reader checks completeness and output hashes, opens the index read-only and raises `KeyError` for unknown IDs. Each lookup returns a list. Each entry has a `route`, an `authority` with file, SHA-256 and one-based line or JSON pointer, and the original `record`. Source-local entries retain their original ID and mapping location. Resolve any additional file references against `package.manifest["inputHashes"]`.

- Deterministic records preserve inline evidence, lineage and declarations. Publication stubs retain declaring Paper IDs. Vocabulary seeds use the pinned category and scheme version.
- Native and derived records retain their own evidence. `spans` uses the Step 14 `Sources.span` layout of document identity and revision, start, exclusive end and quote SHA-256. Discourse containment preserves both named roles.
- Canonicals expand `members` by accepted representative ID. Membership edges return the group decision. Typed assertions retain the frame and directed citations alongside any other support for that edge. Quality decisions and label refinements remain distinct. Never substitute endpoint records for assertion evidence.

The subsequent Neo4j importer should reuse existing environment-variable handling for `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` and `NEO4J_DB`. Explicitly select `multigranularkg` as the destination database. Never print or commit credentials. Neither backend adapter runs here.

Run the short offline tests with `python -m unittest discover -s tests -p 'test_step15_assembly.py' -v`.
