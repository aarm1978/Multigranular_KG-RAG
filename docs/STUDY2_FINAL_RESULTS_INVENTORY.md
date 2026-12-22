# Study 2 final results inventory

**Experimental and technical work COMPLETE. Step 17, including 17.1–17.3, CLOSED and ACCEPTED.** Step 18 remains pending for manuscript preparation and Study 3 handoff. This index identifies the accepted reporting authorities. The underlying decisions and frozen records govern their respective scopes.

Start with the [integrated intrinsic evaluation](../results/metrics/study2_intrinsic_evaluation.md), [structural trajectory](../results/metrics/study2_structural_trajectory.md) and [evaluation decisions](evaluation_decisions.md). Use the [metrics index](../results/metrics/README.md) for machine-readable records. The [Step 16 synthesis](../results/metrics/study2_step16_intrinsic_evaluation.md) and [original trajectory](../results/metrics/trajectory.md) preserve earlier measurements. Use Step 17.1 for current Information Density (ID). Earlier pending statuses describe their own checkpoints.

## Frozen corpus and ontology

- **563 curated artifacts** across Publications 228, GitHub 51, HydroShare 42 and CIROH Hub 242. The [inventory pins and identity rules](../src/assembly/documentary.py), [input adapter](../src/evaluation/step17_inputs/__init__.py) and [verified coverage](../results/metrics/step17_3/v1/results.json) distinguish artifacts from files, documents and text units. GitHub inventories list 11,702 files, of which 499 were marked downloaded. Preserve the private `data/raw/` and `data/interim/` revisions. Semantic production subsets do not redefine corpus membership.
- **Ontology v0.1.9.** Consult the [conceptual model](ontology_v0.1.md), [inventory](ontology_inventory.md), [design decisions](decisions_and_coverage.md), [YAML](../src/ontology/ontology_spec.yaml) and [generated OWL](../src/ontology/ciroh_ontology.owl). The [formalization record](ontology_formalization.md) §15 binds the release to researcher-reported HermiT consistency and zero unsatisfiable named classes. This applies to the frozen ontology. Instance checks covered assembly constraints. No full assembled-instance OWL consistency proof is claimed. Keep earlier extraction releases bound to their original contracts.

## Construction and extraction

| Scope | Accepted result and boundary | Authority |
|---|---|---|
| Deterministic Orders 10–40 | Cumulative HydroShare → GitHub → Hub → Publications. Order 40 has 28,406 nodes and 32,809 edges. Use corrected Hub references, superseding pre-correction counts. | [Baseline acceptance](handoffs/STUDY2_REFERENCE_ENRICHMENT_V1_ACCEPTANCE.md) · [stage records](../results/metrics/snapshots/) |
| Publications semantic production | 216 papers, 209 complete and seven partial. Of 10,893 requests, 10,886 completed and seven remained terminal exceptions. Of 3,933 units, 3,926 were complete, six partial and one uncovered. Selected output contains 182,255 nodes and 89,021 edges. | [Production acceptance](handoffs/STUDY2_STEP13_COMPLETION_ACCEPTANCE.md) · [GPT-6.1 plan](study2_publications_gpt61_batch_v1.0.md) |
| Other semantic production | 335 complete owners across HydroShare 42, GitHub 51 and Hub 242, including 39 zero-yield owners. v4.1 consolidated 9,463 admissions into 4,986 nodes and 4,403 edges. Keep 407 derived inputs separate. | [Step 13 reconciliation](handoffs/STUDY2_STEP13_COMPLETION_ACCEPTANCE.md) · [adjudications](study2_v4_1_reviewer_adjudication_v0.1.md) |
| Retrospective diagnostic | Two cases in each of six strata. Eleven of 12 supported, one questionable for Method versus Algorithm. Three reused prior judgments. Researcher-confirmed with AI assistance. No population estimate. | [Confirmed diagnostic](evaluation/study2_step13_diagnostic_review_confirmed_2026-10-30.json) |

Preserve `var/study2_step13/publications-gpt61-batch/v1/`, `var/study2_step13/publications-production-verification/v1/`, `var/study2_step13/source-local-supplemental-review/v4.1/` and `var/study2_step13/pre-alignment-metrics/v4/`. Admissions, owner records and assembled graph rows have different counting units.

## Extraction evaluation and human references

