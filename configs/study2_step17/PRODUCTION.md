# Study 2 Step 17 production checkpoint

Run from the repository root with `graphrag-baseline` activated. Use the reviewed source and the same installed packages throughout. The pinned transition from acdb083 is described below. Keep the repository-root `.env` private. The repository key loader uses `OPENAI_API_KEY` from the process or that file. The live commands send source text and descriptions to OpenAI and explicitly permit Standard service.

## Start once

```sh
python -B -m src.evaluation.step17_production --live --allow-standard-fallback
```

Leave all three pilot roots intact. Do not run preparation again. The runner checks pilot bindings, completion receipts, ordered histories and the v1 population hashes. It verifies 5,977 occurrences, 5,965 distinct native IDs, 1,065 documents and 563 parents, including every ordered document link. The unit key is its frozen position. Repeated native IDs retain all original associations.

The original three v2 and 77 v3 validated initial and gleaning responses have their own source references, dispatch records and exact bodies. Reuse requires the same occurrence, configuration and payload with only the recorded physical tier substitution. Any mismatch stops execution. The production traversal pools all occurrences afresh, applies native orphan filtering, generates new description summaries and stops at `finalize_graph`. No pilot summary or aggregated graph enters production.

By default four workers use GraphRAG 3.3.0, native Standard prompts and parsing, one glean, gpt-6.1-sol and medium reasoning. A verified Flex HTTP 429 with a request ID, type `resource_unavailable` and code `flex_unavailable` permits one immediate default-tier attempt. The shared Retry-After applies only to Flex. Other requests use Standard until a single successful Flex probe restores the preferred tier. The pilot's tier, truncation and extraction checks remain active. Automatic SDK and LiteLLM retries stay disabled.

## Resume

After interruption, inspect the terminal status and most recent available session report. Keep the entire production directory on durable local storage. Use the same command with explicit resume.

```sh
python -B -m src.evaluation.step17_production --live --allow-standard-fallback --resume
```

The runner takes an exclusive process lock and rechecks configuration, dependencies, source hashes, inputs and the event chain before dispatch. A changed binding, corrupt evidence or completed checkpoint blocks execution. Resume restores validated units, replays completed calls of partial units and retries unfinished operations after confirmed HTTP failures. A recorded Flex capacity rejection awaiting fallback resumes at Standard. Incomplete local aggregation and graph files are rebuilt in a fresh attempt. Completed summaries replay by entity or relationship row in deterministic merge order and by sequential call number within that row. Each prompt must match, including any partial summary reused by the next call. Native finalization can assign new UUIDs if interrupted before sealing. A sealed attempt awaiting publication only finishes publication.

A dispatch without a complete receipt, a transport timeout, an unidentified reply, HTTP 408 or 504, or an invalid success can leave billing uncertain. Ordinary resume stops before sending any requests when such work is unresolved. Only if willing to risk duplicate billing for the unresolved calls, run

```sh
python -B -m src.evaluation.step17_production --live --allow-standard-fallback --resume --retry-ambiguous
```

This permits replacement of only the unresolved ambiguous calls identified at startup, alongside normal continuation. It never invalidates a completed response. A new interruption can require a new decision. Previously dispatched concurrent requests may complete after another worker fails. A power loss between dispatch and durable receipt cannot establish what happened at the provider. Never delete a marker or edit the ledger to force a restart.

## Changing production concurrency

The production-only `--concurrency` option accepts 4 (default), 8, 12 or 16. It controls the extraction semaphore and both pooled summary worker pools. These phases are sequential. An occurrence still performs initial extraction followed by one glean. A summary row still completes its partial requests in order. The pilot remains at four workers. Smoke behavior is unchanged.

After independent review, use the following procedure if production is still incomplete.

1. Disable automatic restarts in the external supervisor. Prefer its drain mechanism if available. Otherwise wait for a natural stop or use one graceful interrupt and allow shutdown to finish. A graceful interrupt can still leave dispatched calls unresolved. Confirm the worker has exited and released `run.lock`. Never force a second writer.
2. With the worker stopped, preserve an independent backup of the complete production directory including any SQLite journal files. Keep all three pilot roots, credentials, environment and working directory unchanged. If the checkpoint has already been published, stop here.
3. Integrate the reviewed changes into the original checkout, including the pinned JSON file. Do not point a new worktree at the live database. The runner resolves its private paths relative to the checkout. Use the same activated Python environment.
4. Start a single normal resume, either manually or via the supervisor.

