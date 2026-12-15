# Step 15 offline source navigation v1

The parent is the researcher-verified [source-links/v1](study2_step15_source_links.md) package at commit `54055722790f2b7cf9a552bf43eb2aab14c6c174`. Its manifest SHA-256 is `10cb6b0dd4c2fbde73ef785edc5bb7e5e09b2a735e913b85f102601b2b43da16`. Keep assembly v1, assembly v2 and source-links/v1 intact.

## Researcher terminal

Use the repository root and the existing `multigranular-kg` environment. Keep the accepted local packages, v2 inputs, Step 14 node mapping, Phase A inventories, deterministic graphs, owner reports, vocabulary authority, publication unit inventories and original Markdown files available. Build requires a fresh `var/study2_step15/source-navigation/v1/` and space for a copy of the graph and index plus the audit ledgers.

```sh
python -m src.assembly.navigation build
python -m src.assembly.navigation verify
```

Both commands run offline. Verification replays the bindings and paths from the pinned parent, compares every graph record and ordered support payload including suppressions, and checks the new lookup entries. Input or binding drift fails closed. Unresolved navigation produces an incomplete package and a nonzero exit. Review `bindings.jsonl` for unresolved rows. The reader rejects incomplete packages.

## Documentary rule

The registry joins Phase A inventory entries to the original curated deterministic records and Step 14 representatives. The inventory hashes are explicit pins for this derivative. HydroShare also has an inherited v2 inventory pin. A referenced or local Paper or Repository does not become a source through its class. GitHub metadata and commit-specific file aliases resolve to the same curated repository. A HydroShare resource may retain an earlier declaration by another resource. Its own inventory membership and that declaration are separate bindings.

Every retained occurrence, including absorbed originals and connected entities, is checked against its actual sources. Native quotes are replayed through the assembly resolver. Publication declarations keep each declaring Paper. The path search accepts an incident assertion supported by that owner. Further hops follow parent-to-child structural relations listed in `navigation.STRUCTURAL` or a frozen Step 13 discourse containment proof. Each hop needs its own assertion support for the same owner and revision. Traversal stops at other corpus roots. Alignment predictions and arbitrary semantic walks cannot provide access. Canonicals delegate to each member through the existing reverse traversal of `consolidatesTo`.

For a missing entity–owner path, select one verified passage in parent support order. A publication declaration with a line interval must resolve uniquely inside that interval in its pinned document. Materialize only the following pattern under ontology v0.1.9.

```text
retained entity ──hasEvidence──▶ EvidenceSpan ◀──hasEvidence── exact source artifact
```

Both edges use PROV-R1. The entity assertion comes from the accepted occurrence. The owner assertion comes from the verified source binding for that fragment. A-PROV01 IDs hash the document identity and revision, half-open offsets and literal text digest. Exact fragments and owner links can be shared. The declared data property `sourceArtifact` stays on the span alongside the location, text, method and version. No publication identity or new scientific relation follows.

The Hub release note at `https://hub.ciroh.org/release-notes/v20250829` binds the local Paper to offsets 779–854. Its prior `NO_PUBLICATION_LINK_DOI_OR_CITATION` remains in the inherited delta and summary. Neither `referencePublication` nor `mentions` is issued for this occurrence.

Vocabulary entries, source configuration and deterministic metadata with explicit field locators remain authority cases. The null creator retains the structured distinction between absent, null and empty XML values even when its owner edge already exists. Missing textual proof cannot be replaced with a metadata exception.

## Audit

- `bindings.jsonl` gives inventory references, retained entity–owner pairs and path witnesses. Each path lists edge ID and parent SQLite support row ID in entity-to-owner order. A null row ID points to the new proof via the one-based `deltaLine`. Canonical rows list membership edges and member IDs for following their own bindings.
- `provenance-delta.jsonl` records each bridge with the exact parent row, original evidence, source inventory pointer, span and both directed records. Counts use unique graph IDs. The inherited `edge-delta.jsonl` stays byte-identical.
- `summary.json` separates inherited and final counts, unique spans and links, graph paths, inventory roots, authority-only bindings, canonical delegation, unresolved navigation and historical semantic holds. A structured locator can accompany a graph path. These categories do not form a node count.
- Open `Assembly(Path("var/study2_step15/source-navigation/v1/"))` as a context manager. Use `lookup("nodes", id)` or `lookup("edges", id)` for direct support. New entries have route `navigation` and role `fragment`, `entity_occurrence` or `document_owner`. The manifest pins the parent index used for row references.

The researcher verified and accepted this offline package with 203,603 nodes, 332,490 edges and zero unresolved navigation bindings. The [Neo4j upgrade and independent verification](study2_step15_neo4j.md) remain pending.
