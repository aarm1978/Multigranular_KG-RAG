# Study 2 · Fact recoverability

Step 17.2 · CLOSED and ACCEPTED. Step 17 is CLOSED and ACCEPTED. The researcher selected these patterns after competency assessment and exploratory queries. The full Order 70 graph contains 203,603 nodes and 332,490 directed edges.

## Directed searches and documentary support

All eight directed patterns have full structural support in ontology v0.1.9. The first column of counts gives physical role tuples before logical grouping. Paper discourse stays local in FR-01–03 and FR-08. FR-04–07 use shared IDs or direct D-16 memberships at the same granularity. Each eligible anchor counts once if any tuple qualifies.

| Pattern | Roles | Physical | Counted | Anchor | Complete / eligible | Incomplete | Conditional | Full / partial / no trace | Full trace rate | Original confirmed / unreviewed |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| FR-01 | p m f | 2,898 | 2,898 | p | 199 / 213 | 14 | 93.43% | 2898 / 0 / 0 | 100.00% | 0 / 2898 |
| FR-02 | p q m f | 40 | 40 | p | 17 / 213 | 196 | 7.98% | 40 / 0 / 0 | 100.00% | 0 / 40 |
| FR-03 | p h t f c | 0 | 0 | p | 0 / 58 | 58 | 0.00% | n/a | n/a | n/a |
| FR-04 | p d | 24 | 23 | p | 18 / 205 | 187 | 8.78% | 23 / 0 / 0 | 100.00% | 0 / 23 |
| FR-05 | d r | 10 | 10 | d | 9 / 9 | 0 | — | 10 / 0 / 0 | 100.00% | 1 / 9 |
| FR-06 | d b | 10 | 10 | d | 8 / 8 | 0 | — | 10 / 0 / 0 | 100.00% | 0 / 10 |
| FR-07 | w u r | 94 | 94 | u | 13 / 185 | 172 | 7.03% | 94 / 0 / 0 | 100.00% | 0 / 94 |
| FR-08 | p m r | 0 | 0 | p | 0 / 213 | 213 | 0.00% | n/a | n/a | n/a |

Roles in tuple order use p = Paper, m = Method, f = Finding, q = ResearchProblem, h = Hypothesis, t = Method, c = Claim, d = DatasetResource, b = DatasetResource, r = Repository, w = DocumentationPage, u = Tool, x = DatasetMention, e = Experiment. The tester t can also be an Experiment. Entry requires a reported Method (01, 02, 08), a reported Hypothesis (03), a dataset use including mentions (04), generation (05), lineage (06) or documented Tool (07). d and b must be distinct referents.

FR-05 and FR-06 have counts only for graph coverage because entry implies a complete edge. Empty tuple sets have no evidence denominator. Traceability requires one coherent set of located assertions including ownership and any membership decision. A pointer does not confirm meaning. The final column preserves the semantic review status at the original offline evaluation, before the complementary review below.

## Retrospective documentary review

The researcher classified all 43 logical pairs in FR-04–06 after the structural searches. Each pair contributes once, including the FR-04 pair with two physical paths. These complementary interpretations leave the eight searches, locator assessments and original E-12 disposition unchanged.

| Pattern | Approved interpretation | Logical pairs |
|---|---|---:|
| FR-04 | Availability | 8 |
| FR-04 | Contextual support | 3 |
| FR-04 | Product or mixed deposit | 3 |
| FR-04 | Software or model | 2 |
| FR-04 | Specific use | 7 |
| FR-05 | Attributed product | 4 |
| FR-05 | Collection | 1 |
| FR-05 | Documented stage | 2 |
| FR-05 | Generation workflow | 3 |
| FR-06 | Area selection | 1 |
| FR-06 | Documented derivation | 8 |
| FR-06 | Explicit version | 1 |

**FR-04.** Specific use requires an explicit role for the particular dataset or an identified component in the study. Contextual support is separate. Availability, a product or mixed deposit, and a software or model reference do not by themselves establish study use. Neither a list nor a citation suffices.

**FR-05.** The review separates attribution of the product from managing a generation workflow, documenting a stage and collecting data. It does not verify an execution. The single earlier E-12 decision remains limited to its exact assertion.

**FR-06.** Documented derivation links an input to a transformation or identifiable product. Area selection and explicit versioning remain separate. The review supplies no missing RDF predicates.

**Locator exceptions.** Seven flags across five FR-04 pairs concern five availability assertions and two companion citations. The exporter’s range check used Python `splitlines()`, which also breaks on form feed or U+001C in these documents. Every quotation occurred exactly once. Counting newline characters gave the same start and end lines as recorded in all seven cases. The original flags and locators remain intact.

