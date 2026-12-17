"""Prepare the native population offline or explicitly execute the fixed pilot."""
import argparse
import asyncio
import fcntl
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path
from uuid import uuid4

import httpx

from src.evaluation.step17_smoke import Stop, require, save
from src.evaluation.step17_smoke.__main__ import config, ROOT
from . import BASE, PILOT, digest, load_sample, prepare, read


def live(cfg, root, resume, transport, *, predecessor, recovery=None):
    """Lock one pilot permanently to its population and prevent blind re-entry."""
    from .run import run

    from .capacity import verify_v1

    evidence = verify_v1(predecessor)
    population = predecessor / "population"
    sample = load_sample(population, sealed=True)
    source = pins = None
    if recovery:
        from .hybrid import verify_v2

        require(root.resolve() != recovery.resolve(), "unsafe_root")
        source, pins = verify_v2(
            recovery,
            evidence,
            digest(population / "population.json"),
            {str(x["position"]): x["family"] for x in sample},
        )
    require(not root.is_symlink() and root.resolve() != predecessor.resolve(), "unsafe_root")
    root.mkdir(mode=0o700, exist_ok=True)
    implementation = [
        root_dir / name
        for root_dir, names in [
            (
                Path(__file__).parent,
                ("__init__.py", "__main__.py", "journal.py", "run.py", "capacity.py", "hybrid.py"),
            ),
            (
                Path(__file__).parent.parent / "step17_smoke",
                ("__init__.py", "__main__.py", "diagnostic.py"),
            ),
        ]
        for name in names
    ]
    with (root / "pilot.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        ledger = root / "ledger"
        binding = dict(
            predecessor=evidence,
            v2=pins,
            population=digest(population / "population.json"),
            implementation={str(p.relative_to(ROOT)): digest(p) for p in implementation},
            versions={
                p: version(p)
                for p in ("graphrag", "graphrag-llm", "litellm", "openai", "httpx", "tiktoken")
            },
        )
        require(not (root / "completed.json").exists(), "already_completed")
        if resume:
            require(read(ledger / "binding.json") == binding, "restart_drift")
        else:
            require(not ledger.exists() and not (root / "attempts").exists(), "explicit_resume_required")
            ledger.mkdir(mode=0o700)
            save(ledger / "binding.json", binding)
        attempt = root / "attempts" / uuid4().hex
        attempt.mkdir(parents=True)
        result = asyncio.run(run(cfg, sample, attempt, ledger, transport, source=source))
        if result["status"] == "ok":
            save(
                root / "completed.json",
                dict(attempt=attempt.name, result=digest(attempt / "result.json")),
            )
        return result


def main():
    """Default to no execution. The offline command never loads a credential."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=["prepare", "pilot"])
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--allow-standard-fallback", action="store_true")
    args = parser.parse_args()
    if args.allow_standard_fallback != args.live:
        parser.error("pilot v3 requires --live --allow-standard-fallback")
    if args.live != (args.mode == "pilot") or args.resume and not args.live:
        parser.error("use prepare or pilot --live --allow-standard-fallback [--resume]")
    logging.disable(logging.CRITICAL)
    try:
        os.environ.update(
            LITELLM_LOCAL_MODEL_COST_MAP="True",
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            GRAPHRAG_RUN_ID="pilot",
            GRAPHRAG_API_KEY="offline",
        )
        if args.live:
            from src.extraction.llm.publications.openai_provider import load_openai_api_key

            os.environ["GRAPHRAG_API_KEY"] = load_openai_api_key(env_path=ROOT / ".env")
        else:
            import sys

            def offline(event, args):
                """Prevent network access even on a missing tokenizer cache."""
                if event in ("socket.connect", "socket.getaddrinfo"):
                    raise Stop("offline")

            sys.addaudithook(offline)
        cfg = config()
        if args.live:
            result = live(
                cfg,
                PILOT.with_name("v3"),
                args.resume,
                httpx.AsyncHTTPTransport(retries=0),
                predecessor=PILOT,
                recovery=PILOT.with_name("v2"),
            )
        else:
            PILOT.mkdir(mode=0o700, parents=True, exist_ok=True)
            result = asyncio.run(prepare(cfg, BASE / "inputs/v1", PILOT / "population"))
    except Exception as exc:
        result = dict(status="failed", failure=str(exc) if isinstance(exc, Stop) else type(exc).__name__)
    print(json.dumps(result, indent=2))
    return int(result.get("status") == "failed")


if __name__ == "__main__":
    raise SystemExit(main())
