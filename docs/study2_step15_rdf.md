# Step 15 offline RDF export

## Step 15 CLOSED / ACCEPTED (2026-12-14)

The researcher ran build and verify from `a514033a1f75d2ed8f73d7d09f797bd42a6ef23b` with RDFLib 7.6.0. Both returned `status=ok` and exit 0. The accepted interoperable package at `var/study2_step15/rdf/v1/` and the operational Neo4j database `multigranularkg` match the [final assembly](study2_step15_assembly.md) at `var/study2_step15/source-navigation/v1/` (manifest SHA-256 `51a8e054c7d8acc62c833fb7269772badacd00c0a9102731add7dd3b4630dbe3`).

| Scope | Accepted count |
|---|---:|
| Original KG nodes | 203,603 |
| Original KG directed edges | 332,490 |
| Attribute resources | 452,485 |
| Support resources | 563,587 |
| Direct evidence items | 701,227 |
| Review evidence items | 169 |
| Total auxiliary RDF resources | 1,717,468 |
| Total N-Quads statements | 17,522,856 |

RDF counts each direct evidence item, including declarations without a text field. Neo4j `literalOccurrences` counts occurrences of string-valued `evidenceText` in direct evidence. Repetitions count individually. The 169 review items remain separate from direct support.

The RDF alone preserves recorded evidence, source bindings and assertion associations. It does not embed the entire corpus. The 86 authority-only cases retain their locators. The Hub Paper retains its documentary bridge and bibliographic hold `NO_PUBLICATION_LINK_DOI_OR_CITATION`.

The RDF manifest pin and its recorded output hashes follow.

| File | SHA-256 |
|---|---|
| `manifest.json` | `10ab2235db219de3633c35e6bc2e5fcf270427ae2f7725b14a758f1e594705f7` |
| `ciroh_ontology.owl` | `cf318846d977f894dad1caa07d390e2ac2253bd2a6f8ecd1e1e43058891dc89a` |
| `data.nq` | `ddafd451770423c0accd470cef5aaecc99d639299234fd6c76ea2a61c33d9891` |
| `summary.json` | `e1f8a151667d599cfea4ac794a24d1247da2fc5945c2c05021d67b2d1f9c6164` |

## Historical execution commands

Preserve the accepted output directory. These commands document the accepted run. From the repository root, keep the accepted [source-navigation/v1](study2_step15_navigation.md) package available. Use the existing environment with RDFLib 7.6.0. Allow space for uncompressed UTF-8 N-Quads including complete evidence and repeated supports.

```sh
micromamba activate multigranular-kg
python -m src.assembly.rdf build
python -m src.assembly.rdf verify
```

Build requires a fresh `var/study2_step15/rdf/v1/`. It stages `data.nq`, a byte-identical `ciroh_ontology.owl`, `summary.json` and `manifest.json` together. Both commands check the navigation manifest against `NAVIGATION`, open the hash-verified Assembly and validate signatures against the pinned v0.1.9 spec. The manifest records the navigation, spec, OWL and output hashes. No imports are fetched.

Both commands report progress every 20,000 records. The separate auxiliary count covers attribute, support, direct evidence and review evidence resources. Quad counts exclude comments and the separate OWL. Verification independently parses the emitted terms, including graph names, types, typed attributes, directed triples, proof roles, associations, ordinals, literal values and exact JSON. It rejects missing, extra or duplicate quads. Both commands hold the accepted snapshot in memory and stream proofs one record at a time. Preserve snapshot order and the `# end` record delimiters for package verification.

## Dataset contract

- Node and assertion IRIs use `urn:ciroh:kg:nodes:` and `urn:ciroh:kg:edges:` followed by the UTF-8 percent-encoded original ID. Package versions do not enter these IRIs.
- `urn:ciroh:kg:nodes` holds types and applicable OWL datatype properties. Frozen OWL inventory annotations and signature aliases resolve class and predicate IRIs. Historical File maps through RepoFile to `https://schema.org/MediaObject`. Variable maps to `ciroh:Variable`. String properties preserve text or use compact JSON for structured values. Boolean properties require a valid boolean lexical value. Null and out-of-domain values stay in metadata.
- Each assertion IRI names exactly one graph containing its directed ontology triple. `consolidatesTo` retains its original meaning. Follow it from members to canonicals and use each member's own proofs. Existing EvidenceSpan nodes retain their domain properties, including literal `sourceArtifact`.
- `urn:ciroh:kg:metadata` holds only technical fields in `urn:ciroh:kg:meta:` (prefix `m:`). Read `m:recordJson` for the complete original record, or query `m:id`, `m:class`, `m:relation`, `m:inventoryId`, `m:preferredLabel` and `m:attribute` with `m:key` and `m:valueJson`. JSON preserves nulls, arrays, structure and scalar types.
- Follow `m:support` in zero-based `m:ordinal` order. Each resource carries its route, authority and complete `m:supportJson` from direct lookup, excluding recursive canonical expansion. Structured locators and vocabulary authorities remain explicit. Each `m:evidence` has its own ordinal, role and `m:itemJson`. Where bound, query literal text, source fields, `m:documentId`, offsets and `m:spanJson` (document with revision, start, end, digest). Citation offsets refer to the cited text. Navigation proofs expose owner and entity IRIs even when a fragment is shared. Quality-review citations use separate `m:reviewEvidence` links.

## SPARQL over the N-Quads alone

The default graph is empty. Use explicit named graphs to preserve assertion identity. A union view supports multi-hop paths across graphs but collapses equal triples and includes metadata unless scoped. Keep the original dataset for evidence joins.

```sparql
PREFIX c: <https://w3id.org/ciroh/ontology#>
SELECT ?member ?canonical ?type WHERE {
  GRAPH ?assertion { ?member c:consolidatesTo ?canonical }
  GRAPH <urn:ciroh:kg:nodes> { ?canonical a ?type }
} LIMIT 20
```

```sparql
PREFIX m: <urn:ciroh:kg:meta:>
SELECT ?id ?s ?p ?o ?i ?j ?role ?text ?owner ?entity WHERE {
  GRAPH ?assertion { ?s ?p ?o }
  GRAPH <urn:ciroh:kg:metadata> {
    ?assertion m:id ?id ; m:support ?support .
    ?support m:ordinal ?i ; m:evidence ?item .
    ?item m:ordinal ?j ; m:role ?role ; m:evidenceText ?text .
    OPTIONAL { ?support m:owner ?owner ; m:entity ?entity }
  }
} ORDER BY ?id ?i ?j LIMIT 20
```
