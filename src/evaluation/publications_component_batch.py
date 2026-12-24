"""R4.6.1 researcher-terminal Batch for the bounded, nonrepeated component readings."""
import argparse
from collections import Counter
from contextlib import redirect_stdout
from dataclasses import dataclass
import fcntl
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from src.evaluation import publications_components as source
from src.evaluation.build_step13_pre_alignment import read, require

previous = source.m.batch
batch, hashes = previous.batch, previous.hashes
w, component = source.w, source.component
replay = component.replay
DEST = w.BASE / "components-batch-extension/v1"
PARENT = "b06f089f5539eedc39c9787d2203180dfab764e856536ef42cad44e07f3d9034"
INPUT = "d3401ddbed6c90e830c7309bf66c354309e2bcfbad625032fac8e9a215ec22c1"


@dataclass
class Plan:
    """One immutable file and its local source evidence."""

    raw: bytes
    requests: dict
    bindings: dict
    estimate: dict


def workload():
    """Only the pinned bounded JSONL can enter this execution authority."""
    root = source.DEST
    require(
        Path.cwd() == batch.ROOT and all(p.resolve() == batch.ROOT / p for p in (root, DEST)), "ROOT_DRIFT"
    )
    with redirect_stdout(StringIO()):
        source.r.review.cache.verify(root, PARENT)
    raw = (root / "requests.jsonl").read_bytes()
    require(replay.digest(raw) == INPUT, "INPUT_DRIFT")
    requests = source.indexed(root / "requests.jsonl", "custom_id")
    cases = {x["custom_id"]: x for x in source.rows(root / "cases.jsonl") if x["status"] == "prepared"}
    bindings = read(root / "bindings.json")
    evidence = source.indexed(root / "provenance.jsonl")
    estimate = read(root / "summary.json")["bounded"]
    require(
        requests.keys() == cases.keys() == bindings.keys() and len(requests) == estimate["requests"] == 16,
        "COVERAGE_DRIFT",
    )
    batch.capacity(len(raw), len(requests), estimate["estimatedInputTokens"])
    for uid, request in requests.items():
        case, binding, body = cases[uid], bindings[uid], request["body"]
        aliases = binding["aliases"]
        require(
            not case["second"]
            and not case["provisionalIncidence"]
            and not case["estimate"]["failures"]
            and not any(x.get("completeStrict") for x in case["priorPresentations"]),
            "INELIGIBLE",
        )
        require(
            request == dict(custom_id=uid, method="POST", url="/v1/responses", body=body)
            and body["model"] == "gpt-6.1-sol"
            and body["reasoning"]["effort"] == "medium"
            and body["max_output_tokens"] == 16384
            and body["instructions"] == component.PROMPT
            and source.r.token(body) == case["bodySha256"],
            "REQUEST_DRIFT",
        )
        payload = json.loads(body["input"])
        keys = sorted({tuple(sorted(x["ids"])) for x in case["scopes"]})
        require(
            sorted(aliases.values()) == case["ids"]
            and binding["protectedMemberships"] == case["protected"]
            and binding["priorMappings"] == case["prior"]
            and [tuple(aliases[i] for i in group) for group in payload["candidateMemberships"]] == keys
            and binding["members"] == {o: evidence[o]["member"] for o in case["ids"]}
            and binding["evidence"] == replay.bind(payload, aliases, binding["sources"], evidence),
            "BINDING_DRIFT",
        )
    return Plan(raw, requests, bindings, estimate)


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
        report = component.process(out, uid, request["body"], response)
        unit.update(
            providerStatus=response.get("status", "unknown"),
            partitionStatus=report["status"],
            reasons=report.get("partitionReasons"),
            error=report.get("error"),
            leadFieldValid=report.get("leadFieldValid"),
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


def collect(plan, api=None):
    """Download once, then reproduce the complete results in isolated storage."""
    remote = batch.snapshot(DEST, INPUT, api)
    progress = batch.progress(remote, len(plan.requests))
    if remote["status"] not in batch.batch.TERMINAL:
        return progress
    results, files = batch.responses(DEST / INPUT, remote, plan.requests, api)
    dest = DEST / "results"
    with TemporaryDirectory(dir=DEST if api is not None else None) as tmp:
        stage = Path(tmp) / "results"
        stage.mkdir()
        summary = dict(
            validate(stage, plan, results),
            provider=progress,
            files=files,
            inputSha256=INPUT,
            terminalSha256=source.r.token(remote),
            runSha256=replay.digest((DEST / "run-manifest.json").read_bytes()),
        )
        w.live.save(stage / "summary.json", summary)
        expected = hashes(stage)
        if dest.exists():
            require(read(dest / "manifest.json") == expected == hashes(dest), "RESULT_DRIFT")
        else:
            require(api is not None, "NO_COLLECTED_RESULTS")
            w.live.save(stage / "manifest.json", expected)
            stage.rename(dest)
    return summary


def run(action):
    """Seal the original bytes and serialize all operations on one execution authority."""
    plan = workload()
    manifest = dict(
        version="component-batch/1",
        parent=PARENT,
        batchSha256=INPUT,
        requests=len(plan.requests),
        bytes=len(plan.raw),
        capacity=batch.recovery.LIMITS["operational"],
        estimate=plan.estimate,
        contracts=["component-adjudication-v1", replay.VERSION],
        code={
            Path(f).name: replay.digest(Path(f).read_bytes())
            for f in (__file__, batch.__file__, previous.__file__, component.__file__, replay.__file__)
        },
    )
    if action == "prepare":
        DEST.mkdir(parents=True, exist_ok=True)
    with (DEST / "writer.lock").open("a" if action == "prepare" else "r") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = DEST / "run-manifest.json"
        sealed = DEST / (INPUT + ".jsonl")
        if action == "prepare":
            batch.recovery.save(sealed, plan.raw)
            batch.recovery.save(path, manifest)
        require(read(path) == manifest and sealed.read_bytes() == plan.raw, "EXECUTION_DRIFT")
        if action == "submit":
            return batch.progress(batch.submit(DEST, INPUT, batch.client()), len(plan.requests))
        if action == "remote":
            return batch.progress(batch.snapshot(DEST, INPUT, batch.client()), len(plan.requests))
        if action in ("collect", "verify"):
            return collect(plan, batch.client() if action == "collect" else None)
        state = DEST / INPUT
        if (state / "created.json").exists():
            remote = batch.snapshot(DEST, INPUT)
            if (DEST / "results").exists():
                return read(DEST / "results/summary.json")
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
