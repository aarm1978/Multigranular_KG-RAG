# R4.7 · Component reconciliation and remaining identity readings

The offline replay verified all 16 R4.6.1 partitions against the collected authority,
including 17 admissible strict assignments, three abstentions and one relation lead.
Actual usage was 25,106 input and 9,961 output tokens. The original 108 candidate
references and 42 bounded proposal scopes have separate crosswalks. The latter include
35 nested, four exact, two affected by abstention and one split prediction.

## Provisional interpretation

Nine assignments support complete automatic extensions under Route C. Two support
new scopes (the study LSTM and routing MLP). Six strict assignments remain open.
Reusing the earlier RHESSys partition adds one further new proposal. R45-P00004
covered all eight with the same evidence and the other strict pair is nested.
Together with the previous 73 new and eight extension candidates this gives **76 new
and 17 extension proposals**. All remain subject to consistency checks. SWMM's
original sampled object retains its exact judgment. No added member inherits it.

* MCMC has explicit nine-member strict support at method-family granularity.
  R44-W00075 recognized that same family and left narrower algorithm or implementation
  identity unestablished. Preserve both assessments and limit the proposal to the family.
* THREDDS needs a joint reading across the 11-member server assignment and the
  four-member historical extension. X-c8bd950d42572439 contains all 15 occurrences
  (14 representatives). The metadata-only abstention stays outside this question.
* R45-P00041 and R45-P00042 already considered the study and corrigendum together
  and returned separate four- and two-member LSTM assignments. R45-P00045 distinguished
  a training condition within the corrigendum. Keep the latter opposed with competing
  targets. No repeated joint request or inferred six-member identity.
* The notebook assignment retains the R44-W00131 opposition even where projection
  collapses the distinction. Review HS 2 versus HS 8. SAC-SMA and competing
  memberships remain unresolved.

## Researcher boundaries

The HEC-RAS prediction divides 19 historical occurrences between 16 general and
three 2D assignments, placing two additions in the latter. E1 is a HECRAS table
row with 2D solver characteristics. Determine whether this identifies a distinct
component or describes a system capability. Check the two existing isVersionOf
links (95, 96), two hasComponent links (44, 167), P01751 opposition and R45-P00060
before interpreting the new mode-to-system lead. The HydroShare Python Client
prediction joins six old and two additional occurrences while abstaining on E5 and
E8. Both historical excerpts describe library operations without identifying hsclient
versus hs_restclient. Preserve both historical groups intact.

## Workload

| Separately selectable Batch | Requests | Occurrences | Estimated input | Estimated output | Batch USD |
|---|---:|---:|---:|---:|---:|
| oversized | 8 | 1,011 | 154,957 | 80,087 | 0.59413 |
| additional | 60 | 793 | 125,134 | 62,842 | 0.47063 |

All eight deferred bodies match their R4.6.1 hashes. The second-pass text table
retains individual evidence aliases and exact locks including C032. NWM reaches
the 128,000 output cap. Technical fit cannot guarantee completion. The additional
Batch uses 50 first-pass and ten second-pass partitions. Local estimates use the
historical first-pass calibration at $1.25/$5 per million input/output tokens.

The 184-lead ledger records 54 with at least one full target in oversized questions
(48 single and six competing), 97 in additional questions, three awaiting oversized
outcomes (NWM, GitHub and PyTorch), 28 other boundaries and two diagnostic Route B
passes awaiting review (Flood Map Service Center and automatic differentiation).
All 30 competing cases remain open. A reading covering one target cannot resolve
competition by itself. HydroServer STA, Adam, kriging and Jupyter remain held.

Additional readings group direct positive witnesses by one automatic target,
retaining complete original and provisionally supported scopes. They also include
four single-target partial proposals (R, EASYMORE, TimeGAN and k-means).
Connectivity defines the question only. R44-W00078 previously established broader
RNN correspondence and left strict membership open. No equivalent complete
partition is requested again. Related unresolved alternatives remain in the audit.

## Private authorities and operation

Under `var/study2_step14/partition-extension/v1/`, inspect `review.md`,
`review.jsonl`, `joint.jsonl`, `assignments.jsonl`, `leads.jsonl` and
`extension-audit.jsonl`. The preparation manifest SHA-256 is
`89c21478260cc78d487f0f5a9c49bcc1a456d3cc24aced10931da0aae74a2580`.
Separate receipts live under `var/study2_step14/partition-batch-extension/v1/`.

From the project root, select either lane. Run sequentially because the inherited
transport stops on active Batches. Preserve the intent directory and reconcile any
ambiguous dispatch before proceeding. Only ANDRES_API_KEY in the ignored repository
.env is used. Capacity checks are local with a 180M limit.

```bash
python -B -m src.evaluation.publications_partitions verify
runner=src.evaluation.publications_partition_batch
lane=oversized  # or additional
python -B -m "$runner" "$lane" prepare && python -B -m "$runner" "$lane" status
python -B -m "$runner" "$lane" submit --execute
python -B -m "$runner" "$lane" remote --execute
# Once terminal
python -B -m "$runner" "$lane" collect --execute && python -B -m "$runner" "$lane" verify
```

Check provider outcomes, partition status, item validity, supersession diagnostics
and relation leads separately. Verification grants no identity or typed approval.
