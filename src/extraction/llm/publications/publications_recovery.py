"""Private, resumable Step 13 recovery. Only live, submit-all and collect may contact OpenAI."""
from __future__ import annotations

import argparse
import fcntl
import json
import re
from jsonschema import ValidationError
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import recovery_plan as plan
from . import recovery_retry as retry
from .batch_transport import BatchAPI, HTTPFailure, decode
from .batch_recovery import nonexecution, nonexecution_outcome
from .recovery_plan import OUT, ROOT, MODEL, base, batch, canonical_json, read, require, save, sha

LIMITS = dict(tpm=4_000_000, rpm=10_000, batch=200_000_000, operational=180_000_000)
STAGES = ("classify", "extract", "retry")


def personal_key(path: Path) -> str:
    """Read one literal personal credential. No environment, interpolation or fallback."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("ANDRES_API_KEY unavailable")
    lines = [
        line
        for line in path.read_text().splitlines()
        if re.match(r"^\s*(?:export\s+)?ANDRES_API_KEY\b", line)
    ]
    match = (
        re.fullmatch(
            r"""\s*(?:export\s+)?ANDRES_API_KEY\s*=\s*(['"]?)([A-Za-z0-9._-]+)\1\s*(?:#.*)?""", lines[0]
        )
        if len(lines) == 1
        else None
    )
    require(match is not None, "ANDRES_API_KEY missing, ambiguous or malformed")
    return match[2]


def sealed(path: Path, value=None) -> dict:
    """Keep a separate checksum alongside each immutable stage index."""
    if value is not None:
        digest = save(path, value)
        save(path.with_suffix(".sha256"), digest)
    require(sha(path.read_bytes()) == read(path.with_suffix(".sha256")), "INDEX_DRIFT")
    return read(path)


def load_item(folder: Path, item: dict) -> dict:
    """Check the private semantic request and binding before use."""
    path = folder / "requests" / (item["id"] + ".json")
    require(sha(path.read_bytes()) == item["digest"], "REQUEST_DRIFT")
    return read(path)


def outcome(folder: Path, rid: str, digest: str) -> dict:
    """Resolve a verified attempt for a native retry."""
    path = folder / "outcomes" / (rid + ".json")
    require(sha(path.read_bytes()) == digest, "OUTCOME_DRIFT")
    return read(path)


def inputs(stage: str, a, units: list):
    """Prepare classification or require a complete associated export for extraction."""
    if stage == "classify":
        yield from plan.classifications(a, units)
    elif stage == "extract":
        folder = OUT / "classify"
        result = verified_result(folder)
        require(
            result.get("transport") == "synchronous"
            and result["counts"] == {"associated": len(result["outcomes"])},
            "CLASSIFIER_HOLD",
        )
        records = []
        for rid, digest in sorted(result["outcomes"].items()):
            for row in outcome(folder, rid, digest)["records"]:
                records.append(
                    dict(requestID=rid, sourceUnitID=row["classification"]["sourceUnitID"], outcome=row)
                )
        export_hash = save(
            folder / "export.json",
            dict(resultSha256=sha((folder / "result.json").read_bytes()), model=MODEL, records=records),
        )
        yield from plan.extractions(a, units, records, export_hash)
    else:
        raise ValueError("RETRY_LIVE_ONLY")


def retry_bundle(folder: Path) -> dict:
    """Resolve the single eligible attempt from the sealed extraction result."""
    parent = folder.parent / "extract"
    require(sha((parent / "result.json").read_bytes()) == retry.PARENT, "EXTRACTION_RESULT_DRIFT")
    result = verified_result(parent)
    require(result["counts"] == {"processed": 655, "retryEligible": 1}, "RETRY_POPULATION")
    prior = outcome(parent, retry.RID, result["outcomes"][retry.RID])
    original = read(parent / "requests" / (retry.RID + ".json"))
    return retry.bundle(original, prior)


