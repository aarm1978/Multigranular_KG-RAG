# Study 2 structural trajectory

The [intrinsic evaluation](study2_intrinsic_evaluation.md) puts these structural results in context. This report combines the accepted Step 17.1 property counts with verified relational richness and Step 16 consolidation.

## Consolidation at assembly

**Full KG CR 0.968468** and **pooled eight-class CR 0.475994** describe different populations. The discovery classes held **5.99%** of the Order 55 baseline and accounted for **99.61%** of the reduction in logical referents.

| Scope | Order 55 | Order 60 | Order 70 | CR 60 | CR 70 | Reduction | Reduction % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Full KG | 201,888 | 195,522 | 195,522 | 0.968468 | 0.968468 | 6,366 | 3.15% |
| Eight discovery classes pooled | 12,101 | 5,760 | 5,760 | 0.475994 | 0.475994 | 6,341 | 52.40% |
| File inventory excluded | 189,187 | 182,821 | 182,821 | 0.966351 | 0.966351 | 6,366 | 3.36% |

The consolidation ratio (CR) divides the logical count by the Order 55 population in each view. At Orders 60 and 70, each unmapped representative and each materialized canonical group contributes one logical referent. Every baseline class retained its Order 60 logical count at assembly, so the absolute and percentage reductions from Order 55 apply to both orders.

## Discovery classes

The [eight-class scope](../../docs/study2_step14_embedding_preflight.md) was defined prospectively before embedding execution. Pooling is a retrospective descriptive analysis. It divides summed logical counts by summed baseline counts, giving each representative equal weight. The full-graph rows include unconsolidated representatives and every discovery and acceptance route. Neither CR estimates identity accuracy or isolates the effect of embeddings. Each baseline CR was 1.000000.

| Scope | Order 55 | Order 60 | Order 70 | CR 60 | CR 70 | Reduction | Reduction % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Tool | 5,766 | 2,488 | 2,488 | 0.431495 | 0.431495 | 3,278 | 56.85% |
| Algorithm | 1,257 | 752 | 752 | 0.598250 | 0.598250 | 505 | 40.18% |
| Workflow | 123 | 118 | 118 | 0.959350 | 0.959350 | 5 | 4.07% |
| AgentBasedModel | 16 | 12 | 12 | 0.750000 | 0.750000 | 4 | 25.00% |
| ConceptualModel | 132 | 78 | 78 | 0.590909 | 0.590909 | 54 | 40.91% |
| MLModel | 2,163 | 1,200 | 1,200 | 0.554785 | 0.554785 | 963 | 44.52% |
| ProcessBasedModel | 2,401 | 962 | 962 | 0.400666 | 0.400666 | 1,439 | 59.93% |
| StatisticalModel | 243 | 150 | 150 | 0.617284 | 0.617284 | 93 | 38.27% |

Outside the eight classes, reductions occurred in DatasetResource (11), Paper (7), Repository (7).

## Construction orders

Orders 10–40 accumulate deterministic HydroShare, GitHub, CIROH Hub and Publications records, in that order. The [Order 50 evaluation snapshot](../../docs/study2_order50_frozen_scope_checkpoint.md) adds accepted occurrence-level semantics and approved derivations before alignment, including post-acceptance relationships. It retains 472 isolated nodes.

Order 55 applies exact source-local deduplication. Order 60 retains the physical representatives and adds canonical nodes and alignment edges. Order 70 adds documentary access. Through Order 55 the historical CR is 1 at the mention level. Later CR values describe logical consolidation even as the physical graph grows.

## Counting policy

The researcher accepted [policy 1.1.0](../../configs/study2_step17/step17_attribute_policy_v1_1.json) retrospectively after reviewing historical results and the full-graph diagnostic. Of 370 direct class–attribute pairs, 291 count and 79 are excluded. Each included nonempty key contributes one. Nulls, blank strings and empty containers contribute zero. False and numeric zero count. An externally actionable identifier and locator such as a paper DOI and URL can both count. These are property occurrences and may express the same fact.

Labels count a populated top-level `preferredLabel` once when its direct counterpart is missing or empty. No other top-level property contributes. Total attributes equal direct occurrences plus supplements. Information density (ID) divides total attributes plus incident edge instances by all physical nodes, including those without attributes. Relational richness (RR) averages the number of distinct incident predicate names. Both directions count and each self-loop contributes once at its node.

## Full KG

The primary view includes every physical node and edge.

