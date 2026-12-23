# R3 — extended source-local Order 55 v1

The [exact extraction contract](study2_step14_extraction_deduplication.md) applies
to all of extended Order 50 v2. This derivative ends at assertion projection.
It contains no semantic identity groups or reprojected decisions. The frozen
graph, alignment and evaluation authorities remain independent.

| Measure | Historical | Extended | Difference |
|---|---:|---:|---:|
| Input nodes | 215,653 | 226,500 | +10,847 |
| Input edges | 337,562 | 356,075 | +18,513 |
| Duplicate blocks | 12,340 | 12,973 | +633 |
| Redundant node copies | 13,765 | 14,460 | +695 |
| Retained nodes | 201,888 | 212,040 | +10,152 |
| Retained assertions | 323,515 | 341,308 | +17,793 |
| Duplicate triples | 12,631 | 13,251 | +620 |
| Precedence suppressions | 1,416 | 1,516 | +100 |
| Redirected assertions across dispositions | 25,216 | 26,429 | +1,213 |

## Evidence and construction

The builder reads the SHA-256 pinned Order 50 manifest
`b276aa0a2ae1e97ac2cf6b198cc3bbc71276f06d03bea79532051ffc6bc9231d`.
It reconstructs declarations with the original preparation function and
the original ontology 0.1.7 bytes from Git. It retains only the fingerprint
fields. All 37,225 historical declarations matched. The 1,706 additional
declarations bring coverage to 38,931 across the original preparation
classes. Other classes retain the original absence of this input.
The same 52 deterministic Repository records carry the historical missing
provenance preparation flag because the preparation family detector returns
no family. All 52 full records matched. Pinned component membership identifies
51 GitHub and one CIROH Hub origin. No declaration was imputed.

The original source resolver verified the two publication inventories,
raw revisions, canonical text and offsets, and the pinned owner reports and
unit coordinates of the other families. Native span counts include repeated
citations and the separately preserved R2.1 weaker assertion.

| Origin | Input nodes | Blocks | Redundant | Retained | Native spans |
|---|---:|---:|---:|---:|---:|
| Publications | 202,758 | 12,973 | 14,460 | 188,298 | 329,085 |
| GitHub | 14,343 | 0 | 0 | 14,343 | 3,463 |
| HydroShare | 1,732 | 0 | 0 | 1,732 | 928 |
| CIROH Hub | 7,661 | 0 | 0 | 7,661 | 6,116 |
| Controlled vocabulary | 6 | 0 | 0 | 6 | 0 |

The unchanged census preserves context ownership, parent paths, declaration
and evidence multiplicity, literal location and the lexicographically least
original ID. The original assertion projector applies ontology 0.1.9
signatures and the frozen precedence tables. Every input assertion maps
to a deterministic component or a native or derivation sidecar line.

## Historical reconciliation

All historical duplicate fingerprints survived. Of 12,973 blocks, 12,337
contain only historical occurrences and 617 contain only recovered occurrences
from the 12 publications. The other 19 include one new occurrence apiece
from the recovered historical requests. Fourteen are Findings and five
are Methods. Three Methods extend prior doubletons. The other 16 blocks
extend singletons. Thus 617 plus 16 accounts for the 633 additional blocks.

Of the 201,888 historical representatives, 201,869 memberships are unchanged,
12 grow with stable IDs, and seven Findings acquire lexicographically smaller
IDs. No split or merger of distinct prior memberships occurred. There are
9,704 representatives from the 12 publications and 455 from the six historical
requests. Seven of the latter replace earlier IDs, giving a net gain of 10,152.

The assertion ledger shows 11 historical changes. Seven reports assertions
became duplicate triples after redirection to the new Finding representatives.
One supports assertion retained its ID with a redirected source. The other
three are the generic mentions already retired by R2.1. The 18,516 incoming
assertion IDs yield 17,803 retained, 613 duplicate and 100 suppressed assertions.
The two usesModel and one mentionsModel replacements all survive unchanged.
Paper 20 retains usesDataset. The weaker mentionsDataset evidence remains
separate in the pinned Order 50 scope delta and never enters the active ledger.

## Population for R4 consideration

| Class | Historical Order 55 | Extended Order 55 | Additional |
|---|---:|---:|---:|
| Tool | 5,766 | 6,101 | 335 |
| Algorithm | 1,257 | 1,321 | 64 |
| Workflow | 123 | 123 | 0 |
| AgentBasedModel | 16 | 25 | 9 |
| ConceptualModel | 132 | 138 | 6 |
| MLModel | 2,163 | 2,345 | 182 |
| ProcessBasedModel | 2,401 | 2,505 | 104 |
| StatisticalModel | 243 | 263 | 20 |
| Total | 12,101 | 12,821 | 720 |

All 12,101 original representatives in these classes retain their IDs and
memberships. The additions comprise 699 from the 12 publications and 21 from
the six historical requests. The identity declaration classes have 14,807
representatives (+337), and geographic classes have 9,753 (+549). These
are source-local populations before eligibility filtering. No inference
about embedding work, nominations or approval transfer follows from them.

## Private package and verification

The package is under `var/study2_step14/order55-extended/v1/`.

- Manifest SHA-256 `37718e0ef04a8ca6977eb5a8b50f18749fe8049323c77d742140e616112f7112`
- Snapshot SHA-256 `f432d61059015f050c3ca8a78d73e03c9a6fea8c99bcd3bb5636d6013c3719e4`