def prepare_retry(folder: Path) -> dict:
    """Use the normal manifest join keys but never generate a retry Batch file."""
    p = retry_bundle(folder)
    digest = save(folder / "requests" / (retry.RID + ".json"), p)
    require(digest == retry.PREPARED, "RETRY_BUNDLE_DRIFT")
    item = dict(id=retry.RID, digest=digest)
    return sealed(
        folder / "manifest.json",
        dict(
            stage="retry",
            model=MODEL,
            limits=LIMITS,
            requests=1,
            jobs=[dict(digest=retry.SECOND, items=[item])],
            transport="synchronous",
            inputByteAllowance=len(canonical_json(p["body"])) + 4096,
            source=sha((OUT / "source.json").read_bytes()),
            parentResult=retry.PARENT,
            generationBudgetException=p["generationBudgetException"],
        ),
    )


def retry_live(folder: Path, m: dict, a, key: str) -> None:
    """Stop on prior Batch evidence or an unanswered POST, even after interruption."""
    require(folder == OUT / "retry" and m.get("transport") == "synchronous", "RETRY_LIVE_ONLY")
    require(
        all(x.name in ("requests", "live", "outcomes") for x in folder.iterdir() if x.is_dir())
        and not any(folder.glob("*.jsonl")),
        "RETRY_BATCH_STATE",
    )
    p = load_item(folder, m["jobs"][0]["items"][0])
    require(
        sha(canonical_json(p) + b"\n") == retry.PREPARED
        and canonical_json(p) == canonical_json(retry_bundle(folder)),
        "RETRY_BUNDLE_DRIFT",
    )
    state = folder / "live" / retry.RID
    manifest = sha((folder / "manifest.json").read_bytes())
    intent = dict(manifest=manifest, exception=p["generationBudgetException"])
    raw = state / "response.json"
    if not state.exists():
        require(
            not any(folder.glob("result.*")) and not (folder / "outcomes").exists(), "MISSING_LIVE_EVIDENCE"
        )
        save(state / "intent.json", intent)
        try:
            payload = retry.post(key, canonical_json(p["body"]))
        except base.provider.OpenAIHTTPError as exc:
            save(state / "http-error.json", exc.diagnostic)
            raise
        save(state / "response.sha256", save(raw, payload))
    require((state / "response.sha256").exists(), "UNCERTAIN_RETRY_RECONCILE")
    require(
        read(state / "intent.json") == intent and sha(raw.read_bytes()) == read(state / "response.sha256"),
        "RETRY_RECEIPT_DRIFT",
    )
    result = retry.process(a, p, read(raw))
    result["delivery"]["responseSha256"] = read(state / "response.sha256")
    digest = save(folder / "outcomes" / (retry.RID + ".json"), result)
    sealed(
        folder / "result.json",
        dict(
            manifest=manifest,
            outcomes={retry.RID: digest},
            transport="synchronous",
            counts={result["delivery"]["disposition"]: 1},
            usagePricedUSD=result["delivery"]["cost"]["estimatedUSD"],
            unknownUsage=0,
        ),
    )
    require(result["processable"], "FINAL_ATTEMPT_HELD")


