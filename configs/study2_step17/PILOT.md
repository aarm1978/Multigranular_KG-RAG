# Study 2 Step 17 pilot

Use the reviewed checkout and the dedicated GraphRAG 3.3.0 environment. Preserve ignored `var/study2_step17/pilot/v1/` and `v2/` unchanged. Recovery writes only to sibling `v3/`. The pilot does not change the smoke files or create a production checkpoint.

## 1. Historical offline population and selection (already complete, skip for recovery)

```sh
micromamba run -n graphrag-baseline python -B -m src.evaluation.step17_pilot prepare
```

Requires the accepted input package and cached o200k_base encoding. The command blocks network connections. It checks both interchange digests, runs the three native input workflows, checks every loaded document, token window, content ID and ordered document link, and retains the complete Parquet tables. Inspect `population/population.json`, `occurrences.json` and `selection.json` before live execution. Preparation refuses an existing population directory.

The strata are the four input families. The parent is the primary document of the artifact. Each occurrence is identified by document ID and zero-based window position. SHA-256 of compact JSON [20261216, identifier] ranks parents and independently ranks occurrences within each parent. Take one per parent in rank order per round until ten per family. No length, content, duplicate-ID or yield filter applies. This favors parent diversity and is not uniform sampling over all windows. Repeated native IDs remain unchanged throughout aggregation.

## 2. Explicit live v3 recovery after review

Activate `graphrag-baseline` and run from the repository root. The flag authorizes paid Standard requests, potentially for nearly all remaining calls. The Flex-only smoke remains separate.

```sh
python -B -m src.evaluation.step17_pilot pilot --live --allow-standard-fallback
```

The preflight verifies the four v1 capacity failures, the immutable v1 population and original selection, and the v2 ledger and failed result. V2 had 28 dispatches, 25 confirmed Flex capacity rejections with 300-second delays, two exhausted budgets and three successes. The journal replays unit 7 initial and gleaning and unit 190 initial from v2 on exact payload matches. The v3 binding pins the source files. Never rebuild or resample.

New requests prefer Flex. Only a Flex HTTP 429 with a provider request ID, error type `resource_unavailable` and code `flex_unavailable` permits one immediate Standard attempt (`service_tier=default`). During the longest outstanding Retry-After, all workers send new calls directly to Standard. At expiry, one new call probes Flex while others continue on Standard. With no positive delay the next call can probe immediately. A successful probe restores Flex unless a newer rejection extended the cooldown. Standard gets one attempt. Other failures stop dispatch. SDK and LiteLLM retries remain disabled.

Each numbered physical exchange has its own request, response, dispatch marker and receipt. Inspect `attempts/<id>/v2_replay.json` for original receipt references and IDs. In `result.json`, `v2_usage` is historical and `usage` covers the cumulative v3 ledger. Tier and operation groups such as `default/initial`, `flex/gleaning` and `default/summary` overlap the family and overall views. Do not sum across views. Capacity rejections carry separate latency and zero attributed tokens.

Requires OPENAI_API_KEY in the ignored repository-root .env or process environment. The repository key loader prefers the process value. No separate GRAPHRAG_API_KEY export is required. This command sends selected publication and other source text to OpenAI. Expect 77 new successful extraction and gleaning calls, plus a data-dependent number of pooled description summaries. There is no explicit output-token or cost ceiling. Unexpected tier or truncation stops further dispatch but cannot undo a billed call or cancel already dispatched concurrent calls.

The pilot schedules four concurrent native extractors with the Standard prompts and one glean. It invokes the installed merge, orphan filter, pooled summarizer and finalize_graph operations. The journal replaces cross-occurrence completion caching so identical prompts cannot silently remove sampled occurrences. Provider-side cache reads and writes remain in usage. A summary can span families and is accounted for separately. No corrections are fed back into the native graph.

Under `attempts/<id>/`, inspect `result.json`, `unit-*.json`, `orphan_diagnostic.json` and `graph/{entities,relationships}.parquet`. The graph covers the selected sample only. Unit-local missing relationships count occurrences with one or more absent endpoint titles. The pooled removal count uses unique ordered endpoint pairs after native aggregation. An unresolved title is absent from this pilot's pooled extracted titles. It says nothing about the unsampled corpus.

## 3. Interrupted runs

Only after inspecting the ledger, use the following command for a clean interruption with complete validated receipts.

```sh
python -B -m src.evaluation.step17_pilot pilot --live --allow-standard-fallback --resume
```

Resume revalidates v1 and v2 and restores the v3 cooldown and per-request attempt history. A confirmed rejection without a dispatched fallback permits only its remaining Standard attempt. The process lock prevents concurrent sessions. The binding pins population, configuration, implementation and dependency versions. The ledger keys extraction by population position and stage, and summaries by exact request hash and occurrence number. Matching requests replay the original response locally through the native stack. Replays do not add to provider usage. A completed run, failed receipt, unmatched dispatch or evidence conflict blocks automatic re-execution. Preserve uncertain outcomes for researcher review. Do not delete markers to bypass the stop.

## Historical planning before hybrid pricing

The accepted one-unit smoke used 8,296 input and 2,859 completion tokens for extraction plus gleaning in 27.2 seconds. At that workload, 40 units imply 331,840 input and 114,360 completion tokens and roughly 4.5 minutes at ideal four-way concurrency before summaries. At the historical planning proxy of $1.25 per million input tokens and $5 per million completion tokens, this is about $0.99 without cache discounts. An illustrative 100 additional summaries of 500 input and 150 completion tokens add about $0.14. These are scenarios, not verified Flex rates or an upper bound. The actual mix, reasoning, cache writes, queue delays and number of summaries may differ substantially.
