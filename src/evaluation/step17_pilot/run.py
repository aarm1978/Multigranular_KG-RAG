"""Native pilot operations with occurrence-level accounting and no output repair."""
import asyncio
from collections import Counter, defaultdict
import time
import httpx

from src.evaluation.step17_smoke import require, save, Stop
from src.evaluation.step17_smoke.diagnostic import observe
from . import context
from .journal import CURRENT, Journal


def aggregate(results, folder):
    """Measure unit-local missing names and compare to native pooled filtering."""
    from graphrag.index.operations.extract_graph.extract_graph import (
        _merge_entities,
        _merge_relationships,
        filter_orphan_relationships,
    )

    entities = _merge_entities([x[0] for x in results])
    before = _merge_relationships([x[1] for x in results])
    after = filter_orphan_relationships(before, entities)
    titles = set(entities.title)
    unresolved = (set(before.source) | set(before.target)) - titles
    kept = set(zip(after.source, after.target))
    units = {}
    families = defaultdict(Counter)
    for nodes, edges, row, diag in results:
        local = set(nodes.title)
        counts = Counter(
            units=1,
            entities=len(nodes),
            relationships=len(edges),
            zero_yield=int(diag["zero_yield"]),
            warning_units=int(bool(diag["warnings"])),
            marker_weights=sum("diagnostic_weight" in x for x in diag["marker_effects"]),
        )
        for kind in ("entities", "relationships"):
            for k, v in diag[kind].items():
                if k == "missing" or k.startswith("changed_"):
                    counts[kind + "_" + k] += v
        for edge in edges.itertuples():
            pair = (edge.source, edge.target)
            absent = set(pair) - local
            counts["unit_local_missing_edges"] += int(bool(absent))
            counts["resolved_elsewhere_edges"] += int(bool(absent) and pair in kept)
            counts["removed_edge_occurrences"] += int(pair not in kept)
        families[row["family"]].update(counts)
        units[row["occurrence"]] = counts
    report = dict(
        merged_entities=len(entities),
        merged_before=len(before),
        merged_after=len(after),
        removed=len(before) - len(after),
        unresolved_titles=len(unresolved),
        families=dict(families),
    )
    save(
        folder / "orphan_diagnostic.json",
        dict(
            report,
            units=units,
            unresolved=sorted(unresolved),
            dropped=[[a, b] for a, b in zip(before.source, before.target) if (a, b) not in kept],
        ),
    )
    return entities, after, report


