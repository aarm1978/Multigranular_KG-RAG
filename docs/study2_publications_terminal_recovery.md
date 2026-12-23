# Step 13 Publications terminal recovery amendment

The researcher authorized one additional Batch submission for each of the seven historical terminal requests in [extended Publications v1](study2_publications_extended_v1.md). The scope is the intersection of the sealed v1 terminal ledger and the frozen seven-request exception register. Both must agree exactly. The original 11,542 selections remain protected, including partially valid responses and selections with no accepted occurrences.

This local amendment to [production acceptance §§8.1–8.3](publication_production_acceptance_policy_v0.1.md) permits one additional delivery per listed request, including the two invalid envelopes. It changes only the provider field `max_output_tokens` from 32,768 to 128,000. The original GPT-6.1-sol model, medium reasoning, inputs, ontology, target menus, schemas and native semantic rules remain in force. Delivery ordinals include prior failed transport events. Each new selection links back to its original history and exception. There is no subsequent retry.

| Paper | Recorded terminal evidence |
|---|---|
| 153, 180, 238, 293 | Two incomplete responses per paper at the output limit. Papers 153 and 238 also had a prior credit rejection. |
| 314 | HTTP 429 credit rejection followed by HTTP 503 server overload. |
| 20 | Rejected relation scope. The envelope was invalid. |
| 237 | Repeated evidence identifier in a single edge's evidence array. The envelope was invalid. |

The two invalid records retain empty historical projection artifacts. Neither contributed a selected production projection. The four truncated requests have no measured unconstrained output length.

## Researcher operation

From the repository root in the multigranular-kg environment, set `M=src.evaluation.publications_terminal_recovery`. Only the repository's ignored `.env` entry `ANDRES_API_KEY` is used. Run each command from the same private workspace.

- `python -B -m "$M" prepare` verifies the parent, historical journal, prepared requests, bindings, counts and sealed Batch. The seven inputs total 138,735 previously counted tokens. A full-output scenario at the pinned Batch rates costs approximately USD 4.65, assuming all input tokens are cache writes. This is a planning scenario, not an invoice.
- `python -B -m "$M" submit` uploads and creates one Batch. Acknowledged jobs are reused. An unresolved upload or creation intent stops the command. Preserve all state for reconciliation. Do not clear the lock or intents to force another delivery.
- `python -B -m "$M" remote-status` reads the acknowledged job. `python -B -m "$M" collect` checks once, preserves terminal output and error files and validates results by exact custom ID. Repeat collection if pending. No collection command dispatches requests.
- After terminal collection, run `python -B -m "$M" build-v2` and `python -B -m "$M" verify-v2` offline. These commands require complete, reconciled evidence. Ambiguous or inconsistent evidence blocks publication.

The ignored working directory is `var/study2_step13/publications-terminal-recovery/v1/`. The prepared manifest SHA-256 is `76ac6c7ee7e49dce24bc99fb889ede8d42bcf5416133e97ffc8887c47d00c8c8`. The original requests, bindings and journal locators remain in the private bundles. Preserve all prior packages and the new receipts together.

The prospective authority at `var/study2_step13/publications-extended/v2/` retains 11,549 logical requests. With k successful new selections, it has 11,542 + k processable requests and 7 − k terminal cases. It retains v1 accounting and adds known usage and unknown-usage counts separately. The earlier timed-out submission for paper 276 remains financially unresolved. The module's `iter_selected()` returns the same row, projection and unresolved-sidecar tuple as v1. Extended Order 50 construction and alignment remain separate work.
