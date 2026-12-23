"""R4.4.1 single, fixed contextual Batch. No token service or semantic retries."""
import argparse
from collections import Counter
from contextlib import redirect_stdout
import fcntl
from io import StringIO
from types import SimpleNamespace
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from src.evaluation import publications_reconciliation as source
from src.evaluation.build_step13_pre_alignment import read, require
from src.extraction.llm.publications import publications_recovery as recovery

workflow = source.workflow
batch = recovery.batch
ROOT = recovery.ROOT
DEST = workflow.BASE / "contextual-batch-extension/v1"
PARENT = "b6cd03f0f7889679726e53623e6d3820677f7a25dbc25416f9d4b0451cd638c5"
INPUT = "b62390f3ba26e23460be762ade5f13a12098613bf72076b0b4347aaca297f83e"
ONLINE = ("submit", "remote", "collect")


def capacity(size: int, count: int, estimate: int) -> None:
    """Reserve conservatively at one token per serialized byte, with no provider counts."""
    require(0 < count <= batch.MAX_REQUESTS and 0 < size <= batch.MAX_BYTES, "FILE_LIMIT")
    require(0 < estimate <= size <= recovery.LIMITS["operational"], "LOCAL_CAPACITY")


def workload():
    """Reproduce all bodies, local aliases and sources against the frozen v0.1.8 contract."""
    require(
        Path.cwd() == ROOT and source.DEST.resolve() == ROOT / source.DEST and DEST.resolve() == ROOT / DEST,
        "ROOT_DRIFT",
    )
    with redirect_stdout(StringIO()):
        source.review.cache.verify(source.DEST, PARENT)

    def pin(path, expected):
        """Read only historical, hash-bound inputs."""
        source.run.base.check(path, expected)
        return path

    spec, _, _ = source.contract(pin)
    raw = (source.DEST / "requests.jsonl").read_bytes()
    require(recovery.sha(raw) == INPUT, "INPUT_DRIFT")
    requests = source.indexed(source.DEST / "requests.jsonl", "custom_id")
    units = source.indexed(source.DEST / "units.jsonl", "unitID")
    aliases = read(source.DEST / "alias-bindings.json")
    sources = read(source.DEST / "source-artifact-bindings.json")
    evidence = source.indexed(source.DEST / "occurrence-provenance.jsonl")
    require(
        len(requests) == 204 and requests.keys() == units.keys() == aliases.keys() == sources.keys(),
        "UNIT_COVERAGE",
    )
    for uid, row in requests.items():
        unit = units[uid]
        body, a, s = source.body_for(unit["occurrenceIDs"], evidence, spec)
        require(
            row == dict(custom_id=uid, method="POST", url="/v1/responses", body=body)
            and source.token(body) == unit["bodySha256"]
            and a == aliases[uid]
            and s == sources[uid],
            "UNIT_DRIFT",
        )
    bodies = Counter(x["bodySha256"] for x in units.values())
    require(
        Counter(bodies.values()) == {1: 198, 2: 3}
        and len({tuple(x["occurrenceIDs"]) for x in units.values()}) == 204,
        "DISTINCT_BINDINGS",
    )
    work = read(source.DEST / "summary.json")["workload"]
    capacity(len(raw), len(requests), work["estimatedInputTokens"])
    return requests, aliases, raw, work


def client():
    """Read only the personal credential from the ignored repository file."""
    return recovery.BatchAPI(recovery.personal_key(ROOT / ".env"))


def check_upload(root, digest, upload):
    """Check acknowledged filename and length before creating a Batch."""
    path = root / (digest + ".jsonl")
    require(
        upload["filename"] == path.name and upload["bytes"] == path.stat().st_size and upload["id"],
        "UPLOAD_DRIFT",
    )


def acknowledgment(root, digest):
    """Require both durable intents and a matching provider acknowledgment."""
    state = root / digest
    upload = read(state / "upload.json")
    check_upload(root, digest, upload)
    ack = read(state / "created.json")
    meta = dict(recovery=digest, stage=root.name)
    require(
        read(state / "upload-intent.json") == meta
        and read(state / "create-intent.json") == dict(file=upload["id"], metadata=meta)
        and ack["input_file_id"] == upload["id"]
        and ack["metadata"] == meta
        and ack["id"]
        and ack["endpoint"] == "/v1/responses",
        "ACK_DRIFT",
    )
    return ack


