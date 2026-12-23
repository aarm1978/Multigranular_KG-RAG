# R4.1 — incremental alignment preparation

This is an offline extension of [Order 55](study2_publications_order55_extended.md).
Discovery still uses pre-deduplication Order 50 occurrences. Each projection
also points to the exact Order 55 representative. Neither this crosswalk nor
text reuse implies semantic equivalence.

## Historical compatibility

The pinned Order 50 v2 and Order 55 v1 inputs preserved all 12,101 historical
representatives in the eight comparison classes, including their snapshot
content and source memberships. None of R3's 19 changed memberships falls
in the prepared population. Full original occurrence records, the historical
eligibility decisions, literal windows and both text hashes reproduced for
all 37,225 prepared records using the original 0.1.7 ontology authorities.

The read-only checks bound the 29 exact approvals to their original decision
records, audit hashes and memberships. Their historical Order 55 projections
already included two changes from exact extraction deduplication. Neither
projection changed again. The original automatic frame of 1,629 groups and
the 221 directed typed relations retained their source and endpoint bindings.
The two original competing memberships remain excluded.

All 135 identity and 105 relation assignments matched their exact frame
records, reviewer packages, extraction aliases, representatives and evidence.
Original weights, returns, initial and revised results remain hash-pinned.
The evaluation applies to its original populations only.

The existing production derivative verified with 1,657 groups including all
29 protected approvals, 8,023 source mappings, one held group of 39 members,
210 materialized typed relations, four removals, four review holds and three
incident holds. The original 19 refinement findings resolve to 14 distinct
preferred labels. Five label holds remain separate. No recorded decision
required a changed binding. Future nominations may change neighborhoods or
introduce competing memberships. No historical judgment is extended here.

## Discovery and preparation

| Class | Historical occurrences | Eligible additions from 12 owners | Eligible additions from six requests | Held additions |
|---|---:|---:|---:|---:|
| Tool | 7,216 | 434 | 1 | 0 |
| Algorithm | 1,257 | 64 | 0 | 0 |
| Workflow | 123 | 0 | 0 | 0 |
| AgentBasedModel | 16 | 9 | 0 | 0 |
| ConceptualModel | 132 | 6 | 0 | 0 |
| MLModel | 2,163 | 165 | 17 | 0 |
| ProcessBasedModel | 2,401 | 102 | 2 | 0 |
| StatisticalModel | 243 | 19 | 1 | 0 |
| Total | 13,551 | 799 | 21 | 0 |

Of 14,371 comparison occurrences, 14,348 are eligible. All 23 holds are
historical Tools missing labels. The 820 additions map to 720 additional
representatives (699 and 21 respectively). Of 12,821 representatives, 12,798
have eligible occurrences.

The separate identifier inventory grew from 14,470 to 14,807, adding 315
Organizations and 22 Repositories. The geographic inventory grew from
9,204 to 9,753, adding 200 NamedPlaces, 107 Watersheds, 107 Gauges, 98
RiverReaches and 37 WaterBodies. None of these additions carries an
identifier declaration or declared existing-node link. Neither inventory
enters the embedding workload. Across all lanes the package has 38,931 records.

## Embedding delta

The [two-view policy](study2_step14_two_view_retrieval_v0.1.md) remains in
effect with a personal credential override. All 280 archived receipts,
17,879 indexed response vectors and their stored normalized matrix rows
verified. The historical cache has 6,013 name and 11,866 evidence inputs.

| View | Added postings | Distinct texts | Reused texts | Reused postings | Missing texts |
|---|---:|---:|---:|---:|---:|
| Name/class | 820 | 434 | 128 | 403 | 306 |
| Evidence | 820 | 714 | 0 | 0 | 714 |

Exact UTF-8 hashes across both views yield 1,020 missing inputs and 18,899
total unique texts. The original batch bounds yield 16 synchronous requests
for text-embedding-3-large, 3,072 dimensions. The 238,275 UTF-8 bytes are a
conservative token ceiling. Scaling by the archived 907,147 prompt tokens
per 3,854,102 bytes gives about 56,083 tokens. At an assumed USD 0.13 per
million input tokens the estimate is USD 0.00729, with a byte-based ceiling
of USD 0.0310 at that rate. This rate is a budgeting assumption. Usage and
billing for the extension remain unknown until researcher execution.

## Private package and commands

The ignored directory `var/study2_step14/alignment-extension/v1/` contains
`occurrences.jsonl`, `projections.jsonl`, `historical-vector-index.jsonl`,
`inputs.jsonl` (missing texts only), `summary.json` and the sealed manifest.
The preparation manifest SHA-256 is
`4c87c3d3d3db56003a2060163d9b973cccfd9ad11b4eefdce22ba6eed41de7a4`.
The missing inputs SHA-256 is
`b69d96a9a1786875bd992d1aea0dbab3c8ce0c73ecf57d8a847022051991bcf2`.

From the repository root in the multigranular-kg environment, verify
offline with the original private authorities and Git history present.

```bash
python -B -m src.evaluation.publications_embeddings verify
python -B -m src.evaluation.publications_embeddings status
python -B -m unittest -b tests.test_publications_embeddings tests.test_publications_order55
```

Only the researcher runs the following sequence when ready to submit.

```bash
python -B -m src.evaluation.publications_embeddings embed --execute &&
python -B -m src.evaluation.publications_embeddings verify-embeddings
```

The command requires exactly one literal ANDRES_API_KEY in the ignored
repository .env. It uses the original durable intents, an exclusive lock,
600-second timeout and zero SDK retries. Optionally limit new requests
with `--max-new-batches 1` on the embed command. Repeating the command
verifies and skips completed requests. Stop for reconciliation on an
uncertain intent or invalid receipt. Preserve the entire directory.
The prepare command is only for a fresh workspace without an execution
history. No command here retrieves neighbors or builds a decision queue.
