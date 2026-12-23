# R4.4.1 — contextual Batch execution

From the repository root in the Study 2 environment, run the offline checks
and then submit once. Only the three commands with `--execute` use the
provider. They require ANDRES_API_KEY in the ignored repository .env.

```bash
python -B -m src.evaluation.publications_contextual_batch prepare &&
python -B -m src.evaluation.publications_contextual_batch status &&
python -B -m src.evaluation.publications_contextual_batch submit --execute
```

Repeat the remote check until terminal, then collect and verify.

```bash
python -B -m src.evaluation.publications_contextual_batch remote --execute
python -B -m src.evaluation.publications_contextual_batch collect --execute
python -B -m src.evaluation.publications_contextual_batch verify
```

The [R4.4 package](study2_publications_reconciliation.md) and reconstructed
v0.1.8 bindings are checked on every operation. The single 1,962,053-byte
file matches the accepted requests SHA-256 exactly. All 204 custom IDs stay
separate across 201 distinct bodies and 705 occurrences. The local forecast
is 388,278 input and 165,834 output tokens (about USD 1.31). The capacity
guard reserves one token per serialized byte against 180M and stops if
another Batch is active. No provider token counts are requested.

The ignored execution root is `var/study2_step14/contextual-batch-extension/v1/`.
Keep the lock, intents and acknowledgments intact. An acknowledged upload
can resume with submit. An ambiguous POST requires independent reconciliation
before proceeding. Do not delete state or start a replacement run.
Offline status shows the last locally recorded state. Collection can resume
interrupted downloads. It preserves raw output and error files under the input
digest, with native reports and resolved hypotheses under `results/execution/`.
Verification replays validation and checks the results manifest. Inspect
`results/outcomes.jsonl` and `results/summary.json` for failures and usage.
Pending or missing rows cause a nonzero collection or verification exit.
A successful integrity check can include recorded provider or validation
failures. No assessment is retried or adopted by this workflow.
