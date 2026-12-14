# Step 15 Neo4j import and verification

The accepted offline input is `var/study2_step15/assembly/v2/`. The CLI checks manifest SHA-256 `da1874c7a350996ca76a5438c1396800198d9346dc7a8eaac57ce92917e356e4`, then opens that explicit path with [Assembly](study2_step15_assembly.md). The reader verifies completeness and output hashes. The importer checks ontology v0.1.9, IDs, endpoints and counts. Preserve both the failed v1 and accepted v2 packages.

## Researcher terminal

Use the repository root and the existing `multigranular-kg` environment with the Neo4j Python driver 6.4.1. Provide `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` and `NEO4J_DB` through the process environment or ignored root `.env` file. Process values take precedence. The database must already exist and `NEO4J_DB` must equal `multigranularkg`. The session selects that database explicitly. Keep credentials private.

Use a dedicated destination with no concurrent writers. The account needs full graph visibility and permission to show constraints. Import also needs write access and permission to create node and relationship uniqueness constraints. Verification uses a read session.

```bash
micromamba activate multigranular-kg
python -m src.assembly.neo4j_import import
python -m src.assembly.neo4j_import verify
```

Both commands report progress every 25,000 records and at phase boundaries. Expect exit 0 and a final JSON line with `status=ok`, 203,545 nodes and 331,745 edges. Import reports added counts, both zero on a complete rerun. Verification reports the four families, the exact isolated-node count derived from v2, 1,657 canonical nodes and three reused typed assertions.

Import scans the entire destination before writing. Only an empty graph or an exact subset of this projection is eligible. Each observed class label and directed predicate type gets an `id` uniqueness constraint. The scans also reject duplicate IDs across labels or types within each collection. Batches are ordered by schema signature and ID, with nodes first. Each transaction merges up to 250 rows targeting 4 MiB of encoded properties, keeping oversized individual records intact. Only newly created records receive properties. Each batch is compared before commit. An interrupted load can be resumed with the same import command. A mismatch exits nonzero. Investigate it before retrying. There is no database clearing or cross-version update.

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

Run the offline contracts with `python -m unittest discover -s tests -p 'test_step15_neo4j.py' -v`. They use an in-memory driver substitute.
