# Publications recovery R4.11 · directed relation review

The offline overlay in `var/study2_step14/relation-extension/v1/` uses
Order 55 representatives and the accepted R4.10 membership keys. Historical
group IDs survive outside the overlay. The keys identify review scopes.
No graph IDs or edges are allocated. The original approvals, held groups,
researcher restrictions and confirmatory objects retain their original scope.

## Evidence and dispositions

The crosswalk covers 14,371 comparison occurrences. Each original cited
endpoint must resolve to one owner. The historical ledger preserves direction,
predicate, signature, witnesses and production line. All 221 ordered projections
are distinct and nonself (134 hasComponent, 80 isVersionOf, 7 isVariantOf).
Of 210 materialized relationships, 194 retain their scopes. Following
[residual reassessment](study2_step14_residual_relations.md), 12 component
and four version relationships need readings of changed scopes. Ten originally
sampled relationships are among them. No human judgment transfers. Four
removals, four review holds and three incident holds stand. Rechecking the
older component leads yielded no newly bound cases.

The claims ledger preserves 35 typed claims projecting to 24 directed keys.

- Eighteen claims support ten existing relationships. W00091 joins the
  reassessment of line 5. W00951 and W00992 match removed line 103 (C032).
  W01393 item 0 matches held line 181, W01006 item 2 touches the held group,
  and W01326 item 0 repeats an abstained question.
- Seven R4.5 and five R4.6 claims require ten distinct readings. Three
  contextual witnesses share one NWM question. HEC-RAS 6.3, the three
  WRF-Hydro releases and NWM 3.0 retain their exact local objects. Possible
  matches to other targets cannot reinstate a hold or replace existing links.
- The HEC-RAS component lead projects internally. Retain the split hold and
  existing lines 44, 95, 96 and 167. No 2D version is inferred.
- Ten of 23 R4.7 leads need readings. For admissible leads use cited witnesses
  on each bound assignment side. NWM items 0, 6 and 7 split across owners,
  2 and 5 project internally and 8 touches a hold. LSTM item 3 repeats an
  abstention. The six unresolved HydroShare, GeoServer and LSTM leads retain
  their R4.9 restrictions. Four self projections overall include the held
  HEC-RAS and unresolved WT-LSTM cases. None enters the Batch.

An earlier terminal reading with the same pair and all offered source
coordinates and quote hashes covers an incoming question. Seven eligible
leads supply additional documentary evidence beyond prior abstentions or
gaps. The prior judgments remain available. No remaining hold can be cleared
by this Batch.

## Execution

The [final relation contract](study2_step14_final_relations.md) groups 36
unordered questions into 23 requests with directional v0.1.9 options, original
quotations and case-local validation. The local estimate is 32,143 input and
13,600 output tokens, USD 0.1082 at the historical Batch assumptions, or
USD 0.4600 using all 83,968 output tokens at estimated input. The sealed
130,191 bytes fit the conservative local capacity check. No token service
is needed. Manifest SHA-256 is
`03ab0573872aacddb451bf7642af5ce08b1a77fd421f346d03222bec540835fd`.

Use the Step 14 environment from the repository root. Build only in a fresh
workspace with all private inputs using
`python -B -m src.evaluation.publications_final_relations build`.
Execution state is separate under `var/study2_step14/relation-batch-extension/v1/`.
Only researcher-terminal network commands use the ignored repository
`.env` and its ANDRES_API_KEY. An uncertain creation requires reconciliation.

```sh
python -B -m src.evaluation.publications_final_relations verify
python -B -m src.evaluation.publications_relation_batch prepare
python -B -m src.evaluation.publications_relation_batch status
python -B -m src.evaluation.publications_relation_batch submit --execute
python -B -m src.evaluation.publications_relation_batch remote --execute
# After terminal status
python -B -m src.evaluation.publications_relation_batch collect --execute
python -B -m src.evaluation.publications_relation_batch verify
```

Collection retains raw responses, native residual citation validation,
usage, invalid items and unresolved cases. Final disposition of these
predictions requires subsequent offline reconciliation.
