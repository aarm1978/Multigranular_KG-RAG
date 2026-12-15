# Step 15 offline RDF export

From the repository root, keep the accepted [source-navigation/v1](study2_step15_navigation.md) package available. Use the existing environment with RDFLib 7.6.0. Allow space for uncompressed UTF-8 N-Quads including complete evidence and repeated supports.

```sh
micromamba activate multigranular-kg
python -m src.assembly.rdf build
python -m src.assembly.rdf verify
```

Build requires a fresh `var/study2_step15/rdf/v1/`. It stages `data.nq`, a byte-identical `ciroh_ontology.owl`, `summary.json` and `manifest.json` together. Both commands check the navigation manifest against `NAVIGATION`, open the hash-verified Assembly and validate signatures against the pinned v0.1.9 spec. The manifest records the navigation, spec, OWL and output hashes. No imports are fetched.

Expect progress every 20,000 records, exit 0 and matching final JSON counts with `status=ok`, 203,603 nodes and 332,490 edges. The separate auxiliary count covers attribute, support, direct evidence and review evidence resources. Quad counts exclude comments and the separate OWL. Verification independently parses the emitted terms, including graph names, types, typed attributes, directed triples, proof roles, associations, ordinals, literal values and exact JSON. It rejects missing, extra or duplicate quads. Both commands hold the accepted snapshot in memory and stream proofs one record at a time. Preserve snapshot order and the `# end` record delimiters for package verification.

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
