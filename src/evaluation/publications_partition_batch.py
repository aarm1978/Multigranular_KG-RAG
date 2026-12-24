"""Researcher-only R4.7 Batch operations for two independently sealed populations."""
import argparse
from contextlib import redirect_stdout
from collections import Counter
import fcntl
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from src.evaluation import publications_partitions as source
from src.evaluation.build_step13_pre_alignment import read, require

b, p, w = source.b, source.p, source.w
batch, replay = b.batch, b.replay
DEST = w.BASE / "partition-batch-extension/v1"
PARENT = "89c21478260cc78d487f0f5a9c49bcc1a456d3cc24aced10931da0aae74a2580"
LANES = ("oversized", "additional")


def workload(lane):
    """Reconstruct the original payload including protected sets and every quote reference."""
    root = source.DEST
    require(
        lane in LANES
        and Path.cwd() == batch.ROOT
        and all(path.resolve() == batch.ROOT / path for path in (root, DEST, DEST / lane)),
        "ROOT_DRIFT",
    )
    with redirect_stdout(StringIO()):
        source.r.review.cache.verify(root, PARENT)
    path = root / (lane + ".jsonl")
    raw = path.read_bytes()
    requests = source.indexed(path, "custom_id")
    bindings = read(root / (lane + "-bindings.json"))
    cases = source.indexed(root / (lane + "-cases.jsonl"), "custom_id")
    estimate = read(root / "summary.json")[lane]
    require(
        requests.keys() == cases.keys() == bindings.keys() and len(requests) == estimate["requests"],
        "COVERAGE",
    )
    batch.capacity(len(raw), len(requests), estimate["estimatedInputTokens"])
    evidence = source.indexed(root / "provenance.jsonl")
    for uid, req in requests.items():
        x = cases[uid]
        binding = bindings[uid]
        ids = x["ids"]
        require(
            not x.get("holds") and not x["estimate"]["failures"] and (x["second"] or lane == "additional"),
            "INELIGIBLE",
        )
        members = {o: evidence[o]["member"] for o in ids}
        endpoints = {o: evidence[o]["endpoint"] for o in ids}
        keys = sorted({tuple(sorted(v["ids"])) for v in x["scopes"]})
        original = req["body"]
        body, a, sources = p.component.request(ids, keys, endpoints, members, original)
        refs = replay.bind(json.loads(body["input"]), a, sources, evidence)
        if x["second"]:
            body = p.final.final_body(body, a, x["protected"], [])
        require(
            body == original
            and source.r.token(body) == x["bodySha256"]
            and body["model"] == "gpt-6.1-sol"
            and body["reasoning"]["effort"] == "medium"
            and body["max_output_tokens"] == x["estimate"]["outputCap"]
            and req == dict(custom_id=uid, method="POST", url="/v1/responses", body=body),
            "BODY_DRIFT",
        )
        require(
            binding
            == dict(
                aliases=a,
                sources=sources,
                evidence=refs,
                members=members,
                priorMappings=x["prior"],
                protectedMemberships=x["protected"],
                priorTargets=binding["priorTargets"],
            )
            and sorted(binding["priorTargets"]) == sorted(x["prior"])
            and all(set(group) <= set(ids) for group in binding["priorTargets"].values()),
            "BINDING_DRIFT",
        )
    return b.Plan(raw, requests, bindings, estimate)


def validate(out, plan, results):
    """Keep provider outcomes, native partition judgments and optional leads separate."""
    (out / "execution").mkdir()
    (out / "bindings").mkdir()
    units = []
    usage, leads, assignments = Counter(), Counter(), Counter()
    for uid, request in plan.requests.items():
        binding = plan.bindings[uid]
        w.live.save(out / "bindings" / (uid + ".json"), binding)
        row = results.get(uid)
        unit = dict(
            unitID=uid,
            providerStatus="missing",
            partitionStatus="not_run",
            requestBodySha256=source.r.token(request["body"]),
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
            incompleteDetails=response.get("incomplete_details"),
        )
        for k in ("input_tokens", "output_tokens", "total_tokens"):
            count = (response.get("usage") or {}).get(k)
            if type(count) is int:
                usage[k] += count
        if row.get("error") or response.get("error") or wrapper.get("status_code") != 200:
            unit.update(providerStatus="provider_error", error=row.get("error") or response.get("error"))
            continue
        validator = p.final if request["body"]["instructions"] == p.final.INSTRUCTIONS else p.component
        report = validator.process(out, uid, request["body"], response)
        unit.update(
            providerStatus=response.get("status", "unknown"),
            partitionStatus=report["status"],
            reasons=report.get("partitionReasons"),
            error=report.get("error"),
            leadFieldValid=report.get("leadFieldValid"),
            unresolved=report.get("mechanicallyUnresolved"),
            supersessions=report.get("supersessions"),
        )
        leads.update(x["status"] for x in report.get("relationLeads", []))
        assignments.update(x["status"] for x in report.get("assignments", []))
    source.emit(out / "unit-summaries.jsonl", units)
    return dict(
        received=len(results),
        usage=usage,
        providerOutcomes=Counter(x["providerStatus"] for x in units),
        partitions=Counter(x["partitionStatus"] for x in units),
        assignmentStatus=assignments,
        relationLeads=leads,
        identityApprovals=0,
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


def run(lane, action):
    """Seal the original bytes and serialize all operations on one execution authority."""
    plan = workload(lane)
    root = DEST / lane
    digest = replay.digest(plan.raw)
    manifest = dict(
        version="partition-batch/1",
        lane=lane,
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
                b.__file__,
                p.component.__file__,
                p.final.__file__,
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
    parser.add_argument("lane", choices=LANES)
    parser.add_argument("action", choices=("prepare", "status", "verify", *batch.ONLINE))
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if args.action in batch.ONLINE and not args.execute:
        parser.error("network operations require --execute")
    result = run(args.lane, args.action)
    print(json.dumps(result, sort_keys=True, indent=2))
    if args.action in ("collect", "verify") and (
        "providerOutcomes" not in result or result["providerOutcomes"]["missing"]
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