See the [documentary aggregate](documentary.json) and [methodology](../../../docs/evaluation_decisions.md#step-172-documentary-review). The categories describe evidence boundaries and carry no performance score.

## Branches and limits

**FR-01** · Synthetic witness `p reports m, p reports f, m produces f`. E-01 requires only Method ownership. Here the same paper must also report the Finding.

Method paths 25,806, missing finding ownership 0, producing paths 2,898.

**FR-02** · Synthetic witness `p reports m, p reports q, p reports f, m resolves q, m produces f`. Both owned branches must share a Method. Combinations cannot establish which finding resolved a problem.

Papers with both branches 151, producing tuples 2,898, resolving tuples 495, shared methods 19.

**FR-03** · Synthetic witness `p reports h, p reports t, p reports f, p reports c, h testedBy t, t produces f, f supports c`. E-13 permits independent branches and Claim supporters. Here one owned tester must produce the supporting Finding. Confirmation is undetermined.

Claim extensions before ownership 0, owned finding prefixes 14, owned hypotheses 153, owned tester prefixes 56, papers with finding 3, papers with tester 23.

**FR-04** · Synthetic witness `p usesDataset d`. E-06 use only. DatasetMention remains unresolved. Citation cannot substitute for use.

Curated resource targets 1, papers with mentions 205, resource referents 21, resource referents with curated root 3, unresolved mention pairs 5,644.

**FR-05** · Synthetic witness `d generatedBy r`. E-12 counts stored generation assertions. Only explicit generation metadata or an exact reviewed witness confirms generation. Execution remains unverified.

Curated repository referents 3, outside curated roots 5, repositories 8.

**FR-06** · Synthetic witness `d derivedFrom b`. Direct distinct datasets only. Qualifiers can overlap. D-27 isVersionOf applies to computational models. C-D14 has no separate versionedFrom predicate.

Cross family evidence 0, derivation 0, format 0, hydroshare only 10, multiple qualifiers 0, other 0, revision 0, same referent excluded 0, unknown family 0, unspecified 9, version 1.

**FR-07** · Synthetic witness `w describesTool u, u implementedBy r`. E-05/E-10 require a documented Tool with implementation at a curated GitHub root. External links cannot establish curated implementation.

Alignment only tuples 94, curated roots 51, exact join tuples 0, external only tools 22, external tuples 103, physical join combinations 94, tools without implementation 150.

**FR-08** · Synthetic witness `p reports m, r implementsMethod m`. E-03 requires the identical Method. Tool implementation cannot substitute for a repository implementing that Method.

Alignment only tuples 0, connected repositories 0, exact join tuples 0, implemented methods 0, implementing repositories 0, reported methods 25,806, shared methods 0.

FR-03 reaches 14 owned Finding prefixes and 0 extensions to Claim before checking Claim ownership. E-13 permits separate test and support paths in the same paper. FR-08 has 0 Repository → implementsMethod → Method paths. A zero establishes only that this directed search returned no tuple. Source occurrence remains undetermined outside exact reviewed evidence. No recall, accuracy, extraction failure or ontology failure follows.

FR-05 has partial structured support for the generation qualifier. At Step 16, only [E-12 case 05](../competency_questions/README.md) confirmed a generation assertion. The later classifications describe all ten pairs. FR-06 has partial qualifier support through assertion attributes. Only an explicit dcterms:isVersionOf identifies a version here. HydroShare-only pairs number 10. Pairs supported across families number 0.

FR-07 also allows `w describes u` or `u documentedBy w` in place of `w describesTool u`. Alignment-only combinations require D-16 to join Tool occurrences. External results are separate. Physical absence of software is unsupported.

## Reconciliation and provenance

The [aggregate JSON](results.json) records each entry population, missing entries across all graph nodes of the anchor class at the stated granularity (including external and unclassified nodes), curated status, alternate repository scope and exact [Step 16](../competency_questions/observations.json) comparisons. These populations do not measure curated corpus coverage. All compared path and logical counts agree. E-01 has 2,898 paths before the ownership check. E-06 has 24 use paths for 23 logical pairs. E-13 has 16 papers with independent branches.

Inventory IDs · C-P05 reports, C-P06 resolves, C-P07 produces, C-P08 testedBy, C-P09 supports, C-P20 usesDataset, D-17 generatedBy, C-D14 derivedFrom, C-DC07 describesTool, D-24 describes, D-25 documentedBy, D-22 implementedBy, C-C16 implementsMethod, D-16 consolidatesTo.

From the repository root in `multigranular-kg`, run `python -B -m src.evaluation.step17_facts` with the frozen assembly and original private readback available. This verifies the original measurements and current rendering and creates a fresh ignored witness directory. Its `--preview` option writes only local outputs.

To verify the classification aggregate and rendered report, run `python -B -m src.evaluation.step17_documentary_review APPROVAL_JSON`, replacing the argument with the original private file path. Add `--write` to regenerate only documentary.json and this report. See the [approved protocol](../../../docs/study2_step17_2_fact_recoverability_v1.md).

Input SHA-256 digests

- README.md `c9db447693d2fb3054680e68f7e1ddb341fe22d6a02f695b14e4bdfc521ac8e9`
- manifest.json `51a8e054c7d8acc62c833fb7269772badacd00c0a9102731add7dd3b4630dbe3`
- observations.json `8fc5734dde1bb67cae8083107a8df698c45f8c12c2bb9b812aa2450b4c4c896f`
- ontology_spec.yaml `6df101620e6931195b1fe5eb665ff15293f702004ca155c3cdba65d63c2dd2b5`
- review_e12_e18.txt `3ea4af024d66a288a78581253ada0a1fc925eaf7daa7ae69a0c5256e7916c135`
- reviewed.json `1e17762f3b1a2ef8a0d832348506cc8f6d775310bac2f2f856a08841abaa1dd3`
- snapshot `f246e3a5ff8cf0652b8e70ac09210da9ba1bf58181f58b9513d1ffd0b934704b`
- study2_step16_competency_questions.md `5300cecd8a312860bc7b6eec9bcc71ccd82f9bf1c7c3ebc77e9d7aebfbb7b3df`
- study2_step17_2_fact_recoverability_v1.md `e8c11c34bd133b0d6bff7f517d39baade40d4f08de5d4de939d3a77b5bb9524e`
