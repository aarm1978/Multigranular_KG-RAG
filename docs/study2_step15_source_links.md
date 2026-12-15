# Step 15 prospective source links, version 1

This authorization applies only to the offline derivative of [accepted assembly v2](study2_step15_assembly.md). The v2 Neo4j load remains unchanged. No earlier disposition, target inventory, ontology or acceptance decision is revised.

## Researcher terminal

From the repository root, activate `multigranular-kg`. Keep both assembly attempts, the accepted v2 manifest and outputs, and its pinned local dependencies available. These include the Step 14 mapping, native records, owner reports, publication unit inventories and deterministic publication graph. Build requires a fresh destination and space for another snapshot and index.

```sh
python -m src.assembly.source_links build
python -m src.assembly.source_links verify
```

Both commands validate the v2 pin and ontology signatures and resolve evidence offline. Build checks the staged package before publishing `var/study2_step15/source-links/v1/`. Verify independently recomputes the decisions from v2 and compares the snapshot, delta, summary, input pins, ordered inherited support bytes (including suppressed rows), appended supports and lookups. A failed check raises an error. A successful verification establishes reproducibility of the derivative. Step 15 remains open.

## Evidence and precedence

The [ontology v0.1.9](../src/ontology/ontology_spec.yaml), [relationship consumer](study2_step13_relationship_consumer_v0.1.md), frozen [family scopes](../src/extraction/llm/nonpublication_semantic_v041.yaml), publication precedence table and [N10](../src/extraction/deterministic/publication_extraction_mapping.md#n10--referenced-tool) govern the input. The manifest identifies the accepted parent and consumed inputs. The N10 mapping digest is pinned prospectively.

Every eligible accepted occurrence participates regardless of degree. Native evidence must match its accepted projection, hash, original owner, authority revision and literal offsets. Both endpoints follow the Step 14 node mapping. A nearby URL, a node label or a location alone cannot establish a reference.

| Owner | Retained occurrence | Prospective assertion |
|---|---|---|
| Hub page | Repository | C-DC14 for a bound GitHub repository URL, otherwise D-26 |
| Hub page | Tool or Concept | D-26 for Tool, C-DC08 for Concept |
| Hub page | DatasetResource or DatasetMention | C-DC15 for a bound HydroShare resource URL on DatasetResource, otherwise C-DC25 |
| GitHub repository | Repository | C-C27 for a bound repository URL or literal repository name in prose, otherwise D-26 |
| GitHub repository | DatasetResource or Tool | C-C19 for an explicit bound DOI or URL, otherwise D-26 for DatasetResource. C-C22 for Tool |
| HydroShare resource | Variable | D-26. DatasetResource cannot own mentionsVariable |
| Curated Paper | N10 Tool stub | C-P31 per exact source declaration, including every declaring Paper, declaration index and target DOI. No use inference |

A reference uses the quoted target identifier or an unambiguous named repository link. The consumer checks prior decisions before issuing a predicate. Held references can fall back to independently grounded mentions. Generic mentions yield to other relations on the pair in either direction. Specific use, dependency, fork and archive roles take precedence over their weaker alternatives. Existing assertions are never removed. Suppressed proposals retain their evidence and blocker IDs only in the delta. Evidence for a weaker relation never becomes evidence for the blocker.

## Four reviewed Hub records

The three C-DC20 authorizations are restricted by accepted native record hash. Each page body itself gives instructions for the corresponding Procedure. The historical edge targets differ from those occurrences.

| Passage | Prior disposition and prospective decision |
|---|---|
| NETWA VM login, environment activation and Jupyter launch | Held `e-page-jupyter` targeted the Python path procedure. Link the page to `p-jupyter` from its numbered instructions. |
| NGIAB Linux Docker installation, startup and verification | Accepted `hp-linux` targeted `procedure-install-test`. Preserve that assertion and link the Linux subsection to `procedure-linux`. |
| Pantarhei multi-node MPI configuration and submission | Held `has-procedure-multi` targeted the hybrid job. The SBATCH change and submission command support `procedure-multi`. |
| Release note about adding a link to NGIAB's academic paper | No authored citation edge. The passage supplies no publication link, DOI or bibliographic citation. Withhold C-DC26 and report the unresolved Paper. |

No held step or parameter attachment is released. Neither Procedure nor Paper admits D-26.

## Audit and lookup

`edge-delta.jsonl` records one decision per support. Each added triple has a stable hash of policy version and directed triple. Reuse retains the existing ID. Read `Assembly(Path("var/study2_step15/source-links/v1/")).lookup("edges", edge_id)` in an Assembly context manager. Each `source_link` entry points to a package-relative delta line and contains the full decision in `record`. Follow `record.support` to the original mapping, authority and evidence. Inherited lookups remain available unchanged through the parent provenance routes.

`summary.json` reports additions and reuse by rule, suppressions, isolation before and after, and unresolved proposals with delta lines. `supportedPairs` counts direct issued or reused policy links. `withoutDirectPolicySupport` also includes pairs governed by precedence. Assembly `complete` and `unresolved` refer only to provenance of materialized graph records. Review `unresolvedCases` and `unresolvedRecords` separately, even for connected nodes.
