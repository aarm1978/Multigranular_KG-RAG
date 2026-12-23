# R4.2 — extended candidate retrieval and review preparation

This offline extension starts from [R4.1](study2_publications_alignment_preparation.md)
and the completed embedding receipts. It stops at unsubmitted request bodies.
Historical assessments, held cases, evaluation samples and canonical objects remain
separate authorities. No historical judgment applies to a changed proposal.

## Retrieval and selection

All 280 original and 16 additional receipts passed the native intent, response,
usage and vector checks. The 17,879 original normalized rows reproduced exactly.
Appending 1,020 new rows gives 18,899 unique text hashes, each bound to a receipt
and response index. The model is text-embedding-3-large at 3,072 dimensions.
Incremental usage was 56,988 prompt tokens.

The original exact cosine search ran on 14,348 eligible Order 50 occurrences
(13,528 historical and 820 additional). It uses float64 normalization, float32
storage, exact class, the original occurrence ID tie order, query/target blocks
32/512 and ten neighbors per view per scope. The 23 held historical Tools
remain out. The identifier and geographic lanes retain their separate R4.1
inventories including 337 and 549 additional occurrences respectively.

There were 670,550 directed nominations, including 11,873 historical to new,
27,312 new to historical and 12,085 new to new. The tables count unordered
occurrence pairs. Selected means the original alias_extended screen plus the
complementary explicit-alias route, with exact approvals excluded. Prepared
counts include the later assessment check below.

| Origin or scope | Nominated | Selected | Prepared |
|---|---:|---:|---:|
| Historical–historical | 502,740 | 73,405 | 7 |
| Historical–new | 33,844 | 5,072 | 5,072 |
| New–new | 8,124 | 2,150 | 2,150 |
| **Total** | **544,708** | **80,627** | **7,229** |
| Within artifact | 115,760 | 29,118 | 2,118 |
| Within family across artifacts | 201,821 | 39,289 | 4,195 |
| Between families | 227,127 | 12,220 | 916 |

| Class | Nominated | Selected | Prepared |
|---|---:|---:|---:|
| AgentBasedModel | 277 | 49 | 36 |
| Algorithm | 43,072 | 2,160 | 190 |
| ConceptualModel | 3,359 | 445 | 44 |
| MLModel | 95,134 | 13,049 | 1,368 |
| ProcessBasedModel | 94,782 | 21,698 | 1,128 |
| StatisticalModel | 5,310 | 496 | 19 |
| Tool | 300,072 | 42,719 | 4,444 |
| Workflow | 2,702 | 11 | 0 |

Name only, evidence only and both views nominated 209,486, 212,590 and
122,632 pairs respectively. The selected counts were 30,195, 12,497 and
37,935. The baseline route selected 56,097 pairs (5,389 prepared) and
explicit alias added 24,530 (1,840 prepared).

## Historical reconciliation

Of 512,024 historical pairs, 9,284 lost all nominations. No historical pair
gained a new nomination. There were 11,569 lost directed nominations and
13,327 lost direction/view combinations. Of 74,051 frozen queue entries,
73,397 remain selected, 626 were displaced entirely and 28 still nominated
lost eligibility. Another 1,304 retained pairs changed selection route.
The frozen inventory keeps 73,416 validated recommendations, six unresolved
invalid comparisons, 20 prior pair assessments and 609 larger assessment
overlaps. None entered the new request set.

Eight previously nominated historical pairs newly passed the baseline
screen. A shared Tool token occurring 137 times now passes the original
one-percent rarity test (cutoff 135.28 to 143.48). Their directed view sets
were unchanged. One pair appears in explicit five-member and 68-member
assessments, with three source references across collective, component and
residual records. It is deferred under the [unified queue](study2_step14_unified_review_queue_v0.1.md)
overlap rule. Any reassessment of that pair needs a separate decision.
Co-presence in a request or canonical membership alone confers no pair judgment.

## Order 55 and impact

