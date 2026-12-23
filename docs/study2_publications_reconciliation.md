# R4.4 — incremental semantic reconciliation

This offline extension starts from [R4.3.1](study2_publications_review_amendment.md).
The researcher authorized the six previously diagnostic distinctions for this
extension only. They fill the six historical invalid slots exactly once. They
do not conflict with any original identity membership, projected membership or
protected approval. Four connect different groups, one has a single grouped
endpoint and one has neither endpoint grouped. None triggered a literal relation
lead. The original decisions, researcher's approvals and evaluation frames stand.

## Reconciled population

The 7,235 incoming assessments comprise 4,940 same-entity, 403 different-entity,
238 shared-target, 203 conceptual and 1,451 abstention recommendations. Retaining
the historical queue independently of retrieval displacement gives 81,280
pair records including 80,651 assessed and 629 historical deferrals. The separate
R4.2 deferred comparison stays outside the workload. Identifier and geographic
lanes were left alone.

The builder checks that direct keys plus exact pair fallback reproduce historical
comparison memberships before simulating the extended A/B safeguards. Oversized
blocks stay unexpanded. The simulation uses original occurrence evidence. Order
55 representatives and frozen targets support impact checks only. Multiple
witnesses and common targets never establish additional comparisons.

| A/B candidate scope | Before overlap check | Disjoint |
|---|---:|---:|
| Outside frozen groups | 386 | 16 |
| Possible extension | 916 | 1 |
| One source-local representative | 21 | 10 |
| Total | 1,323 | 27 |

The 4,850 scopes containing incoming comparisons include 4,464 held after
overlap checks and 359 provisional nonidentity scopes. The 1,296 overlap holds
are included in the 4,464. The 27 disjoint scopes remain provisional. Ten
collapse on projection. No identity was adopted.

Direct-key changes leave 99 historical simulation memberships outside the new
scope inventory, including two exact approval scopes. Nine previously disjoint
old scopes now overlap and three additional old-only scopes are held. The
crosswalk preserves their history. No approval extends to a larger membership.

## Review boundaries

The 948 flagged comparisons in review-flags.jsonl have overlapping reasons.
They identify issues for reconciliation. No new human review sample was drawn.

- Positive comparisons connect 283 ungrouped representatives to possible
  targets. Sixty have competing targets (815 comparisons). Keep alternatives
  separate pending complete evidence.
- Six comparisons show opposing recommendations across two Tool target pairs.
  Two positive comparisons also encounter materialized hasComponent links.
  Preserve direction and composition until explicitly resolved. Three positive
  assessments cite conflict evidence.
- Fifty comparisons touch four protected approvals, including 41 positive
  comparisons. Forty-eight touch the held group and 88 touch the two excluded
  membership conflicts. Keep their original restrictions.
- Incidence includes 226 materialized groups, 101 materialized typed relations,
  20 sampled identity groups and 54 sampled typed relations through shared
  endpoints. Existing human judgments cover only original objects.

## Next contextual workload

The builder reproduced all 1,795 historical request bodies and alias/source
bindings with ontology 0.1.8 from commit eb1bc51f427f0f52be97986d5ecee097ed47961b.
The same contract uses gpt-6.1-sol, medium reasoning and 16,384 output tokens.
It includes literal source evidence and signature-constrained optional predicates.
The operational checkout ontology remains unchanged.

The incremental scheduling choice retains historical component neighborhoods
containing an explicit affected comparison and omits old-only neighborhoods.
All additional overlap endpoints are covered. Thirty-one historical endpoints
lie outside retained component units. They remain traceable in components.jsonl.
Across 49 affected components, 111 requests cover overlap neighborhoods and
93 more pack remaining typed leads. The 443 typed leads include all 238 shared
targets, 203 conceptual comparisons and two affirmative literal leads among
distinctions. Every lead is assigned once. Of 3,354 held identity leads, 341
are co-located and 3,013 remain deferred under the original routing rule.
Units can address an overlap scope without any separate typed or held lead.

Across both routes 504 of 1,296 overlapping scopes fit wholly inside at least
one unit. The remaining 792 cannot receive a complete-scope conclusion from
partial witnesses. Contextual validation, route C, collective reconciliation,
component adjudication and typed closure depend on future results.

The 204 requests cover 705 occurrences. For each unit size, the estimator
scales serialized body bytes by measured input tokens per byte and uses mean
output tokens from the original 1,792 Batch responses. The estimated 388,278
input and 165,834 output tokens cost about USD 1.31 at historical Batch planning
rates of USD 1.25 and USD 5 per million respectively. This excludes later stages
and retries. No provider counting, submission or adjudication occurred.

## Private package

The ignored directory is var/study2_step14/reconciliation-extension/v1.
The pair-routing and review-bindings ledgers link to the amended assessments,
their source occurrences and representatives. Proposals, competing extensions,
prior scope crosswalks, typed incidence and review flags remain separate from
requests.jsonl. Units, alias bindings, source-artifact bindings and occurrence
provenance support later collection. No execution authorization is implied.

- Manifest SHA-256 `b6cd03f0f7889679726e53623e6d3820677f7a25dbc25416f9d4b0451cd638c5`
- Requests SHA-256 `b62390f3ba26e23460be762ade5f13a12098613bf72076b0b4347aaca297f83e`

Run `python -B -m src.evaluation.publications_reconciliation verify` offline.
The build operation requires a fresh destination.