def submit(root, digest, api):
    """Reuse Publications intent transitions without repacking the contextual requests."""
    state = root / digest
    source.run.base.check(root / (digest + ".jsonl"), digest)
    if (state / "created.json").exists() or (root / "results").exists() or (state / "terminal.json").exists():
        return acknowledgment(root, digest)
    require(not (state / "create-intent.json").exists(), "UNCERTAIN_BATCH_CREATION")
    if (state / "upload.json").exists():
        check_upload(root, digest, read(state / "upload.json"))
    else:
        require(not (state / "upload-intent.json").exists(), "UNCERTAIN_UPLOAD")
    for job in api.listing("batches"):
        require((job.get("metadata") or {}).get("recovery") != digest, "REMOTE_DUPLICATE")
        require(job["status"] in batch.TERMINAL, "ACTIVE_BATCH_STOP")

    def checked_upload(path):
        """Gate creation on the acknowledged file metadata."""
        result = api.upload(path)
        check_upload(root, digest, result)
        return result

    recovery.submit(SimpleNamespace(upload=checked_upload, create=api.create), root, digest)
    return acknowledgment(root, digest)


def progress(remote, count):
    """Keep remote completion distinct from native validation."""
    result = dict(batchID=remote["id"], status=remote["status"], requests=count)
    counts = remote.get("request_counts")
    if counts:
        done, failed = counts["completed"], counts["failed"]
        require(
            counts["total"] in (0, count) and min(done, failed) >= 0 and done + failed <= count,
            "REMOTE_COUNTS",
        )
        result.update(completed=done, failed=failed, pending=count - done - failed)
    return result


def snapshot(root, digest, api=None):
    """Pin terminal state once and never use a network fallback during verification."""
    ack = acknowledgment(root, digest)
    path = root / digest / "terminal.json"
    latest = path.with_name("progress.json")
    if path.exists():
        remote = read(path)
    elif api is None:
        remote = read(latest) if latest.exists() else ack
    else:
        remote = api.retrieve(ack["id"])
    require(all(remote[k] == ack[k] for k in ("id", "metadata", "input_file_id", "endpoint")), "REMOTE_DRIFT")
    if remote["status"] in batch.TERMINAL:
        require(api is not None or path.exists(), "COLLECT_FIRST")
        if api is not None:
            recovery.save(path, remote)
    else:
        require(not path.exists(), "TERMINAL_DRIFT")
        if api is not None:
            batch.replace_atomic(latest, workflow.live.encode(remote) + b"\n")
    return remote


def responses(state, remote, requests, api):
    """Persist both authentic files before joining exclusively on custom_id."""
    files = {}
    for field in ("output_file_id", "error_file_id"):
        fid = remote.get(field)
        if not fid:
            continue
        path = state / (field + ".jsonl")
        seal = path.with_suffix(".sha256")
        if not seal.exists():
            require(api is not None, "MISSING_PROVIDER_FILE")
            recovery.save(seal, recovery.save(path, api.content(fid)))
        source.run.base.check(path, read(seal))
        files[path] = read(seal)
    results = {}
    seen = set()
    for path in files:
        for line in path.read_bytes().splitlines():
            row = recovery.decode(line)
            uid = row["custom_id"]
            require(uid in requests and uid not in results, "UNKNOWN_OR_DUPLICATE_CUSTOM_ID")
            response_id = ((row.get("response") or {}).get("body") or {}).get("id")
            if response_id:
                require(response_id not in seen, "DUPLICATE_RESPONSE")
                seen.add(response_id)
            results[uid] = row
    return results, {p.name: h for p, h in files.items()}