The [amended protocol](study2_evaluation_protocol_amendment_v0.3.md) and [intrinsic synthesis §3](../results/metrics/study2_intrinsic_evaluation.md#3-extraction-and-human-evaluation) separate the following denominators. Keep node and relation results in that order.

- **Human Core.** Five model-blind units with 118 eligible reference nodes and 61 relations. Strict micro F1 was 0.264317 and 0.093023 for [corrected confirmatory GPT-5.6](../data/curation/papers/m2/human_core_gold/publication_human_core_n5_corrected_evaluation_step7b_pre_freeze_v1.0.0.md), and 0.261224 and 0.109375 for [post-hoc GPT-6.1](../data/curation/papers/m2/publication_human_core_n5_gpt61_extraction/gpt61_posthoc_strict_evaluation_v1.0.0.md), selected for production. The [secondary review records](evaluation_decisions.md#exact-source-artifacts-to-reuse-at-manuscript-time) distinguish semantic recovery over gold from source support over predictions. They leave strict scores intact.
- **Independent two-unit subset.** [Pre-adjudication symmetric detection F1](../data/curation/papers/m2/human_core_gold/publication_human_core_n2_final_reliability_synthesis_v0.1.md) was 0.543689 and 0.490566. The equivalence sensitivity was 0.757282 and 0.867925.
- **Six-unit complementary review.** Two reviewers agreed initially on [171/182 fixed candidates](../data/curation/papers/m2/publication_step8_human_review/publication_step8_initial_review_agreement_v1.0.0.md), κ −0.007549 with highly skewed marginals. [Reconciliation](../data/curation/papers/m2/publication_step8_final_evaluation/publication_step8_closure_freeze_v1.0.0.json) supported 130/133 nodes and 49/49 relations. Candidate review cannot measure omissions.
- **SciERC.** All 100 test documents, 1,685 gold entities and 974 gold relations. [Strict micro F1](scierc_postrun_evaluation_v0.1.0.md) was 0.410728 and 0.306019 under record isolation, 0.406422 and 0.302935 under document rejection. Both views were fixed after diagnostics and before gold scoring. Preserve [Step 9 closure](../data/curation/papers/m2/scierc_step9_closure_v0.1.0.json) and `var/scierc_external_anchor/`. [Overlap](scierc_overlap_sensitivity_report_v0.1.0.md) and [contextual equivalence](scierc_contextual_equivalence_v0.1.0.md) are sensitivities. No CIROH-wide accuracy estimate follows.

## Cross-source semantic alignment

Use the [exact deduplication record](study2_step14_extraction_deduplication.md) and [frozen confirmatory design](study2_step14_confirmatory_evaluation_v1.md). The earlier [pre-production frames](study2_step14_final_alignment.md) precede reprojection. Three reviewers received disjoint assignments. The 29 historical approvals and calibration examples were outside automatic evaluation.

| [Confirmatory results](study2_step14_confirmatory_results.md) | Sample / population | Supported | Weighted support | One-sided 95% lower bound | Gate |
|---|---:|---:|---:|---:|---|
| Initial identity groups | 135 / 1,629 | 129 | 96.55% | 92.77% | Pass |
| Initial directed relations | 105 / 221 | 91 | 86.68% | 81.94% | Fail |
| Revised identity groups | 135 / 1,629 | 134 | 99.75% | 97.46% | Pass |
| Revised directed relations | 105 / 221 | 104 | 99.55% | 98.01% | Pass |

Both 90% point support and an 80% lower bound were required. Initial identity retained three missing judgments. Initial relations missed the point threshold. Reviewers reconsidered the **same sample** after differently timed clarifications about labeling and collective evidence. The researcher used AI-assisted consultations. Preserve both exports in `var/study2_step14/alignment-evaluation/confirmatory-results/v1/`. These estimates concern proposals, with no estimate of discovery recall or final corrected graph accuracy.

[Production incorporation](../results/metrics/study2_intrinsic_evaluation.md#4-production-and-alignment) retained 1,628 automatic groups and 29 historical approvals. Of 210 incorporated typed predictions, three reused existing triples. The 39-member National Water Model group and three incident relations remain withheld. Keep the private `var/study2_step14/deduplicated-alignment/v1/` and `var/study2_step14/materialized-alignment/v1/` ledgers.

## Final KG, trajectory and structural measures

Use the [eight-order trajectory](../results/metrics/study2_structural_trajectory.md) and [Step 17.1 measurements](../results/metrics/step17_1/v1.1.0/trajectory.json). [Order 50](study2_order50_frozen_scope_checkpoint.md) has 215,653 nodes and 337,562 edges before alignment. Order 55 fixes source-local representatives. Order 60 adds canonical groups and alignment edges. [Order 70 assembly](study2_step15_assembly.md) adds 58 EvidenceSpan nodes, 537 source links and 208 evidence edges. Its 203,603 nodes comprise 201,888 representatives, 1,657 canonicals and 58 spans. It contains 332,490 directed edges.

| Consolidation scope | Order 55 | Logical count at both 60 and 70 | Reduction | CR |
|---|---:|---:|---:|---:|
| **Full KG** | 201,888 | 195,522 | 6,366 (3.15%) | **0.968468** |
| **Eight discovery classes pooled** | 12,101 | 5,760 | 6,341 (52.40%) | **0.475994** |

Count each unmapped representative and canonical group once. The [eight classes](../results/metrics/study2_structural_trajectory.md#discovery-classes) held 5.99% of the baseline and 99.61% of the reduction. Scope was prospective. Pooling was retrospective and includes unconsolidated representatives and all acceptance routes. Neither ratio measures identity accuracy or embedding effectiveness.

[Retrospective policy 1.1.0](../configs/study2_step17/step17_attribute_policy_v1_1.json) counts 291 of 370 direct pairs. Order 70 full ID **4.826422** uses 316,028 direct property occurrences, 1,666 supplemental labels and 664,980 incident edge occurrences across all 203,603 nodes. RR **1.693369** averages distinct incident predicates. Properties can repeat information. File-inventory exclusion is an internal sensitivity only, with 190,902 nodes, 319,547 edges, ID 4.686033 (Δ −0.140389) and RR 1.736493.

## Competency and fact recoverability

- [Reviewed competency](../results/metrics/competency_questions/reviewed.json) has 17 complete, six partial and two empty among 25 applicable questions. E-15 was excluded by [protocol](study2_step16_competency_questions.md). Preserve [original observations](../results/metrics/competency_questions/observations.json), [review limits](../results/metrics/competency_questions/README.md) and `var/study2_step16/competency-questions/`. One example often sufficed. Empty results do not establish source absence.
- [Eight retrospective patterns](../results/metrics/fact_recoverability/README.md) have structural support, six with matches. The [structural record](../results/metrics/fact_recoverability/results.json) separates tuples from eligible anchors. FR-01 and FR-02 complete 199 and 17 of 213 Method-reporting papers respectively. FR-03 completes 0/58 despite 14 Finding prefixes. FR-04 completes 18/205 paper referents. FR-05 and FR-06 have nine and eight dataset anchors respectively, with entry already requiring an edge. FR-07 reaches curated implementations for 13/185 documented Tools. FR-08 completes 0/213 because the repository implementation branch is absent.
- [Documentary interpretation](../results/metrics/fact_recoverability/documentary.json) covers all 43 logical pairs once across FR-04/05/06 (23/10/10), including seven specific uses, four attributed products and eight documented derivations. Preserve the original private approval and `var/study2_step17/fact_recoverability/`. All seven locator flags matched the recorded newline-based ranges. Traceability, interpretation and structural availability remain separate. No fact recall or QA score is defined.

## GraphRAG and preservation for Study 3

**Manuscript inclusion remains undecided.** The [accepted internal comparison](../results/metrics/step17_3/v1/README.md) covers 1,065 documents and 5,977 occurrences with 5,965 distinct text-unit IDs. GraphRAG 3.3.0 Standard through `finalize_graph` has 54,505 entities and 242,317 relationships. ID **10.891551** counts 109,010 title and description occurrences plus 484,634 incidences over all entities. RR is **N/A — no discrete native relationship types**. Preserve native parsing and orphan filtering. The [full-view decision](evaluation_decisions.md#5-external-comparison-vs-microsoft-graphrag) limits interpretation to structure given differences in granularity, classification, property modeling and edge multiplicity. No semantic, retrieval or QA ranking follows.

- Preserve `var/study2_step15/source-navigation/v1/`, its snapshot, bindings and provenance index, the frozen corpus, [Neo4j verification](study2_step15_neo4j.md) and [RDF package](study2_step15_rdf.md) at `var/study2_step15/rdf/v1/`. The verified graph has zero isolates and 204,455 documentary paths including 150 bridges. Retain 86 authority-only cases and the Hub Paper bibliographic hold. RDF auxiliary resources and quads are serialization counts.
- Under `var/study2_step17/`, keep `inputs/v1/`, `pilot/` with the frozen v1 population and all pilot evidence, and the entire `production/v1/`, including sibling state, manifests, occurrence mapping, configuration and prompts. The [preservation contract](../configs/study2_step17/PRODUCTION.md) specifies an independent working copy of the four finalized Parquet tables (documents, text units, entities and relationships) for later continuation. Do not repeat extraction or finalization.
- **Verification.** Use [tracked-only structural regeneration](../results/metrics/README.md#reproduction-and-evidence) and the input hashes in each report. Full replay requires private frozen sources and the corresponding environments. The [GraphRAG aggregate](../results/metrics/step17_3/v1/results.json) binds the manifest, interchange and state hashes. Its generator digest changed at closure for the status label only. The accepted measurement revision is `6f883582`.
- **Blockers and pending work.** No unresolved scientific or reproducibility blocker is known within the accepted scope. Preserve the stated exceptions and evidence limits. Citation checks, manuscript decisions and the Study 3 handoff belong to Step 18. Public-release preparation and optional repository cleanup are separate from technical closure.
