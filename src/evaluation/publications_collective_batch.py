"""R4.5.1 single sealed collective Batch with native v3 and v4 replay."""
import argparse
from collections import Counter
from contextlib import redirect_stdout
from dataclasses import dataclass
import fcntl
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from src.evaluation import publications_collective as source
from src.evaluation import publications_contextual_batch as batch
from src.evaluation.build_step13_pre_alignment import read, require

replay = source.collective.replay
v3, w = replay.v3, replay.w
DEST = w.BASE / "collective-batch-extension/v1"
PARENT = "8bae00f206cdad0b4b3856ff5ad70c8072e0583bc9f0e352c91df4995ff872e8"
INPUT = "c784544e919c364dde5bdb0dddcbb9825483c3e5bb82d7121e1f56c32ff01342"


@dataclass
class Plan:
    """Verified request bytes and request-local evidence namespaces."""

    raw: bytes
    requests: dict
    aliases: dict
    sources: dict
    bindings: dict
    members: dict
    protected: set
    estimate: dict


def workload() -> Plan:
    """Verify the pinned authority, complete coverage and native source bindings offline."""
    root = source.DEST
    require(
        Path.cwd() == batch.ROOT and all(p.resolve() == batch.ROOT / p for p in (root, DEST)), "ROOT_DRIFT"
    )
    with redirect_stdout(StringIO()):
        source.r.review.cache.verify(root, PARENT)
    raw = (root / "requests.jsonl").read_bytes()
    require(replay.digest(raw) == INPUT, "INPUT_DRIFT")
    requests = source.indexed(root / "requests.jsonl", "custom_id")
    units = source.indexed(root / "units.jsonl", "unitID")
    aliases = read(root / "alias-bindings.json")
    sources = read(root / "source-artifact-bindings.json")
    evidence = source.indexed(root / "occurrence-provenance.jsonl")
    estimate = read(root / "summary.json")["workload"]
    require(
        len(requests) == estimate["requests"] == 146
        and requests.keys() == units.keys() == aliases.keys() == sources.keys(),
        "UNIT_COVERAGE",
    )
    batch.capacity(len(raw), len(requests), estimate["inputTokens"])
    bindings = {}
    for uid, row in requests.items():
        body = row["body"]
        require(
            row == dict(custom_id=uid, method="POST", url="/v1/responses", body=body)
            and source.r.token(body) == units[uid]["bodySha256"]
            and sorted(aliases[uid].values()) == units[uid]["occurrenceIDs"]
            and body["model"] == "gpt-6.1-sol"
            and body["reasoning"]["effort"] == "medium"
            and body["max_output_tokens"] == 16384,
            "CONTRACT_DRIFT",
        )
        bindings[uid] = replay.bind(json.loads(body["input"]), aliases[uid], sources[uid], evidence)
    index = source.coverage.index_units({u: x["occurrenceIDs"] for u, x in units.items()})
    require(index.keys() == evidence.keys() and len(evidence) == estimate["occurrences"], "OCCURRENCE_DRIFT")
    for scope in source.rows(root / "coverage.jsonl"):
        status, ids = source.coverage.presentation(scope, index)
        require(status in ("fully_co_present", "excluded") and ids == scope["requests"], "COVERAGE_DRIFT")
    prior = source.collective.PRIOR
    hashes = read(root / "manifest.json")["inputHashes"]
    protected = set()
    for name in ("occurrence-mappings.jsonl", "historical-approvals.jsonl"):
        path = prior / name
        require(str(path) in hashes, "UNBOUND_PROTECTION")
        for row in source.rows(path):
            protected.update(row["occurrenceIDs"] if "occurrenceIDs" in row else [row["occurrenceID"]])
    require(protected.isdisjoint(evidence), "PROTECTED_SCOPE")
    return Plan(
        raw,
        requests,
        aliases,
        sources,
        bindings,
        {o: p["member"] for o, p in evidence.items()},
        protected,
        estimate,
    )