def prepare(stage: str, a) -> dict:
    """Seal complete Batch files, including exact bindings for each custom ID."""
    units = plan.inventory(a)
    folder = OUT / stage
    if stage == "retry":
        return prepare_retry(folder)
    jobs = []
    lines = bytearray()
    items = []
    seen = set()
    covered = []
    allowance = 0

    def flush():
        """Commit a content-addressed shard before publishing the plan."""
        if items:
            digest = sha(lines)
            save(folder / (digest + ".jsonl"), bytes(lines))
            jobs.append(dict(digest=digest, items=list(items)))
            lines.clear()
            items.clear()

    for p in inputs(stage, a, units):
        b = p["body"]
        binding = p["binding"]
        rid = binding["requestID"]
        require(
            rid not in seen
            and b["model"] == MODEL
            and b["reasoning"] == {"effort": "medium"}
            and b["store"] is False
            and b["max_output_tokens"] == (4096 if stage == "classify" else 32768)
            and b["text"]["format"]["strict"] is True
            and "tools" not in b,
            "REQUEST_CONFIG",
        )
        seen.add(rid)
        if stage == "classify":
            covered.extend(s["sourceUnitID"] for s in binding["sources"])
        else:
            covered.append(binding["passIdentity"])
            if len(seen) % 50 == 0:
                print(f"Prepared {len(seen)} {stage} requests", flush=True)
        digest = save(folder / "requests" / (rid + ".json"), p)
        cid = sha(canonical_json([stage, rid, digest]))
        line = canonical_json(dict(custom_id=cid, method="POST", url="/v1/responses", body=b)) + b"\n"
        require(len(line) <= batch.MAX_BYTES, "OVERSIZE_REQUEST")
        if len(lines) + len(line) > batch.MAX_BYTES or len(items) >= batch.MAX_REQUESTS:
            flush()
        items.append(dict(id=rid, digest=digest, custom_id=cid))
        lines.extend(line)
        allowance += len(line) + 4096
    flush()
    if stage == "classify":
        require(
            Counter(covered) == Counter(u["sourceUnitID"] for u in units if u["requestEligible"]),
            "UNIT_COVERAGE",
        )
    elif stage == "extract":
        require(
            Counter(covered)
            == Counter(m["passIdentity"] for r in read(OUT / "routing.json") for m in r["menus"]),
            "PASS_COVERAGE",
        )
    require(allowance <= LIMITS["operational"], "BATCH_CAPACITY")
    manifest = dict(
        stage=stage,
        model=MODEL,
        limits=LIMITS,
        requests=len(seen),
        jobs=jobs,
        inputByteAllowance=allowance,
        source=sha((OUT / "source.json").read_bytes()),
        classifierModelSubstitution={"from": "gpt-5.6-sol", "to": MODEL},
        historicalParent=base.PARENT_SHA,
    )
    if stage != "classify":
        manifest["parentResult"] = sha((OUT / STAGES[STAGES.index(stage) - 1] / "result.json").read_bytes())
    if stage == "extract":
        manifest["routingSha256"] = sha((OUT / "routing.json").read_bytes())
        manifest["classificationExportSha256"] = sha((OUT / "classify/export.json").read_bytes())
    return sealed(folder / "manifest.json", manifest)


def manifest_for(folder: Path) -> dict:
    """Verify the local plan and all dispatch bytes before the first mutation."""
    m = sealed(folder / "manifest.json")
    require(
        m["stage"] == folder.name
        and m["limits"] == LIMITS
        and m["model"] == MODEL
        and m["source"] == sha((OUT / "source.json").read_bytes())
        and m["inputByteAllowance"] <= LIMITS["operational"],
        "PLAN_DRIFT",
    )
    require(
        sha((OUT / "units.jsonl").read_bytes()) == read(OUT / "source.json")["inventorySha256"], "UNITS_DRIFT"
    )
    if folder.name == "extract":
        require(
            m["routingSha256"] == sha((OUT / "routing.json").read_bytes())
            and m["classificationExportSha256"] == sha((OUT / "classify/export.json").read_bytes()),
            "ROUTING_DRIFT",
        )
    if folder.name != "classify":
        parent = OUT / STAGES[STAGES.index(folder.name) - 1]
        verified_result(parent)
        require(m["parentResult"] == sha((parent / "result.json").read_bytes()), "PARENT_DRIFT")
    if folder.name == "retry":
        require(
            m.get("transport") == "synchronous"
            and m["requests"] == 1
            and len(m["jobs"]) == 1
            and [i["id"] for i in m["jobs"][0]["items"]] == [retry.RID],
            "RETRY_MANIFEST",
        )
        load_item(folder, m["jobs"][0]["items"][0])
        return m
    for job in m["jobs"]:
        require(sha((folder / (job["digest"] + ".jsonl")).read_bytes()) == job["digest"], "SHARD_DRIFT")
        for i in job["items"]:
            load_item(folder, i)
    return m