def validate(out, requests, aliases, results):
    """Run the original contextual processor in isolation, preserving independent bindings."""
    workflow.live.save(out / "alias-bindings.json", aliases)
    execution = out / "execution"
    execution.mkdir()
    states = Counter()
    usage = Counter()
    with (out / "outcomes.jsonl").open("xb") as stream:
        for uid, request in requests.items():
            row = results.get(uid)
            status = "missing"
            response = {}
            if row is not None:
                wrapper = row.get("response") or {}
                response = wrapper.get("body") or {}
                for field in ("input_tokens", "output_tokens", "total_tokens"):
                    amount = (response.get("usage") or {}).get(field)
                    if type(amount) is int:
                        usage[field] += amount
                if row.get("error") or wrapper.get("status_code") != 200 or response.get("error"):
                    status = "provider_error"
                else:
                    report = workflow.process(out, uid, request["body"], response)
                    status = (
                        report["status"] if response.get("status") == "completed" else "incomplete_or_failed"
                    )
            states[status] += 1
            stream.write(
                workflow.live.encode(
                    dict(
                        custom_id=uid,
                        status=status,
                        responseID=response.get("id"),
                        usage=response.get("usage"),
                        providerRowSha256=source.token(row) if row is not None else None,
                        bodySha256=source.token(request["body"]),
                        aliasesSha256=source.token(aliases[uid]),
                    )
                )
                + b"\n"
            )
    return dict(validation=states, usage=usage, received=len(results), identityApprovals=0)


def collect(root, digest, requests, aliases, api=None):
    """Publish a complete terminal accounting atomically, or replay it read-only."""
    remote = snapshot(root, digest, api)
    status = progress(remote, len(requests))
    if remote["status"] not in batch.TERMINAL:
        return status
    results, files = responses(root / digest, remote, requests, api)
    dest = root / "results"
    with TemporaryDirectory(dir=root if api is not None else None) as tmp:
        stage = Path(tmp) / "results"
        stage.mkdir()
        summary = dict(
            validate(stage, requests, aliases, results),
            provider=status,
            files=files,
            inputSha256=digest,
            terminalSha256=source.token(remote),
        )
        workflow.live.save(stage / "summary.json", summary)

        def hashes(folder):
            """Recheck every native output including failures and resolved aliases."""
            return {
                str(p.relative_to(folder)): recovery.sha(p.read_bytes())
                for p in folder.rglob("*")
                if p.is_file() and p != folder / "manifest.json"
            }

        expected = hashes(stage)
        if dest.exists():
            require(read(dest / "manifest.json") == expected == hashes(dest), "RESULT_DRIFT")
        else:
            require(api is not None, "NO_COLLECTED_RESULTS")
            workflow.live.save(stage / "manifest.json", expected)
            stage.rename(dest)
    return summary


def run(action: str) -> dict:
    """Lock one fixed execution root and refuse drift before any provider operation."""
    requests, aliases, raw, work = workload()
    manifest = dict(
        version="contextual-batch/1",
        parent=PARENT,
        batchSha256=INPUT,
        bytes=len(raw),
        requests=len(requests),
        capacity=recovery.LIMITS["operational"],
        estimatedInputTokens=work["estimatedInputTokens"],
        estimatedBatchUSD=work["estimatedBatchUSD"],
        implementation=recovery.sha(Path(__file__).read_bytes()),
    )
    if action == "prepare":
        DEST.mkdir(parents=True, exist_ok=True)
    with (DEST / "writer.lock").open("a" if action == "prepare" else "r") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = DEST / "run-manifest.json"
        batchfile = DEST / (INPUT + ".jsonl")
        if action == "prepare":
            recovery.save(batchfile, raw)
            recovery.save(path, manifest)
        require(read(path) == manifest and batchfile.read_bytes() == raw, "EXECUTION_DRIFT")
        if action == "submit":
            return progress(submit(DEST, INPUT, client()), len(requests))
        if action == "remote":
            return progress(snapshot(DEST, INPUT, client()), len(requests))
        if action in ("collect", "verify"):
            return collect(DEST, INPUT, requests, aliases, client() if action == "collect" else None)
        state = DEST / INPUT
        if (state / "created.json").exists():
            remote = snapshot(DEST, INPUT)
            if (DEST / "results").exists():
                return read(DEST / "results/summary.json")
            return progress(remote, len(requests))
        events = ("create-intent", "upload", "upload-intent")
        return dict(
            manifest,
            localState=next((e for e in events if (state / (e + ".json")).exists()), "not_submitted"),
        )


def main():
    """Require an explicit researcher-terminal network gate."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "status", "verify", *ONLINE))
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if args.action in ONLINE and not args.execute:
        parser.error("network operations require --execute")
    result = run(args.action)
    print(json.dumps(result, sort_keys=True, indent=2))
    if args.action in ("collect", "verify") and (
        "validation" not in result or result["validation"]["missing"]
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
