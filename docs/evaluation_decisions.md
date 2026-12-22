# Evaluation Decisions — Study 2

**Multi-Granular Knowledge Graph for Heterogeneous CIROH Artifacts — Intrinsic Evaluation Strategy**

**Final technical status.** Steps 17.1, 17.2, 17.3 and Step 17 are CLOSED and ACCEPTED. Study 2 experimental and technical work is COMPLETE. Step 18 remains pending for manuscript preparation and Study 3 handoff. Earlier plans and pending-status notes describe their original checkpoints. Citation checks and manuscript choices remain with Step 18.

**Current reporting authorities.** The [final results inventory](STUDY2_FINAL_RESULTS_INVENTORY.md) indexes the [structural trajectory](../results/metrics/study2_structural_trajectory.md), [integrated intrinsic evaluation](../results/metrics/study2_intrinsic_evaluation.md), [fact recoverability results](../results/metrics/fact_recoverability/README.md) and [GraphRAG characterization](../results/metrics/step17_3/v1/README.md).

**Purpose.** This document records the evaluation design for Study 2: which metrics are
computed, at which points in KG construction, and how structural comparison against
Microsoft GraphRAG is framed.
It is a decisions record (rationale + table skeletons) intended as direct input to the
manuscript's evaluation section, and as the contract for the metrics-computation script.

**A note on justification.** Each methodological decision below is tagged with its
justification status: anchored (a verified source exists, e.g. MINE in the proposal),
`[CITE-NEEDED: …]` (a reference must be found before the manuscript), or argued (justified
by explicit reasoning rather than citation). Citations are NOT invented here; placeholders
mark where literature support must be added. This doubles as a checklist of what still
needs grounding.

## Manuscript reporting checkpoint — Human Core GPT-6.1 selection (2026-10-20)

**Status:** Researcher decision recorded for later Study 2 manuscript/dissertation
writing (Step 18); **not** a manuscript draft, new confirmatory evaluation, or
authorization to dispatch the full corpus. On 2026-10-20, the researcher
selected `gpt-6.1-sol` as the **prospective Publications semantic-production
model** for Step 13, and decided to **report its Human Core N=5 findings in
the manuscript alongside the historical GPT-5.6 results**, rather than
reporting only GPT-5.6.

### Results to bring into the manuscript

The five original Human Core units and frozen reference support are shared:
**118 nodes and 61 relations**. The original GPT-5.6 Step 7B strict
evaluation is **confirmatory**; the subsequent GPT-6.1 strict evaluation is
explicitly **POST-HOC MODEL SENSITIVITY**, using the unchanged matcher and
Human Core. Both models' semantic-recovery and source-support rates are
**secondary, researcher-confirmed post-hoc analyses**, not substitutions
for strict precision/recall/F1.

| Measure | GPT-5.6 Sol | GPT-6.1 Sol |
|---|---:|---:|
| Strict node TP / FP / FN | 30 / 79 / 88 | 32 / 95 / 86 |
| Strict node F1 | 0.264317 | 0.261224 |
| Strict relation TP / FP / FN | 6 / 62 / 55 | 7 / 60 / 54 |
| Strict relation F1 | 0.093023 | 0.109375 |
| Human Core node semantic recovery (one-to-one) | 64/118 = 54.2373% | 78/118 = 66.1017% |
| Human Core relation semantic recovery (one-to-one) | 33/61 = 54.0984% | 41/61 = 67.2131% |
| Source-supported node predictions | 103/109 = 94.4954% | 120/127 = 94.4882% |
| Source-supported relation predictions | 66/68 = 97.0588% | 65/67 = 97.0149% |

**Interpretation:** GPT-6.1 yields 14 additional researcher-confirmed
semantic correspondences among Human Core nodes and eight among relations,
with essentially unchanged source-support rates. The strict *node* F1 is
slightly lower for GPT-6.1; its strict *relation* F1 is slightly higher.
Do **not** describe GPT-6.1 as uniformly better on all strict metrics.

**Critical reporting boundaries:**
- Semantic recovery measures one-to-one correspondence with Human Core;
  **it is not a revised strict Recall or F1**.
- Source-supported prediction rate asks whether each assertion is supported
  **as proposed** (including typing and relation endpoints), even when Human
  Core omitted it; **it is not conventional gold-referenced Precision**.
- The secondary judgments used **ChatGPT-assisted exhaustive
  pre-adjudication with researcher confirmation of grouped recommendations
  and escalated cases**. The researcher did **not** independently and blindly
  re-annotate every GPT-6.1 prediction. Preserve this provenance when writing
  the paper; do not describe it as an independent blinded human evaluation.
- N=5 was a deliberately bounded Human Core. No statistical significance,
  equivalence, full-corpus generalization or demonstrated causal improvement
  follows from these descriptive comparisons.
