# Study 2 | Intrinsic evaluation

**RQ2 · Representing relationships within and across scientific artifacts in operational hydrology**\
Accepted Step 17.1 structural revision · Step 16 evidence through 16 December 2026 · Steps 17.2 and 17.3 accepted

The graph connects source-specific assertions through shared referents while preserving which artifact supplied each claim. In [E-21](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/results/metrics/competency_questions/observations.json), a HydroShare resource supplied a gauge and spatial coverage. A paper using the resource supplied the study place. The two dataset records resolved to one referent. The query could therefore recover all three facts while keeping the study place distinct from the dataset’s declared coverage. One dataset satisfied this full pattern.

**Consolidation was concentrated in the eight classes targeted for semantic discovery.** The full KG represented 201,888 baseline entities as 195,522 logical referents (CR 0.968468, a reduction of 6,366 or 3.15%). The eight classes retained 5,760 logical referents from 12,101 baseline entities (pooled CR 0.475994, a reduction of 6,341 or 52.40%). The graph demonstrates specific cross-artifact links. Their availability depends on which relations the pipelines extracted and which identities the evidence could establish.

## 1. Structure and consolidation

The [trajectory](study2_structural_trajectory.md) records all eight orders. Order 55 fixes the population after exact source-local deduplication. For each view, CR divides the number of unmapped representatives plus canonical groups by the corresponding Order 55 population. Orders 60 and 70 agree in every baseline class.

| Population | Order 55 representatives | Order 60 logical count | Order 70 logical count | Final CR | Reduction |
|---|---:|---:|---:|---:|---:|
| Full KG | 201,888 | 195,522 | 195,522 | **0.968468** | **6,366 (3.15%)** |
| Eight discovery classes pooled | 12,101 | 5,760 | 5,760 | **0.475994** | **6,341 (52.40%)** |
| File inventory excluded, sensitivity | 189,187 | 182,821 | 182,821 | 0.966351 | 6,366 (3.36%) |