def verified_result(folder: Path) -> dict:
    """Prohibit downstream preparation from partial or mismatched results."""
    m = manifest_for(folder)
    result = sealed(folder / "result.json")
    require(
        result["manifest"] == sha((folder / "manifest.json").read_bytes())
        and set(result["outcomes"]) == {i["id"] for j in m["jobs"] for i in j["items"]},
        "RESULT_COVERAGE",
    )
    return result


def submit(api: BatchAPI, folder: Path, digest: str) -> None:
    """Never repeat an uncertain POST. Resume acknowledged uploads and skip existing jobs."""
    require(folder.name != "classify", "CLASSIFICATION_LIVE_ONLY")
    require(folder.name != "retry", "RETRY_LIVE_ONLY")
    state = folder / digest
    meta = dict(recovery=digest, stage=folder.name)
    upload = state / "upload.json"
    created = state / "created.json"
    if (state / "terminal.json").exists() or (folder / "result.json").exists():
        require(created.exists(), "MISSING_SUBMISSION_EVIDENCE")
    if not upload.exists():
        require(
            not (state / "upload-intent.json").exists()
            and not created.exists()
            and not (state / "create-intent.json").exists(),
            "UNCERTAIN_UPLOAD",
        )
        save(state / "upload-intent.json", meta)
        save(upload, api.upload(folder / (digest + ".jsonl")))
    require(read(state / "upload-intent.json") == meta, "UPLOAD_DRIFT")
    file_id = read(upload)["id"]
    require(isinstance(file_id, str) and file_id, "FILE_ID")
    intent = dict(file=file_id, metadata=meta)
    if not created.exists():
        require(not (state / "create-intent.json").exists(), "UNCERTAIN_BATCH_CREATION")
        save(state / "create-intent.json", intent)
        save(created, api.create(file_id, meta))
    receipt = read(created)
    require(
        read(state / "create-intent.json") == intent
        and receipt["input_file_id"] == file_id
        and receipt["metadata"] == meta
        and receipt["id"],
        "ACK_DRIFT",
    )


def download(api: BatchAPI, folder: Path, job: dict):
    """Poll once and retain exact terminal provider files before interpreting any row."""
    state = folder / job["digest"]
    if not (state / "created.json").exists():
        return None
    ack = read(state / "created.json")
    terminal = state / "terminal.json"
    if not terminal.exists():
        response = api.retrieve(ack["id"])
        if response["status"] not in batch.TERMINAL:
            return None
        save(terminal, response)
    receipt = read(terminal)
    require(
        receipt["id"] == ack["id"]
        and receipt["input_file_id"] == ack["input_file_id"] == read(state / "upload.json")["id"]
        and receipt["metadata"] == dict(recovery=job["digest"], stage=folder.name),
        "BATCH_BINDING",
    )
    rows = {}
    for field in ("output_file_id", "error_file_id"):
        if not receipt.get(field):
            continue
        path = state / (field + ".jsonl")
        if not path.exists():
            save(path.with_suffix(".sha256"), save(path, api.content(receipt[field])))
        data = path.read_bytes()
        require(sha(data) == read(path.with_suffix(".sha256")), "PROVIDER_FILE_DRIFT")
        for line in data.splitlines():
            row = decode(line)
            require(row["custom_id"] not in rows, "DUPLICATE_RESPONSE")
            rows[row["custom_id"]] = row
    require(set(rows) == {i["custom_id"] for i in job["items"]}, "INCOMPLETE_BATCH_RECONCILE")
    return ack["id"], rows