Read `summary.json` and `manifest.json` alongside the files under `graph/`.
The complete node and assertion mappings use original IDs as keys.
`historical-representatives.jsonl` includes all historical representatives,
their successors and additions. `historical-assertion-changes.jsonl`
contains only changed or retired historical mappings.
`scope-dispositions.json` links the amendment to retained assertions.
`duplicate-blocks.jsonl` records full memberships and fingerprints.
`declarations.jsonl` records the exact declaration inputs used in the census.

From the repository root with the multigranular-kg environment active,
local Git history and the private inputs available, reproduce all outputs
in temporary storage and compare hashes with the published version.

```bash
python -B -m src.evaluation.publications_order55 verify
python -B -m unittest -b tests.test_publications_order55 tests.test_publications_scope tests.test_publications_order50
```

Use `build` only on a fresh destination. The module refuses existing output.

## Complete ontology class census

| Class | Input | Blocks | Redundant | Retained |
|---|---:|---:|---:|---:|
| AgentBasedModel | 25 | 0 | 0 | 25 |
| Algorithm | 1,321 | 0 | 0 | 1,321 |
| Aquifer | 46 | 0 | 0 | 46 |
| Award | 20 | 0 | 0 | 20 |
| Background | 2,219 | 0 | 0 | 2,219 |
| Claim | 3,781 | 0 | 0 | 3,781 |
| Concept | 13,014 | 0 | 0 | 13,014 |
| ConceptualModel | 138 | 0 | 0 | 138 |
| Conclusion | 1,101 | 0 | 0 | 1,101 |
| Contribution | 1,293 | 0 | 0 | 1,293 |
| DataDescription | 10,969 | 0 | 0 | 10,969 |
| DatasetFile | 757 | 0 | 0 | 757 |
| DatasetMention | 8,646 | 0 | 0 | 8,646 |
| DatasetResource | 328 | 0 | 0 | 328 |
| Definition | 2,722 | 0 | 0 | 2,722 |
| Dependency | 308 | 0 | 0 | 308 |
| Discussion | 3,745 | 0 | 0 | 3,745 |
| DocumentationPage | 242 | 0 | 0 | 242 |
| EvaluationMetric | 9,962 | 0 | 0 | 9,962 |
| Example | 230 | 0 | 0 | 230 |
| Examples | 537 | 0 | 0 | 537 |
| ExecutionEnvironment | 35 | 0 | 0 | 35 |
| Experiment | 3,898 | 333 | 333 | 3,565 |
| File | 11,702 | 0 | 0 | 11,702 |
| Finding | 27,046 | 4,661 | 4,661 | 22,385 |
| Function | 86 | 0 | 0 | 86 |
| FutureWork | 1,470 | 0 | 0 | 1,470 |
| Gauge | 1,123 | 0 | 0 | 1,123 |
| HydrologicFeature | 7 | 0 | 0 | 7 |
| Hypothesis | 170 | 0 | 0 | 170 |
| Identifier | 1,199 | 0 | 0 | 1,199 |
| License | 41 | 0 | 0 | 41 |
| Limitation | 2,712 | 0 | 0 | 2,712 |
| Link | 1,767 | 0 | 0 | 1,767 |
| MLModel | 2,345 | 0 | 0 | 2,345 |
| Measurement | 15 | 0 | 0 | 15 |
| Method | 35,222 | 6,429 | 7,916 | 27,306 |
| ModelVersion | 8 | 0 | 0 | 8 |
| NamedPlace | 4,340 | 0 | 0 | 4,340 |
| Organization | 4,790 | 0 | 0 | 4,790 |
| Paper | 6,786 | 0 | 0 | 6,786 |
| Parameter | 7,672 | 0 | 0 | 7,672 |
| Person | 2,207 | 0 | 0 | 2,207 |
| Procedure | 192 | 0 | 0 | 192 |
| ProcessBasedModel | 2,505 | 0 | 0 | 2,505 |
| RelatedResearch | 6,337 | 0 | 0 | 6,337 |
| RepoFile | 242 | 0 | 0 | 242 |
| Repository | 696 | 0 | 0 | 696 |
| RepositoryPurpose | 6 | 0 | 0 | 6 |
| ResearchGoal | 1,010 | 0 | 0 | 1,010 |
| ResearchProblem | 2,359 | 0 | 0 | 2,359 |
| ResearchQuestion | 375 | 0 | 0 | 375 |
| ResearchSignificance | 555 | 0 | 0 | 555 |
| ResourceType | 3 | 0 | 0 | 3 |
| RiverReach | 1,646 | 0 | 0 | 1,646 |
| Section | 1,583 | 0 | 0 | 1,583 |
| SpatialCoverage | 31 | 0 | 0 | 31 |
| StatisticalModel | 263 | 0 | 0 | 263 |
| Step | 513 | 0 | 0 | 513 |
| Subject | 600 | 0 | 0 | 600 |
| TemporalCoverage | 21 | 0 | 0 | 21 |
| Theme | 599 | 0 | 0 | 599 |
| TheoreticalBasis | 461 | 0 | 0 | 461 |
| Tool | 7,651 | 1,550 | 1,550 | 6,101 |
| ToolConfiguration | 1 | 0 | 0 | 1 |
| VPU | 32 | 0 | 0 | 32 |
| Variable | 20,008 | 0 | 0 | 20,008 |
| Venue | 84 | 0 | 0 | 84 |
| WaterBody | 700 | 0 | 0 | 700 |
| Watershed | 1,859 | 0 | 0 | 1,859 |
| Workflow | 123 | 0 | 0 | 123 |
