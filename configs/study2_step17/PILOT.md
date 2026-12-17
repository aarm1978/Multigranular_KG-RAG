# Study 2 Step 17 pilot

Use the reviewed checkout and the dedicated GraphRAG 3.3.0 environment. Preserve ignored `var/study2_step17/pilot/v1/` unchanged. Recovery writes only to sibling `v2/`. The pilot does not change the smoke files or create a production checkpoint.

## 1. Historical offline population and selection (already complete, skip for recovery)

```sh
micromamba run -n graphrag-baseline python -B -m src.evaluation.step17_pilot prepare
```

Requires the accepted input package and cached o200k_base encoding. The command blocks network connections. It checks both interchange digests, runs the three native input workflows, checks every loaded document, token window, content ID and ordered document link, and retains the complete Parquet tables. Inspect `population/population.json`, `occurrences.json` and `selection.json` before live execution. Preparation refuses an existing population directory.

The strata are the four input families. The parent is the primary document of the artifact. Each occurrence is identified by document ID and zero-based window position. SHA-256 of compact JSON [20261216, identifier] ranks parents and independently ranks occurrences within each parent. Take one per parent in rank order per round until ten per family. No length, content, duplicate-ID or yield filter applies. This favors parent diversity and is not uniform sampling over all windows. Repeated native IDs remain unchanged throughout aggregation.

## 2. Explicit live v2 recovery after review

The command verifies four distinct recorded initial HTTP 429 Flex capacity rejections, zero completed units and zero ambiguous dispatches in v1. It checks the sealed population and loads the original selection in order. Never rebuild or resample it.

Only a 429 with a request ID, error type `resource_unavailable` and code `flex_unavailable` qualifies. Each logical call gets at most six retries after 15, 30, 60, 120, 240 and 300 seconds plus 0.1–1 second jitter. Longer Retry-After instructions take precedence. All workers wait for the latest deadline. SDK and LiteLLM retries stay off. Each physical exchange has a separate numbered ledger entry. Capacity rejections count toward dispatches and have separate latency and exhaustion counts. They contribute no tokens to usage.

```sh
micromamba run -n graphrag-baseline python -B -m src.evaluation.step17_pilot pilot --live
```

Requires OPENAI_API_KEY in the ignored repository-root .env or process environment. The repository key loader prefers the process value. No separate GRAPHRAG_API_KEY export is required. This command sends selected publication and other source text to OpenAI. Expect 80 extraction and gleaning calls on success, plus a data-dependent number of pooled description summaries. There is no explicit output-token or cost ceiling. Unexpected tier or truncation stops further dispatch but cannot undo a billed call or cancel already dispatched concurrent calls.

The pilot schedules four concurrent native extractors with the Standard prompts and one glean. It invokes the installed merge, orphan filter, pooled summarizer and finalize_graph operations. The journal replaces cross-occurrence completion caching so identical prompts cannot silently remove sampled occurrences. Provider-side cache reads and writes remain in usage. A summary can span families and is accounted for separately. No corrections are fed back into the native graph.

Under `attempts/<id>/`, inspect `result.json`, `unit-*.json`, `orphan_diagnostic.json` and `graph/{entities,relationships}.parquet`. The graph covers the selected sample only. Unit-local missing relationships count occurrences with one or more absent endpoint titles. The pooled removal count uses unique ordered endpoint pairs after native aggregation. An unresolved title is absent from this pilot's pooled extracted titles. It says nothing about the unsampled corpus.

## 3. Interrupted runs

Only after inspecting the ledger, use the following command for a clean interruption with complete validated receipts.

```sh
micromamba run -n graphrag-baseline python -B -m src.evaluation.step17_pilot pilot --live --resume
```

Resume revalidates v1 and retains the v2 retry budget and remaining cooldown. Exhaustion blocks restart. The process lock prevents concurrent sessions. The binding pins population, configuration, implementation and dependency versions. The ledger keys extraction by population position and stage, and summaries by exact request hash and occurrence number. Matching requests replay the original response locally through the native stack. Replays do not add to provider usage. A completed run, failed receipt, unmatched dispatch or evidence conflict blocks automatic re-execution. Preserve uncertain outcomes for researcher review. Do not delete markers to bypass the stop.

## Preliminary planning

The accepted one-unit smoke used 8,296 input and 2,859 completion tokens for extraction plus gleaning in 27.2 seconds. At that workload, 40 units imply 331,840 input and 114,360 completion tokens and roughly 4.5 minutes at ideal four-way concurrency before summaries. At the historical planning proxy of $1.25 per million input tokens and $5 per million completion tokens, this is about $0.99 without cache discounts. An illustrative 100 additional summaries of 500 input and 150 completion tokens add about $0.14. These are scenarios, not verified Flex rates or an upper bound. The actual mix, reasoning, cache writes, queue delays and number of summaries may differ substantially.
