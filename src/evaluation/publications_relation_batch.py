"""Researcher-terminal R4.11 Batch with native residual-relation validation."""
import argparse
from collections import Counter
from contextlib import redirect_stdout
import fcntl
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from src.evaluation import publications_final_relations as source
from src.evaluation.build_step13_pre_alignment import read, require

previous = source.identity.batch.previous
batch, replay, b, w = previous.batch, previous.replay, previous.b, source.w
DEST = w.BASE / "relation-batch-extension/v1"
PARENT = "03ab0573872aacddb451bf7642af5ce08b1a77fd421f346d03222bec540835fd"


def workload():
    """Require the exact sealed input bytes, case coverage and native contract."""
    root = source.DEST
    require(
        Path.cwd() == batch.ROOT and all(p.resolve() == batch.ROOT / p for p in (root, DEST)), "ROOT_DRIFT"
    )
    with redirect_stdout(StringIO()):
        source.r.review.cache.verify(root, PARENT)
    raw = (root / "requests.jsonl").read_bytes()
    requests = source.r.indexed(root / "requests.jsonl", "custom_id")
    bindings = read(root / "bindings.json")
    summary = read(root / "summary.json")
    batch.capacity(len(raw), len(requests), summary["estimatedInputTokens"])
    require(requests.keys() == bindings.keys() and len(requests) == summary["requests"], "REQUEST_DRIFT")
    for uid, row in requests.items():
        body = row["body"]
        require(
            body["instructions"] == source.prep.PROMPT
            and body["text"]["format"]["schema"] == source.prep.SCHEMA
            and body["model"] == "gpt-6.1-sol"
            and body["reasoning"]["effort"] == "medium"
            and body["max_output_tokens"] == 2048 + 1024 * len(bindings[uid]["cases"]),
            "CONTRACT_DRIFT",
        )
    return b.Plan(raw, requests, bindings, summary)


def validate(out, plan, results):
    """Persist native receipts and independent case outcomes without adopting predictions."""
    (out / "execution").mkdir()
    (out / "bindings").mkdir()
    units = []
    usage, outcomes = Counter(), Counter()
    for uid, req in plan.requests.items():
        binding = plan.bindings[uid]
        w.live.save(out / "bindings" / (uid + ".json"), binding)
        row = results.get(uid)
        unit = dict(
            unitID=uid,
            providerStatus="missing",
            unresolved=sorted(binding["cases"]),
            requestBodySha256=source.r.token(req["body"]),
            bindingSha256=source.r.token(binding),
        )
        units.append(unit)
        if row is None:
            continue
        wrapper = row.get("response") or {}
        response = wrapper.get("body") or {}
        unit.update(
            providerRowSha256=source.r.token(row),
            responseID=response.get("id"),
            usage=response.get("usage"),
            httpStatus=wrapper.get("status_code"),
        )
        for k in ("input_tokens", "output_tokens", "total_tokens"):
            count = (response.get("usage") or {}).get(k)
            if type(count) is int:
                usage[k] += count
        if row.get("error") or response.get("error") or wrapper.get("status_code") != 200:
            unit.update(providerStatus="provider_error", error=row.get("error") or response.get("error"))
            continue
        report = source.residual.process(out, uid, req["body"], response)
        unit.update(
            providerStatus=response.get("status", "unknown"),
            error=report.get("error"),
            envelopeErrors=report.get("envelopeErrors"),
        )
        if not unit["error"] and not unit["envelopeErrors"]:
            unit["unresolved"] = report["missingOrUnresolved"]
            outcomes.update("invalid" if x["reasons"] else x["original"]["outcome"] for x in report["items"])
    source.emit(out / "unit-summaries.jsonl", units)
    return dict(
        received=len(results),
        usage=usage,
        providerOutcomes=Counter(x["providerStatus"] for x in units),
        itemOutcomes=outcomes,
        unresolvedCases=sum(len(x["unresolved"]) for x in units),
    )


def collect(root, digest, plan, api=None):
    """Download once, then reproduce the complete results in isolated storage."""
    remote = batch.snapshot(root, digest, api)
    progress = batch.progress(remote, len(plan.requests))
    if remote["status"] not in batch.batch.TERMINAL:
        return progress
    results, files = batch.responses(root / digest, remote, plan.requests, api)
    dest = root / "results"
    with TemporaryDirectory(dir=root if api is not None else None) as tmp:
        stage = Path(tmp) / "results"
        stage.mkdir()
        summary = dict(
            validate(stage, plan, results),
            provider=progress,
            files=files,
            inputSha256=digest,
            terminalSha256=source.r.token(remote),
            runSha256=replay.digest((root / "run-manifest.json").read_bytes()),
        )
        w.live.save(stage / "summary.json", summary)
        expected = b.hashes(stage)
        if dest.exists():
            require(read(dest / "manifest.json") == expected == b.hashes(dest), "RESULT_DRIFT")
        else:
            require(api is not None, "NO_COLLECTED_RESULTS")
            w.live.save(stage / "manifest.json", expected)
            stage.rename(dest)
    return summary


def run(action):
    """Seal the original bytes and serialize all operations on one execution authority."""
    plan = workload()
    root = DEST
    digest = replay.digest(plan.raw)
    manifest = dict(
        version="relation-extension/1",
        parent=PARENT,
        batchSha256=digest,
        requests=len(plan.requests),
        bytes=len(plan.raw),
        capacity=batch.recovery.LIMITS["operational"],
        estimate=plan.estimate,
        contracts=["final-relations", "residual-relations"],
        code={
            Path(f).name: replay.digest(Path(f).read_bytes())
            for f in (
                __file__,
                batch.__file__,
                previous.__file__,
                source.residual.__file__,
                source.prep.__file__,
                replay.__file__,
            )
        },
    )
    if action == "prepare":
        root.mkdir(parents=True, exist_ok=True)
    with (DEST / "writer.lock").open("a" if action == "prepare" else "r") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = root / "run-manifest.json"
        sealed = root / (digest + ".jsonl")
        if action == "prepare":
            batch.recovery.save(sealed, plan.raw)
            batch.recovery.save(path, manifest)
        require(read(path) == manifest and sealed.read_bytes() == plan.raw, "EXECUTION_DRIFT")
        if action == "submit":
            return batch.progress(batch.submit(root, digest, batch.client()), len(plan.requests))
        if action == "remote":
            return batch.progress(batch.snapshot(root, digest, batch.client()), len(plan.requests))
        if action in ("collect", "verify"):
            return collect(root, digest, plan, batch.client() if action == "collect" else None)
        state = root / digest
        if (state / "created.json").exists():
            remote = batch.snapshot(root, digest)
            if (root / "results").exists():
                return read(root / "results/summary.json")
            return batch.progress(remote, len(plan.requests))
        events = ("create-intent", "upload", "upload-intent")
        return dict(
            manifest,
            localState=next((x for x in events if (state / (x + ".json")).exists()), "not_submitted"),
        )


def main():
    """Require explicit researcher-terminal execution for network operations."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "status", "verify", *batch.ONLINE))
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if args.action in batch.ONLINE and not args.execute:
        parser.error("network operations require --execute")
    result = run(args.action)
    print(json.dumps(result, sort_keys=True, indent=2))
    if args.action in ("collect", "verify") and (
        "providerOutcomes" not in result or result["providerOutcomes"]["missing"]
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
