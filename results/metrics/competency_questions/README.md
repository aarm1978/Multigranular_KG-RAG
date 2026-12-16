# Study 2 · Step 16 | Interpreting the competency checks

**16 December 2026 · Researcher-reviewed results**

The [protocol](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/docs/study2_step16_competency_questions.md) distinguishes representational support from evidence in the assembled graph. The researcher defined the operational criteria after assembly and before query execution. Representation and instance outcomes remain separate throughout the review.

## Reviewed results

| Observed status | Original v1 | Reviewed | Reviewed IDs |
|---|---:|---:|---|
| Complete | 15 | 17 | E-01, E-02, E-04, E-05, E-08, E-09, E-10, E-12, E-13, E-14, E-17, E-18, E-19, E-20, E-21, E-23, E-24 |
| Partial | 5 | 6 | E-06, E-11, E-16, E-22, E-25, E-26 |
| Empty | 2 | 2 | E-03, E-07 |
| Pending review | 3 | 0 | — |

The [machine observations](observations.json) retain the original counts and review flags. The [reviewed record](reviewed.json) gives the researcher’s dispositions by ID. Only E-12, E-16 and E-18 changed. All 25 applicable questions ran with zero technical errors. E-15 was excluded by prior protocol and has no empirical outcome.

Each ID counts once. A complete result satisfies the operational requirement, usually through one qualifying example. A partial result supports a meaningful component while leaving a required element unresolved. An empty result records zero qualifying instances under the search rule. None of these categories estimates population coverage, extraction recall or QA accuracy.

### Researcher decisions on the three pending observations

**E-12 · Complete.** Readback case 05 links the Gage replacements catalog to `community_hf_patcher`. The repository documentation explicitly connects the entry script to the catalog output. This documents generation as specified in D-17. It does not verify a particular run or all ten stored assertions.

- Source `README.md`, lines 37 and 58–61, revision `9fc9dd48f532e44a3141e7619dc174d0a8d47e3d`

**E-16 · Partial.** Seven of 13 generic National Water Model referents have paper-use evidence. None has a qualifying implementing repository or describing page. No candidate in any reported group has an implementing repository. One release-specific referent and two unresolved referents have documentation links. Those links cannot be transferred to the generic target. A repository that downloads, processes or displays model output does not thereby implement the model. The query does not restrict its implementation branch to the 51 curated roots. Resolving acronym ambiguity alone cannot supply this missing role. The 39-member hold and three withheld relations remain in effect. The release and unresolved groups contain 32 and 59 referents respectively. Candidate groups can overlap and must be read separately.

**E-18 · Complete.** Readback case 02 contains explanatory prose for both required roles in `GEE_Workshop`. The notebook explains the role of a cross-validation function in model evaluation and separately describes the XGBoost algorithm. These statements concern the same repository. They do not imply that the function implements XGBoost. This example establishes one qualifying repository without adjudicating the full candidate population.

- Function, cell 7
- Algorithm, cell 0
- Source `GEE_ML_Workflow/GEE_Workshop_CH2.ipynb`, zero-based cells, revision `305936dbcbde5a9a26020e394a7bc5f4b899a74d`

Three complete results retain review flags. E-09 has 11 qualifying products and 55 pages requiring scope review. E-14 has one complete hierarchy and three page-attribution flags. E-24 has 225 models with a qualifying producer and value on the same metric occurrence. Its 477 ambiguous value paths remain unresolved.

### Operational scope

E-08 demonstrated assertion-level provenance in five nonempty predicate strata. The original repository–method example was empty. E-10 found 172 of 185 documented tool referents without a recorded implementation among the 51 curated repositories. The check cannot establish physical absence of software. E-20 returned 152 distinct note–repository–PR combinations across 29 notes and 28 note–page pairs. Nineteen notes had both components. A link from a release note does not establish that a PR created the page.

## E-22 | Funding evidence by artifact family

