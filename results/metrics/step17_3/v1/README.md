# Study 2 · Final full-graph structural characterization

Step 17.3 v1 · CLOSED and ACCEPTED after independent researcher review. Step 17 is CLOSED and ACCEPTED. Both graphs cover the four-family corpus. GraphRAG uses the native Microsoft GraphRAG 3.3.0 Standard checkpoint through `finalize_graph`. The Multigranular KG uses [Order 70 full](../../step17_1/v1.1.0/trajectory.json) under policy 1.1.0.

| Measure | GraphRAG | Multigranular KG |
|---|---:|---:|
| Nodes | 54,505 | 203,603 |
| Directed relationship instances | 242,317 | 332,490 |
| Informative attribute occurrences | 109,010 | 317,694 |
| Mean attributes per node | 2.000000 | 1.560360 |
| Incident edge occurrences | 484,634 | 664,980 |
| Mean incidences per node | 8.891551 | 3.266062 |
| Information Density | 10.891551 | 4.826422 |
| Relational Richness | N/A — no discrete native relationship types | 1.693369 |

Information Density divides the sum of informative property occurrences and incident edge occurrences by all nodes. Each reported mean is rounded independently after division to six decimals. The larger GraphRAG value reflects more incident edges per node and more counted properties per node, despite smaller absolute populations.

## Mapping and interpretation

Each GraphRAG entity ID identifies one node. Exact, unique titles resolve relationship endpoints. Each nonempty title and description counts once. Nulls, blank strings and empty containers contribute zero. Entity type is classification. IDs, provenance, statistics and relationship fields contribute no node attributes. Free-text relationship descriptions do not encode a discrete predicate field. No predicate was inferred. Order 70 RR independently averages distinct incident predicates per node.

Entity IDs, titles and relationship IDs were unique within their respective columns. All endpoints resolved. The denominator includes 3,026 isolated entities. Both directions of 5,466 reciprocal endpoint pairs remain. Each relationship contributes once per distinct endpoint. The graph contains 0 self-loops.

Aggregation recorded 54,593 title–type groups. Native finalization skips empty and repeated titles. Only finalized entity rows enter the denominator. Native orphan filtering removed 4,412 of 246,729 merged relationships. The report preserves the remaining rows as stored.

Order 70 retains source-local representatives, canonical groups, file inventories and evidence nodes. Its class-specific properties and supplemental labels differ from GraphRAG’s entity descriptions. Aggregation, classification, node granularity and relationship multiplicity affect the averages. No file-inventory filter was applied. The counts describe representation only and cannot establish semantic quality, extraction accuracy, retrieval performance or QA effectiveness.

## Coverage and verification

The frozen interchange covers 563 parent artifacts across 1,065 documents. All 5,977 text-unit occurrences retain their document links across 5,965 distinct IDs. Input coverage does not guarantee an entity or relationship for every unit. Native zero-yield units, initial/gleaning parsing discrepancies, terminal-marker weight changes and orphan filtering remain unchanged.

From the repository root in `graphrag-baseline`, run `python -B -m src.evaluation.step17_graphrag_structure` with the frozen checkpoint, sibling state file and original interchange available. The default verifies both published files byte for byte. Add `--write` to regenerate only these two aggregate files.

The [aggregate JSON](results.json) records the [implementation](../../../../src/evaluation/step17_graphrag_structure.py), evaluator, policy, interchange, state and individual checkpoint file hashes. See the [approved mapping](../../../../docs/evaluation_decisions.md#5-external-comparison-vs-microsoft-graphrag).

- Checkpoint manifest SHA-256 `3a28792c936e8c7831a8be0fad396852b7b062afc2a50a1131a6d5dff32b1404`
- Accepted trajectory SHA-256 `bc77b88e309ccb8eeb272ca5d86a23737ba6696f92263cb385f6db8bb5ebf55d`