def associate(a, p: dict, response: dict) -> dict:
    """Run the original model-bound validator and exact v0.3 unit association."""
    a.paired.rebind(base.provider.validate_provider_response, REQUESTED_MODEL=MODEL)(response)
    obj = decode(base.provider.extract_model_output(response))
    binding = p["binding"]
    require(binding["requestBodySha256"] == sha(canonical_json(p["body"])), "CLASSIFIER_BINDING")
    return a.classifier.associate(obj, binding, sha(canonical_json(binding)), a.schema)


def live(api: BatchAPI, folder: Path, m: dict, a, workers: int = 4) -> None:
    """Resume sealed synchronous requests under the existing exclusive writer lock."""
    require(folder.name == "classify" and 1 <= workers <= 16, "LIVE_CONFIGURATION")
    require(not any((folder / j["digest"]).exists() for j in m["jobs"]), "CLASSIFIER_BATCH_STATE")
    items = [i for j in m["jobs"] for i in j["items"]]
    manifest = sha((folder / "manifest.json").read_bytes())
    require(len({i["id"] for i in items}) == len(items) == m["requests"], "LIVE_COVERAGE")
    live_root = folder / "live"
    finished = (folder / "result.json").exists() or (folder / "result.sha256").exists()
    ready, saved = [], []
    for item in items:
        rid = item["id"]
        state = live_root / rid
        if state.exists():
            require((state / "response.sha256").exists(), "UNCERTAIN_LIVE_REQUEST")
            saved.append(item)
        else:
            require(
                not finished and not (folder / "outcomes" / (rid + ".json")).exists(), "MISSING_LIVE_EVIDENCE"
            )
            ready.append(item)

    def classify(item: dict) -> tuple:
        """Bind an intent before one POST. Only a checksummed response permits local recovery."""
        rid = item["id"]
        state = live_root / rid
        p = load_item(folder, item)
        data = canonical_json(p["body"])
        require(
            p["binding"]["requestID"] == rid
            and p["binding"]["requestBodySha256"] == sha(data)
            and p["body"]["model"] == MODEL,
            "LIVE_BINDING",
        )
        intent = dict(
            manifest=manifest, requestID=rid, preparedSha256=item["digest"], transport="synchronous"
        )
        raw = state / "response.json"
        if not state.exists():
            save(state / "intent.json", intent)
            try:
                payload = api.request("POST", "/responses", data)
            except HTTPFailure as exc:
                save(state / "http-error.json", exc.evidence)
                raise
            save(state / "response.sha256", save(raw, payload))
        require(
            read(state / "intent.json") == intent
            and sha(raw.read_bytes()) == read(state / "response.sha256"),
            "LIVE_RESPONSE_DRIFT",
        )
        response = read(raw)
        cost = a.paired.usage_cost(response, base.PRICING)
        try:
            require(response.get("service_tier") == "default", "CLASSIFIER_TIER")
            require(cost["estimatedUSD"] is not None, "UNKNOWN_USAGE")
            result = associate(a, p, response)
        except (ValueError, base.provider.OpenAIProviderError, ValidationError) as exc:
            save(
                state / "hold.json",
                dict(reason=type(exc).__name__, cost=cost, responseSha256=read(state / "response.sha256")),
            )
            raise ValueError("CLASSIFICATION_HOLD") from None
        result["delivery"] = dict(
            transport="synchronous",
            responseSha256=read(state / "response.sha256"),
            responseID=response.get("id"),
            usage=response["usage"],
            pricing=base.PRICING,
            cost=cost,
            disposition="associated",
        )
        return rid, save(folder / "outcomes" / (rid + ".json"), result), cost["estimatedUSD"]

    outcomes = {}
    costs = {}
    # Resolve every previous response before permitting another provider call.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for group in (saved, ready):
            for offset in range(0, len(group), workers):
                for rid, digest, cost in pool.map(classify, group[offset : offset + workers]):
                    outcomes[rid] = digest
                    costs[rid] = cost
                print(f"Classification {len(outcomes)}/{len(items)} associated", flush=True)
    require(len(outcomes) == m["requests"], "INCOMPLETE_CLASSIFICATION")
    sealed(
        folder / "result.json",
        dict(
            manifest=manifest,
            outcomes=outcomes,
            counts={"associated": len(outcomes)},
            transport="synchronous",
            usagePricedUSD=sum(costs[i["id"]] for i in items),
            unknownUsage=0,
        ),
    )


