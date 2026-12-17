"""Recover native extraction tables and give each native summary call a stable owner."""
import asyncio
import json

import pandas as pd

from src.evaluation.step17_smoke import require
from .journal import SUMMARY
from .store import pack


def persist(journal, row, record, nodes, edges):
    """Commit parsed rows and observation-only diagnostics after both receipts validate."""
    key = str(row["position"])
    record.update(unit_id=row["unit_id"], columns=[list(nodes), list(edges)])
    journal.add("unit", key, {}, pack(record))
    journal.guards.pop(key)
    journal.completed += 1
    if journal.completed % 10 == 0 or journal.completed == len(journal.owners):
        journal.progress()


def restore(journal, row):
    """Restore exact column order even when either native table was empty."""
    key = str(row["position"])
    record = json.loads(journal.store.get(journal.units[key])[1])
    require(
        record["occurrence"] == row["occurrence"]
        and record["unit_id"] == row["unit_id"]
        and record["family"] == row["family"],
        "unit_drift",
    )
    for stage in ("initial", "gleaning"):
        journal.pending.remove(key + "/" + stage)
    journal.completed += 1
    journal.reused += 1
    nodes, edges = [
        pd.DataFrame(record["native"][kind], columns=columns)
        for kind, columns in zip(("entities", "relationships"), record["columns"], strict=True)
    ]
    return nodes, edges, row, record["diagnostic"]


async def summarize(
    *,
    extracted_entities,
    extracted_relationships,
    model,
    max_summary_length,
    max_input_tokens,
    summarization_prompt,
    num_threads,
    callbacks,
):
    """Use GraphRAG 3.3.0's row extractor and merge semantics with stable row-local call indices."""
    from graphrag.index.operations.summarize_descriptions.summarize_descriptions import (
        run_summarize_descriptions,
    )

    async def table(frame, columns, name):
        """Keep the native row order independent of scheduling and repeated prompt bytes."""
        rows = iter(enumerate(frame.itertuples(index=False)))
        results = [None] * len(frame)
        failed = asyncio.Event()

        async def worker():
            """Propagate one immutable row identity through all partial summaries."""
            for i, row in rows:
                if failed.is_set():
                    return
                identifier = str(row.title) if name == "entity" else (str(row.source), str(row.target))
                token = SUMMARY.set([f"{name}-{i}", 0])
                try:
                    result = await run_summarize_descriptions(
                        identifier,
                        sorted(set(row.description)),
                        model,
                        max_summary_length,
                        max_input_tokens,
                        summarization_prompt,
                    )
                    results[i] = result.description
                except BaseException:
                    failed.set()
                    raise
                finally:
                    SUMMARY.reset(token)

        workers = [asyncio.create_task(worker()) for _ in range(num_threads)]
        outcomes = await asyncio.gather(*workers, return_exceptions=True)
        for error in outcomes:
            if isinstance(error, BaseException):
                raise error
        summaries = frame[columns].copy()
        summaries["description"] = results
        return frame.drop(columns=["description"]).merge(summaries, on=columns, how="left")

    entities = await table(extracted_entities, ["title"], "entity")
    edges = await table(extracted_relationships, ["source", "target"], "relationship")
    return entities, edges
