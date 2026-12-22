# Study 2 · Step 17.2 · Fact recoverability

Protocol v1.0 · 22 December 2026 · Implementation base `42a4d478dcd99fe0479b9dd7c1fc74e0aed96a76`

## Question and scope

Which scientific assertions and connected patterns can be reconstructed from the assembled KG using explicit records, without generative inference? This is a descriptive analysis of the full Order 70 graph. The researcher selected the eight patterns after the competency assessment and exploratory queries. Preserve that timing. Do not use the exploratory counts as targets or adapt the patterns to their yield.

Use the frozen ontology v0.1.9, the accepted Step 15 source-navigation/v1 package, and the Step 16 competency protocol, observations and reviewed dispositions. Reuse the existing read-only Assembly reader and assertion lookups. No live service, rebuild or change to source data is needed.

- Ontology YAML SHA-256 `6df101620e6931195b1fe5eb665ff15293f702004ca155c3cdba65d63c2dd2b5`
- Assembly manifest SHA-256 `51a8e054c7d8acc62c833fb7269772badacd00c0a9102731add7dd3b4630dbe3`
- Order 70 snapshot SHA-256 `f246e3a5ff8cf0652b8e70ac09210da9ba1bf58181f58b9513d1ffd0b934704b`
- Expected physical graph size of 203,603 nodes and 332,490 directed edges.

## Three independent observations

1. **Representational support.** Classify each pattern or qualifier as full, partial or unsupported using the declared signatures, directions and semantics. Cite inventory IDs and show a minimal schema-valid synthetic witness for each supported path. Distinguish ontology properties from capabilities supplied by stored attributes or provenance. Synthetic fixtures test the query and never enter empirical counts.
2. **Observed instances.** Record distinct qualifying tuples and anchors, intermediate branches, and the specific missing join when a path is incomplete. A successful supported search with no matching tuples yields zero. Use null with a reason for an unsupported operation or an undefined rate. Execution errors are errors. Inapplicability requires independent evidence about scope.
3. **Documentary evidence.** For each qualifying tuple, check availability of assertion-specific support and usable locators for every required edge, including ownership and any identity bridge used. Retain at least one coherent witness for a fully traceable tuple. Never assemble a witness from incompatible alternatives. Report counts with full, partial or no traceability and any unassessed cases. A stored pointer only establishes traceability. Semantic confirmation requires matching source evidence or a documented prior review for that exact assertion. Keep unreviewed and inconclusive cases separate. With no qualifying tuple, tuple-level evidence assessment is not applicable.

A zero means no qualifying match in this graph under the stated rule. It cannot establish whether the fact occurs in the original corpus. Only an independently established, in-scope positive reference and an equivalent search can substantiate a missed fact. An absence established by a separate source review must name the bounded scope examined. Without such evidence, leave source occurrence undetermined. Never treat absence as automatic failure or success.

## Identity and counting

Keep physical IDs, directed assertion IDs and source roles. Use direct IDs for local discourse. Across artifacts allow only a shared ID or explicit accepted D-16 membership of the same logical referent at the same granularity. Preserve the identity witness, distinguish exact from alignment-mediated joins, and separate curated roots from external references. Never join on a name, common paper alone, proximity, similarity, version, implementation, provenance or parent. No inferred predicates or transitive closure.

Count distinct role tuples and distinct anchors separately. Deduplicate repeated support records. Distinguish source-local tuples from logical tuples when identity grouping changes a count. For each anchor with the specified entry branch, count it once as complete if any full tuple exists, otherwise as incomplete. Report missing entry branches separately when an independent population exists. When a pattern has no complete instances, retain partial branches and report the reason for the observed gap only as far as supported. Give conditional fractions only with a named eligible population, aligned units and nonzero denominator. For FR-05 and FR-06 give counts only when the entry condition already implies a complete edge. Report rates of traceability separately from graph coverage. Do not combine them into a global score, fact recall, precision or QA accuracy.

## Operational patterns

For FR-01 through FR-03 require direct C-P05 `reports` links from one Paper to every participating discourse node. Anchor on the paper, keeping distinct local roles. For each pattern give the distinct papers entering the first branch and those with complete tuples. If reporting coverage of the 228 curated papers, verify roster membership and separate corpus coverage from conditional graph coverage.

