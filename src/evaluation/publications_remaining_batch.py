"""Researcher-terminal operation of the two remaining R4.9.1 readings."""
import argparse
from contextlib import redirect_stdout
import fcntl
from io import StringIO
import json
from pathlib import Path

from src.evaluation import publications_identity_adjudication as source
from src.evaluation.build_step13_pre_alignment import read, require

previous = source.prior.batch
batch, replay = previous.batch, previous.replay
DEST = source.w.BASE / "remaining-batch/v1"
PARENT = "0872d9ced5c172a21ef28ac3f9e361f0018b85d7d435b8be8522de47d61efe09"
INPUT = "1d9fe38c6da82d7c9b4d0601050f3bf1627661ca8df52d07225369eb1f4579f6"


def workload():
    """Verify both final-pass contracts and the byte-identical offline file."""
    root = source.DEST
    require(
        Path.cwd() == batch.ROOT and all(p.resolve() == batch.ROOT / p for p in (root, DEST)), "ROOT_DRIFT"
    )
    with redirect_stdout(StringIO()):
        source.r.review.cache.verify(root, PARENT)
    raw = (root / "requests.jsonl").read_bytes()
    require(replay.digest(raw) == INPUT, "INPUT_DRIFT")
    requests = source.s.indexed(root / "requests.jsonl", "custom_id")
    cases = source.s.indexed(root / "cases.jsonl", "custom_id")
    bindings = read(root / "bindings.json")
    estimate = read(root / "summary.json")["additional"]
    require(
        requests.keys() == cases.keys() == bindings.keys() == {"R491-" + k for k in source.SOFTWARE}, "SCOPE"
    )
    batch.capacity(len(raw), len(requests), estimate["estimatedInputTokens"])
    evidence = source.s.indexed(root / "provenance.jsonl")
    for uid, row in requests.items():
        x = cases[uid]
        binding = bindings[uid]
        a = binding["aliases"]
        body = row["body"]
        require(
            x["second"]
            and not x["estimate"]["failures"]
            and x["bodySha256"] == source.r.token(body)
            and body["instructions"] == source.s.p.final.INSTRUCTIONS
            and body["max_output_tokens"] == x["estimate"]["outputCap"]
            and body["model"] == "gpt-6.1-sol"
            and body["reasoning"]["effort"] == "medium",
            "BODY_DRIFT",
        )
        payload = json.loads(body["input"])
        for occurrence in payload["occurrences"]:
            for q in occurrence["evidence"]:
                q["text"] = payload["textTable"][q.pop("textRef")]
        require(
            sorted(a.values()) == x["ids"]
            and not payload["lockedMemberships"]
            and not binding["protectedMemberships"]
            and binding["evidence"] == replay.bind(payload, a, binding["sources"], evidence)
            and binding["members"] == {o: evidence[o]["member"] for o in x["ids"]},
            "BINDING_DRIFT",
        )
    return previous.b.Plan(raw, requests, bindings, estimate)


def run(action):
    """Seal the original bytes and serialize all operations on one execution authority."""
    plan = workload()
    root = DEST
    digest = replay.digest(plan.raw)
    manifest = dict(
        version="remaining-partitions/1",
        parent=PARENT,
        batchSha256=digest,
        requests=len(plan.requests),
        bytes=len(plan.raw),
        capacity=batch.recovery.LIMITS["operational"],
        estimate=plan.estimate,
        contracts=["component-adjudication-v1", "final-components-v2", replay.VERSION],
        code={
            Path(f).name: replay.digest(Path(f).read_bytes())
            for f in (
                __file__,
                batch.__file__,
                previous.__file__,
                previous.p.component.__file__,
                previous.p.final.__file__,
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
            return previous.collect(root, digest, plan, batch.client() if action == "collect" else None)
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
