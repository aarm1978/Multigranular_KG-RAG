# CODEX_HANDOFF.md

## Publications recovery R6 closed on codex/publications-recovery

The [recovery report](../../results/metrics/publications_recovery/v1/README.md)
and [closure ledger](../../results/metrics/publications_recovery/v1/closure.json)
cover all 228 publications. Order 70 has 213,834 nodes and 350,700 edges,
ID 4.818626, RR 1.699356, full CR 0.968412 and pooled eight-class CR 0.479526.
The researcher completed RDF verification, isolated Neo4j readback and
competency replay. Reviewed outcomes are 17 complete, six partial and two
empty with E-15 excluded. Retain the original evaluation objects and NWM
restrictions. No further recovery runs or consumer switch are pending.
Keep both databases intact. The checkpoint below describes the historical
experiment and remains separate from recovery.

## Study 2 experimental and technical work COMPLETE

**Step 17 and Steps 17.1, 17.2 and 17.3 are CLOSED and ACCEPTED.** The researcher accepted the independently reviewed [Step 17.3 characterization](../../results/metrics/step17_3/v1/README.md) measured at `6f883582`. The [final results inventory](../STUDY2_FINAL_RESULTS_INVENTORY.md) is the navigation authority.

**Step 18 remains pending** for manuscript preparation and Study 3 handoff. No scientific or reproducibility blocker is known within the accepted scopes. Retain the private evidence and verify its bindings before any later transfer. Publication-repository preparation and optional repository cleanup are separate tasks.

