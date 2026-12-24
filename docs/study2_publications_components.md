# R4.6.1 · Bounded component and historical extension readings

The R4.6 parent retains 73 new candidates and eight automatic extensions provisionally.
SAC-SMA and competing memberships remain unresolved. Original evaluation membership,
approval scope and historical production mappings stay frozen.

Under `var/study2_step14/components-extension/v1/`, `cases.jsonl` indexes complete
occurrence scopes, proposal sources, locks, historical mappings, pair references and
prior readings. `provenance.jsonl` binds occurrence evidence to Order 55 representatives.
No joint membership is inferred from overlap. The native Step 14 component contract
asks for a complete partition with independently cited assignments.

Of six bounded components, RHESSys (R46-006) remains in `prior-partition-hold.json`.
R45-P00004 already returned an exact strict partition of all eight with identical
aliases and evidence. R45-P00058 covers a compatible subset of two. Resolving the
nested competition remains a reconciliation decision. Three other components occurred
inside larger windows and now pose separate partition questions. All eleven bounded
extensions proceed. MCMC's R44-W00075 covered the same nine but established broader
correspondence only. The new question tests strict partitioning across the original
and proposed memberships.

| Population | Requests | Occurrences | Estimated input | Estimated output | Batch USD |
|---|---:|---:|---:|---:|---:|
| Bounded execution | 16 | 143 | 26,179 | 11,336 | 0.08940 |
| Component feasibility only | 4 | 691 | 123,626 | 54,738 | 0.42822 |
| Extension feasibility only | 4 | 320 | 31,331 | 25,349 | 0.16591 |

Planning estimates use historical first-pass usage per serialized byte and output
per occurrence at $1.25/$5 per million input/output tokens. Second-pass estimates
are less certain. All eight oversized cases pass the historical text-table, schema,
context and output checks locally. NWM (370, protected C032), HydroShare (100),
GeoServer (37) and LSTM (184) remain separate from PyTorch (59), GitHub (61),
Python (79) and Google Earth Engine (121). NWM reaches the 128,000 output cap.
Technical fit cannot guarantee completion. None enters this Batch.

## Remaining leads

`lead-review.jsonl` records each representative's comparison keys, assessments,
target scope, opposition, projected support and planned coverage. Among 154 pair-only
and 30 competing leads, 83 and 17 respectively appear in prior assessments, including
63 and 10 assessed jointly with some target members. Zero have prior strict evidence
covering the full extension. Four appear in bounded requests without full target
coverage.

* 48 pair-only leads depend on oversized readings. Another 100 need whole-scope
  review. Check HydroServer STA, Adam, kriging and Jupyter for opposition, typed or
  protected boundaries. Review the diagnostic Route B passes for Flood Map Service
  Center and automatic differentiation separately before considering any addition.
* All 30 competing leads need target resolution, including six with at least one
  complete target in a deferred reading. No partial witness resolves competition.

## Researcher execution

Use the project Python environment at the repository root. The immutable input SHA-256
is `d3401ddbed6c90e830c7309bf66c354309e2bcfbad625032fac8e9a215ec22c1`.
The separate `var/study2_step14/components-batch-extension/v1/` authority uses
gpt-6.1-sol, medium reasoning, 16,384 output tokens and local 180M capacity checks.
The client reads only ANDRES_API_KEY from the ignored repository .env. No provider
token counting is needed.

```bash
python -B -m src.evaluation.publications_components verify
runner=src.evaluation.publications_component_batch
python -B -m "$runner" prepare && python -B -m "$runner" status
python -B -m "$runner" submit --execute
python -B -m "$runner" remote --execute
# Once terminal
python -B -m "$runner" collect --execute
python -B -m "$runner" verify
```

Retain the execution directory. Stop for reconciliation on an ambiguous intent.
Offline verification reproduces native partition, assignment and optional lead
diagnostics from saved receipts. Inspect each separately from provider completion.
No automatic retries, identity approvals or typed closure follow collection.