| ID | Required directed assertions and tuple | Entry branch and interpretation |
|---|---|---|
| FR-01 | (Paper, Method, Finding). C-P07 Method → produces → Finding. | Paper reports Method. Compare with E-01, documenting the additional Finding ownership requirement. |
| FR-02 | (Paper, ResearchProblem, Method, Finding). The same Method → resolves → ResearchProblem (C-P06) and → produces → Finding (C-P07). | Paper reports Method. Give both branch counts and distinct shared methods. A shared method does not establish that this particular finding resolved this problem. Count structural combinations only. |
| FR-03 | (Paper, Hypothesis, tester, Finding, Claim). C-P08 Hypothesis → testedBy → Method or Experiment, that tester → produces → Finding, that Finding → supports → Claim (C-P09). | Paper reports Hypothesis. Report each connected prefix. E-13 allows two independent branches. A chain does not establish that the hypothesis was confirmed or equals the claim. |
| FR-04 | (Paper, DatasetResource). C-P20 Paper → usesDataset → DatasetResource. | Anchor on papers with usesDataset to a resource or mention. Report unresolved DatasetMention separately. Citations and mentions alone cannot establish use. Reconcile with the use branch of E-06. |
| FR-05 | (DatasetResource, Repository). D-17 DatasetResource → generatedBy → Repository. | Anchor on datasets with an explicit generation edge. Report distinct repositories too. Use the E-12 generation qualifier and reviewed witness at its actual scope. A link, a download or a use is insufficient. |
| FR-06 | (DatasetResource, predecessor DatasetResource). C-D14 directed derivedFrom between distinct resources. | Anchor on source datasets with this edge. Count direct lineage pairs. Separate version, revision, format, derivation and unspecified source predicates using assertion-level predicateQName where available. Report multiple qualifiers without inflating the pair total. |
| FR-07 | (DocumentationPage, Tool, Repository). C-DC07 describesTool or D-24 describes targeting Tool, or stored inverse D-25 documentedBy, and the same Tool → implementedBy → Repository (D-22). | Anchor on distinct documented Tool referents, following E-05/E-10. Resolve implementations to the 51 curated GitHub roots. Keep external-only results separate. Count page–tool–repository combinations and unique tools separately. |
| FR-08 | (Paper, Method, Repository). Paper → reports → Method and Repository → implementsMethod → that identical Method (C-C16). | Anchor on papers reporting a Method. Also report repositories with implementsMethod and their intersection through Method. Follow E-03. No Tool or implementedBy substitution. |

FR-06 concerns links between datasets. Distinguish within-family from cross-family evidence. In v0.1.9, versionedFrom is a note on C-D14, not a separate dataset predicate. D-27 isVersionOf is for computational models. HydroShare maps dcterms:isVersionOf, prov:wasRevisionOf, dcterms:isFormatOf and prov:wasDerivedFrom to derivedFrom. Inspect the retained qualified evidence before making any version claim. Likewise, addresses is a note on C-P06. Use resolves.

## Outputs and checks

Report the three observations side by side per pattern, including technical status, counting units, branch counts, scoped denominators and a compact explanation of limitations. Preserve informative zeros. Compare matching definitions to E-01, E-03, E-05/E-10, E-06, E-12 and E-13 without changing their historical records. Explain different scopes or units. Investigate unexplained discrepancies before publication.

Keep private witnesses, evidence text, source locators and review candidates in a fresh ignored run directory. Provide deterministic examples for each nonempty pattern and a small review list for ambiguous qualifiers. Publish only aggregate JSON and a concise English Markdown report with input hashes, reproducible commands and evidence limits. Keep the historical Step 16 synthesis unchanged. Update current navigation and the integrated evaluation once results are verified. Keep Step 17.2 open for researcher review.

Use focused positive and near-miss tests including unrelated nodes in one paper, mixed papers, shared labels without identity, valid D-16 joins, missing support, parallel edges, zero eligible anchors, non-equivalent predicates and execution errors. Ensure deterministic output and no mutation of the frozen graph.
