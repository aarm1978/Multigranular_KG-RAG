# Extended Order 50 v1 — pre-alignment only

The private build at `var/study2_step13/order50-extended/v1/` uses
`publications-extended/v2` manifest SHA-256
`fefeb915bf4d96e09f58819418c80a391987f608c08d2d481c91d9e7b3fd46d9`.
Its output manifest SHA-256 is
`0f9d080b0eadc3b0f73890a1fe234460aee4e60fbd87dcd116e7f612d70d109a`.
The snapshot SHA-256 is
`c7812bef72a7efcd8ffbd07a0bb59796e03884e794d2379dc0ea13c5a3a6dc19`.

## Construction and checks

The builder retains the pinned historical deterministic and other-family
records, removes the entire historical Publications extraction layer from
the in-memory seed and consumes the v2 reader once. The selection ledger
matches all 11,548 accepted rows across 228 distinct curated owners,
including 440 empty projections. The correction has 12 selections separate
from the parent paper's 39. Of 11,549 logical requests, one remains terminal
(paper 20). Five unresolved identity records retain their sidecar bindings.
No identity resolution occurs here.

The native projection adapter loads 193,102 node and 94,282 edge occurrences.
The original relationship consumer evaluates all publication scopes against
the combined accepted records using the pinned ontology 0.1.7 from
`922177db`. Stronger relations suppress 49,473 Paper and 22,134 discourse
mentions. The build retains 407 other-family D-26 derivations with their
original evidence and checks for stronger relations on those pairs.
All original nodes and edges match by ID and complete record. Filtering the
new native and derivation streams to their historical subsequences reproduces
both original sidecar SHA-256 values.

| Population | Nodes | Before derivation, edges | Derived edges | Total edges |
|---|---:|---:|---:|---:|
| Historical Order 50 | 215,653 | 126,233 | 211,329 | 337,562 |
| 12 recovered owners, 656 selections | +10,380 | +4,744 | +12,643 | +17,387 |
| Six historical requests | +467 | +517 | +609 | +1,126 |
| Extended Order 50 | 226,500 | 131,494 | 224,581 | 356,075 |

The two additions respectively contribute 5,754 and 154 C-P05 edges,
443 and zero C-P10 edges, 172 and one C-P12 edges, and 6,274 and 454
D-26 edges.

## Eight comparison classes before deduplication

| Class | Historical | 12 owners | Six requests | Extended |
|---|---:|---:|---:|---:|
| Tool | 7,216 | 434 | 1 | 7,651 |
| Algorithm | 1,257 | 64 | 0 | 1,321 |
| Workflow | 123 | 0 | 0 | 123 |
| AgentBasedModel | 16 | 9 | 0 | 25 |
| ConceptualModel | 132 | 6 | 0 | 138 |
| MLModel | 2,163 | 165 | 17 | 2,345 |
| ProcessBasedModel | 2,401 | 102 | 2 | 2,505 |
| StatisticalModel | 243 | 19 | 1 | 263 |
| Total | 13,551 | 799 | 21 | 14,371 |

These are raw snapshot counts. No downstream candidate eligibility,
alignment, evaluation or graph assembly is implied.

## Offline reproduction

Use the multigranular-kg Python environment at the repository root with the
private inputs and local Git history available. Run `python -B -m
src.evaluation.publications_order50 verify` to reproduce in temporary storage
and compare the manifest and all five files. Allow about 1.5 GiB of temporary
space. Use `build` only on a fresh destination. It refuses existing output.

Use `snapshot.json` with `native-provenance.jsonl`,
`derivation-provenance.jsonl`, `selections.jsonl` and `summary.json` as a unit.
The selection ledger binds each owner and request to its v2 projection,
sidecar and journal offset or outcome path. The summary records the sole
terminal disposition separately. Keep the original Order 50 and its
downstream results frozen.
