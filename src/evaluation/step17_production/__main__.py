"""Run the isolated Study 2 production prefix only with explicit live opt-in."""
import argparse
import asyncio
from contextlib import closing
import fcntl
import json
import logging
import os
import shutil
import threading
import time
from uuid import uuid4

import httpx

from src.evaluation.step17_pilot import digest
from src.evaluation.step17_pilot.run import execute
from src.evaluation.step17_smoke import require, Stop
from src.evaluation.step17_smoke.__main__ import ROOT, config
from . import PRODUCTION, POP, match_imports, pilot, population, runtime
from . import checkpoints
from .compatibility import WORKERS
from .journal import Production, digest as digest_bytes
from .store import Store, pack


def sync(path):
    """Flush file contents or directory entries before publishing."""
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write(path, value):
    """Publish a complete local report in one atomic rename."""
    temp = path.with_name(uuid4().hex + ".tmp")
    with temp.open("xb") as f:
        f.write(pack(value))
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)
    sync(path.parent)


def publish(root, seal):
    """Finish a pending local publication without running the workflow again."""
    stage = root / "attempts" / seal["attempt"]
    for name, h in seal["files"].items():
        require(digest(stage / name) == h, "checkpoint_drift")
    write(stage / "manifest.json", dict(seal, state_sha256=digest(root / "state.sqlite")))
    require(not (root / "checkpoint").exists(), "already_completed")
    stage.rename(root / "checkpoint")
    sync(root)
    sync(root / "attempts")


async def workflow(cfg, rows, stage, journal, report):
    """Use the pilot's native extraction and finalization in an isolated HTTP session."""
    import litellm
    from litellm.caching.llm_caching_handler import LLMClientCache

    old = litellm.aclient_session, litellm.in_memory_llm_clients_cache
    async with httpx.AsyncClient(transport=journal, timeout=900, follow_redirects=False) as client:
        litellm.aclient_session, litellm.in_memory_llm_clients_cache = client, LLMClientCache()
        try:
            journal.progress("extraction")
            await execute(cfg, rows, stage, journal, report, checkpoints=checkpoints)
        finally:
            journal.stop = True
            if journal.active:
                await asyncio.gather(*list(journal.active), return_exceptions=True)
            litellm.aclient_session, litellm.in_memory_llm_clients_cache = old


def finish(stage, folder, rows, journal, report, binding):
    """Seal complete native tables, provenance, diagnostic coverage and usage."""
    import pyarrow.parquet as pq

    graph = stage / "graph"
    require(
        len(journal.units) == len(rows) == journal.completed
        and not journal.pending
        and not journal.inflight
        and not journal.retry
        and set(journal.success) == set(journal.state)
        and len(journal.success) == len(rows) * 2 + journal.summaries,
        "unresolved_requests",
    )
    for name in ("documents.parquet", "text_units.parquet"):
        shutil.copyfile(folder / name, graph / name)
        require(digest(graph / name) == binding["tables"][name], "table_drift")
    for name, size in report["finalized"].items():
        require(
            size > 0 and pq.ParquetFile(graph / (name + ".parquet")).metadata.num_rows == size,
            "finalization",
        )
    for name in ("population.json", "selection.json", "occurrences.json"):
        shutil.copyfile(folder / name, stage / name)
        require(digest(stage / name) == binding["tables"][name], "mapping_drift")
    write(stage / "provenance.json", binding)
    report.update(
        status="ok",
        unresolved=0,
        summary_requests=journal.summaries,
        zero_yield=sum(c["zero_yield"] for c in report["aggregation"]["families"].values()),
        coverage=dict(
            occurrences=len(rows),
            distinct_ids=len({r["unit_id"] for r in rows}),
            documents=len({r["document"] for r in rows}),
            parents=len({r["parent"] for r in rows}),
        ),
    )
    write(stage / "result.json", report)
    files = {}
    for path in sorted(stage.rglob("*")):
        if path.is_file():
            sync(path)
            files[str(path.relative_to(stage))] = digest(path)
    for path in (graph, stage, stage.parent):
        sync(path)
    return dict(
        attempt=stage.name,
        files=files,
        workflow="finalize_graph",
        events_sha256=journal.store.tail.hex(),
    )


