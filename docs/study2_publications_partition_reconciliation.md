# R4.8 · Offline partition reconciliation

The two native R4.7 replays verified 68 completed responses and their input, evidence
and receipt bindings. The 62 complete, three partial and three held partitions contain
161 assignments covering 1,804 occurrences. Original responses and decisions are
unchanged. The historical identity-closure consumer supplies item corrections and
optional lead resolution. No new validation exception was applied.

| Assignment disposition | Count |
|---|---:|
| Exact historical strict membership | 23 |
| Compatible strict extension | 59 |
| Compatible new scope | 3 |
| Admissible strict assignment requiring boundary review | 22 |
| Held strict assignment | 3 |
| Admissible distinct | 16 |
| Unresolved distinct | 4 |
| Abstention | 31 |

The three partial partitions contribute 20 unchanged, two extension and two new
compatible strict assignments as well as 20 strict boundary cases. All 100 affected
historical targets have exact old-member lineage. Besides 23 unchanged scopes and
59 possible extensions, 18 require review. The original sampled objects (one
unchanged, five extension targets and three review targets) remain frozen. C032
retains its exact two members. No approval or judgment extends to any new member.

SWMM, CNN and THREDDS have independently supported larger scopes replacing three
earlier **provisional** extensions. The three new scopes cover NWM v2 retrospective
output, the UCRB SWE experiment and general GeoServer software. The disjoint
inventory now has **79 new and 73 extension proposals**. No historical supersession
or canonical change has been executed.

## Decisions and evidence

* Across assignments, 445 projected opposition scopes are already internal to a
  materialized owner. Preserve those records. The 39 additional scopes would
  internalize opposition across existing boundaries. Retain incoming opposition,
  held owners, projected overlaps, incomplete old membership and typed collapses
  for review. A pair-only target can be separately accounted for when the same
  partition explicitly places its complete membership in another strict assignment.
* General NWM (246) includes 221 of 234 historical general members, two complete
  groups of eight and two, three from the held group and 12 other occurrences.
  There are 287 inherited and 31 cross-boundary opposition scopes. Its 30 incident
  typed records include held and removed links. Do not merge. The 39-member Q001/T15
  hold spans nine predictions. The multi-version E125 abstains, separating it from
  release-specific readings without clearing the group or its three held links.
* NWM v1.2 would add E158 to ten members. Five historical material exceptions
  distinguish its general-model evidence from release-specific evidence. The same
  occurrence also describes a v1.2 geometry scenario. Review both. E270 has only
  a travel-time caption with prior P02445 opposition. A separate proposed transfer
  experiment would collapse the materialized isVersionOf at line 51.
* GeoServer separates general product (5), integrated service (24 occurrences,
  20 representatives), distribution approach (7) and dataset (1). The service
  includes all three old occurrences. R44-W00155 grouped two approach references
  against the dataset in a related-nonidentical assessment. The mechanical pair
  expansion also flags those two against each other. Keep the approach in review.
* Three distinct singletons lack a required qualification citation (NWM E330,
  LSTM E123 and E177). HydroShare E60 contrasts software with an operational
  deployment via E59 and E60 from the same sentence. Its contradictory citations
  leave singleton validation unresolved. Preserve all authored roles.
* CFE (14) has conflicting acronym expansions. AutoRoute (14) has conflicting
  descriptions of stage–discharge calculations. Random Forest (20) has a neural
  network classification inconsistent with tree-ensemble evidence. The authors
  favor a common referent. The descriptive conflicts alone do not demonstrate
  different identities. All three retain the contradictory-identity hold.
* Frame et al. remains a researcher question at study-specific comparator
  granularity. The four study occurrences, two corrigendum occurrences and E177
  have 11 internal comparisons (eight positive, three abstentions) and no strict
  seven-member assessment. R45-P00041 and R45-P00042 separated the two earlier
  scopes. R45-P00045 distinguished a training condition. E179 and E181 stay at
  general architecture granularity. The larger architecture partition remains open.
* The historical resolver recovers 14 of 20 unresolved leads using explicit aliases,
  admissible assignments and citations to both sides. Three native leads remain.
  LSTM lead 4 also cites E124Q1 outside the resolved endpoints. Keep its original
  role. Six remain unbound (three GeoServer descriptions, two unresolved distinct
  endpoints and one same-assignment proposal). No predicate or edge is inferred.

## Remaining work

Of 154 pair-only leads, 145 received whole-target readings. Four boundary cases
and two diagnostic Route B passes remain for researcher review. The last three
depend on updated PyTorch, GitHub and NWM scopes. Among 30 competing leads, six
received at least one complete target reading. Partial coverage does not settle
competing targets. Preserve SAC-SMA, the earlier HEC-RAS and client questions,
and unresolved competing memberships.

Three deferred questions currently warrant fresh whole-scope readings if pursuing
all uncontested extensions. PyTorch (61), GitHub (62) and a separate partial LSTM
proposal (11) total 134 occurrence presentations. NWM needs a boundary decision
first. No repeat of the completed partitions is indicated. No requests were built.

Private authority under `var/study2_step14/partition-reconciliation/v1/`.
Start with `review.md`, `frame.json`, `validation-review.jsonl`, `history.jsonl`,
`quality.jsonl` and `remaining.jsonl`. Full assignments, alternatives, typed
impact, optional leads and prior-to-provisional mappings accompany the inventory.
Manifest SHA-256 is `df861c808262f0071d2d3e6c057edd068bc3aa6a8d2c02570d77962dbc0aade0`.

```bash
python -B -m src.evaluation.publications_partition_reconciliation verify
```