def process(out, uid, plan, row):
    """Retain whole-response failure even when independent items remain admissible."""
    body = plan.requests[uid]["body"]
    unit = dict(
        unitID=uid,
        requestBodySha256=replay.digest(w.live.encode(body)),
        originalRequest=str(source.DEST / "requests.jsonl"),
        aliasBindings=plan.aliases[uid],
        sourceBindings=plan.sources[uid],
        itemCounts={},
        decoded=False,
        providerStatus="missing",
        v3Status="not_run",
    )
    if row is None:
        return unit, []
    wrapper = row.get("response") or {}
    response = wrapper.get("body") or {}
    unit.update(
        providerRowSha256=source.r.token(row),
        responseID=response.get("id"),
        usage=response.get("usage"),
        incompleteDetails=response.get("incomplete_details"),
        httpStatus=wrapper.get("status_code"),
    )
    if row.get("error") or wrapper.get("status_code") != 200 or response.get("error"):
        unit.update(providerStatus="provider_error", error=row.get("error") or response.get("error"))
        return unit, []
    report = v3.process(out, uid, body, response)
    raw = Path("execution") / (uid + ".response.json")
    unit.update(
        providerStatus=response.get("status", "unknown"),
        v3Status=report["status"],
        strictFailure=report.get("failedRule"),
        rawResponse=str(DEST / "results" / raw),
        originalValidation=str(DEST / "results/execution" / (uid + ".validation.json")),
        rawSha256=replay.digest((out / raw).read_bytes()),
    )
    try:
        require(
            response.get("status") == "completed" and not response.get("incomplete_details"),
            "INCOMPLETE_RESPONSE",
        )
        value = w.transport.decode(w.live.provider.extract_model_output(response))
    except (ValueError, TypeError, KeyError, w.live.provider.OpenAIProviderError) as exc:
        unit["decodeError"] = str(exc)
        return unit, []
    # Match the historical replay's independent whole-response consistency check.
    try:
        v3.validate(value, body)
    except (ValueError, v3.ValidationError, KeyError, TypeError):
        complete = False
    else:
        complete = True
    require(complete == (unit["v3Status"] == "validated_hypotheses_only"), "V3_REPLAY_DRIFT")
    records, layers = replay.items_for(value, body, plan.aliases[uid], plan.bindings[uid], plan.members)
    unit.update(layers, decoded=True)
    for item in records:
        item.update(
            unitID=uid,
            rawResponse=unit["rawResponse"],
            rawSha256=unit["rawSha256"],
            v3Status=unit["v3Status"],
        )
    return unit, records


def validate(out, plan, results):
    """Run historical mechanical gates across this dispatch without adopting any decision."""
    w.live.save(out / "alias-bindings.json", plan.aliases)
    w.live.save(out / "source-artifact-bindings.json", plan.sources)
    (out / "execution").mkdir()
    units, items, usage = {}, [], Counter()
    for uid in plan.requests:
        unit, records = process(out, uid, plan, results.get(uid))
        units[uid] = unit
        items.extend(records)
        for field in ("input_tokens", "output_tokens", "total_tokens"):
            amount = (unit.get("usage") or {}).get(field)
            if type(amount) is int:
                usage[field] += amount
    require(
        sum(sum(u["itemCounts"].values()) for u in units.values())
        == len(items)
        == len({source.collective.ref(x) for x in items}),
        "ITEM_ACCOUNTING",
    )
    # Unknown aliases stay in the ledger as failures, never in a membership index.
    known = (x for x in items if None not in x["occurrenceIDs"] and isinstance(x["modelItem"], dict))
    _, strict, _, opposition = source.collective.collective_index(known, units)
    for item in items:
        flags, permitted = replay.reconciliation_gate(item, plan.protected, strict, opposition)
        item.update(
            reconciliationFlags=flags, downstreamPolicyEvaluationPermitted=permitted, canonicalApproved=False
        )
    source.emit(out / "unit-summaries.jsonl", units.values())
    source.emit(out / "item-ledger.jsonl", items)
    return dict(
        received=len(results),
        usage=usage,
        responsesWithUsage=sum(isinstance(u.get("usage"), dict) for u in units.values()),
        wholeFailures=Counter(u["strictFailure"] for u in units.values() if u.get("strictFailure")),
        providerOutcomes=Counter(u["providerStatus"] for u in units.values()),
        wholeResponses=Counter(u["v3Status"] for u in units.values()),
        decoded=sum(u["decoded"] for u in units.values()),
        itemStatus=Counter(x["status"] for x in items),
        itemsByCategory={
            c: dict(Counter(x["status"] for x in items if x["category"] == c))
            for c in sorted({x["category"] for x in items})
        },
        admissibleFromRejected=sum(
            x["v3Status"] == "invalid_or_incomplete" and x["status"] == replay.VALID for x in items
        ),
        identityApprovals=0,
    )


def hashes(root):
    """Hash the replay including native response, validation and resolved files."""
    return {
        str(p.relative_to(root)): replay.digest(p.read_bytes())
        for p in root.rglob("*")
        if p.is_file() and p != root / "manifest.json"
    }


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
        version="collective-batch/1",
        parent=PARENT,
        batchSha256=INPUT,
        requests=len(plan.requests),
        bytes=len(plan.raw),
        capacity=batch.recovery.LIMITS["operational"],
        estimate=plan.estimate,
        contracts=[v3.VERSION, replay.VERSION],
        code={
            Path(f).name: replay.digest(Path(f).read_bytes())
            for f in (__file__, batch.__file__, v3.__file__, replay.__file__)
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