- Preserve the original confirmatory GPT-5.6 Step 7 closure, strict results,
  fixed Human Core, ontology and matching contract; **do not reopen Step 7C**.
  GPT-6.1 results are a model-selection/post-hoc sensitivity companion.
- The choice of GPT-6.1 for prospective Publications production additionally
  considers the earlier paired smoke's lower observed API cost and higher
  latency. This note does **not** authorize an API run or set a monetary cap;
  later Step 13 production preparation should estimate cost and satisfy the
  already-approved execution-manifest budget/STOP provisions minimally.

### Exact source artifacts to reuse at manuscript time

- GPT-5.6 corrected strict Step 7B:
  `data/curation/papers/m2/human_core_gold/publication_human_core_n5_corrected_evaluation_step7b_pre_freeze_v1.0.0.json`
- GPT-5.6 researcher-reviewed secondary sensitivity:
  `data/curation/papers/m2/human_core_gold/publication_human_core_n5_corrected_evaluation_posthoc_semantic_equivalence_researcher_review_v1.0.0.json`
- GPT-6.1 strict post-hoc model sensitivity:
  `data/curation/papers/m2/publication_human_core_n5_gpt61_extraction/gpt61_posthoc_strict_evaluation_v1.0.0.json`
- GPT-6.1 researcher-reviewed secondary sensitivity and its provenance ledger:
  `data/curation/papers/m2/publication_human_core_n5_gpt61_extraction/gpt61_posthoc_secondary_researcher_review_v1.0.0.json`
  and
  `data/curation/papers/m2/publication_human_core_n5_gpt61_extraction/gpt61_posthoc_researcher_judgment_ledger_v1.0.0.json`
- Frozen secondary review criteria:
  `docs/publication_human_core_posthoc_semantic_equivalence_sensitivity_protocol_v0.1.1.md`.
- GPT-6.1 strict evaluation was committed as `22309460`;
  GPT-6.1 reviewed secondary results as `238e1f8`.
  Keep the corresponding Markdown summaries as report-ready references.

**Writing follow-up (not now):** When drafting the Study 2 evaluation
section, present both models in one explicitly labeled comparative table,
identify GPT-5.6's confirmatory status and GPT-6.1's post-hoc status, and
discuss strict vs. semantically grounded coverage separately. Make the
production-model choice traceable to these observations, not a claim of
statistically established superiority.

---

## SciERC post-run failure-handling decision — 2026-10-06

The researcher explicitly approved
[`scierc_postrun_failure_isolation_amendment_v0.1.0.md`](scierc_postrun_failure_isolation_amendment_v0.1.0.md)
after completed official test execution and diagnostics of inconsistent model
mentionText/span pairs. **This amendment was not predeclared and is not a
confirmatory failure-handling policy.** Before accessing gold, fix and hash both
views: (A) uniformly exclude only inconsistent entities and their dependent
relations while retaining independent records unchanged, with all other errors
fail-closed; (B) document-rejection sensitivity using the original 98 valid
predictions and empty collections for the two originally rejected documents.
Both use the complete frozen 100-document gold and unchanged native scorer and
must be reported regardless of outcome. No correction, inferred intent, semantic
adjudication, new predictions, provider rerun, or Publication Production Acceptance
is authorized. Original runtime evidence and frozen authorities stay unchanged.
Step 9 remains open; Step 8 acceptance/closure is unaffected.

## Current accepted architecture

The authoritative prospective Study 2 evaluation architecture is
[`study2_evaluation_protocol_amendment_v0.3.md`](study2_evaluation_protocol_amendment_v0.3.md)
and [`publication_step5_evaluation_authority_v0.1.4.md`](publication_step5_evaluation_authority_v0.1.4.md),
both **FROZEN/CLOSED**. Step 8 execution remains separately authorized. It governs this
decisions record wherever historical design text conflicts with it. The current
architecture is: bounded, model-blind **Human Core N=5**; independent **reliability
N=2**; complementary candidate-conditioned **N=6 pooled validation** with full
independent 6/6 review of the same 182 items before reconciliation and optional
non-exhaustive omission observations; a **SciERC external IE anchor**; and **GraphRAG for
structural comparison only**. The N=6 candidate source is the frozen corrected
`step5_n6` cohort, not the historical 227-request C1 realization. No standalone
exhaustive/model-blind completeness procedure, audit-to-pool matching, saturation,
missed-reference proportion, or completeness statistic is a current requirement.
Historical three-LLM, broad-gold-standard, paired per-model GraphRAG, and prior audit
design text below are retained as design history, not current authority.