The 80,627 selected pairs project to 66,246 distinct nonself representative
pairs, 12,834 further copies and 1,547 self projections. Of 7,230 incremental
candidates, 5,731 are distinct nonself projections, 1,399 further copies and
100 self projections. One distinct occurrence comparison shares a representative
pair with an earlier validated comparison. The original discovery and assessment
unit is the exact occurrence pair. Keeping that unit preserves its own evidence.
After deferral the prepared set has 5,730 distinct nonself projections.
Switching to representative-level assessment would change the methodology.

Impact uses all 7,230 incremental candidates, including the deferred pair.
The following counts are overlapping endpoint incidence, never predictions.

- 4,134 pairs touch 223 materialized groups. Of 726 new occurrences with
  selected comparisons, 136 have neighbors in multiple existing groups.
- 50 pairs touch four protected approvals. 1,597 touch 20 sampled identity
  groups and 1,547 touch endpoints of 54 sampled typed relations.
- 48 touch the held group and 88 touch the two excluded membership conflicts.
  401 touch endpoints of two removed relations, 375 touch three relations
  held in review and 61 touch three held through endpoint incidence.
  4,958 touch occurrences in earlier held decision scopes. Two touch
  mechanically unresolved terminal occurrences. No exclusion is propagated
  to a different pair.

## Offline review package

The unchanged compact presentation uses existing direct containers or centered
stars, recorded specificity, at most 12 comparisons, 12 entities and 12,000
UTF-8 bytes. It binds literal excerpts back to R4.1 and includes only available
historical pilot incident context. No new neighborhood evidence is inferred.
The native request builder reproduced a frozen production request exactly.
New units have an R42- prefix. The 2,185 requests preserve gpt-6.1-sol,
medium reasoning, 16,384 output tokens, store disabled, the selected production
instructions and strict pair-specific schema.

The historic complete-body bytes/4 proxy is 3,675,244 input tokens. At historical
Batch assumptions of USD 1.25/M input and 5/M output, the old 64–256 output
tokens per pair scenario yields USD 6.91–13.85. The output cap with that input
proxy yields USD 183.59. A better planning estimate is **USD 14.90** before
cache discounts. Across 14,549 historical Batch outputs, measured usage was
23,174,374 input and 22,111,606 output tokens. For each explicit pair count
per request, scale the new byte proxy by historical actual/proxy input and use
the corresponding mean output per request. This gives about 2.78M input and
2.28M output tokens. Usage, prices and capacity require confirmation before
any separately authorized execution.

## Private authorities and verification

Under the ignored var/study2_step14 directory, the authoritative manifests are

| Directory | Manifest SHA-256 |
|---|---|
| retrieval-extension/v1 | 95570eaa18e2aad7e116b2f94817f324c5a8e5e342397ff1bffb9b508c00ce5c |
| candidate-extension/v1 | 4d018e49e3ce48066927812a62a0513d16d69b8b4d4ce93f0b5748a0f8d890fa |
| review-extension/v1 | 0c2ea9d7f1662223da367fcf35a17d07ef287b910159f93c0ad02a064004c0d4 |

Candidate pairs reference one-based nomination lines. View prefixes 0 and 1
index the ordered endpoint list. The candidate queued disposition and workload
strata precede the final deferred ledger. Use only review-extension/v1 for
prepared requests. The representative, impact, prior-incidence and new-neighbor
ledgers are separate from provider inputs. The prepared ledger binds each Batch
body to its local pairs and evidence. No submission or execution journal exists.

Run from the repository root in the multigranular-kg environment.

```bash
python -B -m src.evaluation.publications_retrieval verify &&
python -B -m src.evaluation.publications_candidates verify &&
python -B -m src.evaluation.publications_review verify &&
PYTHONPATH=.:tests python -B -m unittest -b test_publications_retrieval
```

For fresh offline construction only, use build in place of verify in that order.
Existing output directories are refused. The private integration test checks
all three pinned authorities and reconciles each provider line to the exact
unassessed occurrence set after deferral.