The [pre-execution rule](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/docs/study2_step16_competency_questions.md#L268-L276) asks for one complete award–agency chain with a Research Organization Registry (ROR) identifier **per family**. The [evaluator](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/src/evaluation/step16_competency.py#L507-L517) evaluates the families independently. Different awards and different agencies may satisfy them.

| Family | One-edge funding paths | Two-edge paths with agency ROR | Two-edge paths without agency ROR | Interpretation |
|---|---:|---:|---:|---|
| DatasetResource | 49 | 15 | 46 | At least one complete chain is present. |
| Paper | 0 | 0 | 0 | The graph query ran. Publication funding extraction was outside the implemented scope. |
| Combined E-22 | — | — | — | Partial. Only the resource family supplies a qualifying chain. |

**Representation.** The frozen ontology permits [Paper or DatasetResource to Award](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/src/ontology/ontology_spec.yaml#L299-L301) and [Award to Organization](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/src/ontology/ontology_spec.yaml#L448-L450) through `fundedBy`. The later C-D28 addition supplies the agency relation missing from the earlier ontology discussed in OBS-PUB-021.

**Production scope.** [OBS-PUB-021](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6ef5b55fe8f5ba2443a52b347b6c6471815b2154/docs/publication_ontology_observations_register.md#L714-L748) documented the deterministic Publications gap before the competency run. The [Step 13 closure](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6ef5b55fe8f5ba2443a52b347b6c6471815b2154/docs/handoffs/STUDY2_STEP13_COMPLETION_ACCEPTANCE.md#L29-L32) retains Publications v0.1.5. Its [Award](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6ef5b55fe8f5ba2443a52b347b6c6471815b2154/src/extraction/llm/publications/publication_target_inventory_v0.1.5.yaml#L621-L644) and [Paper funding](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6ef5b55fe8f5ba2443a52b347b6c6471815b2154/src/extraction/llm/publications/publication_target_inventory_v0.1.5.yaml#L2241-L2275) entries assign deterministic responsibility and record `out_of_scope`, `not_emitted` and `not_attempted` for the LLM workflow. A prose [Organization mention](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6ef5b55fe8f5ba2443a52b347b6c6471815b2154/docs/publication_llm_extraction_target_inventory_v0.1.5.md#L19-L35) cannot establish a funding role. [HydroShare](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6ef5b55fe8f5ba2443a52b347b6c6471815b2154/src/extraction/deterministic/extract_hydroshare.py#L849-L900) builds both edges from structured award metadata. The paper-side zero describes the resulting graph. It provides no estimate of the prevalence of acknowledgments in papers or of missed funding statements.

**Counting unit.** The 15 and 46 counts describe paths through organization nodes. They cannot be interpreted as disjoint sets of awards or resources. In the saved example, the same resource and award NA22NWS4320003 reach an organization indexed by ROR and another indexed by name. The ROR-bearing path uses the same HydroShare award entry on both edges (E-22 assertion positions 2 and 0, `awards[0]`). The name-based agency edge (position 1, `awards[1]`) comes from another resource linked to the award. No new agency identities were inferred.

## Other limits on cross-artifact interpretation

| ID | Observed evidence | Inference boundary |
|---|---|---|
| E-03 · Empty | Zero stored Repository → implementsMethod → Method paths. E-08 also reports zero instances of that predicate in the same graph run. | The [GitHub instructions](https://github.com/aarm1978/Multigranular_KG-RAG/blob/6ef5b55fe8f5ba2443a52b347b6c6471815b2154/src/extraction/llm/source_local_semantics.py#L31-L38) preserve unresolved implementation claims without inventing a publication endpoint. The missing implementation edge precludes the paper join. The check cannot estimate how frequently repositories have companion papers. |
| E-06 · Partial | 28 repository-use paths, 117 verified paper–dataset citation pairs and 23 paper–dataset use pairs. Nine pairs meet both paper criteria. Zero datasets connect the repository and paper branches. | [E-06](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/docs/study2_step16_competency_questions.md#L100-L108) requires a common resolved dataset. No direct paper–repository reference is required. Actual overlap and unresolved identity cannot be distinguished from this result alone. |
| E-11 · Partial | 1,745 reach paths and 18,937 variable paths. No eligible COMID binding completed the query. | The stored reach and variable records alone cannot identify a variable for the requested reach. |
| E-25 · Partial | 1,288 paper-grounded model–parameter pairs and 158 repository parameter paths. Zero shared pairs under the model-context rule. | The query cannot establish a calibrated physical range across those two sources. |
| E-26 · Partial | 20 distinct cited Zenodo software DOIs, 51 curated repository roots, zero stored archive matches, zero repository DOI candidates and zero verified cross-identifier matches. | [E-26](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/docs/study2_step16_competency_questions.md#L308-L316) allows a documented archive link even if the paper omits a GitHub URL. An external mirror falls outside the inventory. The result does not locate any missing mirror or establish that all mirrors are external. |

The repository patterns in [E-03 and E-06](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/src/evaluation/step16_queries.py#L21-L33) and the model implementation pattern in E-16 search stored relationships. E-26 explicitly limits the target to [curated repository roots](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/src/evaluation/step16_competency.py#L866-L923). Limited overlap between the source collections is one possible explanation for missing connections. These checks do not estimate overlap in the underlying documents.

## E-07 | Why the empty result matters

The schema permits one person to contribute to a repository and author a paper. The [inventory](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/docs/ontology_inventory.md#L42-L45) describes a cross-role example from design work. The production mappings preserve [publication author mentions by paper and position](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/src/extraction/deterministic/publication_extraction_mapping.md#L520-L548) and [repository contributor records by source](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/src/extraction/deterministic/github_extraction_mapping.md#L382-L430).

Step 14 [considered person identifiers separately from semantic comparisons](https://github.com/aarm1978/Multigranular_KG-RAG/blob/4e024706a58457f716cef3b80a92368ea584819b/docs/study2_step14_semantic_candidates.md#L29-L41). Its [scope decision](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9ce5b7a4db3f8125154c326c89c5d1387292b4b8/docs/study2_step14_scope_and_completion_decision_v0.1.md#L10-L47) allows unresolved identities. The frozen [D-16 range](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/src/ontology/ontology_spec.yaml#L558-L562) excludes Person as a canonical target. The [agent-layer documentation](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/docs/ontology_v0.1.md#L116-L130) distinguishes identifier evidence from completed alignment.

The [E-07 rule](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/docs/study2_step16_competency_questions.md#L110-L118) allowed shared nodes or exact person-bound identifiers. The evaluator checked stored ORCIDs using normalization and a check digit, without external registry authentication. The 355 contributor paths and 1,658 author paths yielded zero shared nodes and zero matching identifiers. These are path counts. The requested result consists solely of people linked across the roles. Separate lists therefore supply diagnostic counts and leave the answer empty. The design example remains undemonstrated by the assembled graph under this rule.

## Manuscript wording

> We assessed whether the ontology could express each competency question and separately examined which operational requirements the populated graph satisfied. Of 25 applicable checks, 17 met the specified conditions, six yielded partial evidence, and two returned no qualifying instance. The remaining design question concerned citation intent, which the extraction protocol had deferred. These descriptive counts characterize the evaluated graph snapshot. For most questions, one qualifying instance sufficed to demonstrate the capability.
>
> Cross-artifact integration varied by relation. For example, 13 of 185 tool referents documented in the Hub had a recorded implementation in the curated repository inventory. In contrast, repository contributor records and publication author mentions yielded no shared person node or matching person-bound ORCID. The graph preserved both roles, but the available identity evidence did not establish a link between them. This result leaves the actual overlap between authors and contributors undetermined.

> Funding illustrates how extraction scope shaped the observed results. The ontology supports funding links for both datasets and papers. HydroShare supplied structured award and agency metadata, including 15 paths with an agency ROR identifier. The Publications pipeline did not extract paper-to-award links. E-22 therefore yielded partial evidence, and the absence of paper-level links leaves funding acknowledgments in the underlying texts unassessed.

## Reproducibility

- [Evaluator](https://github.com/aarm1978/Multigranular_KG-RAG/blob/69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd/src/evaluation/step16_competency.py) at `69ce89a9eb28fbf66c1e4c9511dc3f9fdcc400cd`
- Projection `source-navigation/v1` in `multigranularkg`, manifest SHA-256 `51a8e054c7d8acc62c833fb7269772badacd00c0a9102731add7dd3b4630dbe3`
- Original evaluation SHA-256 `15d4495db52d19cb8e569b6f5bcc5f992ef819cb2d5c003b40ce8dfecb0a8118`
- Original report SHA-256 `4cef42e49864ad63ac0a8b347ec3d49d567cf63549d4126901d7a05fb8169c8b`
- Private readback SHA-256 `3ea4af024d66a288a78581253ada0a1fc925eaf7daa7ae69a0c5256e7916c135`

### Reading the public record

The original evaluation and report remain local in `var/study2_step16/competency-questions/v1/`. The adjacent private readback is indexed by case number. The public derivative retains question wording, operational criteria, representation assessments, execution status, component counts, query patterns and the shared Cypher template. Review flags describe the original execution. E-14 page identifiers are replaced by their zero-based review-list positions. NGIAB and NWM entries retain the saved order within each group, without entity keys.

For each question, each witness contains one list per path. The numbers index `assertionLocators` and the lexicographically sorted assertion keys of that question in the hash-verified local evaluation, starting at zero. Routes follow the original support order. Use the same position in the local support list to recover its associated source locators. Empty paths have no relationship. The derivative omits raw evidence, personal data, runtime inventories and graph identifiers from the witness lists. The public review references above identify the bounded decisions separately.

Competency review is complete. Step 16 remains open for intrinsic-evidence synthesis.