The 6/6 replication successor was authorized before any Step 8 production judgment
or activation file. Its paired candidate-support agreement plan is exact observed
agreement and three-category nominal Cohen's kappa, with confusion/count tables,
overall (182), nodes (133), and relations (49); target-level results are descriptive
only where support is adequate. This is not extraction IAA or Human Core reliability.
The historical 2/6 authorities and accepted primary package remain byte-identical.

### Step 8 researcher acceptance — ACCEPTED / FROZEN_CLOSED

The researcher accepts the Step 8 closure materialized at commit
`edece69d545eb08ef54b269f2cc5f7c649b6abc8`. Step 8 is **ACCEPTED / FROZEN_CLOSED**.
This acceptance binds the exact file
`data/curation/papers/m2/publication_step8_final_evaluation/publication_step8_closure_freeze_v1.0.0.json`
with SHA-256 `f1b434fbc995f17222ba4bb65a4e220af5856d5a3f6be9d4a10b4f3c6ba56b94`.

This note records acceptance after materialization; the freeze snapshot's pending
acceptance field and the summary are preserved as historical bytes, not rewritten.
The initial reviews/agreement, reconciliation export, and all final evaluation
artifacts remain byte-identical. Step 9 remains open and separately paused; this
acceptance changes none of its status or authorization boundaries and does not
authorize its resumption or provider execution.

### Step 8 initial-review agreement interpretation

The frozen unreconciled Step 8 agreement artifact reports exact observed agreement of
171/182 = 0.939560 and three-category nominal Cohen's kappa of -0.007549 overall.
The expected agreement is 0.940013. Reviewer marginals were highly concentrated in
`supported_as_proposed` (172/182 versus 181/182), which explains the divergence
between high raw agreement and near-zero kappa. Nodes report 124/133 = 0.932331
observed agreement with kappa 0; relations report 47/49 = 0.959184 observed agreement
with kappa -0.010309.

Kappa remains reported because it was predeclared, but it must be interpreted alongside
exact agreement, marginals, and the frozen confusion tables rather than alone.
Reconciliation does not alter the initial kappa or any initial-review agreement result,
and no replacement reliability metric is added post hoc. The prevalence/marginal-
imbalance interpretation requires literature support before manuscript use.
`[CITE-NEEDED: methodological source on Cohen's kappa under highly imbalanced category marginals/prevalence.]`

---

## 1. Framing: intrinsic evaluation, two purposes

The proposal (Section 3.4) commits to a **multi-layer intrinsic evaluation** with three
components: (i) extraction accuracy and semantic depth against a gold standard, (ii)
consolidation measured by redundancy reduction, and (iii) ontology soundness via
competency questions and consistency checks. The proposal explicitly frames this as
"comparative only in an intrinsic sense — measuring improvements across stages of the
pipeline rather than against external baselines," because no external ontology/KG exists
for the CIROH ecosystem.

**Addition from the proposal defense.** During the defense, an external comparison was
added *for two schema-agnostic structural metrics only* (information density, relational
richness), against a KG produced by Microsoft GraphRAG. This is consistent with the
proposal because these two metrics do not depend on the schema, so they can compare two
KGs with different schemas fairly. This addition is recorded as a defense commitment, not
a post-hoc change. `[CITE-NEEDED: Microsoft GraphRAG — the original GraphRAG paper/library
reference for the baseline.]`

The evaluation therefore serves **two distinct purposes**, which must not be conflated:

- **Purpose 1 — Internal trajectory (self-comparison).** Structural metrics measured at
  successive construction points, each compared against earlier versions of the *same* KG.
  Characterizes how structural density and relation-type diversity change as additional
  sources are integrated and entities are later consolidated. No external baseline. This
  is the proposal's intrinsic stance.
- **Purpose 2 — External comparison (vs. GraphRAG).** The two schema-agnostic metrics
  measured on the *final assembled* KG and on GraphRAG's KG of the *same complete corpus*.
  Shows that the ontology-guided pipeline yields a structurally richer graph than a
  schema-agnostic one. GraphRAG enters only at the final state.

The two purposes meet at one state — the **final assembled KG** — which is both the last
point of the internal trajectory and the operand of the external comparison.

**Scope boundary (important for honest claims).** Density and richness measure *how much
structure*, not *how correct* it is. A denser graph is not automatically a better one.
Correctness evidence is established separately under the amended human-reference components
and logical soundness through the formal HermiT validation gate. The schema-agnostic
comparison supports a claim of *structural richness*, which—combined with correctness
and consistency evidence—supports the overall claim of a faithful, rich representation.
It is one leg of the argument, not the whole.

---

## 2. Metrics, defined

### 2.1 Structural metrics (schema-agnostic) — measurable now

