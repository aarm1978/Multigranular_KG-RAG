# Study 2 · Step 16 | Competency questions on the final knowledge graph

**Researcher-approved scope · 15 December 2026 · Before instance execution**

**RQ2** — How can the semantic relationships between and within heterogeneous scientific artifacts (papers, code, datasets, and documentation) be represented in operational hydrology?

The [original 26 questions](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/docs/ontology_inventory.md#part-7--table-e-competency-questions) guided ontology design. This protocol specifies **25 instance checks** for the accepted graph at the [Order 70 checkpoint](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/docs/codex/CODEX_HANDOFF.md). The researcher delimited their scope after graph construction and before the competency queries were run. These are design requirements. They do not constitute an independent QA benchmark.

## Scope of the evaluation

| IDs | Count | Treatment |
|---|---:|---|
| E-01–E-07, E-11–E-13, E-16–E-19, E-22–E-26 | 19 | Retain the original meaning and make the required joins and parameters explicit. |
| E-09, E-14, E-21 | 3 | Allow the specific indirect paths below. Name the intermediate page, component or paper in each result. |
| E-08 | 1 | Test assertion-level provenance in the implemented representation. Keep the original example separately observable. |
| E-10 | 1 | Compute the difference between Hub-documented tools and those with a recorded implementation in the 51 curated repositories. |
| E-20 | 1 | Retrieve pull requests and linked pages by release note. Retain both components under one ID. |
| E-15 | 1 | Preserve the design question and imported vocabulary assessment. The Publications protocol deferred citation intent. Exclude it from instance execution and empirical denominators. |

Keep all 26 IDs in the report. Execute the 25 in-scope checks once against the accepted graph. One ID can require several Cypher queries. The number of queries, branches, anchors or examples never changes the question count.

## Two separate observations per question

**Representation.** State whether the frozen classes, properties, attributes and paths support the specified meaning fully, partially or not at all. Identify the relevant layer when an imported vocabulary or the property graph provides a capability. Distinguish the operational question from the original wherever the two differ. The [historical design review](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/docs/ontology_inventory.md#part-8--completeness-passes) and [OWL v0.1.9 consistency check](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/docs/ontology_formalization.md#15-v019-formal-freeze-2026-11-26) remain separate evidence. No heading below preassigns an empirical outcome.

**Realization.** For each in-scope question, record which parts are supported by the observed data. A complete instance normally requires at least one witness satisfying the required roles on the same anchor. E-08 specifies a provenance demonstration, E-10 a set operation, and E-19 two independent requests. Follow the question-specific rule when one applies.

| Observation | Interpretation |
|---|---|
| Complete | The stated operational requirement is met. Retain branch and anchor counts so that an example cannot imply exhaustive coverage. |
| Partial | A meaningful component is present, but another required connection, role or qualifier is missing. |
| Empty | A valid search finds no qualifying instance. Distinguish null optional matches and aggregate rows from actual witnesses. Preserve any informative zero. |
| Inapplicable | Independent evidence establishes that a required target falls outside the evaluation scope. Missing assertions, retained holds and sparse evidence alone do not qualify. |

Record E-15 separately as **excluded by prior protocol**, with no execution, empirical status or numeric result. An execution failure is a technical error. Ambiguous evidence remains pending review. Neither can be counted as an empty result or used to shrink the evaluated population.

## Execution and interpretation

- Use the [accepted Neo4j projection](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/docs/study2_step15_neo4j.md#property-contract) of `var/study2_step15/source-navigation/v1/` in `multigranularkg`. The expected manifest SHA-256 is `51a8e054c7d8acc62c833fb7269772badacd00c0a9102731add7dd3b4630dbe3`. Reuse the existing verification and check the selected database and stored pin. Do not rebuild, import, fetch external data or write to the graph.
- Evaluate generic placeholders over all eligible observed anchors. Use grouped counts, separate branches and deterministic examples ordered by stable IDs. Only examples may be limited. Where a question includes a fixed target, retain it even if evidence is sparse. Show NGIAB separately as the named illustration of E-14. NWM is mandatory for E-16.
- Keep original entity and assertion IDs. Use the same node or an accepted common `consolidatesTo` target for logical identity at the same granularity. Retain direct source-local matches. Never merge by label, similarity, common family, provenance, or a common parent. Identifier comparisons explicitly allowed below are query evidence only. Respect subject, owner, identifier role and version. Distinguish curated records and referenced stubs. Do not require a stub itself to be curated when it resolves to an accepted curated member.
- Use the [v0.1.9 signatures](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/ontology/ontology_spec.yaml) and actual stored directions. Reverse traversal is allowed. Keep the direction of the asserted edge in the output. Use concrete model and feature subtypes, accepted `reports` attachments for discourse owners and actual assertion support. A node-level `hasEvidence` path, generic `mentions`, or shared source cannot promote a relation to a stronger one. Do not assume a derived inverse or a parent predicate was materialized.
- For each question, retain the query, parameters or anchor selection, components, distinct counts with units, and a compact witness with stable IDs and source locators where available. Use `recordJson` and ordered `supportJson` or [recover](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/assembly/neo4j_readback.py) for exact associations. Separate deterministic records, accepted semantic assertions and evidence requiring interpretation. When a qualifier cannot be established mechanically, flag the case for bounded researcher review.
- Keep one row per original question. For a compound question, show each component even if another is empty. An absent alternative in a classification task can be a valid zero. Never require every alternative to occur just to demonstrate that a query distinguishes them. If no classifiable example exists, a valid query can still be empty. Report how many anchors have the whole pattern as well as a representative witness. A successful example establishes existence only.

## Question-by-question criteria

Each block quotes the original wording from Table E. The short codes refer to the frozen inventory. Where supplied, the operational formulation controls the instance query. Assess scope and evidence independently.

### E-01 · Methods and findings

> Which methods does paper X report, and what findings do they produce?

**Basis** — C-P05, C-P07

**Evidence** — Follow `Paper → reports → Method → produces → Finding` within the same publication. Count distinct papers with at least one complete chain and retain the three IDs.

**Boundary** — A method reported without a linked finding is partial. A finding elsewhere in the paper, or a finding produced only by an unconnected experiment, cannot fill the gap.

### E-02 · Use versus mention across papers

> Which computational models are *used* (vs. merely *mentioned*) across more than one paper?

**Basis** — C-P05, C-P13, C-P23, D-16

**Evidence** — Group models by accepted referent. Count distinct publications with direct `usesModel` or a reported method that uses the model. Require at least two distinct using papers. Return `mentionsModel` separately and show mention-only papers after subtracting uses of that referent.

**Boundary** — Two mentions, repeated occurrences in one paper, or one use plus one mention fail the threshold. Zero qualifying models is a valid empty result. A mention-only comparison group may be empty.

### E-03 · Implementation of a published method

> Which repositories implement a method described in a given paper?

**Basis** — C-P05, C-C16, D-02

**Evidence** — Require the same Method as the target of `Repository → implementsMethod` and `Paper → reports`. A Hub `describesMethod` assertion does not identify the paper.

**Boundary** — A stored implementation assertion with an unresolved [paper endpoint](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/extraction/llm/nonpublication_semantic_v041.yaml) can support E-08 on its own. It cannot establish the paper join. Method is outside the D-16 target list. Never substitute a name match or D-22.

### E-04 · Dataset use in watershed studies

> Which datasets are used by papers that study a given watershed?

**Basis** — C-P17, C-P20, D-01, D-18

**Evidence** — For one paper, require `studiesFeature` targeting a Watershed, directly or via its reported method, and `usesDataset` targeting a DatasetResource. Group distinct resources by watershed and paper.

**Boundary** — Preserve unresolved DatasetMention objects separately. `referencesDataset`, geographic overlap and a shared named place establish neither use nor a watershed study.

### E-05 · Tool descriptions and implementations

> Which documentation pages describe a tool implemented by a CIROH repository?

**Basis** — C-DC07, D-22, D-24, D-25

**Evidence** — Find a Hub page describing a Tool and that same tool `implementedBy` a CIROH repository. Use the 51 curated repository roots for the primary operational scope. Keep any explicitly linked external targets outside the curated result.

**Boundary** — An explicit `describesTool`, typed `describes` or stored inverse can establish description. A catalog entry, repository link, or use of the tool alone is insufficient. Do not generalize the 51 to all CIROH software.

### E-06 · Dataset use and citation across artifacts

> For a dataset, which repositories use it and which papers cite/use it?

**Basis** — C-C15, C-P20, C-P29, D-01, D-05

**Evidence** — For the same DatasetResource, return repositories with `usesDataset` and papers with either `referencesDataset` or `usesDataset`. Report bibliographic citation, use and their overlap. Check citation provenance for references. Require both artifact families for a complete example.

**Boundary** — An explicit dataset citation suffices for the citation alternative only. Unresolved mentions and generic URLs do not identify a shared dataset. A single family yields partial evidence.

### E-07 · Shared contributors

> Which contributors appear across both a repository and a paper?

**Basis** — A-AG01, C-C04, C-P01, ID-R1

**Evidence** — Join repository contributors and paper authors through a common Person node or an identical verified person identifier such as a person-bound ORCID on each side. Retain both original roles. Report exact identifier comparisons separately from stored node identity.

**Boundary** — Person is outside D-16. Names, GitHub handles and weak keys cannot establish cross-source identity. Unmatched author and contributor lists alone do not answer the question. Minimize exposed personal data.

### E-08 · Provenance of semantic assertions

> What is the provenance (source + evidence) of "repo R implements method M"?

**Operational question** — What source and supporting evidence are associated with a given semantic assertion in the knowledge graph, such as a repository implementing a scientific method?

**Basis** — C-C16, D-02, PROV-R1 and the [relationship evidence contract](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/docs/ontology_formalization.md#35-edge-level-evidence-lives-in-the-property-graph-not-the-tbox). The property graph stores the association between each assertion and its support. OWL class restrictions alone cannot establish this association.

**Evidence** — Keep a distinct result for the original `Repository → implementsMethod → Method` example. For the broader demonstration, use the fixed set `implementsMethod`, `usesModel`, `usesDataset`, `produces`, `implementedBy` and `generatedBy`. Report the distinct eligible assertion count per predicate. For each nonempty stratum, select the first eligible assertion in ascending stable edge-ID order before examining its support. For `implementsMethod`, select from Repository–Method assertions first. If only Tool implementations exist, keep that example separate and leave the original result empty. Count both signatures separately.

**Boundary** — Recover the edge ID, directed endpoints, source and associated evidence from that relationship’s own [ordered supports](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/assembly/neo4j_readback.py#L43-L80). Preserve each route and locator. Never substitute endpoint evidence or silently replace a selected case. Report full operational demonstration when at least one case was selected and all selected cases have recoverable source and support. Show gaps by predicate. A selected assertion missing a required source or support yields partial evidence. Flag ambiguous cases for review. If no original assertion exists, report the original example as empty, even when the general demonstration succeeds. If all six strata are empty, report the general demonstration as empty. These examples do not estimate a population accuracy rate.

### E-09 · Product procedures and steps

> Which procedures document a given product, and what steps do they contain?

**Basis** — C-DC07, C-DC17, C-DC20, C-DC10 · page-mediated

**Evidence** — Bind a product to its describing or cataloging page, then follow `hasProcedure → Procedure → hasStep → Step`. Preserve the page and procedure IDs. Require a product-specific page or explicit scope in the stored support for the procedure.

**Boundary** — A page with several products and unassigned procedures yields page-level candidates only. A procedure without steps is partial. No direct product-to-procedure edge or step order may be inferred.

### E-10 · Tools without a recorded curated implementation

> Which tools are documented in the Hub but absent from the curated 51 repos?

**Operational question** — Which tools documented in the CIROH Hub have no recorded implementation relationship with any of the 51 curated GitHub repositories?

**Basis** — C-DC07, D-22, D-24, D-25 and the curated GitHub inventory. Use the same definition of Hub description and accepted Tool identity as E-05.

**Evidence** — Establish the set of 51 distinct curated GitHub repository roots. Define H as the set of distinct Hub-documented Tool referents. Define L as the subset of H with an accepted `implementedBy` path to any of those roots, including through accepted identities on either endpoint. Return the set difference `H − L` and report `|H|`, `|L|`, `|H − L|` and `100 × |H − L| / |H|`. Reconcile the two disjoint subsets against H. Distinct tools count once, regardless of the number of pages, members or implementation links.

**Boundary** — A page documenting a repository does not by itself prove tool implementation. No external repository survey or separate external classification is required. With a verified inventory and nonempty H, an empty difference is a complete answer with zero unmatched tools. If H is empty, report the empty population and a null percentage. A mismatched inventory is a technical issue. The result describes recorded links in the accepted graph and cannot establish physical absence of source code.

### E-11 · Variables for a river reach

> Which variables are mentioned in papers about a given river reach (COMID)?

**Basis** — C-P17, C-P16, C-P05, A-DOM07b

**Evidence** — Require a RiverReach with an explicit COMID binding, a paper studying that reach directly or via its method, and `mentionsVariable` on that paper or its reported DataDescription. Return COMID, paper and variable.

**Boundary** — A reach name, river basin or ambiguous identifier alone cannot establish COMID. Variables are mentioned in the paper. This does not establish that they were measured at the reach.

### E-12 · Explicit dataset generation

> Which datasets were generated by a given repository (where explicitly stated)?

**Basis** — D-17

**Evidence** — Read `DatasetResource → generatedBy → Repository` and verify assertion-specific evidence of generation. Group by repository. Include accepted explicit metadata or prose with its locator.

**Boundary** — Use, a software reference, download, co-occurrence and derivation from another dataset cannot demonstrate repository generation. If no generation assertion exists, the answer is empty.

### E-13 · Hypotheses and supported claims

> Which hypotheses does a paper test, and which claims does it support — kept distinct?

**Basis** — C-P05, C-P08, C-P09

**Evidence** — Within one publication, find a reported Hypothesis `testedBy` a Method or Experiment and a distinct Claim receiving `supports` from a Finding or a different Claim in that paper. Report both branches and their paper intersection.

**Boundary** — Testing is independent of positive support. Do not require the claim to be the tested hypothesis. A reported hypothesis, an unlinked claim or support for a Conclusion alone fails the respective branch.

### E-14 · Composite product hierarchy

> For a composite product (e.g. NGIAB), what are its components/distributions, repos, docs, dataset, and paper?

**Basis** — D-06, C-DC17, C-DC19, D-22, D-23, D-25, C-DC15 · mediated dataset

**Evidence** — For one cataloged composite, follow `hasComponent` and report components or distributions, implementations, documentation, dataset references and papers. Require all requested roles in that hierarchy, preserving the product or component that owns each path. Report NGIAB separately and preserve missing branches.

**Boundary** — For the dataset leg use a product-specific documentation page with `referencesDataset` and a supported link to this product or component. Label that route as mediated. D-05 does not license Tool → DatasetResource. A general catalog URL or co-listed products do not establish attribution.

### E-15 · Citation intent deferred by the Publications protocol

> Which papers cite a given paper *as a data source* vs. *as evidence* vs. *extend* it?

**Basis** — C-P21, D-08, C-P29 and the [CiTO import](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/ontology/ciroh_ontology.owl#L11). The [CiTO vocabulary](https://sparontologies.github.io/cito/current/cito.html) provides `cito:citesAsDataSource`, `cito:citesAsEvidence` and `cito:extends`. The [local property](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/ontology/ciroh_ontology.owl#L107-L121) records generic Paper-to-Paper citation. The typed references in its comments do not assign citation functions to individual assertions. C-P29 targets a DatasetResource.

**Prior scope decision** — The [frozen Publications inventory](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/extraction/llm/publications/publication_target_inventory_v0.1.5.yaml#L3265-L3296) treats C-P21 as deterministic context. It explicitly reserves [typed citation grounding and citation intent](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/extraction/llm/publications/publication_target_inventory_v0.1.5.yaml#L3877-L3880) for a `separate_follow_on_protocol`. This decision predates Step 16.

**Disposition** — Retain a representation record for the imported vocabulary and the local profile. No Cypher query, empirical score, execution failure, zero or empty-match classification applies. Do not replace the question with a generic citation count. No new citation extraction is authorized.

### E-16 · National Water Model

> For NWM (process-based): which papers use it, repos implement it, docs describe it?

**Basis** — C-P13, C-P05, D-22, C-DC16, D-16

**Evidence** — Keep NWM as the fixed target. Resolve the generic National Water Model only to supported ProcessBasedModel records. Report distinct using papers, implementing repositories and describing pages for each accepted referent. Require all three roles on the same referent. Show releases and unresolved occurrences separately.

**Boundary** — Do not reactivate the [39-member hold or the three incident relations](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/docs/codex/CODEX_HANDOFF.md#step-14-production-alignment-materialized-offline). Do not union results by acronym, redistribute version-specific assertions or replace NWM. A repository using NWM does not establish implementation.

### E-17 · Repository configuration and dependencies

> Which configuration files / dependencies and which file roles does a repo expose?

**Basis** — C-C01, C-C02, A-C02

**Evidence** — For each curated repository return `hasFile` paths and stored `fileRole` values, and independently return `dependsOn` dependencies. For configuration examples use the frozen roles `dependency_manifest`, `environment_manifest` and `dockerfile`. Require a qualifying file with role and a dependency for the same repository.

**Boundary** — Use the [existing file-role derivation](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/preprocessing/build_github_corpus.py#L194-L236) and report other roles as observed. No new file classifier. Do not associate a dependency with a particular file without explicit support. A file may be inventoried without being downloaded.

### E-18 · Functions and algorithms in prose

> Which functions/algorithms are described in prose for a given repository?

**Basis** — C-C08, C-C20

**Evidence** — For the same repository, report `describesFunction` and `describesAlgorithm` as separate result sets with prose support. A complete two-part demonstration includes a witness for each. Do not require that the function implement the algorithm.

**Boundary** — One branch is partial. Generic mentions, file names, code-only occurrences and assumptions based on the programming language cannot fill the other branch.

### E-19 · Collections and launched applications

> Which collections does a HydroShare resource belong to, and what app does a ToolResource launch?

**Basis** — C-D12, C-D13, C-D10, C-D11, D-10, D-12

**Evidence** — Evaluate two [independent requests](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/extraction/deterministic/hydroshare_extraction_mapping.md#L143-L151). For a HydroShare resource, return its collections using `isMemberOf` or a reverse traversal of `hasMember`. For a resource of type Tool, follow `hasToolConfig → ToolConfiguration → launchesApp → Tool`. Report the stored launch URL separately.

**Boundary** — Each branch needs a witness. The two resources need not be the same. Preserve declared collection roles and distinguish external stubs. A URL alone does not establish app identity. Deduplicate equivalent membership directions.

### E-20 · Release notes, pull requests and documentation links

> Which release notes announce PRs to a given repository, and which pages did they add?

**Operational question** — Which release notes announce pull requests for a given repository, and which documentation pages are linked from those release notes?

**Basis** — C-DC18 and D-19. The [Hub mapping](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/extraction/deterministic/ciroh_hub_extraction_mapping.md#L1131-L1185) distinguishes the two roles of `announces`. Restrict the source to a Hub `release-note`. Exclude blog posts even when they announce a PR.

**E-20a** — Group by note and repository. For `announcementTargetType=pull_request`, retain repository identity, PR number and URL. The [extractor groups declarations](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/extraction/deterministic/extract_ciroh_hub.py#L1675-L1696) for the same note and repository. Expand all preserved `sourceDeclarations` from the assertion support, using the [existing parser](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/extraction/deterministic/extract_ciroh_hub.py#L308-L316) on each declaration’s `rawTarget`. Reconcile with the primary PR field, retain the supporting edge ID, and deduplicate by note, repository and PR number. The primary field alone can undercount. Flag conflicting or unparseable evidence.

**E-20b** — For each qualifying note, independently return its distinct linked DocumentationPage targets with [the page announcement role](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/extraction/deterministic/extract_ciroh_hub.py#L1814-L1828) `documentation_page`. Keep curated and referenced targets distinguishable. A note with no linked page stays in E-20a. Count only resolvable page targets in this branch. An arbitrary hyperlink is insufficient.

**Boundary** — Return separate PR and page sets per note. Report how many qualifying notes have both components. A complete example requires a common note, a PR and a linked page. PRs without page links yield partial evidence. With no qualifying PR, report an empty operational result. Do not construct a PR-by-page Cartesian product or claim that any PR created a particular page.

### E-21 · Features, study places and coverage

> Which hydrologic features vs. named places vs. spatial-coverage geometries link to a dataset?

**Basis** — C-D15, C-D07, C-P18, C-P20, D-18 · mediated place

**Evidence** — For a single DatasetResource return its directly referenced hydrologic features, its declared geometry or footprint, and separately the NamedPlace studied by a paper or its method when that paper uses the dataset. Preserve the connecting paper. For the full linked interpretation, all three categories must have evidence for this dataset.

**Boundary** — A study place is contextual. It is not a directly asserted dataset location. Do not substitute paper coverage for dataset geometry or infer spatial overlap. If a direct dataset-to-NamedPlace assertion is required, that stronger reading has partial support.

### E-22 · Awards, agencies and ROR

> Which awards fund resources/papers, and through which agency (incl. ROR)?

**Basis** — A-AG-R2, C-D09, C-D28, ID-R1

**Evidence** — Evaluate DatasetResource and Paper separately. Trace each artifact through `fundedBy → Award → fundedBy → Organization` and return an agency-bound ROR. Show counts with and without ROR. Demonstrate one complete chain per requested artifact family for the combined result.

**Boundary** — Direct organization funding without an award is partial. Preserve an explicit agency even if it lacks ROR. No lookup or name-based ROR assignment. Do not require a single award to fund both families.

### E-23 · Models, methods and algorithms

> For a given model, which methods are *applied to* it, which *algorithms* do those methods use, and what type is the model?

**Basis** — C-P14, C-P28, A-DOM03a–e

**Evidence** — Return a concrete model subtype and a Method that both `appliesTo` that model and `usesAlgorithm` an Algorithm. Keep the same method and its evidence context across the two assertions.

**Boundary** — `usesModel` does not substitute for `appliesTo`. An algorithm in another method or paper cannot complete the chain. An ontology superclass alone does not establish the specific model type.

### E-24 · Metric values and producers

> Which performance metrics (and values) are reported for model M, and which method/experiment produced them?

**Basis** — C-P25, C-P26, C-P07, C-P14, A-DOM11

**Evidence** — Use a particular EvaluationMetric occurrence with an actual performance value and `evaluates` the target model. Link the reporter through `Experiment → reportsMetric` or `Method/Experiment → produces → Finding → reportsMetric`. Preserve the reported value, context and producer together.

**Boundary** — A metric evaluating only a method is insufficient for attribution to a model unless explicit support also binds that result to the target. The same metric name or a shared canonical identity cannot transfer a value between runs. A model-bound result missing a value or producer is partial.

### E-25 · Calibrated parameters and ranges

> Which calibrated parameters (with physical ranges) does a process-based model use, across papers and repos?

**Basis** — C-P27, C-C24, C-P05, D-16, A-DOM12

**Evidence** — Require a paper-grounded ProcessBasedModel with `hasParameter` and a repository with `usesParameter` for the same parameter and model context. A method or experiment route requires explicit model binding. Require calibrated status and a physical range for this model-parameter pair. Keep range, units where given and sources together.

**Boundary** — Separate generic ranges, calibration search bounds, single values and defaults from documented physical ranges. `mentionsParameter` is insufficient. Respect the [accepted identity granularity](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/docs/study2_step14_scope_and_completion_decision_v0.1.md). A name or range match cannot create parameter identity.

### E-26 · Zenodo software archives

> For a paper-cited Zenodo DOI, which curated corpus repository archives the same software?

**Basis** — D-20, C-C18, ID-R1, publication N10

**Evidence** — Start with a paper citation explicitly bound to a Zenodo software DOI. Use the [typed target and its declaration](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/docs/study2_step15_source_links.md#evidence-and-precedence), then require a curated Repository linked to that exact archive through `archivedAs` or the documented D-20 cross-identifier resolution. Preserve paper, DOI, target, repository and authority. Report stored edges separately from verified identifier joins.

**Boundary** — A C-P31 `mentionsTool` attachment alone does not prove bibliographic citation. Exclude dataset and paper DOIs, bare README strings and [mismatched versions](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/src/extraction/deterministic/github_extraction_mapping.md#L945-L970). Retain the [deep_bucket_lab mismatch](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/docs/ontology_inventory.md#L473-L474) as a negative control. Never match on name or upgrade a held link.

## Reporting and limits

Report the complete 26-row record, including the 25 in-scope checks, the E-15 exclusion and any pending observations. For E-08 show the original example separately, for E-10 report the set difference, and for E-20 keep the two components under the same question. State every additional applicability limit with its authority. Do not drop questions based on observed results.

Summarize the evidence by scientific capability and illustrate it with traceable examples. If a proportion is useful, give its numerator, denominator, unit and scope. Use a null proportion when the denominator is zero. The questions differ in complexity. Do not assign a global pass threshold, treat the historical design review as 26 successful executions, or infer extraction recall, corpus completeness, identity accuracy or QA performance.

Preserve the [accepted assembly and evidence decisions](https://github.com/aarm1978/Multigranular_KG-RAG/blob/9177ee92c048205df618a5e83d372e0469113387/docs/study2_step15_assembly.md), including 86 authority-only bindings and the Hub Paper hold `NO_PUBLICATION_LINK_DOI_OR_CITATION`. A documentary route cannot serve as a bibliographic assertion. Preserve accepted nonidentity, version and withheld decisions. No inference of a new full-ABox consistency result follows from these queries.

### Minimal output

| Field | What to retain |
|---|---|
| Question and scope | Original ID and text, operational wording when different, eligible anchors or parameters, applicability and reason |
| Representation | Required roles, layer, path, support judgment and limitations |
| Execution | Database and graph pin, code commit, query reference, parameters, execution status, explicit E-15 exclusion |
| Observation | Distinct counts and units by component, joint count where required, example IDs with assertion-specific evidence locators |
| Interpretation | Instance outcome, unresolved qualifiers, holds and limits on claims |

Keep query definitions versioned. Limit displayed examples after computing counts. Do not publish raw supports, private identifiers or credentials. Displayed examples illustrate the rule and do not constitute an independent assessment of correctness.

## Literature to retain for the manuscript

### Related work

- **Grüninger & Fox (1995).** [Methodology for the Design and Evaluation of Ontologies](https://eil.mie.utoronto.ca/wp-content/uploads/enterprise-modelling/papers/gruninger-ijcai95.pdf). IJCAI workshop. Introduces motivating scenarios and formal requirements. Our pattern checks do not reproduce its completeness proofs.
- **Wiśniewski et al. (2019).** [Analysis of Ontology Competency Questions and their formalizations in SPARQL-OWL](https://doi.org/10.1016/j.websem.2019.100534). *Journal of Web Semantics*. Supports explicit translation of questions into query patterns and attention to modeling choices.
- **Farazi et al. (2020).** [OntoKin](https://doi.org/10.1021/acs.jcim.9b00960). *Journal of Chemical Information and Modeling*. Discusses questions requiring terminology, instances, or both. Useful for separating the two kinds of evidence.
- **Lippolis, Lodi & Nuzzolese (2025).** [The Water Health Open Knowledge Graph](https://doi.org/10.1038/s41597-025-04537-4). *Scientific Data*, 12, 274. Environmental precedent for design-time tests with sample data and demonstration queries on a populated endpoint.

### Methods and interpretation

- **Hahmann et al. (2025).** [ContaminOSO](https://doi.org/10.3233/FAIA250501). *Formal Ontology in Information Systems*. All 14 questions were translated into queries on a graph populated from real environmental observations. Cite for applying an existing requirement set to real data.
- **Peeters et al.** [Rights to Richness](https://semantic-web-journal.net/system/files/swj4181.pdf), Section 6.2 and Table 9. [Accepted manuscript, Semantic Web](https://www.semantic-web-journal.net/content/rights-richness-connecting-cultural-artefacts-rights-and-context-1). Distinguishes execution from population evidence, including 15 nonempty and 20 empty queries. Cite for interpreting empty results. Confirm final bibliographic details at submission.
- **W3C (2012).** [OWL 2 Web Ontology Language Primer, second edition](https://www.w3.org/TR/owl2-primer/). Supports the distinction between open-world entailment and absence of a stored match in a database, especially for E-10.

**Methods wording for the manuscript, pending execution**

> We used 26 competency questions to guide ontology development. After graph construction and before executing the instance queries, we reviewed the requirements against the frozen ontology, extraction scope and storage model. We specified indirect paths for three questions, retained the original implementation example within a broader assessment of assertion provenance, and clarified the scope of repository comparisons and release-note links. The Publications protocol had deferred citation-intent classification, leaving 25 questions for instance-level evaluation. We distinguish representational support from evidence in the assembled graph and report component-level observations for compound questions.

Add the execution details and observed results only after researcher review.