The [approved comparison](../evaluation_decisions.md#5-external-comparison-vs-microsoft-graphrag) gives GraphRAG ID 10.891551 and Order 70 full ID 4.826422. Order 70 RR remains 1.693369. GraphRAG supplies no discrete native relationship types. Preserve its unavailable RR and full view. GraphRAG manuscript inclusion remains undecided.

The [fact recoverability report](../../results/metrics/fact_recoverability/README.md) preserves all eight structural outcomes and separates the [approved documentary counts](../../results/metrics/fact_recoverability/documentary.json) for 43 logical pairs. The retrospective review leaves the original E-12 decision intact. All seven flagged locators matched the stored line numbers under newline counting.

Preserve the private approval file, original readback, frozen inputs and ignored Step 17.2 witness and review bundles. See the [reconciliation and verification instructions](../evaluation_decisions.md#step-172-documentary-review).

Use the current [structural trajectory](../../results/metrics/study2_structural_trajectory.md) and [integrated intrinsic evaluation](../../results/metrics/study2_intrinsic_evaluation.md). The researcher accepted the revised measurements at `1743f207`. The current report reconciles full CR 0.968468 and pooled CR 0.475994 from historical class counts. Order 70 file-inventory exclusion changes ID by −0.140389 (−2.909%). Verify with `python -B -m src.evaluation.study2_structural_report` using tracked aggregates only.

GraphRAG 3.3.0 Standard production completed through `finalize_graph` using the [production runner](../../configs/study2_step17/PRODUCTION.md) and the reviewed transition from `acdb083` to `2e8da0e`. The read-only inspection verified all 12 manifest files, the sibling SQLite digest and 145,007 chained events. The checkpoint covers 563 parents, 1,065 documents and 5,977 occurrences (5,965 distinct native IDs). It contains 54,505 entities and 242,317 relationships. All 80 pilot responses and 69,325 production successes reconciled with zero unresolved requests. Preserve native parsing limitations, all pilot evidence, frozen inputs and ignored `var/study2_step17/production/v1/` unchanged. Use an independent copy for later Study 3 continuation.

The researcher approved the retrospective [attribute policy 1.1.0](../../configs/study2_step17/step17_attribute_policy_v1_1.json). The [separate revised trajectory](../../results/metrics/step17_1/v1.1.0/trajectory.md) was calculated and verified byte for byte across eight orders and both views. All 370 direct pairs reconciled (291 included, 79 excluded). Order 70 full has 316,028 direct occurrences and 1,666 supplemental labels, ID 4.826422 and RR 1.693369. All acceptance references matched. Historical RR, edge incidence and graph counts were unchanged throughout. See the [methodological decision and reproduction command](../evaluation_decisions.md#step-171-revised-attribute-policy). Keep the original Step 16 series intact.

## Study 2 Step 16 CLOSED / ACCEPTED (2026-12-16)

The researcher accepted the [final intrinsic evaluation](../../results/metrics/study2_step16_intrinsic_evaluation.md) within its documented scientific scopes. Steps 1–15 remain closed within their accepted scopes.

### Step 16 history — Competency evaluation completed (2026-12-16)

The [reviewed results](../../results/metrics/competency_questions/README.md) preserve the [original observations](../../results/metrics/competency_questions/observations.json) separately from the [reviewed dispositions](../../results/metrics/competency_questions/reviewed.json). Execution at `69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd` covered 25 applicable questions with zero technical errors. Review resolved E-12 and E-18 as complete and E-16 as partial, yielding 17 complete, six partial and two empty. E-15 remains excluded by prior protocol. Preserve the local v1 run and private readback. Intrinsic-evidence synthesis was pending at this checkpoint.

### Step 16 history — Order 70 measured and promoted (2026-12-15)

The researcher ran and reviewed Order 70 at `1b9f91817f429d2b4679edd27e7cfb3830b16119` (exit 0). The [promoted trajectory](../../results/metrics/trajectory.md#order-70-consolidation) records unchanged consolidation from Order 60. Report the full KG CR **0.968468** and pooled eight-class CR **0.475994** together under the [manuscript reporting decision](../evaluation_decisions.md#order-70-manuscript-reporting). The original run remains at `var/study2_step16/order70/v1/`. At promotion, instance checks and intrinsic-evidence synthesis were pending. Steps 1–15 remain closed within their accepted scopes.

## Study 2 Step 15 CLOSED / ACCEPTED (2026-12-14)

The [final assembly](../study2_step15_assembly.md) is `var/study2_step15/source-navigation/v1/` (manifest SHA-256 `51a8e054c7d8acc62c833fb7269772badacd00c0a9102731add7dd3b4630dbe3`). Both the operational Neo4j database `multigranularkg` and the [interoperable RDF package](../study2_step15_rdf.md) at `var/study2_step15/rdf/v1/` (manifest SHA-256 `10ab2235db219de3633c35e6bc2e5fcf270427ae2f7725b14a758f1e594705f7`) match its 203,603 nodes and 332,490 directed edges.

On 2026-12-14 the researcher completed RDF build and verify from `a514033a1f75d2ed8f73d7d09f797bd42a6ef23b`. Both returned `status=ok` and exit 0. The 1,717,468 auxiliary RDF resources and 17,522,856 total quads are serialization counts. Preserve the 86 authority-only cases and the Hub Paper’s bibliographic hold.

At Step 15 acceptance, Step 14 was closed and Steps 16–18 were pending.

### Step 15 acceptance history

The researcher-terminal run of `343e848464d7f9cdd29293a6ad0263d4cc6537d2` produced the accepted [offline assembly](../study2_step15_assembly.md) at `var/study2_step15/assembly/v2/` with all 203,545 nodes and 331,745 edges resolved, zero unresolved and exit 0. Preserve the failed v1 attempt and accepted v2. Step 14 remains closed.

The researcher accepted the [Neo4j import and verification](../study2_step15_neo4j.md) of v2 in `multigranularkg` at checkpoint `c57265a0b5a0dd5a40d0641d44f91912afcda094` with 203,545 nodes, 331,745 edges and 378 isolates.

The researcher verified and accepted [source-links/v1](../study2_step15_source_links.md) from `54055722790f2b7cf9a552bf43eb2aab14c6c174` with 203,545 nodes, 332,282 edges, 537 additions and 2,025 support decisions. Isolates fell from 378 to one. Preserve this package and the unresolved Hub Paper disposition `NO_PUBLICATION_LINK_DOI_OR_CITATION`.

The researcher built and verified [source-navigation/v1](../study2_step15_navigation.md) from `7191b3eeaa320cf555a12967dcd31799e16a3b0f`. The accepted package is complete with zero unresolved navigation bindings, 203,603 nodes and 332,490 edges. Its 58 spans and 208 hasEvidence edges cover 150 missing owner paths. The Hub Paper has documentary access and retains its semantic hold. Preserve all accepted packages.

The researcher completed and accepted the [Neo4j upgrade and verify-navigation](../study2_step15_neo4j.md) from `259adaf0e5e80526ad18aa0768a2ed0377745ef1` with 203,603 nodes, 332,490 edges, zero isolates, 204,455 documentary paths, 150 bridges, 1,657 canonicals and `hubPaperBridge=true`.

## Step 14 production alignment materialized offline

The researcher authorized production incorporation after the bounded quality review. The v0.1.9 derivative is `var/study2_step14/materialized-alignment/v1/snapshot.json`. Its sibling group, relation and quality-decision ledgers trace each change to the frozen frames and review evidence. Run `python -m src.evaluation.step14_materialization verify` from the repository root. On a fresh checkout with the frozen local inputs, use the same command with `build` first.

The derivative retains 1,628 automatic groups and all 29 historical approvals, with 8,023 source-to-canonical links. The 39-member NWM group and its three incident typed relations remain held. Four typed proposals were removed, three additional abstentions and one unresolved Q014 relation were withheld. Of 210 incorporated typed predictions, three reuse existing triples. Fourteen distinct preferred-label refinements were applied. Five other label suggestions lost specificity or changed the denoted unit. Q014/T1–T2 passed individual validation. Q020 uses the publication’s explicit HYPE release shorthand and general-model description through a separate offline disposition. Both original failed receipts remain intact.

Orders 55 and 60 are recorded in the [structural trajectory](../../results/metrics/trajectory.md). Structural metrics count physical nodes and edges. For consolidation, each unmapped source-local representative and each materialized group counts once against the fixed Order 55 denominator. The full graph retains 201,888 source-local nodes and adds 1,657 canonical nodes, representing 195,522 logical entities.

## Step 14 confirmatory human evaluation

The [frozen protocol](../study2_step14_confirmatory_evaluation_v1.md) and design were committed before the single 135-group and 105-triple draw. Three independent review packages and their private crosswalks live under `var/study2_step14/alignment-evaluation/confirmatory-v1/`. Each reviewer assesses 45 complete identity groups and 35 directed relations. The shared calibration session has separate cases and exports. The [confirmatory closure](../study2_step14_confirmatory_results.md) records the initial identity pass and relation failure, followed by revised numerical passes for both populations. The historical evaluations remain unchanged. Subsequent production incorporation follows the bounded decisions recorded above.

Order 55 uses the frozen exact-deduplicated source-local graph. The earlier trajectory records retain their original inputs and values.

## Exact source-local extraction derivative and revised frames

The [offline extraction deduplication and reprojection](../study2_step14_extraction_deduplication.md) produces the pre-evaluation derivative under `var/study2_step14/deduplicated-alignment/v1/`. The revised unsampled frames contain 1,629 automatic semantic identity proposals and 221 typed relations. The 29 historical approval records retain their exact authority. Two overlapping projected proposals remain held. The existing exploratory pilot and final-alignment/v1 remain reproducible against their original inputs.

## Final Step 14 offline alignment closure (2026-11-27)

The [final alignment package](../study2_step14_final_alignment.md) closes the residual Batch and preserves the v2 membership overlay. The unsampled populations contain 2,084 automatic identity groups and 221 directed relation predictions. All 29 historical approvals remain separate. Two terminal mechanical failures are recorded. The next research decision concerns the independent human evaluation protocol.

## Bounded residual identity extension closed

The [residual closure and final relation Batch](../study2_step14_residual_relations.md) records 2,117 disjoint identity groups, including four preserved scopes with explicit production consistency holds. The researcher subsequently excluded those four memberships from prospective consolidation. Use `residual-relations/v2` for dispatch. It contains 2,520 cases in 897 requests and projects against 2,113 groups covering 9,908 occurrences. The earlier pre-production population below remains the comparison baseline.

## Step 14 pre-production adjudication closed

The [final relation closure](../study2_step14_relation_closure.md) records the scoped NWM supersession and the final unsampled populations. The 2,195 disjoint identity groups cover 8,911 occurrences, and the 104 distinct directed relation predictions retain their original evidence. Independent human evaluation remains pending.

## Ontology v0.1.9 formally frozen (2026-11-26)

The researcher authorized the freeze after manual HermiT classification passed. The [formalization record, §15](../ontology_formalization.md) identifies the verified OWL and records the inferred-hierarchy inspection. The Step 14 identity-closure package below retains its original v0.1.8 representation assessment.

## Step 14 identity adjudication closed (2026-11-26)

The [identity closure](../study2_step14_identity_closure.md) records 2,166 automatic proposals covering 8,813 occurrences and 29 protected researcher approvals covering 99. All 157 conflict components have terminal dispositions. The ignored package at `var/study2_step14/identity-closure/v1/` records 45 supersessions and the D-16 representation holds. The next workstream is typed-relation assessment using the consolidated relation inputs. Production graph writes and independent evaluation remain pending.

## Prospective Step 14 policy amendment (2026-11-12)

The [automatic identity acceptance amendment](../study2_step14_automatic_identity_acceptance_v0.1.md)
supersedes only universal per-case human approval for future production. A frozen
automatic procedure may accept identities with independent bounded probabilistic,
model-blind human evaluation; automatically accepted is not human verified.
Historical checkpoints below, the 29 pilot approvals and frozen outputs retain
their original authority. No identities or canonical mappings are approved here.

Focused offline feasibility consumer: `src.evaluation.step14_automatic_acceptance_preview`,
using saved `adjudication-triage/v1` and its pinned sidecars. A/B safeguards and the
one-time 60/80/100-judgment evaluation blueprint are provisional. No sample is drawn.
The corrected v0.2.0 feasibility simulation uses LLM-positive/entity-level and
exact entity-owned identifiers as predicted support, not human verification.
Unspecified metadata alone no longer forces a hold; explicit conflicts, evidence
gaps, incomplete semantic comparison sets and unsafe overlaps remain blocked.
Raw source/capture version differences are not inferred entity-version conflicts.
Corpus execution remains researcher-terminal work. Freeze and independently
evaluate production rules before sampling/materialization; retain the ontology
gate before canonicalization/Step 15.

> Operational milestone checkpoint, 2026-11-11. This navigation aid does not replace methodological authorities. Historical handoffs remain in Git history.

**Step 14 scope update (2026-11-06):** On `feature/cross-source-semantic-alignment`, follow the [researcher-approved prospective scope and completion decision v0.1](../study2_step14_scope_and_completion_decision_v0.1.md). It bounds candidate discovery and completion without approving additional identity cases or canonical allocation; the Step 13 checkpoint below remains historical authority.

## Step 14 recommendation-generation checkpoint (2026-11-11)

**Recommendation generation: CLOSED with four retained invalid units / six unresolved
pairs. Step 14 itself remains OPEN.** Researcher-confirmed final consolidation:
**14,545 validated units / 73,416 unique pairs**, comprising 14,528 original Batch
units and 17 isolated live recoveries. Local output:
`var/study2_step14/live-recovery/v1/consolidated-v1/` (`recommendations.jsonl`,
`summary.json`). Dataset SHA-256, verified against the saved bytes:
`51b48500fd3cd41d5e421effaadf3b495ae6e54cdf1818c40a3edd116c3468ec`.

The unresolved units are `step14:U002220`, `step14:U004656`, `step14:U005240`
(one pair each), and `step14:U005870` (three pairs). They remain excluded, not
repaired or promoted. No further replay is planned. The summary's `complete=false`
correctly records incomplete pair coverage; checkpoint closure does not override it.
Original Batch and supplemental live accounting remain separate. The 20 prior
completed pair assessments and 609 prior group overlaps remain separately accounted
from the 74,051-pair candidate pool.

Semantic calibration is closed. Selected instructions remain the original pilot plus
`step14-semantic-calibration/0.1.0` clarification, **without** the v3 category
clarification; see [production contract](../study2_step14_production_recommendations_v0.1.md).
Instruction SHA-256: `02484da6f9e5d85880091940dec0ca91079f1943861fabffcab92aa7497f3b63`.
The 83/89/39-pair calibration diagnostics and final recommendations are not gold-standard
accuracy estimates or approved identities. Preserve all historical contracts,
calibration artifacts, production journals, raw receipts and ignored recovery outputs.

**Next workstream:** focused offline recommendation/coverage analysis, bounded identity
adjudication, the existing ontology decision gate, canonical consolidation and KG
assembly under their applicable authorities. No automatic approvals, canonical
allocations or KG writes follow from this checkpoint. Follow the existing scope and
identity/granularity policies; do not reopen recommendation generation.
Historical sections below describe Step 13, not the current Step 14 status.

## Historical Step 13 checkpoint

**Study 2 Step 13: CLOSED / ACCEPTED within documented scientific limits.** See [completion acceptance](../handoffs/STUDY2_STEP13_COMPLETION_ACCEPTANCE.md) and [researcher-confirmed diagnostic decisions](../evaluation/study2_step13_diagnostic_review_confirmed_2026-10-30.json).

Branch: `codex/publication-human-core-annotation-ui`. Accepted v4.1 implementation checkpoint: `f506ec9644707552c435b74400e63049ac27a738`. Measured relationship-consumer checkpoint: `bbb15281f5e6709ba3988289dcc0f0275caf28a6`. Historical preparation/closure commits and authorities remain unchanged.

## Selected outputs and authorities

- HydroShare, GitHub and CIROH Hub: `var/study2_step13/source-local-supplemental-review/v4.1/owners/`, 335 complete owners. Owner-level totals: **4,986 nodes + 4,403 edges**. Group-level admissions: **9,463 = 5,060 nodes + 4,403 edges**, across 1,005 selected complete responses. **407 governed derived construction inputs are separately accounted and now consumed in the v4 evaluation snapshot** under the approved relationship-consumer authority. Original Batch and supplemental live accounting remain separate.
- Publications: `var/study2_step13/publications-gpt61-batch/v1/`, selected accepted projections verified in `var/study2_step13/publications-production-verification/v1/`. **10,886 completed-protected requests and seven terminal exceptions** out of 10,893; 182,255 node occurrences and 89,021 edge occurrences are not globally distinct KG entities.
- Current ontology **v0.1.7, formally frozen**: [formalization §13](../ontology_formalization.md#13-dataset-range-amendment-017-formally-frozen). Historical extraction authority versions and pins remain unchanged.
- [Step 13 construction policy](../study2_step13_construction_acceptance_policy_v0.1.md), [materialized evidence amendment](../study2_materialized_corpus_evidence_amendment_v0.1.md) with implementation v0.5, and [v4.1 adjudication authority](../study2_v4_1_reviewer_adjudication_v0.1.md). Three explicit reviewer exclusions and their authentic accepted counterparts remain traceable; six malformed abstentions remain quarantined.
- Publications keeps its separate frozen production/evaluation authorities. Step 11/12 authorities, original responses, historical v2/v3/v4 interpretations and source snapshots remain immutable. Earlier implementation-only pending statements do not override the completed acceptance record.

## Scientific limits and next workstream

The 12 diagnostic cases have **11 Supported / R03 Questionable**, including R09 Supported. Judgments are ChatGPT-assisted, researcher-confirmed and **post-production**, not independent/blinded evaluation or population precision/recall/F1. All six family × ordinary/conditional strata are covered twice; three earlier selective adjudications are reused. The retrospective timing deviation is explicit. R03's Algorithm-versus-Method concern remains documented without retyping or exclusion. Holds, abstentions, zero-yield owners, seven Publications exceptions and unresolved cross-source identities remain limitations.

## Measured pre-alignment checkpoint and transition

The researcher completed the **v4 evaluation-only order-50 measurement**, governed by [relationship consumer v0.1](../study2_step13_relationship_consumer_v0.1.md). Local root: `var/study2_step13/pre-alignment-metrics/v4/`; metric record: `metrics/snapshots/step13_semantic_pre_alignment.json`.

| View | Nodes | Edges | Information density | Relational richness |
|---|---:|---:|---:|---:|
| Full | 215,653 | 337,562 | 4.471021 | 1.617979 |
| File-inventory-excluded | 202,952 | 324,619 | 4.495861 | 1.653825 |

211,329 approved derived edges were added; 67,928 generic mentions were suppressed by precedence. Original v3 nodes/edges and historical authorities remain unchanged. Isolation decreased from 89,787 to **472**: Hub 348, GitHub 89, HydroShare 12, Publications deterministic 23. These counts describe occurrence-based structural coverage, not accuracy or cross-source entity uniqueness. Snapshot SHA-256: `1f3e3ca0ba8d6e012652ab986875a994aa2ba700cb0cdd8ddb409d99c6238209`.

**Order-50 promotion is COMPLETE after hash verification.** The existing v4 metric JSON is now tracked at `results/metrics/snapshots/step13_semantic_pre_alignment.json` (SHA-256 `d98c065cc0f0bc78aa40e7552bdb809de2a44a11d02bf19abe2a0c77e137a43e`); `results/metrics/trajectory.md` was regenerated from saved records without a new measurement. Historical order-10/20/30/40 files remain byte-identical. See [frozen-scope promotion](../study2_order50_frozen_scope_checkpoint.md). The deterministic order-40 baseline remains 28,406 nodes / 32,809 edges.

Bounded read-only residual review: `var/study2_step13/residual-source-anchoring/v1/` (`synthesis.md`, `diagnostic.json`, `representatives.json`), reproducible with `src.evaluation.residual_source_anchoring`. All 472 exact IDs reconcile. 445 source-bound occurrences are outside active family D-26 profiles; four Hub nodes have provenance-only anchoring (three Procedures, one Paper); 23 deterministic Publication Tools retain unresolved bibliographic roles. These are mechanical triage classifications, not independent semantic judgments. Existing held edge/evidence/parent-path failures remain held. No blanket mentions expansion or automatic residual repair is authorized.

**At the historical Step 13 transition, Step 14 alignment had not begun; the current workstream is recorded above.** The 445 potential weak-mention extensions remain a separately governed prospective option, not part of this frozen checkpoint. **Step 15 obligation:** every retained entity should have an explicitly navigable, evidence-grounded source provenance path, separate from substantive semantic relationships. Check connected entities too: zero-degree auditing alone does not establish source reachability. Any residual weak-mention/source-anchor amendment requires a separate researcher decision. Graph reachability is distinct from source provenance: zero-degree nodes have no nonempty graph path, but their original evidence remains traceable. Preserve this boundary rather than optimizing toward zero isolates. No semantic alignment or final KG assembly occurred in this task.

Follow local `AGENTS.md`. Do not repeat completed extraction, diagnostic reviews or corpus evaluations; do not modify historical journals, frozen outputs or ontology. Provider calls, graph writes and semantic alignment require their own authorization. Step 14A remains optional/default skipped under the existing policy. Preserve exact source-local identities and evidence before any later resolution.
