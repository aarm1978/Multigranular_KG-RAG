# R4.5.1 — collective adjudication Batch

Run from the repository root in the Study 2 environment. The ignored
execution directory is `var/study2_step14/collective-batch-extension/v1/`.
Each operation checks the [R4.5 authority](study2_publications_collective.md),
sealed bytes, occurrence aliases, quotation and source bindings. Only
commands with `--execute` contact the provider, using ANDRES_API_KEY from
the ignored repository .env exclusively.

## Prepare, check local status and submit once

```bash
python -B -m src.evaluation.publications_collective_batch prepare &&
python -B -m src.evaluation.publications_collective_batch status &&
python -B -m src.evaluation.publications_collective_batch submit --execute
```

The single file retains all 146 custom IDs and 1,037,373 original bytes.
Local capacity verification reserves one token per byte against 180M.
The R4.5 usage estimate is 209,082 input and 104,884 output tokens
(about USD 0.79). There are no provider token-counting requests.
Submission stops if another Batch is active. Keep the lock and all intents
and receipts. A confirmed upload can resume through submit. An ambiguous
upload or creation requires reconciliation before proceeding.

## Monitor, collect and verify

Repeat the remote check until terminal. Offline `status` shows the last
recorded state.

```bash
python -B -m src.evaluation.publications_collective_batch remote --execute
```

```bash
python -B -m src.evaluation.publications_collective_batch collect --execute
python -B -m src.evaluation.publications_collective_batch verify
```

Collection resumes interrupted downloads. Original output and error files
remain under the input digest. The results directory contains the native
v3 execution records, unit summaries, v4 item ledger, usage summary and
integrity manifest. Offline verification replays the sealed files. Pending or
missing rows produce a nonzero exit. A verified ledger can include provider
errors, invalid responses, abstentions and items requiring review.

Read provider counts, whole-response validation and individual admissibility
separately. Completed, decodable responses undergo item replay even when
whole-response validation fails. Mechanical flags use this dispatch's
windows and historical protected memberships. Cross-run reconciliation and
identity decisions remain pending. No unsuccessful assessment is resubmitted.
