# Extended Step 13 Publications production v1

The extension covers all 228 curated artifacts, including the corrigendum as an independent primary artifact. It preserves the 216-publication production at `study2-experimental-closure-v1.0.0` and adds 12 owners. All seven terminal exceptions belong to the frozen population. Complete coverage here means that every routed pass has a processable response. Partial validity can still produce accepted occurrences.

| Counting unit | Frozen | Recovery | Extended |
|---|---:|---:|---:|
| Publications | 216 | 12 | 228 |
| Complete / partial publications | 209 / 7 | 12 / 0 | 221 / 7 |
| All source units | 5,907 | 358 | 6,265 |
| Eligible for classification | 4,497 | 267 | 4,764 |
| Classifier abstentions / unresolved | 563 / 1 | 28 / 1 | 591 / 2 |
| Routed units | 3,933 | 238 | 4,171 |
| Complete / partial / uncovered routed units | 3,926 / 6 / 1 | 238 / 0 / 0 | 4,164 / 6 / 1 |
| Unique requests and passes | 10,893 | 656 | 11,549 |
| Processable | 10,886 | 656 | 11,542 |
| Valid / partially valid | 10,257 / 629 | 626 / 30 | 10,883 / 659 |
| Accepted node occurrences | 182,255 | 10,380 | 192,635 |
| Accepted edge occurrences | 89,021 | 4,744 | 93,765 |
| Unresolved identity sidecar records | 5 | 0 | 5 |

These counts precede relationship derivation, suppression, exact deduplication and alignment. They do not measure semantic correctness. The original human evaluations and published checkpoint denominators retain their original scope.

## Recovery lineage and cost

The recovery classifier used GPT-6.1-sol in place of GPT-5.6-sol for 72 synchronous requests. Publication extraction retained GPT-6.1-sol. One of 656 initial Batch responses reached the 32,768-token output limit. The researcher authorized a 128,000-token synchronous submission under a local exception to [§8.2](publication_production_acceptance_policy_v0.1.md). It timed out locally. Remote execution and billing remain unknown. The researcher subsequently authorized one exceptional third submission through Batch with the identical enlarged body. The local selection records this additional exception to the two-attempt limit. It selects only submission three, with 35 valid evidence spans, 122 accepted node occurrences and 118 accepted edge occurrences. No general policy change or further dispatch is authorized.

The 658 extraction submissions represent 656 logical requests. Known usage-priced amounts are USD 31.021958 for the first Batch submissions, including truncation, and USD 0.206593 for the exceptional Batch submission. The known recovery extraction subtotal is USD 31.228551. Classification adds USD 1.114182. The historical extraction record retains USD 531.80398075 and its original usage qualifications. Combined known extraction cost is USD 563.03253175. These are usage estimates. The synchronous timeout has no assigned charge and the invoice total is unknown.

## Offline authority and consumption

From the repository root in the multigranular-kg environment, use `python -B -m src.evaluation.publications_extended verify`. Use `build` for a new local copy with all pinned private inputs available. Existing files must match exactly. Neither operation contacts a provider.

The ignored package is `var/study2_step13/publications-extended/v1/`. Its manifest SHA-256 is `67f9a3e171d2997b2752ee4395dbe9bdbfaa1e21df167621b81a9d0280647b6b`. Preserve the original journal, frozen verification, private preparation authorities, recovery request and response directories and all three submission histories alongside this package.

- `units.jsonl` covers all source units. `coverage.json` reconciles requests, dispositions and exceptions by owner, routed unit and pass.
- `requests.jsonl` indexes the original journal offsets and recovery outcome paths by unique request. `third-outcome.json` contains the exceptional native selection, projection and unresolved sidecar. `summary.json` separates populations and accounting.
- After verification, `src.evaluation.publications_extended.iter_selected()` yields the request row, accepted projection and separate unresolved identity sidecar for each processable request. Only the accepted projection supplies admitted occurrences. Terminal exceptions remain indexed.

Extended Order 50 requires a separate consumer for the combined selection and owner mapping. The [historical assembly](../src/evaluation/build_step13_pre_alignment.py) and [relationship consumer](../src/evaluation/materialize_step13_relationships.py) bind the original journal, counts and v3 inputs. A new derivative must combine the extended selection with unchanged deterministic and other-family inputs, then apply the existing C-P05, C-P10, C-P12 and D-26 rules, stronger-relation suppression and provenance checks. The original v3/v4 artifacts and Order 50 remain unchanged.
