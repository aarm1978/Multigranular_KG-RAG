# R4.3.1 — retrospective validation of incremental recommendations

The researcher authorized this amendment after reviewing ten rejected
[R4.3](study2_publications_review_batch.md) responses. The frozen controller,
provider outputs, usage and original request-level failures remain unchanged.
The amended results are retrospective and carry no identity approval.

## Validation boundary

The offline builder checks the sealed preparation and replays the original
journal under a shared read-only lock. It reproduces the frozen summary and
comparison ledger. Only the rejected responses enter individual validation.
The request envelope, case ID, explicit pairs and original occurrence bindings
must agree exactly before any sibling can pass. Each item then goes through
the original validator with the schema restricted to its explicit pair.

Content hashes bind clearance to the reviewed recommendations and all their
scientific explanations. Unreviewed changes stop publication. There is no
general inference of semantic consistency from prose. The reviewed level
mismatches concern named scientific model referents at the stated granularity.
The explanations preserve uncertainty about releases and trained instances.

For same- and different-entity recommendations authored at conceptual level,
the operational level follows the existing entity mapping. For different
entities only, conflict citations can satisfy the nonempty citation requirement
if they cover both endpoints. A temporary validator input checks this condition
after the original locality and duplicate checks. The stored supporting list
remains empty and all conflict citations retain their original role.

## Results

| Disposition | Same entity | Different entities | Total added |
|---|---:|---:|---:|
| Independently valid sibling | 7 | 0 | 7 |
| Derived entity level | 2 | 11 | 13 |
| Bilateral conflict evidence only | 0 | 2 | 2 |
| Total | 9 | 13 | 22 |

All 7,207 previously accepted comparisons were preserved. All 2,185 requests
now have complete recommendation coverage across 7,229 occurrence pairs.
The totals are 4,940 same entity, 397 different entities, 238 shared reference
target only, 203 conceptual similarity only and 1,451 abstentions. No holds
remain in this workload. The separately deferred historical pair stays outside it.

## Historical diagnostic

All six remaining comparisons across four final historical live recovery
responses failed RECOMMENDATION_SCOPE_MISMATCH. Each recommended different
entities with conceptual level. All six passed with derived entity level.
No historical change was adopted. The historical authority remains at
73,416 validated comparisons and six unresolved.

## Private R4.4 input

Use only comparisons.jsonl under var/study2_step14/review-amendment/v1.
Each row carries the operational assessment, original reconciliation record,
zero-based authored assessment index, original level, content hash, validation
cause and transformations. The one-based preparedLine binds the original
request and evidence sidecar. The original receipt and outcome byte offsets
refer to the R4.3 journal. The separate historical-diagnostic.jsonl is excluded
from production. The manifest SHA-256 is
`6d051352700c46c8fdf73d04b13428cb08e00ef351f25d1e162257949861961a`.

Run `python -B -m src.evaluation.publications_review_amendment verify` offline.
The build command requires a fresh output directory.