def run(cfg, root, folder, transport, *, resume=False, retry=False, concurrency=4):
    """Serialize processes. Seal the successful attempt before making it visible."""
    require(type(concurrency) is int and concurrency in WORKERS, "invalid_concurrency")
    require(not retry or resume, "retry_requires_resume")
    require(not root.is_symlink(), "unsafe_root")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = root / "state.sqlite"
    with (root / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(not (root / "checkpoint").exists(), "already_completed")
        require(not db.is_symlink() and not (root / "attempts").is_symlink(), "unsafe_state")
        if resume:
            require(db.is_file(), "missing_state")
        else:
            require(not db.exists() and not (root / "attempts").exists(), "explicit_resume_required")
        print("Checking sealed pilot and population", flush=True)
        imports, history = pilot()
        rows = population(folder)
        settings = runtime(cfg)
        match_imports(imports, rows, settings)
        tables = {
            name: digest(folder / name)
            for name in (
                "documents.parquet",
                "text_units.parquet",
                "population.json",
                "occurrences.json",
                "selection.json",
            )
        }
        population_report = json.loads((folder / "population.json").read_bytes())
        require(
            history["population"] == tables["population.json"]
            and all(tables[k] == v for k, v in population_report["hashes"].items()),
            "population_drift",
        )
        binding = dict(runtime=settings, pilot=history, tables=tables)
        initialized = (root / "attempts").exists()
        store = Store(db, existing=initialized)
        with closing(store.db):
            journal = Production(
                store,
                transport,
                {str(r["position"]): r["family"] for r in rows},
                binding,
                imports,
                retry,
            )
            if journal.finished:
                seal = journal.finished
            else:
                stage = root / "attempts" / uuid4().hex
                stage.mkdir(parents=True)
                sync(root)
                journal.concurrency = concurrency
                execution = dict(
                    concurrency=concurrency,
                    implementation=settings["implementation"],
                    initial_event=store.n,
                    initial_chain_sha256=store.tail.hex(),
                    original_binding_sha256=digest_bytes(store.get(1)[1]),
                )
                write(stage / "execution.json", execution)
                sync(stage.parent)
                report = dict(status="failed", execution=execution)
                initial = journal.usage["overall"]["dispatched"]
                done = threading.Event()

                def heartbeat():
                    """Report elapsed activity even during local CPU-bound phases."""
                    while not done.wait(60):
                        journal.progress()

                thread = threading.Thread(target=heartbeat, daemon=True)
                thread.start()
                try:
                    try:
                        asyncio.run(workflow(cfg, rows, stage, journal, report))
                        report["status"] = "workflow_complete"
                    finally:
                        counts = journal.usage["overall"]
                        report.update(
                            production_usage=dict(journal.usage),
                            session_usage=dict(journal.session),
                            historical_usage=history["historical"],
                            physical_this_session=counts["dispatched"] - initial,
                            physical_all_runs=counts["dispatched"]
                            + sum(v["overall"]["dispatched"] for v in history["historical"].values()),
                            pilot_responses=len(imports),
                            replayed_this_session=journal.replayed,
                            restored_units=journal.reused,
                            elapsed_seconds=time.monotonic() - journal.started,
                            ambiguous_unresolved=sum(s == "ambiguous" for s in journal.state.values()),
                            unresolved=len(set(journal.state) - set(journal.success)),
                        )
                        write(stage / "session.json", report)
                        if report["status"] == "failed":
                            journal.progress("stopped")
                            print(
                                f"Unresolved requests {report['unresolved']} · ambiguous {report['ambiguous_unresolved']}",
                                flush=True,
                            )
                    journal.progress("sealing")
                    store.recheck()
                    seal = finish(stage, folder, rows, journal, report, binding)
                    journal.add("final", "", seal)
                finally:
                    done.set()
                    thread.join()
        publish(root, seal)
        return json.loads((root / "checkpoint/result.json").read_bytes())


def main():
    """Require explicit consent for live hybrid use and for unresolved ambiguous retries."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for flag in ("live", "allow-standard-fallback", "resume", "retry-ambiguous"):
        parser.add_argument("--" + flag, action="store_true")
    parser.add_argument("--concurrency", type=int, choices=WORKERS, default=4)
    args = parser.parse_args()
    if not args.live or not args.allow_standard_fallback or args.retry_ambiguous and not args.resume:
        parser.error("use --live --allow-standard-fallback [--resume [--retry-ambiguous]]")
    logging.disable(logging.CRITICAL)
    try:
        from src.extraction.llm.publications.openai_provider import load_openai_api_key

        os.environ.update(
            LITELLM_LOCAL_MODEL_COST_MAP="True",
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            GRAPHRAG_RUN_ID="production",
            GRAPHRAG_API_KEY=load_openai_api_key(env_path=ROOT / ".env"),
        )
        cfg = config()
        result = run(
            cfg,
            PRODUCTION,
            POP,
            httpx.AsyncHTTPTransport(retries=0),
            resume=args.resume,
            retry=args.retry_ambiguous,
            concurrency=args.concurrency,
        )
        print(json.dumps({k: result[k] for k in ("status", "coverage", "finalized", "unresolved")}))
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        print("Stopped ·", str(exc) if isinstance(exc, Stop) else type(exc).__name__, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