def process(a, stage: str, p: dict, row: dict, batch_id: str) -> tuple:
    """Apply the frozen classifier association or original native acceptance controller."""
    if nonexecution({"row": row}):
        return "nonexecution", nonexecution_outcome({"row": row})
    if stage == "classify":
        require(not row.get("error") and row["response"]["status_code"] == 200, "CLASSIFIER_PROVIDER_HOLD")
        response = row["response"]["body"]
        require(response.get("service_tier") in ("default", "batch"), "CLASSIFIER_TIER")
        return "associated", associate(a, p, response)
    number = 2 if stage == "retry" else 1
    p["providerInput"] = p["providerInput"].encode()
    receipt = batch.response_record(row, p, a.paired, batch_id, number)
    result = batch.native_process(p, receipt, number, p.get("first"), a.paired, a.stream)
    batch.verify_outcome(p, receipt, result, number)
    return (
        "processed" if result["processable"] else "retryEligible" if result["retryEligible"] else "held"
    ), result


def collect(api: BatchAPI, folder: Path, m: dict, a) -> None:
    """Collect all submitted shards without posting. Seal only complete results."""
    require(folder.name != "retry", "RETRY_LIVE_ONLY")
    if (folder / "result.sha256").exists():
        verified_result(folder)
        return
    outcomes = {}
    counts = Counter()
    usage_usd = 0.0
    unknown = 0
    for job in m["jobs"]:
        downloaded = download(api, folder, job)
        if downloaded is None:
            continue
        batch_id, rows = downloaded
        for item in job["items"]:
            rid = item["id"]
            row = rows[item["custom_id"]]
            body = (row.get("response") or {}).get("body") or {}
            cost = a.paired.usage_cost(body, batch.PRICING)
            if not nonexecution({"row": row}):
                if cost["estimatedUSD"] is None:
                    unknown += 1
                else:
                    usage_usd += cost["estimatedUSD"]
            try:
                label, result = process(a, folder.name, load_item(folder, item), row, batch_id)
            except (ValueError, base.provider.OpenAIProviderError, ValidationError) as exc:
                if folder.name != "classify":
                    raise
                label, result = "held", dict(reason=type(exc).__name__)
            result["delivery"] = dict(
                batchID=batch_id,
                customID=item["custom_id"],
                rowSha256=sha(canonical_json(row)),
                cost=cost,
                disposition=label,
            )
            outcomes[rid] = save(folder / "outcomes" / (rid + ".json"), result)
            counts[label] += 1
    if len(outcomes) == m["requests"]:
        sealed(
            folder / "result.json",
            dict(
                manifest=sha((folder / "manifest.json").read_bytes()),
                outcomes=outcomes,
                counts=dict(counts),
                usagePricedUSD=usage_usd,
                unknownUsage=unknown,
            ),
        )