| Order | Nodes | Edges | Direct | Labels | Total attributes | Attributes/node | Incidences/node | ID | RR | CR |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 | 1,303 | 1,628 | 3,681 | 0 | 3,681 | 2.825019 | 2.498849 | 5.323868 | 1.342287 | 1.000000 |
| 20 | 14,083 | 14,393 | 67,265 | 0 | 67,265 | 4.776326 | 2.044025 | 6.820351 | 1.051765 | 1.000000 |
| 30 | 18,750 | 21,037 | 96,725 | 0 | 96,725 | 5.158667 | 2.243947 | 7.402613 | 1.159680 | 1.000000 |
| 40 | 28,406 | 32,809 | 131,669 | 0 | 131,669 | 4.635253 | 2.310005 | 6.945258 | 1.138210 | 1.000000 |
| 50 | 215,653 | 337,562 | 329,735 | 0 | 329,735 | 1.529007 | 3.130603 | 4.659611 | 1.617979 | 1.000000 |
| 55 | 201,888 | 323,515 | 315,970 | 0 | 315,970 | 1.565076 | 3.204896 | 4.769971 | 1.654269 | 1.000000 |
| 60 | 203,545 | 331,745 | 315,970 | 1,666 | 317,636 | 1.560520 | 3.259672 | 4.820192 | 1.689597 | 0.968468 |
| 70 | 203,603 | 332,490 | 316,028 | 1,666 | 317,694 | 1.560360 | 3.266062 | 4.826422 | 1.693369 | 0.968468 |

## File inventory excluded

This sensitivity view excludes DatasetFile (A-D03), File and RepoFile (A-C02) and every edge touching those classes. Degree and predicate names never select records. The graph itself is unchanged.

| Order | Nodes | Edges | Direct | Labels | Total attributes | Attributes/node | Incidences/node | ID | RR | CR |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 | 546 | 871 | 1,411 | 0 | 1,411 | 2.584249 | 3.190476 | 5.774725 | 1.747253 | 1.000000 |
| 20 | 1,624 | 1,934 | 6,744 | 0 | 6,744 | 4.152709 | 2.381773 | 6.534483 | 1.394089 | 1.000000 |
| 30 | 6,049 | 8,094 | 34,510 | 0 | 34,510 | 5.705075 | 2.676145 | 8.381220 | 1.400066 | 1.000000 |
| 40 | 15,705 | 19,866 | 69,454 | 0 | 69,454 | 4.422413 | 2.529895 | 6.952308 | 1.213435 | 1.000000 |
| 50 | 202,952 | 324,619 | 267,520 | 0 | 267,520 | 1.318144 | 3.198973 | 4.517117 | 1.653825 | 1.000000 |
| 55 | 189,187 | 310,572 | 253,755 | 0 | 253,755 | 1.341292 | 3.283228 | 4.624520 | 1.695159 | 1.000000 |
| 60 | 190,844 | 318,802 | 253,755 | 1,666 | 255,421 | 1.338376 | 3.340970 | 4.679345 | 1.732483 | 0.966351 |
| 70 | 190,902 | 319,547 | 253,813 | 1,666 | 255,479 | 1.338273 | 3.347760 | 4.686033 | 1.736493 | 0.966351 |

## Sensitivity effects

Each signed change is file inventory excluded minus full. Percentages in parentheses use the full value as denominator. A dash indicates an undefined percentage. All changes use integer counts and exact fractions before rounding.

| Order | Excluded nodes | Excluded edges | Nodes excluded % | Δ ID | Δ attributes/node | Δ incidences/node | Δ RR | Δ CR |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 | 757 | 757 | 58.096700% | +0.450857 (+8.469%) | -0.240770 (-8.523%) | +0.691627 (+27.678%) | +0.404966 (+30.170%) | +0.000000 (+0.000%) |
| 20 | 12,459 | 12,459 | 88.468366% | -0.285868 (-4.191%) | -0.623617 (-13.056%) | +0.337749 (+16.524%) | +0.342324 (+32.548%) | +0.000000 (+0.000%) |
| 30 | 12,701 | 12,943 | 67.738667% | +0.978607 (+13.220%) | +0.546409 (+10.592%) | +0.432198 (+19.261%) | +0.240386 (+20.729%) | +0.000000 (+0.000%) |
| 40 | 12,701 | 12,943 | 44.712385% | +0.007050 (+0.102%) | -0.212840 (-4.592%) | +0.219890 (+9.519%) | +0.075225 (+6.609%) | +0.000000 (+0.000%) |
| 50 | 12,701 | 12,943 | 5.889554% | -0.142493 (-3.058%) | -0.210863 (-13.791%) | +0.068370 (+2.184%) | +0.035846 (+2.215%) | +0.000000 (+0.000%) |
| 55 | 12,701 | 12,943 | 6.291112% | -0.145452 (-3.049%) | -0.223784 (-14.299%) | +0.078332 (+2.444%) | +0.040890 (+2.472%) | +0.000000 (+0.000%) |
| 60 | 12,701 | 12,943 | 6.239898% | -0.140847 (-2.922%) | -0.222144 (-14.235%) | +0.081297 (+2.494%) | +0.042886 (+2.538%) | -0.002117 (-0.219%) |
| 70 | 12,701 | 12,943 | 6.238120% | -0.140389 (-2.909%) | -0.222087 (-14.233%) | +0.081698 (+2.501%) | +0.043124 (+2.547%) | -0.002117 (-0.219%) |