async def execute(cfg, sample, folder, journal, report, *, checkpoints=None):
    """Use native GraphExtractor per occurrence followed by the native pooled operations."""
    from graphrag.index.operations.extract_graph.graph_extractor import (
        GraphExtractor,
        COMPLETION_DELIMITER,
    )
    from graphrag.index.workflows.extract_graph import get_summarized_entities_relationships
    from graphrag.index.workflows.finalize_graph import run_workflow
    from graphrag_llm.completion import create_completion

    e, s = cfg.extract_graph, cfg.summarize_descriptions
    model = create_completion(cfg.get_completion_model_config(e.completion_model_id))
    workers = journal.concurrency if checkpoints else 4
    semaphore = asyncio.Semaphore(workers)
    failures = {}
    completed = 0

    async def extract(row):
        """Preserve the native content ID while assigning an independent occurrence ledger."""
        nonlocal completed
        key = str(row["position"])
        async with semaphore:
            if journal.stop:
                return None
            token = CURRENT.set(key)
            errors = []
            try:
                if checkpoints and key in journal.units:
                    return checkpoints.restore(journal, row)
                extractor = GraphExtractor(
                    model,
                    e.resolved_prompts().extraction_prompt,
                    e.max_gleanings,
                    on_error=lambda err, trace, details: errors.append(type(err).__name__),
                )
                guard = journal.register(key, extractor._process_result)
                uid = row["unit_id"]
                nodes, edges = await extractor(row["text"].strip(), e.entity_types, uid)
                require(
                    not errors and not guard.failure and len(guard.contents) == 2, "extraction_failed"
                )
                native = dict(entities=nodes.to_dict("records"), relationships=edges.to_dict("records"))
                diag = observe(guard.parser, guard.contents, uid, native)
                zero = all(x.strip() == COMPLETION_DELIMITER for x in guard.contents)
                lost = diag["native_concat_reproduced"] and any(
                    diag[k]["missing"] and diag[k]["delimiter_restores_separate"] for k in native
                )
                diag["zero_yield"] = zero
                empty = nodes.empty and edges.empty
                require(empty == zero or (empty and lost), "ambiguous_yield")
                record = dict(
                    occurrence=row["occurrence"],
                    family=row["family"],
                    native=native,
                    diagnostic=diag,
                    zero_yield=zero,
                )
                completed += 1
                if checkpoints:
                    checkpoints.persist(journal, row, record, nodes, edges)
                else:
                    save(folder / f"unit-{key}.json", record)
                    print(f"Completed units {completed}/{len(sample)}", flush=True)
                return nodes, edges, row, diag
            except Exception as exc:
                journal.stop = True
                failures[key] = dict(
                    error=str(exc) if isinstance(exc, Stop) else type(exc).__name__, native=errors
                )
                return None
            finally:
                CURRENT.reset(token)

    results = await asyncio.gather(*(extract(x) for x in sample))
    report.update(failures=failures, completed_units=sum(x is not None for x in results))
    require(not failures and not journal.stop and all(results), "unit_failure")
    if checkpoints:
        require(all(key.endswith("/summary") for key in journal.pending), "unused_extraction")
        journal.progress("aggregation")
    else:
        require(all(x.name == "summary" for x in journal.pending), "unused_extraction")
    entities, edges, report["aggregation"] = aggregate(results, folder)
    require(len(entities) and len(edges), "empty_native_graph")
    journal.summary = True
    ctx = context(folder / "graph")
    if checkpoints:
        journal.progress("summarization")
        get_summarized_entities_relationships = checkpoints.summarize
    entities, edges = await get_summarized_entities_relationships(
        extracted_entities=entities,
        extracted_relationships=edges,
        callbacks=ctx.callbacks,
        model=model,
        max_summary_length=s.max_length,
        max_input_tokens=s.max_input_tokens,
        summarization_prompt=s.resolved_prompts().summarize_prompt,
        num_threads=workers,
    )
    require(not journal.stop and not journal.pending, "unreconciled_calls")
    if checkpoints:
        journal.progress("finalize_graph")
    provider = ctx.output_table_provider
    await provider.write_dataframe("entities", entities)
    await provider.write_dataframe("relationships", edges)
    await run_workflow(cfg, ctx)
    report["finalized"] = {
        name: len(await provider.read_dataframe(name)) for name in ("entities", "relationships")
    }


async def run(cfg, sample, folder, ledger, transport, *, source=None):
    """Use a fresh HTTP client and the journal as the sole persistent replay cache."""
    import litellm
    from litellm.caching.llm_caching_handler import LLMClientCache

    started = time.monotonic()
    report = dict(status="failed")
    journal = Journal(
        ledger,
        transport,
        {str(x["position"]): x["family"] for x in sample},
        hybrid=source is not None,
        source=source,
    )
    old = litellm.aclient_session, litellm.in_memory_llm_clients_cache
    async with httpx.AsyncClient(transport=journal, timeout=900, follow_redirects=False) as client:
        litellm.aclient_session, litellm.in_memory_llm_clients_cache = client, LLMClientCache()
        try:
            await execute(cfg, sample, folder, journal, report)
            report["status"] = "ok"
        except Exception as exc:
            journal.stop = True
            report["failure"] = str(exc) if isinstance(exc, Stop) else type(exc).__name__
            if journal.active:
                await asyncio.gather(*list(journal.active), return_exceptions=True)
        finally:
            litellm.aclient_session, litellm.in_memory_llm_clients_cache = old
    report.update(
        usage=journal.accounting(), replayed=journal.replayed, seconds=time.monotonic() - started
    )
    if source is not None:
        save(folder / "v2_replay.json", journal.recovered)
        report.update(v2_replayed=len(journal.recovered), v2_usage=source.accounting())
    save(folder / "result.json", report)
    return report