def status(folder: Path) -> dict:
    """Summarize durable local evidence only, without polling."""
    if not (folder / "manifest.json").exists():
        return dict(stage=folder.name, state="unprepared")
    m = sealed(folder / "manifest.json")
    states = Counter()
    for job in m["jobs"]:
        state = folder / job["digest"]
        states[
            next(
                (
                    name
                    for name in ("terminal", "created", "create-intent", "upload", "upload-intent")
                    if (state / (name + ".json")).exists()
                ),
                "ready",
            )
        ] += 1
    if folder.name in ("classify", "retry") and not any((folder / j["digest"]).exists() for j in m["jobs"]):
        states = Counter()
        for job in m["jobs"]:
            for item in job["items"]:
                rid = item["id"]
                state = folder / "live" / rid
                if (state / "hold.json").exists():
                    states["held"] += 1
                elif (folder / "outcomes" / (rid + ".json")).exists():
                    states["outcome" if folder.name == "retry" else "associated"] += 1
                elif (state / "response.sha256").exists():
                    states["received"] += 1
                elif state.exists():
                    states["uncertain"] += 1
                else:
                    states["ready"] += 1
    result = sealed(folder / "result.json") if (folder / "result.sha256").exists() else None
    return dict(
        stage=folder.name,
        requests=m["requests"],
        inputByteAllowance=m["inputByteAllowance"],
        jobs=dict(states),
        results=result["counts"] if result else None,
        usagePricedUSD=result["usagePricedUSD"] if result else None,
        unknownUsage=result["unknownUsage"] if result else None,
    )


def main() -> None:
    """Serialize recovery commands and isolate every write from production v1."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=STAGES)
    parser.add_argument("action", choices=("prepare", "live", "submit-all", "collect", "status"))
    parser.add_argument("--workers", type=int, choices=range(1, 17), default=4)
    args = parser.parse_args()
    if args.stage == "classify" and args.action in ("collect", "submit-all"):
        parser.error("Use classify live for synchronous classification")
    if args.stage == "retry" and args.action in ("collect", "submit-all"):
        parser.error("Use retry live for the final attempt")
    if args.action == "live" and args.stage == "extract":
        parser.error("Extraction uses Batch")
    folder = OUT / args.stage
    key = personal_key(ROOT / ".env")
    if args.action != "status":
        OUT.mkdir(parents=True, exist_ok=True)
        with (OUT / "writer.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            a = plan.authorities()
            if args.action == "prepare":
                prepare(args.stage, a)
            else:
                m = manifest_for(folder)
                api = BatchAPI(key)
                if args.action == "live":
                    plan.inventory(a)
                    if args.stage == "retry":
                        retry_live(folder, m, a, key)
                    else:
                        live(api, folder, m, a, args.workers)
                elif args.action == "submit-all":
                    plan.inventory(a)  # Recheck Markdown and canonical bindings before submission.
                    # A later shard may already have an uncertain POST from a prior run.
                    for job in m["jobs"]:
                        state = folder / job["digest"]
                        for operation in ("upload", "create"):
                            receipt = "upload.json" if operation == "upload" else "created.json"
                            require(
                                not (state / (operation + "-intent.json")).exists()
                                or (state / receipt).exists(),
                                "UNCERTAIN_BATCH_SUBMISSION",
                            )
                    total = new = created = 0
                    for index, job in enumerate(m["jobs"], 1):
                        existing = (folder / job["digest"] / "created.json").exists()
                        submit(api, folder, job["digest"])
                        total += len(job["items"])
                        if not existing:
                            new += len(job["items"])
                            created += 1
                        print(
                            f"Batch {index}/{len(m['jobs'])} acknowledged, {total}/{m['requests']} requests",
                            flush=True,
                        )
                    require(total == m["requests"], "SUBMISSION_COVERAGE")
                    print(
                        f"New submissions: {created} batches, {new} requests. Previously acknowledged: {total-new} requests.",
                        flush=True,
                    )
                else:
                    collect(api, folder, m, a)
    print(json.dumps(status(folder), sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Never echo provider bodies, validation payloads or credential-bearing errors.
        reason = (
            str(exc) if type(exc) is ValueError and re.fullmatch(r"[A-Z_]+", str(exc)) else type(exc).__name__
        )
        if isinstance(exc, FileNotFoundError):
            reason = "missing prerequisite, check previous stage status and frozen local inputs"
        elif type(exc) is ValueError and str(exc).startswith("ANDRES_API_KEY"):
            reason = "ANDRES_API_KEY unavailable or ambiguous in repository .env"
        raise SystemExit("Recovery stopped: " + reason) from None