**The revised Order 70 ID sensitivity is negative, -0.140389 (-2.909%).** Attributes per node changed by -0.222087 (-14.233%), outweighing the increase of +0.081698 (+2.501%) in incident edges per node. The historical policy yielded a positive ID difference. The sign changed with the treatment of properties on the same graphs.

## Assembly and provenance

The [accepted assembly](../../docs/study2_step15_assembly.md) added 58 EvidenceSpan nodes and 745 edges in each view, comprising 537 source links and 208 `hasEvidence` edges. The spans and evidence edges support documentary navigation. EvidenceSpan has no Order 55 population and its comparable CR is null. The 86 authority-only bindings remain separate. The Hub Paper retains `NO_PUBLICATION_LINK_DOI_OR_CITATION` despite its documentary bridge.

The [historical provenance table](trajectory.md#order-70-assembly-contribution-and-provenance) preserves the source-navigation manifest, the 2026-12-15 execution revision, runtime and preview hashes. The [accepted Step 17.1 record](step17_1/v1.1.0/trajectory.json) anchors each source graph and historical record by SHA-256. The rows below link the records used for counts, RR and consolidation.

| Order | Snapshot SHA-256 | Historical metric record SHA-256 |
|---:|---|---|
| [10](snapshots/hydroshare_deterministic.json) | `4fbfcb2548f51323e9bfc83a0ea9ffa76bfa8344f9c86c4550efce7373515576` | `f170423aef593bfb7d5832b7139c181512f216c0d73fe2aa77ac0da92e41c3fd` |
| [20](snapshots/hydroshare_github_deterministic.json) | `57e60ab935fe1041fc80e9aca87feee024a9c28163b00776bf20f90a0bb3154c` | `504dfd9e5c6f97fdf4de83b7d4f33f917b98e34769a83d5c1cd6afd4dace8f73` |
| [30](snapshots/hydroshare_github_hub_deterministic.json) | `5a3230fe1170713cc39a43802fb7970c6af55d1ad1598a3bfc5ccd3c59a4f03b` | `dd26b5913e678373ebda899fca0a41d4fb3d5e2eb3b847c3bad891b468fb6569` |
| [40](snapshots/hydroshare_github_hub_publications_deterministic.json) | `b5e28c5437be2df9a615f2e17c919279dae262515def4f69458bf3547e17e127` | `3e5529be4338455098da92b0edbf2db9f6ef9c79f802496a2fec34ab4d6a9ba3` |
| [50](snapshots/step13_semantic_pre_alignment.json) | `1f3e3ca0ba8d6e012652ab986875a994aa2ba700cb0cdd8ddb409d99c6238209` | `d98c065cc0f0bc78aa40e7552bdb809de2a44a11d02bf19abe2a0c77e137a43e` |
| [55](snapshots/step14_exact_deduplicated.json) | `97b56e29000cca2390faf15d2a359705d5378faee57e9aad0d1546f0a63e8173` | `b793d1bb2f1cd89fd3d8ac5ecd91e20f0a78cb16f4fa56b391e27c50f2681923` |
| [60](snapshots/step14_materialized.json) | `301aa30e62dcc59620d338fd7ef9e437a59bc56e78e7c3294ee9d1f6ab21deac` | `eb0d4f487687169ed5b6fb9055a6409ed88fccd0bb81b104398d4472ad6193c7` |
| [70](snapshots/step16_final_assembled.json) | `f246e3a5ff8cf0652b8e70ac09210da9ba1bf58181f58b9513d1ffd0b934704b` | `4000cf722bf187057cc723fc3f3d8c68b789268217f5e96412a702d24dbff081` |

Accepted aggregate SHA-256 `bc77b88e309ccb8eeb272ca5d86a23737ba6696f92263cb385f6db8bb5ebf55d`. Policy SHA-256 `50b99acab17fe8cfcf082b9a540b784e2a4c2d6e93323735782b46fa118cb4c3`. See the [evaluation decisions](../../docs/evaluation_decisions.md#step-171-revised-attribute-policy). Run `python -B -m src.evaluation.study2_structural_report` to verify this report from tracked files. Add `--write` to regenerate it.
