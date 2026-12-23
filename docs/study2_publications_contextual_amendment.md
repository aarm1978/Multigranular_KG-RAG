# R4.4.2 — retrospective contextual validation

The researcher authorized an offline amendment for the 16 rejected
[R4.4.1 responses](study2_publications_contextual_batch.md). The original
receipts, validation outcomes and 188 accepted projections remain unchanged.
First native failures were nine evidence bindings, five referent scope
violations and two gap membership failures.

The amendment clears five non-broader referents in the operational view.
It records 20 supporting and two contradictory citations to other members
of the same request as context with original roles, indices and owners.
Every recovered assessment, including abstentions, needs direct support for
each member. Unknown citations cannot become context. Five single-member
gaps and one gap with misbound evidence remain diagnostic only.

Independent row checks precede full native validation against the original
request and reversible alias resolution. Opposed identity and nonidentity
claims within the same strict group are held. A larger multi-member
distinction cannot be expanded into all pairwise negatives. In R44-W00131
the rationale explicitly distinguishes the E4/E7 collection from E8 and
preserves the E4/E7 identity claim. No incremental rows required a hold.

| Hypotheses | Original 188 | Recovered 16 | Combined |
|---|---:|---:|---:|
| Strict identity | 147 | 16 | 163 |
| Broader correspondence | 91 | 13 | 104 |
| Related nonidentical | 12 | 7 | 19 |
| Distinct | 6 | 4 | 10 |
| Abstention | 122 | 26 | 148 |
| All assessments | 378 | 66 | 444 |
| Typed relations | 3 | 2 | 5 |
| Admissible ontology gaps | 16 | 3 | 19 |

## Historical diagnostic only

Of 1,795 original units, 1,714 passed originally. Of 81 rejections, 80
would pass with 394 assessments, 26 typed hypotheses and 27 admissible
gaps. Two W01394 typed hypotheses retain E3 references separately as
context while independently citing both endpoints. In W01371 the four-member
distinction lacks E4 support. Its E3/E4 sibling and one gap survive independent
checks but cannot supply the missing citation. They are excluded from the
80 full responses. No historical amendment or identity approval was adopted.

## Offline reproduction

Run `python -B -m src.evaluation.publications_contextual_amendment verify`.
Use `build` only for an absent destination. The ignored directory
`var/study2_step14/contextual-amendment/v1/` contains the combined
`responses.jsonl`, separate `historical-diagnostic.jsonl`, summary and
integrity manifest. Each record links its original execution prefix, custom
ID, body and response hashes, bindings and operational and resolved values.
Validation establishes contract compliance only. Collective reconciliation
and adoption remain pending.
