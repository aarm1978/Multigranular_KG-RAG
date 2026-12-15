# Step 15 Neo4j import and verification

The historical v2 input is `var/study2_step15/assembly/v2/`. The CLI checks manifest SHA-256 `da1874c7a350996ca76a5438c1396800198d9346dc7a8eaac57ce92917e356e4`, then opens that explicit path with [Assembly](study2_step15_assembly.md). The reader verifies completeness and output hashes. The importer checks ontology v0.1.9, IDs, endpoints and counts. Preserve both the failed v1 and accepted v2 packages.

## Researcher terminal

Use the repository root and the existing `multigranular-kg` environment with the Neo4j Python driver 6.4.1. Provide `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` and `NEO4J_DB` through the process environment or ignored root `.env` file. Process values take precedence. The database must already exist and `NEO4J_DB` must equal `multigranularkg`. The session selects that database explicitly. Keep credentials private.

Use a dedicated destination with no concurrent writers. The account needs full graph visibility and permission to show constraints. Import and upgrade also need write access and permission to create node and relationship uniqueness constraints. Both verification commands use a read session. Constraint checks accept the Cypher 5 and 25 uniqueness names without changing the database language.

### Accepted v2 database to source-navigation/v1

Keep both v2 and [source-navigation/v1](study2_step15_navigation.md) on disk. The target is `var/study2_step15/source-navigation/v1/`, pinned to manifest SHA-256 `51a8e054c7d8acc62c833fb7269772badacd00c0a9102731add7dd3b4630dbe3`. Run these commands for the existing researcher-verified v2 database.

```sh
micromamba activate multigranular-kg
python -m src.assembly.neo4j_import upgrade
python -m src.assembly.neo4j_import verify-navigation
```

Before writing, the upgrade checks both local packages, the inherited graph and the ordered support prefix. It scans the whole destination and requires every v2 ID. Each inherited object must exactly match its old or target projection. Additions may already exist only in exact target form. Unknown IDs, duplicate IDs, missing inherited records, unexpected labels, changed directed triples and mixed properties fail preflight.

The upgrade adds missing records and patches inherited properties in place with typed `MATCH` queries. It checks each batch before and after updating in the same transaction. Keep other writers offline throughout. Batches use the same row and byte bounds as the historical loader. After interruption rerun `upgrade`. A fully upgraded rerun checks the graph and constraints without issuing writes.

Both commands print progress and a final JSON summary. Expect exit 0, `status=ok`, `package=source-navigation/v1`, 203,603 nodes and 332,490 relationships.

- From intact v2, expect `added` of 58 EvidenceSpan nodes and 745 relationships (537 source links and 208 hasEvidence links). Expect `updated` of 203,545 nodes and 331,745 relationships for package references and any additional support. A completed rerun reports zero for both categories.
- Independent verification compares every target property, label, ID and directed triple. It checks 204,455 documentary paths against the accepted binding witnesses, 1,657 canonical groups, four source families, 86 authority-only cases and zero isolates. It checks 150 bridges including the residual Hub Paper, 818 reused source-link supports and the three inherited typed reuses. The release note retains its historical citation hold.

### Historical v2 commands

These commands remain scoped to v2. Do not run them against an upgraded database.

```bash
micromamba activate multigranular-kg
python -m src.assembly.neo4j_import import
python -m src.assembly.neo4j_import verify
```

Both commands report progress every 25,000 records and at phase boundaries. Expect exit 0 and a final JSON line with `status=ok`, 203,545 nodes and 331,745 edges. Import reports added counts, both zero on a complete rerun. Verification reports the four families, the exact isolated-node count derived from v2, 1,657 canonical nodes and three reused typed assertions.