The definitions below document the original Step 16 policy. The
[Step 17.1 refinement](#step-171-revised-attribute-policy) governs the separate
retrospective Multigranular KG trajectory. The scoped [Step 17.3 decision](#5-external-comparison-vs-microsoft-graphrag) governs the final comparison, including field selection and the availability of relational richness.

Inspired by the Measure of Information in Nodes and Edges (MINE) benchmark (proposal ref
[97]). `[CITE-NEEDED: confirm MINE citation [97] resolves to the correct reference in
references.bib.]`

- **Information density** — average number of *semantically informative* attributes and
  relations per entity, **excluding purely administrative or identifier fields** (e.g.
  internal IDs, checksums, bag URLs, timestamps). *Decision (argued):* the exclusion list
  must be defined explicitly and applied identically to both KGs in the comparison, or the
  metric is not comparable. The script defines one fixed global administrative/identifier
  exclusion set plus a small class-specific mapping for keys whose meaning is contextual.
  Both sets and their observed per-class use are recorded in every metrics result. False
  Boolean values remain countable when their keys are informative; administrative Boolean
  keys are excluded by policy rather than treated as absent.
- **Relational richness** — average number of *distinct relation types* incident on each
  entity. Counts relation-type variety per node, not relation volume.

Both are schema-agnostic: they ask "how many informative attributes / distinct relation
types per entity," never "does class X exist." This is precisely why they can compare KGs
with different schemas (ours vs. GraphRAG's).

#### File-inventory sensitivity policy

`File`, `DatasetFile`, and `RepoFile` are legitimate semantic KG content: they represent
declared repository files, dataset distributions, and documentation source files. They
remain in every actual KG output. Structural metrics are always reported in two variants:

- `full` is the primary description of the actual KG product and uses every node and edge;
- `file_inventory_excluded` is a sensitivity analysis introduced after the deterministic
  trajectory revealed the effect of explicit file-level granularity. Its policy was frozen
  before generating the GraphRAG baseline and conducting the external comparison. It
  excludes the complete explicit file-inventory layer and all edges incident to it.

Both variants are always reported together and neither result is suppressed. The
sensitivity analysis does not delete or alter graph content. Its frozen executable class
policy is:

```python
FILE_INVENTORY_CLASSES = frozenset({"DatasetFile", "File", "RepoFile"})
```

The approved class-to-inventory-ID audit is `DatasetFile` → A-D03, `File` → A-C02, and
`RepoFile` → A-C02. The class set is the selector; inventory IDs are validation checks,
not a second filtering rule. An approved class with an unexpected inventory ID causes
evaluation to fail.

The frozen artifacts contain 757 `DatasetFile` nodes, all degree one and incident only to
`hasFile`; 11,702 `File` nodes, all degree one and incident only to `hasFile`; and 242
`RepoFile` nodes, all degree two and incident to both `hasFile` and `hasSourceFile`.
`DatasetFile` represents 58.773292% of the HydroShare graph and `File` represents
92.083727% of the GitHub graph. Thus the explicit file-inventory layer is dominated by
degree-one `File` and `DatasetFile` nodes, while CIROH Hub `RepoFile` nodes connect both
their source repository and their derived documentation page. Removing `RepoFile` in the
sensitivity view also removes its `hasSourceFile` edges because the complete inventory
layer is excluded—not merely leaf edges.

Selection is never based on degree or relation name. Excluded edges are derived only from
whether their source or target is an excluded node. Consequently, a file-inventory node
with several relations remains excluded and an unrelated degree-one node remains retained.
Every numerator and denominator is recomputed independently on the retained graph.

Metric snapshots use `schemaVersion: "1.2"` and `evaluatorVersion: "1.2.0"`. They record
the input path and SHA-256, the
attribute-exclusion policy, excluded classes, counts by class, endpoint-derived excluded
edge counts by relation, and deterministic digests of excluded node and edge IDs. Each ID
digest sorts IDs lexicographically, joins them with `"\n"`, appends one final `"\n"`,
encodes UTF-8, and computes lowercase SHA-256. Individual excluded IDs are not persisted.

### 2.2 Consolidation metric — measurable across stages

- **Consolidation ratio** = (unique canonical entities) / (total extracted entity
  mentions). Lower values indicate greater consolidation of extracted mentions into
  shared canonical entities. The ratio measures the degree of consolidation, not its
  correctness; erroneous over-merging can also lower the ratio. Measured at three points
  (§3): before semantic alignment, after alignment, after assembly. *Decision (argued,
  from proposal):* computed **globally and per entity type**, to separate intended
  multiplicity (e.g. versioned datasets) from undesirable duplication.

### 2.3 Human-reference metrics — bounded current evidence

Human Core N=5 scoring and the N=2 reliability procedure are frozen/closed under their
existing matching and closure authorities; they are bounded evidence, not claims against a
broad “gold standard.” Complementary N=6 pooled validation is a frozen current
architecture. Optional incidental omission observations are outside its positive pooled
reference and excluded from Recall/F1 and completeness-related statistics. The SciERC
adapter binding is frozen as a separate external anchor; see amendment v0.3 for current
boundaries and execution status.

### 2.4 Ontology validation — partially done

Competency questions as Cypher/SPARQL queries (pending instances), logical consistency via
the formal HermiT gate (PASS for formally frozen ontology 0.1.5 — classification completed,
consistent, zero named unsatisfiable classes, and no execution errors), and constraint
validation during assembly. Recorded for completeness; the formalization phase already
established consistency. The validated ontology 0.1.5 OWL SHA-256 is
`ce5f6d3d8ac926dc8ff872c9a36066758a86068b6681417bf7edc6aaeccf1e71`.

---

## 3. Measurement points (the trajectory)

Two granularities of trajectory are distinguished. **Fine granularity is adopted** (decision
confirmed), because density and richness evolve as sources are added and entities
consolidated, and the fine trajectory makes source-driven structural changes visible at low marginal
cost (re-running the same script).

The construction pipeline stages and their measurement points are cumulative:

| Stage | Measurement point | Structural metrics | Consolidation ratio | LLM-model dimension? |
|---|---|---|---|---|
| Extraction (per source) | after HydroShare det. | density, richness | (mentions, pre-consolidation) | no (deterministic) |
| | after +GitHub det. | density, richness | | no |
| | after +Hub det. | density, richness | | no |
| | after +Papers det. | density, richness | | no |
| | after Publication semantic layer added | density, richness | ratio "before alignment" | governed by the amended evaluation architecture |
| Alignment (consolidation) | after semantic alignment | density, richness | ratio "after alignment" | governed by the amended evaluation architecture |
| Assembly | after graph assembly | density, richness | ratio "after assembly" | governed by the amended evaluation architecture |

Thus “+ GitHub” means the concatenated HydroShare and GitHub mention graphs, not GitHub in
isolation. Module-only diagnostics may be computed for quality control, but they are stored
separately and do not become internal-trajectory rows. Pre-alignment cumulative snapshots
perform no canonical-key matching, stub resolution, semantic merging, or consolidation.

The cumulative structural metrics are not expected to be monotonic. Adding a source
dominated by low-degree or attribute-sparse entity classes can lower a global average while
still increasing graph coverage and total represented information. Global values must
therefore be interpreted together with node and edge counts and per-class diagnostics.

*Historical note — superseded:* the previous ×3 model matrix is not a current requirement.
Any future evaluation design must follow the prospective architecture in amendment v0.3.

*Decision (argued):* the three proposal-mandated consolidation-ratio points (before/after
alignment, after assembly) are the coarse trajectory; the per-source structural points are
the fine trajectory. Both use the same script on different node/edge snapshots.

*What "before vs. after alignment" means.* The deterministic and LLM extractors **seed**
entity mentions with their best deterministic key (ORCID/ROR/SPDX, else name key) but do
**not** merge duplicates. Semantic alignment is the separate step that merges equivalent
mentions (the multiple "David Tarboton"s, the "University of Alabama" variants, the same
Tool across HydroShare and the Hub). The difference between the two ratios is exactly the
effect of consolidation. (This alignment step is not yet built; it is a pending pipeline
component.)

---

## 4. Historical three-LLM robustness analysis — superseded

This section preserves the earlier design rationale only. It is superseded by the current
accepted architecture above and must not be used to require three LLMs, select a model, or
define a correctness baseline.

**Models (confirmed):** `gpt-oss-120b`, `qwen3.6-27b`, `gpt-5.5-2026-04-23`.
`[VERIFY: confirm these exact identifiers at experiment time — model names version
rapidly; qwen version was confirmed by the lab.]`

**The claim is robustness, not model selection.** The contribution is NOT "which LLM is
best." It is that the **intrinsic improvement holds regardless of the model used** — i.e.
the ontology-guided pipeline produces a structurally rich KG, and its advantage over the
schema-agnostic baseline persists, across all three models. `[CITE-NEEDED: a reference
motivating multi-model robustness / sensitivity analysis as a validity practice in
LLM-based extraction.]`

**Why the model dimension is bounded.** The LLM affects only the interpretive extraction
layer. Everything else (deterministic extraction, ontology, consolidation, assembly) is
identical across models. So a model change varies only the LLM-produced subgraph.

**Reporting decision (argued):** report structural metrics on the **full KG** per model
(the real product; the primary robustness evidence), and, as a supporting analysis, on the
**isolated LLM-layer subgraph** per model (which isolates the model's effect, since the
large deterministic portion can otherwise dilute model differences). The full-KG view
carries the main robustness argument; the isolated view shows even the model-sensitive part
is stable.

**Cost/ordering note (pending).** Running the LLM extraction ×3 (and GraphRAG ×3, see §5)
multiplies compute. Open models (`gpt-oss-120b`, `qwen3.6-27b`) are cheaper/local;
`gpt-5.5-2026-04-23` is the paid one. *Suggested order:* validate the full evaluation
pipeline with the open models first, reserve the paid model for last, to avoid burning
costly credits while debugging. Budget to be defined with the advisor (ties to the pending
lab OpenAI-credit item).

---

## 5. External comparison vs. Microsoft GraphRAG

**Step 17.3 · CLOSED and ACCEPTED.** The researcher accepted the independently reviewed characterization measured at `6f883582`. The reporting update changes the status and generator digest only.
Compare the frozen Microsoft GraphRAG 3.3.0 Standard graph through `finalize_graph`
with the [Order 70 full record](../results/metrics/step17_1/v1.1.0/trajectory.json)
under policy 1.1.0. Both populations cover all four artifact families. This decision
supersedes the earlier expectation of identical field exclusions and two numerical
cross-graph measures. The internal trajectory, its file-inventory sensitivity view
and consolidation results remain unchanged. Apply no file-inventory filter to GraphRAG.

**Native representation.** Each finalized entity is one node keyed by `id`.
Resolve source and target by exact entity title, retaining every relationship row
and every isolated entity. Count parallel and reciprocal rows independently. Count
a self-loop once at its node. Preserve native aggregation, parser limitations and
orphan filtering. No repair or relationship reclassification is part of measurement.

**Information Density.** Use the same nonempty-value rule, incidence convention and
six-decimal rounding as Step 17.1. In GraphRAG only `title` and `description`
can each contribute one property occurrence per node. Title carries descriptive
content even though endpoints use it for lookup. Entity `type` supplies classification.
Exclude internal and display IDs, text-unit links, frequency, degree, all other
administrative or derived fields and all relationship attributes. Sum informative
occurrences and incident edge occurrences before dividing by all nodes. Round each
mean independently. Use Order 70’s approved class-specific properties and label
supplement without reinterpreting them through the GraphRAG schema.

**Relational Richness.** The native relationship table supplies free-text descriptions
and no discrete relationship-type field. Record GraphRAG RR as JSON `null` with
reason `no_discrete_native_relationship_types` and display “N/A — no discrete native relationship types”.
Neither a generic label nor a predicate inferred from prose is admissible. No proxy
or numerical RR comparison is defined. Retain the accepted Multigranular KG RR
independently.

The [versioned report](../results/metrics/step17_3/v1/README.md) and
[aggregate record](../results/metrics/step17_3/v1/results.json) describe these
final graph populations only. Node granularity, classification, relationship
multiplicity and attribute modeling affect density. Shared input scope does not
guarantee the same represented facts or contributions from every source. The
comparison cannot establish semantic superiority, extraction accuracy, retrieval
performance or QA effectiveness. Manuscript inclusion remains undecided.

---

## 6. Report table skeletons

### 6.1 Internal trajectory — structural metrics (Purpose 1)

The trajectory report uses three tables. Table A is the primary full-KG result. Table B is
explicitly labeled as a sensitivity analysis and is not a replacement graph. Table C
reports `file_inventory_excluded − full`, with absolute and percentage deltas wherever the
full value is nonzero.

#### Table A — Full KG

| Construction point | Nodes | Edges | Information density | Informative attributes per node | Incident edges per node | Relational richness | Consolidation ratio |
|---|---:|---:|---:|---:|---:|---:|---|
| HydroShare (det.) | | | | | | | |
| + GitHub (det.) | | | | | | | |
| + Hub (det.) | | | | | | | |
| + Papers (det.) | | | | | | | |

#### Table B — File-inventory-excluded sensitivity analysis

Uses the same rows and columns as Table A.

#### Table C — Sensitivity effect

| Construction point | Excluded nodes | Excluded edges | Excluded nodes as percentage of full graph | Delta information density | Delta informative attributes per node | Delta incident edges per node | Delta relational richness | Delta consolidation ratio |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| HydroShare (det.) | | | | | | | | |
| + GitHub (det.) | | | | | | | | |
| + Hub (det.) | | | | | | | | |
| + Papers (det.) | | | | | | | | |

The historical per-model instantiation is superseded; use the amendment for any
model-sensitive evaluation design.

### 6.2 Consolidation ratio — global and per entity type (Purpose 1)

| Stage | Global | Person | Organization | Tool | ComputationalModel | DatasetResource | … |
|---|---|---|---|---|---|---|---|
| before alignment | | | | | | | |
| after alignment | | | | | | | |
| after assembly | | | | | | | |

Per-type columns separate intended multiplicity (e.g. versioned datasets) from undesirable
duplication.

### 6.3 Human-reference (current bounded architecture)

#### Strict Human Core N=5 metrics

| Layer / source | Precision | Recall | F1 | Fact recoverability |
|---|---|---|---|---|
| Human Core N=5 (frozen Step 7 closure) | | | | |

#### Complementary N=6 candidate-conditioned validation

The frozen N=6 pooled procedure is a separate candidate-conditioned human-validation
component. Under v0.1.2 it does not produce Recall, F1, completeness, saturation, or
missed-reference statistics. No new N=6 quantitative metric is defined here.

---

## 7. Historical measurement plan

- **Now:** information density, relational richness, and mention-level counts at the
  HydroShare deterministic point and the cumulative HydroShare + GitHub deterministic
  point. GitHub alone is retained only as a module diagnostic.
- **As construction proceeds:** materialize the next cumulative snapshot and re-run the
  same evaluator after each added source and each consolidation stage (the fine trajectory).
- **Later (separately authorized implementation/execution):** N=6 pooled validation and
  any separate SciERC external-anchor execution.
- **Later (requires GraphRAG runs):** the §5 comparison.

---

## 8. Planning notes and comparison constraints

- `[CITE-NEEDED]` items above: MINE [97] verification; GraphRAG reference; and IE-metrics
  references appropriate to the amended architecture.
- GraphRAG 3.3.0 Standard and full corpus coverage were verified at Step 17 (§5).
- Retain the historical attribute policy (§2.1) and use the scoped §5 mapping for Step 17.3.
- Preserve the frozen Multigranular KG file-inventory class policy and endpoint-derived
  edge filtering as a supporting sensitivity analysis; do not claim symmetric GraphRAG
  filtering without a pre-defined common cross-schema identification protocol.
- Preserve the frozen pooled-validation and SciERC bindings during their separately
  authorized implementation/execution, and do not treat optional omission observations as
  completeness evidence.

## Step 14 scoped consolidation reporting

The eight embedding-discovery classes were defined before embedding execution. The combined CR is a retrospective descriptive summary of the frozen full-graph results. It shows how much consolidation occurred among all representatives in those classes, including those left unconsolidated, regardless of discovery or acceptance route. Summing the logical counts before division weights each baseline representative equally. The global CR remains the whole-graph measure. Neither ratio estimates embedding effectiveness or identity accuracy. [Embedding preflight](study2_step14_embedding_preflight.md) · [Counts and ratios](../results/metrics/study2_structural_trajectory.md#discovery-classes)

## Step 16 Order 70 decision before measurement (2026-12-15)

The researcher retains each view’s fixed Order 55 identity population for comparable
after-assembly CR. Count each unmapped representative and each materialized canonical
group once. Apply this rule globally, per class and to the pooled eight classes above.
A class without an Order 55 population has `CR=null` (not applicable because the
baseline denominator is absent).

Measure the accepted [source-navigation graph](study2_step15_navigation.md) under
the existing structural counting and file-inventory policies. Include all 58 added
EvidenceSpan nodes and their 208 hasEvidence edges in the physical graph. Report
these provenance-only additions separately from the 537 source links. They add no
identity mentions or referents. Historical measurements and decisions remain fixed.

## Order 70 manuscript reporting

Report the [full KG and pooled eight-class CR](../results/metrics/study2_structural_trajectory.md#consolidation-at-assembly) together in both the main Results text and the consolidation table. Give each Order 55 denominator, logical count, CR and absolute and percentage reduction. State that Orders 60 and 70 agree. Show class-level variation and explain how the eight classes account for 99.61% of the reduction from 5.99% of the baseline population.

Distinguish the prospective discovery scope from the retrospective descriptive pooling of counts. Include unconsolidated representatives and all discovery and acceptance routes. Neither ratio measures identity accuracy or isolates embedding effectiveness. Report file-inventory exclusion separately as a sensitivity analysis.

See the [accepted Step 16 intrinsic evaluation](../results/metrics/study2_step16_intrinsic_evaluation.md) for the synthesis and reporting limits across evidence sources.

## Step 17.1 revised attribute policy

The researcher reviewed all 370 observed direct class–attribute pairs **after**
seeing the historical structural results. On 2026-12-22 the researcher also
approved the top-level label supplement after reviewing the full-graph diagnostic.
Disclose this timing when reporting the [revised trajectory](../results/metrics/step17_1/v1.1.0/trajectory.md).
The [Step 16 trajectory](../results/metrics/trajectory.md), its snapshot records
and the original evaluator 1.2.0 remain historical evidence. Differences between
the two series at the same order reflect a measurement change on the same graph.

The [approved policy 1.1.0](../configs/study2_step17/step17_attribute_policy_v1_1.json)
has SHA-256 `50b99acab17fe8cfcf082b9a540b784e2a4c2d6e93323735782b46fa118cb4c3`.
Its 291 inclusions and 79 exclusions govern individual fields by class. A property
can convey descriptive, scientific, structural, contextual or externally actionable
information. For example, a paper DOI and URL can support identification and access.
Both count when populated. Internal processing records such as
`Paper.sourceDeclarations` remain excluded. Apply the explicit decisions even when
another class uses a similar key.

Count **property occurrences**. Several representations can describe one fact,
so a higher count alone establishes neither more independent facts nor greater
semantic accuracy. A nonempty included direct key contributes one regardless of
the length of a string, list or nested object. Nulls, whitespace-only strings and
empty containers contribute zero. False and numeric zero are populated values.
An absent pair contributes zero within a view. Any unrecognized direct pair stops
publication for review, even when empty. The union over the trajectory must match
the entire reviewed inventory.

Across all classes, count one supplemental top-level `preferredLabel` only if
populated and the direct `attributes.preferredLabel` is absent or empty. A populated
direct field takes precedence even if the two values differ. No other top-level
key contributes. Report the supplement separately from the 370 direct pairs.

For each order and view, divide the sum of direct occurrences, supplemental labels
and incident edge occurrences by all retained nodes, including those with no
counted properties. Round only the resulting averages. Keep the §2.1 incidence,
self-loop, distinct predicate and file-inventory rules. Consolidation is unaffected.
The revised JSON carries forward the accepted global consolidation values for
context. The current report independently sums historical per-class counts at
Orders 55, 60 and 70 and checks the pooled result against the saved Order 70
record. Compute sensitivity as excluded minus full using unrounded ratios of
counts, with percentage change relative to full. At Order 70 the revised ID
change is negative (−0.140389, −2.909%).

With the frozen inputs available, run `python -B -m src.evaluation.step17_trajectory`
in `multigranular-kg` from the repository root to recompute and verify both published
files byte for byte. Adding `--publish` writes the separate version directory only
after checking all source digests, view partitions, counts, incidences, relational
richness and the pair union. The [JSON report](../results/metrics/step17_1/v1.1.0/trajectory.json)
records source and policy hashes for each view, historical record hashes by order
and the reused evaluator digest.

## Step 17.2 documentary review

**CLOSED and ACCEPTED.** The researcher selected the [eight recovery patterns](study2_step17_2_fact_recoverability_v1.md) after competency assessment and exploratory queries. The complementary documentary review took place after the structural evaluation. The researcher approved all 43 classifications in the private input. Its original proposal label remains part of the historical file. No reviewed disposition was assigned by a text rule.

Keep three observations separate. A directed graph search yields structural tuples. A coherent set of assertion and identity locators establishes traceability. Documentary review interprets the evidence available for an individual pair. The original [eight-pattern record](../results/metrics/fact_recoverability/results.json) retains the review status at execution. The [documentary summary](../results/metrics/fact_recoverability/documentary.json) counts each logical pair once, preserving alternatives, companion citations and identity decisions as evidence. There is no combined score, precision, recall or accuracy estimate.

- **FR-04** requires a role in the study for the specific data or an identified component to count as specific use. Contextual support, availability, a product or mixed deposit, and software or a model are separate dispositions. Listing, depositing or citing a resource alone cannot establish that role.
- **FR-05** separates attribution of a product, management of a generation workflow, a documented stage and collection. These describe what sources attribute. Execution remains unverified. The original E-12 decision concerns one exact assertion and retains that scope.
- **FR-06** requires a documented link from an input to a transformation or identifiable product for derivation. Explicit version and area selection are separate categories. The eight documentary derivations supply no additional RDF qualifiers. Only one assertion carries an explicit version predicate.

Seven assertion flags across five FR-04 pairs arose from how the exporter split lines. Five availability declarations and two reference-list citations failed its range containment check with Python `splitlines()`, which also splits at form feed and U+001C. In each pinned Markdown document the corresponding literal occurred exactly once. Counting newline characters reproduced both recorded line numbers for all seven. The stored ranges contained the quotations under newline splitting. Retain both observations without relocating evidence or changing the historical flags.

From the repository root in `multigranular-kg`, run `python -B -m src.evaluation.step17_documentary_review APPROVAL_JSON` with the original private file path. The verifier needs the original private witness run, documentary export, E-12 readback, frozen Assembly, inventories and referenced Markdown. It checks byte digests, ordered roles, directed assertions, citations, memberships and all support records before aggregating. Add `--write` to regenerate the documentary JSON and current fact report only. The tracked digest identifies the approved input without disclosing case identities, text or rationales.