```sh
python -B -m src.evaluation.step17_production --live --allow-standard-fallback --resume --concurrency 16
```

5. Pass `--concurrency 16` on every supervisor launch and restart. If the supervisor pins a Git revision, validates an argument list or assumes a four-request ceiling, review those checks against the new revision and desired worker count. Keep ambiguity handling explicit. Never add automatic `--retry-ambiguous`. The module, paths, lock, SQLite schema, event kinds, progress lines and existing report fields are unchanged. The monitor may now see up to 16 simultaneous dispatches. Check the new attempt's `execution.json` for the effective count and confirm recovered units advance without duplicate dispatches before re-enabling supervision.
6. To reduce concurrency at a later safe stop, use the same reviewed code and replace 16 with 4, 8 or 12. Do not revert the code to change the worker count. Higher concurrency can increase contention, simultaneous ambiguous calls and rate-limit failures. An unrelated 429 still stops execution.

The original first binding remains immutable. Ordinary exact restart matching still applies. The sole additional transition uses `production-concurrency.json` to check all 14 original implementation hashes at `acdb0838a7a96c792393deba2f696b845d889c19` and all 15 successor hashes. The predecessor map has an independent SHA-256 pin in code. Reconstructing the predecessor binding with only the implementation map substituted must reproduce the original bytes exactly. Input, configuration, version, pilot and other binding drift still block recovery, as does an invalid event chain. Future implementation changes require separate review.

Before workflow dispatch, each new attempt atomically records its worker count, implementation hashes, original binding digest and starting event-chain position in `execution.json`. These fields also appear in the session report and successful result. The published checkpoint includes the successful execution record in its manifest. Prior attempts stay in place, including the execution record if a process dies before writing its session report.

## Private artifacts

All output is under ignored `var/study2_step17/production/v1/`. Preserve this directory as a unit. A 60-second heartbeat accompanies workflow progress. Summary counts reflect completed individual requests, including partial summaries and replays. The total is data dependent.

- `state.sqlite` holds the append-only SHA-256 chained event log and chain head. SQLite commits each dispatch before sending and commits the response and validated receipt together. Preserve any SQLite journal alongside the database after an interruption. The `events` table orders records by `seq`. Its JSON `meta` contains kind, logical key and evidence. The `body` BLOB holds exact request bytes for dispatches, response bytes for outcomes and native parsed rows plus diagnostics for unit records. Pilot records concatenate the original request and response at the recorded request size. Prior client IDs and prior state preserve replacement lineage. No authorization headers are recorded.
- `attempts/<id>/` retains incomplete local stages. `session.json` is written on orderly exit when possible. A hard stop can leave only the database current.
- `checkpoint/graph/` contains `documents.parquet` and `text_units.parquet` copied byte for byte from the population plus native finalized `entities.parquet` and `relationships.parquet`. The checkpoint directory appears by atomic rename after sealing.
- `checkpoint/manifest.json` records SHA-256 digests relative to the checkpoint, the pre-seal event chain head and the sibling database digest. `provenance.json` includes settings with credential placeholders, prompts, implementation hashes, versions and pilot references. Preserve the occurrence mapping and selection with these files.
- `checkpoint/result.json` records coverage, zero yield, failures, orphan counts and usage. `orphan_diagnostic.json` contains unit-local and pooled evidence. Parsing diagnostics remain observational. Historical pilot usage is separated by run. Production usage covers all production attempts. Session usage is a subset. Tier, operation, family and overall totals overlap. Only physical attempts count toward provider usage. Unknown usage stays missing. An authorized replacement resolves the logical operation while leaving the historical ambiguity visible.

For Study 3, verify the manifest and copy the four tables into an independent working directory. Continue with the accepted downstream workflows from that copy. Preserve the original checkpoint without running extraction or finalization again. The lock and hashes protect against accidental reuse and drift. They cannot recover lost storage or authenticate a maliciously replaced database. Keep a secure independent backup.