Import scans the entire destination before writing. Only an empty graph or an exact subset of this projection is eligible. Each observed class label and directed predicate type gets an `id` uniqueness constraint. The scans also reject duplicate IDs across labels or types within each collection. Batches are ordered by schema signature and ID, with nodes first. Each transaction merges up to 250 rows targeting 4 MiB of encoded properties, keeping oversized individual records intact. Only newly created records receive properties. Each batch is compared before commit. An interrupted load can be resumed with the same import command. A mismatch exits nonzero. Investigate it before retrying. The historical import never clears the database or updates versions.

Verification compares every ID, physical label, predicate, directed endpoint and property against a fresh projection. It checks constraints, family source access, isolated IDs, actual member-to-canonical paths and reused relationship support.

## Property contract

- Each node has its inherited class label, including the historical `File` spelling. Each relationship has its inherited predicate as its type. Both carry `id`, `inventoryId` and `preferredLabel` where present. Query scalar attributes with simple identifier names as `attr_<name>`. The prefix prevents metadata collisions.
- `recordJson` preserves the whole graph record. `supportJson` preserves the ordered direct supports, original evidence, hashes, mappings, bindings and decisions. JSON uses sorted keys, UTF-8, compact separators and original array order, including nulls. The canonical member expansion is available through the original `consolidatesTo` paths and assembly lookup.
- `supportRoutes`, `supportCount`, `sourceIds`, `sourceLocations`, `sourceFamilies`, `evidenceTexts` and `extractionMethods` expose queryable summaries where available. Text multiplicity is preserved. Other lists contain distinct values. Use `supportJson` for associations. Native records use the LLM route, derived records retain their rule, and alignment decisions carry their authority. Relationship evidence comes only from that assertion's lookup, including additional support on reused triples.
- The inherited HydroShare sentinel and creator edge preserve empty evidence and `locatorJson` with the three recorded source states. Vocabulary seeds retain scheme and authority properties. Neither route supplies invented text.
- `assemblyManifestSha256`, `assemblyVersion` and `importFormat` track the projection on every record. Decode `assemblyRef` as JSON `[packagePath, collection, id]` and call `package.lookup(collection, id)` on that package for the complete record.

```cypher
MATCH (member)-[link:consolidatesTo]->(canonical)
WHERE canonical.id = $canonicalId
RETURN member.id, member.sourceIds, member.sourceLocations, member.evidenceTexts,
       link.assemblyRef, canonical.preferredLabel
```

## Evidence readback

The target retains the complete ordered `supportJson` on each object. A `source_link` entry binds the assertion ID, directed endpoints, rule and disposition to `record.support`, including its original owner, evidence, spans or publication declaration. A `navigation` entry binds one role to the entity, owner, literal quote, document identity, revision hashes and offsets. The three roles are `fragment`, `entity_occurrence` and `document_owner`. For shared spans the aligned arrays `evidenceRoles`, `evidenceEntities`, `evidenceOwners` and `evidenceTexts` preserve repeated proofs.

This query pairs the entity and owner links for the residual Hub Paper using stored properties only.

```cypher
MATCH (p:Paper)-[a:hasEvidence]->(s:EvidenceSpan)<-[b:hasEvidence]-(page:DocumentationPage)
WHERE p.id = 'ciroh_hub:local:e4e53b510ba6097e3f3aa713cb4992dc815859fbc24dd33f2e3e39710b725a90'
  AND page.id = 'hub:page:70d3e8184b17cd5ab0f4'
  AND p.id IN b.evidenceEntities AND page.id IN a.evidenceOwners
RETURN p.id, page.id, s.attr_evidenceText, a.supportJson, b.supportJson
```

For any returned `properties(n)` or `properties(r)`, `src.assembly.neo4j_readback.recover(props)` yields ordered (support, role, evidence) triples. The verifier independently decodes the database scan, checks literal multiplicity, assertion associations, span hashes and proof pairing without following any file or `assemblyRef`. It separately uses the pinned target as the reference for exact projection comparison and path verification. Structured locator and vocabulary authorities remain available without manufactured quotes.

Run `python -m unittest tests.test_step15_neo4j tests.test_step15_neo4j_upgrade` for the focused offline contracts using an in-memory driver substitute.