The eight classes accounted for 5.99% of the baseline and 99.61% of the reduction. The [class breakdown](study2_structural_trajectory.md#discovery-classes) ranges from Workflow (4.07%) to ProcessBasedModel (59.93%). DatasetResource, Paper and Repository contributed the remaining 11, 7 and 7 reductions. The discovery scope was prospective. The retrospective pooled statistic includes unconsolidated representatives and all acceptance routes. It cannot determine identity accuracy or isolate the contribution of embeddings.

| Order 70 physical view | Nodes | Directed edges | Direct attributes | Supplemental labels | Total attributes | Information density | Relational richness |
|---|---:|---:|---:|---:|---:|---:|---:|
| Full KG | 203,603 | 332,490 | 316,028 | 1,666 | 317,694 | 4.826422 | 1.693369 |
| File inventory excluded | 190,902 | 319,547 | 253,813 | 1,666 | 255,479 | 4.686033 | 1.736493 |

The full count comprises 201,888 retained representatives, 1,657 canonical nodes and 58 added EvidenceSpan nodes. The 8,023 mapped representatives leave 193,865 unmapped. Adding the canonical groups gives 195,522 logical referents. Assembly added 537 source links and 208 `hasEvidence` edges. Both physical views count these 745 edges and the 58 spans. EvidenceSpan has no baseline population, so its comparable CR is undefined (`null`).

[Information density](study2_structural_trajectory.md#counting-policy) averages informative properties plus incident edges across all nodes. The researcher approved [policy 1.1.0](../../configs/study2_step17/step17_attribute_policy_v1_1.json) retrospectively after reviewing historical measurements and the full-graph diagnostic. It counts populated properties for 291 of 370 direct class–attribute pairs and supplements a missing or empty direct label with a populated top-level `preferredLabel`. Actionable identifiers and locators can describe the same fact. Property counts alone cannot establish how many independent facts readers can recover.

Excluding DatasetFile, File and RepoFile and their incident edges changes only the measurement. At Order 70, informative properties per node fall from 1.560360 to 1.338273 while incident edges per node rise from 3.266062 to 3.347760. The [net ID change](study2_structural_trajectory.md#sensitivity-effects) is negative (−0.140389, −2.909%), reversing the historical sign on the same graph. Relational richness still averages distinct incident predicates per node. The [Order 70 record](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/results/metrics/snapshots/step16_final_assembled.json) uses the accepted snapshot without backend transport properties, RDF auxiliary resources or quad counts.

## 2. Competency questions

The researcher [specified operational criteria](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/docs/study2_step16_competency_questions.md) after assembly and before execution, separating schema support from instance evidence. All 25 applicable checks ran successfully. E-15 retained its design assessment outside the empirical denominator because the Publications protocol deferred citation intent.

The [original observations](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/results/metrics/competency_questions/observations.json) included 15 complete, five partial, two empty and three pending. [Evidence review](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/results/metrics/competency_questions/README.md) confirmed explicit dataset generation in E-12 and descriptions of a function and an algorithm in the same repository in E-18. E-16 was partial. Papers used the National Water Model, but no candidate had a qualifying implementation link. The [reviewed record](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/results/metrics/competency_questions/reviewed.json) therefore contains **17 complete, six partial and two empty**. One qualifying example usually sufficed. These counts describe operational requirements of differing complexity and cannot estimate population coverage or QA performance.

| Capability | Instance evidence | Interpretation |
|---|---|---|
| Within-paper structure | E-01 identified 2,898 method–finding paths in 199 papers. E-13 found 16 papers with both hypothesis testing and claim support. | A paper can support multiple paths and distinct scientific roles. |
| Cross-source implementation | E-05 and E-10 identified implementations for 13 of 185 Hub-documented tool referents among 51 curated repositories. | The other 172 lack a recorded link in that inventory. Software may exist elsewhere. |
| Provenance and mediated paths | E-08 recovered assertion support in five nonempty predicate strata. E-20 found 19 release notes with both PR announcements and page links. | The original method-implementation example was empty. A release note cannot establish which PR created a page. |
| Funding | E-22 found 15 dataset–award–agency paths with ROR and 46 without. Paper funding yielded zero paths. | Awards can recur across paths. The schema supports both families. [Publication funding extraction](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/results/metrics/competency_questions/README.md#L40-L54) remained unimplemented. Acknowledgments in the papers remain unassessed. |

E-03 lacked a stored repository-to-method implementation edge. E-07 found neither a shared person node nor a matching person-bound ORCID across 355 contributor and 1,658 author paths. The remaining partial results lacked a shared dataset (E-06), an eligible COMID binding (E-11), a shared model–parameter context (E-25) or a verified curated repository match for 20 cited Zenodo software DOIs (E-26). The extent of overlap in the source documents remains unknown. E-09, E-14 and E-24 retain unresolved branches alongside qualifying examples.

## 3. Extraction and human evaluation

The [evaluation decisions](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/docs/evaluation_decisions.md#L122-L175) distinguish reference matching, source support and candidate review. Each has its own denominator. The [bounded reference design](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/docs/study2_evaluation_protocol_amendment_v0.1.md) and [amended scope](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/docs/study2_evaluation_protocol_amendment_v0.2.md) restrict extraction recall to eligible reference comparisons. The [6/6 replication amendment](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/docs/study2_evaluation_protocol_amendment_v0.3.md) and [Step 5 agreement rules](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/docs/publication_step5_evaluation_authority_v0.1.4.md) govern the complementary review. These measures cannot be pooled into corpus-wide precision, recall or F1.

### Publications · Human Core

Five model-blind units supplied 118 reference nodes and 61 relations in eligible targets. The [corrected GPT-5.6 evaluation](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/data/curation/papers/m2/human_core_gold/publication_human_core_n5_corrected_evaluation_step7b_pre_freeze_v1.0.0.md) was confirmatory. [GPT-6.1](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/data/curation/papers/m2/publication_human_core_n5_gpt61_extraction/gpt61_posthoc_strict_evaluation_v1.0.0.md) used the unchanged matcher in a post-hoc sensitivity analysis and was selected for Publications production.

| Model and layer | TP / FP / FN | Strict micro precision | Recall | F1 | Secondary semantic recovery | Secondary source support |
|---|---:|---:|---:|---:|---:|---:|
| GPT-5.6 Sol · nodes | 30 / 79 / 88 | 0.275229 | 0.254237 | 0.264317 | 64/118 | 103/109 |
| GPT-5.6 Sol · relations | 6 / 62 / 55 | 0.088235 | 0.098361 | 0.093023 | 33/61 | 66/68 |
| GPT-6.1 Sol · nodes | 32 / 95 / 86 | 0.251969 | 0.271186 | 0.261224 | 78/118 | 120/127 |
| GPT-6.1 Sol · relations | 7 / 60 / 54 | 0.104478 | 0.114754 | 0.109375 | 41/61 | 65/67 |

Strict correspondence was limited, especially for relations. GPT-6.1 had slightly lower strict node F1 and higher strict relation F1. The [secondary reviews](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/docs/evaluation_decisions.md#L18-L75) examined one-to-one semantic correspondence with the reference and whether the source supported each prediction as proposed. ChatGPT assisted the researcher, who confirmed grouped recommendations and escalated cases. These judgments leave strict scores intact. A source-supported prediction can fall outside the bounded reference.

On the [independent two-unit subset](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/data/curation/papers/m2/human_core_gold/publication_human_core_n2_final_reliability_synthesis_v0.1.md), pre-adjudication symmetric detection F1 was 0.543689 for nodes and 0.490566 for relations. Target presence agreement was 25/27 and 20/24. Human-reviewed equivalence sensitivity yielded 0.757282 and 0.867925, respectively. These results describe two units.

### Complementary review · Six units

Two reviewers independently assessed all 182 fixed candidates before reconciliation. Their [three-category tables](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/data/curation/papers/m2/publication_step8_human_review/publication_step8_initial_review_agreement_v1.0.0.md) show why raw and chance-corrected agreement differed. The reviewers labeled 172 and 181 items as supported, respectively. Their marginals imply expected agreement of 0.940013.

| Candidates | Initial exact agreement | Cohen’s κ | Supported after reconciliation |
|---|---:|---:|---:|
| Nodes | 124/133 | 0 | 130/133 |
| Relations | 47/49 | −0.010309 | 49/49 |
| All | 171/182 (93.96%) | −0.007549 | 179/182 |

[Reconciliation](https://github.com/aarm1978/Multigranular_KG-RAG/blob/edece69d545eb08ef54b269f2cc5f7c649b6abc8/data/curation/papers/m2/publication_step8_final_evaluation/publication_step8_closure_freeze_v1.0.0.json) left one unsupported and two insufficient-evidence items. The initial agreement statistics remain unchanged. Reviewing a fixed candidate set cannot estimate how many assertions were missed.

### SciERC · External extraction benchmark

All 100 test documents and their gold support remained in both [post-run views](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/docs/scierc_postrun_evaluation_v0.1.0.md). View A removed three inconsistent entity records and three dependent relations. View B assigned empty predictions to the two affected documents. Both policies were set after output diagnostics and fixed before gold scoring.

| Micro F1 | Strict A | Strict B | Mechanical overlap on A | Contextual equivalence on A |
|---|---:|---:|---:|---:|
| Entities | 0.410728 | 0.406422 | 0.517507 | 0.493668 |
| Relations | 0.306019 | 0.302935 | 0.486214 | 0.461359 |

[Mechanical overlap](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/docs/scierc_overlap_sensitivity_report_v0.1.0.md) relaxes matching boundaries. [Contextual review](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/docs/scierc_contextual_equivalence_v0.1.0.md) used an LLM-assisted rubric without independent human adjudication. Both sensitivities reuse existing predictions. The [external benchmark](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/data/curation/papers/m2/scierc_step9_closure_v0.1.0.json) measures extraction under SciERC’s annotation scheme and supplies no CIROH accuracy estimate.

## 4. Production and alignment

[Source-specific production](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6ef5b55fe8f5ba2443a52b347b6c6471815b2154/docs/handoffs/STUDY2_STEP13_COMPLETION_ACCEPTANCE.md) covered 216 papers (209 complete, seven partial). Of 10,893 requests, 10,886 completed and seven remained terminal exceptions. Of 3,933 source units, 3,926 were complete, six partial and one uncovered. The other three pipelines completed 335 owner records across HydroShare (42), GitHub (51) and CIROH Hub (242). Their diagnostics retained 91 held candidates, 55 suppressed duplicates, 11,017 valid abstentions, six quarantined malformed abstentions and 39 zero-yield owners.

The retrospective diagnostic covered two cases in each of six source-by-admission strata. Eleven were supported. R03 remained questionable because of Method versus Algorithm typing. Three cases reused prior judgments. ChatGPT assisted the researcher, who confirmed the decisions. This small diagnostic cannot estimate population precision or recall.

The [alignment design](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/docs/study2_step14_confirmatory_evaluation_v1.md) sampled 135 of 1,629 automatic identity groups and 105 of 221 directed predictions. Three reviewers received disjoint assignments. The 29 historical approvals and calibration examples were excluded. Both a weighted support estimate of at least 90% and a one-sided 95% lower bound of at least 80% were required.

| Assessment | Supported / sampled | Weighted support (95% interval) | One-sided lower bound | Decision |
|---|---:|---:|---:|---|
| Initial identity | 129/135 | 96.55% (91.77–98.59%) | 92.77% | Pass |
| Initial relation | 91/105 | 86.68% (80.90–90.86%) | 81.94% | Fail |
| Revised identity | 134/135 | 99.75% (96.61–99.98%) | 97.46% | Pass |
| Revised relation | 104/105 | 99.55% (97.38–99.55%) | 98.01% | Pass |

The [initial analysis](https://github.com/aarm1978/Multigranular_KG-RAG/blob/57c23b35773e977c9b66ead145906d7b999f4593/docs/study2_step14_confirmatory_results.md) retained three missing identity judgments. Clarifications about labeling and collective evidence reached reviewers at different times. The researcher used AI-assisted consultations. The revisions reconsidered the same sample. The initial relation estimate missed the point threshold despite clearing the lower-bound threshold.

After bounded quality review, the researcher [authorized incorporation](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/docs/codex/CODEX_HANDOFF.md#L31-L37) of 1,628 automatic groups and 29 historical approvals. Of 210 incorporated typed predictions, three reused existing triples. The 39-member NWM group and its three incident relations remain withheld. The estimates concern sampled proposals. They establish neither discovery recall nor post-correction accuracy of the final graph.

## 5. Constraints and evidence access

[HermiT classification of ontology v0.1.9](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/docs/ontology_formalization.md#L849-L855) found a consistent ontology and zero unsatisfiable named classes. [Assembly checks](https://github.com/aarm1978/Multigranular_KG-RAG/blob/d5dca91d05d6893f2d6196624366a9071540917a/docs/study2_step15_assembly.md) covered record identities, relation signatures, endpoints and evidence associations. The logical result applies to the ontology. Instance validation used the recorded assembly constraints.

[Neo4j verification](https://github.com/aarm1978/Multigranular_KG-RAG/blob/d5dca91d05d6893f2d6196624366a9071540917a/docs/study2_step15_neo4j.md#L13-L30) confirmed 204,455 documentary paths, including 150 bridges, with zero isolated nodes and zero unresolved navigation bindings. The [86 authority-only cases](https://github.com/aarm1978/Multigranular_KG-RAG/blob/d5dca91d05d6893f2d6196624366a9071540917a/docs/study2_step15_assembly.md#L3-L9) comprise 78 metadata, six vocabulary and two configuration bindings. The Hub Paper has documentary access and retains `NO_PUBLICATION_LINK_DOI_OR_CITATION`. These checks did not include a full OWL consistency proof over the assembled instances. Both Neo4j and the [verified RDF representation](https://github.com/aarm1978/Multigranular_KG-RAG/blob/d5dca91d05d6893f2d6196624366a9071540917a/docs/study2_step15_rdf.md) preserve the recorded evidence and its associations for independent queries. The complete source documents remain separate.

**Interpretation for RQ2.** Typed relations and shared identities let readers follow specific scientific claims across artifacts while preserving the evidence for each role. The measured reduction in repeated referents was largest in the targeted classes. Strict extraction scores and unresolved links limit which claims readers can recover. A traceable path shows how a claim is represented and sourced. Assessing its correctness requires evidence specific to that claim.

### Reproducibility

The [execution record](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6b8d165f4926b774d61cca3084b3c4675497da45/docs/codex/CODEX_HANDOFF.md#L3-L15) binds the competency run to the accepted projection.

The [structural report](study2_structural_trajectory.md#assembly-and-provenance) links the historical provenance and reconciles the [accepted measurements](step17_1/v1.1.0/trajectory.json) with the snapshot records. Run `python -B -m src.evaluation.study2_structural_report` from the repository root to verify that report. See the [evaluation decisions](../../docs/evaluation_decisions.md#step-171-revised-attribute-policy) and [historical Step 16 synthesis](study2_step16_intrinsic_evaluation.md) for the revision history.

## 6. Fact recoverability · Closed and accepted

The researcher selected [eight patterns](../../docs/study2_step17_2_fact_recoverability_v1.md) after competency assessment and exploratory queries. All eight paths can be expressed in ontology v0.1.9. Six have qualifying tuples in the [offline Order 70 evaluation](fact_recoverability/README.md). Counts describe explicit graph records. The denominators below are anchors entering a branch.

Of 213 papers reporting Methods, 199 report a Finding produced by a reported Method (2,898 tuples). Although 151 papers have both problem-resolution and finding-production branches, only 17 connect them through the same Method (40 combinations involving 19 Methods). This join cannot establish which Finding resolved a particular ResearchProblem. Of 58 papers reporting Hypotheses, 23 reach an owned tester and three reach a Finding through that tester. None of the 14 resulting prefixes extends to a Claim. E-13 allowed independent branches. The graph also has no Repository implementing a Method through C-C16, consistent with E-03.

Of 205 paper referents with a stored dataset-use link to a resource or mention, 18 reach a resource (23 logical pairs). Ten generation pairs link nine dataset referents to eight repository referents. Only one generation assertion has exact E-12 confirmation. Ten direct lineage pairs have HydroShare-only evidence. One preserves a version qualifier and nine lack a source predicate. Of 185 documented Tools, 13 reach a curated implementing repository through 94 page–Tool–repository combinations. Another 22 reach only repositories outside the curated roots.

Each counted tuple has a coherent set of assertion locators, including any required identity decisions. Seven FR-04 flags involved different line-splitting conventions. All seven quotations occurred uniquely at the recorded newline-based line ranges. A zero leaves occurrence in the source corpus undetermined.

The researcher subsequently approved [documentary classifications](fact_recoverability/README.md#retrospective-documentary-review) for all 43 logical pairs in FR-04–06. The review complements the structural observations. Each pair counts once, even when more than one assertion reaches it.

- **FR-04** yielded seven instances of specific study use, three of contextual support, eight of availability, three products or mixed deposits and two software or model references. A listed or cited resource alone cannot establish its use.
- **FR-05** yielded four attributed products, three generation workflows, two documented stages and one collection. These attributions cannot verify a particular execution. E-12 retains its original single-assertion scope.
- **FR-06** yielded eight documented derivations, one explicit version and one area selection. Documentary interpretation adds no missing source predicates.

These observations do not estimate fact recall or QA accuracy. The independently reviewed [Step 17.3 characterization](step17_3/v1/README.md) is descriptive. GraphRAG manuscript inclusion remains undecided.

**Step 17 CLOSED and ACCEPTED.** Study 2 experimental and technical work is COMPLETE. Step 18 remains pending for manuscript preparation and Study 3 handoff. See the [final results inventory](../../docs/STUDY2_FINAL_RESULTS_INVENTORY.md).
