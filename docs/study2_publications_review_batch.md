# R4.3 — incremental semantic assessment Batch

The only permitted input is the [accepted R4.2](study2_publications_retrieval.md)
review-extension/v1 directory under var/study2_step14. There is no path
override. Preparation verified all 2,185 native identities, 14,975,213 Batch
bytes and 7,229 explicit occurrence pairs, including repeated and self
projections. The single deferred pair is absent.

| Authority | SHA-256 |
|---|---|
| R4.2 manifest | 0c2ea9d7f1662223da367fcf35a17d07ef287b910159f93c0ad02a064004c0d4 |
| Batch input | 139677a6c2bff54ebb643fb5797e49316940b18ef214d773547da02fe007e785 |
| R4.3 run manifest | f38f1f9f2f36863e53337abc4a8dac350854f2ab7c04fe2dd860e09ffe9e4a6a |

The private execution root is var/study2_step14/review-batch-extension/v1.
Keep its journal, head, staged events, inputs and downloaded files together.
Never reset the journal or upload manually. The runner retains the original
gpt-6.1-sol instructions, strict schemas, medium reasoning and 16,384 output cap.
It uses only the literal ANDRES_API_KEY in the ignored repository .env.

## Researcher terminal

Use the repository root and the multigranular-kg environment. Preparation
is idempotent. Local status verifies the authority and replays the locked
journal offline. Run commands separately with no concurrent journal writer.

```bash
python -B -m src.evaluation.publications_review_batch prepare
python -B -m src.evaluation.publications_review_batch status
python -B -m src.evaluation.publications_review_batch count --execute &&
python -B -m src.evaluation.publications_review_batch submit --execute
python -B -m src.evaluation.publications_review_batch remote --execute
```

The original Step 14 gate requires 2,185 successful provider input counts,
one per distinct request, including instructions and schema. These are
additional read-only calls. Transient failures or interruption before durable
recording can add calls. Resume count to skip saved results. The single file
must fit 180 million input tokens. Another active Batch blocks new dispatch.
The historical usage estimate is about USD 14.90 for generation, subject to
usage and pricing. The byte proxy with every request at its output limit
gives USD 183.59. Neither figure is a measured charge.

Repeat remote as needed. It reports provider counts separately from local
validation. Once terminal, run collection and offline reconciliation.

```bash
python -B -m src.evaluation.publications_review_batch collect --execute
python -B -m src.evaluation.publications_review_batch verify
```

Resume interrupted submission with submit. A pending intent requires one
matching remote object and verified bindings. Stop for reconciliation on
ambiguity, rejection or integrity errors. No unsuccessful request is retried.
Collection saves authentic output and error files before native association.
Missing results and failed or cancelled jobs stop reconciliation with nonzero
exit status and retain available evidence. Verification can account for partial
terminal results after download. Collection before settlement exits nonzero.

The reconciliation directory holds comparisons.jsonl and summary.json.
The ledger links each pair to its native request, local pair, custom ID and
journal offsets. Settlement means receipt processing finished. Inspect the
validated, invalid, incomplete, failed, missing and unresolved counts separately.
Only valid units contribute to the five recommendation categories, including
abstentions. Reported usage is priced by the historical cache-aware Batch
adapter. Unknown or conservatively estimated charges remain distinguished.
No recommendation changes a canonical object or evaluation record.
