"""One final Batch for the seven frozen Step 13 exceptions. No automatic resubmission."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
from collections import Counter
from functools import partial
from pathlib import Path

from jsonschema import Draft202012Validator

from src.evaluation import publications_extended as v1
from src.extraction.llm.publications import publications_recovery as run
from src.extraction.llm.publications import publication_semantic_pipeline as pipeline
from src.extraction.llm.publications.recovery_plan import (
    ROOT,
    D,
    MODEL,
    base,
    batch,
    read,
    require,
    canonical_json,
    sha,
    save,
)

WORK = D / "publications-terminal-recovery/v1"
DEST = D / "publications-extended/v2"
PLAN = "76ac6c7ee7e49dce24bc99fb889ede8d42bcf5416133e97ffc8887c47d00c8c8"
PARENT = "67f9a3e171d2997b2752ee4395dbe9bdbfaa1e21df167621b81a9d0280647b6b"
OWNERS = {"153", "180", "238", "293", "314", "20", "237"}
LIMIT = 128000
VERSION = "publications-terminal-recovery/1.0.0"
EXCEPTION = dict(
    policy=base.acceptance.POLICY_ID,
    sections=["8.1", "8.2", "8.3"],
    authorization="Researcher authorized one additional Batch submission per frozen terminal request",
    maximumAdditionalSubmissions=1,
    originalMaxOutputTokens=32768,
    maxOutputTokens=LIMIT,
)


def eligible(rows: list, exceptions: list) -> dict:
    """Admission depends solely on the frozen terminal set, never on projection yield."""
    targets = {e["requestID"]: e for e in exceptions}
    terminal = [r for r in rows if r["status"] == "terminal_review"]
    require(
        len(terminal) == len(targets) == len(exceptions) == 7
        and {r["paperID"] for r in terminal} == OWNERS
        and {r["requestID"] for r in terminal} == set(targets)
        and len({r["requestID"] for r in rows}) == len(rows),
        "TERMINAL_PARTITION",
    )
    for row in terminal:
        e = targets[row["requestID"]]
        require(
            row["population"] == "historical"
            and not {"projectionSha256", "selectedAttemptNumber"} & row.keys()
            and e["category"] == "terminal_review"
            and all(e[k] == row[k] for k in v1.FIELDS),
            "INELIGIBLE_SELECTION",
        )
    return targets


def parent() -> tuple:
    """Check immutable v1 and return the exact request and exception ledgers."""
    path = v1.DEST / "manifest.json"
    require(v1.file_hash(path) == PARENT, "V1_MANIFEST_DRIFT")
    m = run.sealed(path)
    for name, digest in m["outputs"].items():
        require(v1.file_hash(v1.DEST / name) == digest, "V1_OUTPUT_DRIFT")
    errors = v1.VERIFICATION / "exceptions.json"
    require(v1.file_hash(errors) == v1.EXCEPTIONS, "EXCEPTIONS_DRIFT")
    rows = list(map(run.decode, (v1.DEST / "requests.jsonl").read_bytes().splitlines()))
    targets = eligible(rows, read(errors))
    require(
        len(rows) == 11549 and sum(r["status"] != "terminal_review" for r in rows) == 11542, "V1_COVERAGE"
    )
    return rows, targets, m


def journal_records(targets: dict, expected: str) -> dict:
    """Read only target events while hashing the entire immutable canonical journal."""
    records = {rid: [] for rid in targets}
    digest = hashlib.sha256()
    offset = 0
    with (batch.RUN / "execution.jsonl").open("rb") as stream:
        for line in stream:
            digest.update(line)
            # Canonical requestID follows payload and precedes seq.
            rid = (
                line[-320:].rsplit(b'"requestID":"', 1)[-1].split(b'"', 1)[0].decode("ascii", errors="ignore")
            )
            if rid in targets:
                outer = run.decode(line)
                event = outer["record"]
                require(
                    event["requestID"] == rid and outer["sha256"] == sha(canonical_json(event)), "EVENT_DRIFT"
                )
                records[rid].append((offset, outer))
            offset += len(line)
    require(digest.hexdigest() == expected, "JOURNAL_DRIFT")
    return records


def amended(original: dict) -> dict:
    """Change exactly the provider ceiling. Preserve the complete scientific request."""
    body = original["body"]
    require(
        body["model"] == MODEL
        and body["reasoning"] == {"effort": "medium"}
        and body["max_output_tokens"] == 32768
        and body["store"] is False
        and body["input"] == original["providerInputUTF8"]
        and body["text"]["format"]["schema"] == original["schema"]
        and sha(canonical_json(body)) == original["binding"]["providerEnvelopeSha256"],
        "ORIGINAL_BODY_DRIFT",
    )
    return dict(body, max_output_tokens=LIMIT)


def rebuild(a, rows: list, targets: dict, m: dict) -> tuple:
    """Resolve exact journal bundles and all prior delivery records using frozen hashes."""
    originals = journal_records(targets, m["inputHashes"][v1.rel(batch.RUN / "execution.jsonl")])
    entries = {e["identity"]["requestID"]: e for e in read(batch.RUN / "run-manifest.json")["requests"]}
    items = []
    lines = []
    bundles = {}
    for row in rows:
        rid = row["requestID"]
        if rid not in targets:
            continue
        history = targets[rid]["history"]
        events = originals[rid]
        require(
            [e["record"]["event"] for _, e in events]
            == ["prepared", "token_count"] + ["receipt", "outcome"] * len(history)
            and events[-1][0] == row["byteOffset"]
            and events[-1][1]["sha256"] == row["recordSha256"],
            "HISTORY_DRIFT",
        )
        original, count, *deliveries = [e["record"]["payload"] for _, e in events]
        native = dict(original, providerInput=original["providerInputUTF8"].encode())
        batch.verify_variant(native, entries[rid], a.stream)
        require(
            original["request"]["requestID"] == original["binding"]["requestID"] == rid
            and original["binding"]["passIdentity"] == row["passIdentity"]
            and count["bodySha256"] == original["binding"]["providerEnvelopeSha256"],
            "REQUEST_BINDING",
        )
        for n, h in enumerate(history):
            receipt, out = deliveries[2 * n : 2 * n + 2]
            require(
                sha(canonical_json(receipt)) == out["receiptSha256"] == h["receiptSha256"]
                and receipt["number"] == out["number"] == h["delivery"] == n + 1
                and not out["native"]["processable"],
                "HISTORICAL_DELIVERY",
            )
        body = amended(original)
        body_hash = sha(canonical_json(body))
        number = len(history) + 1
        cid = sha(canonical_json([VERSION, PARENT, rid, number, body_hash]))
        binding = dict(original["binding"], providerEnvelopeSha256=body_hash)
        bundle = dict(
            original=original,
            body=body,
            binding=binding,
            exception=EXCEPTION,
            prior=targets[rid],
            journalEvents=[
                dict(offset=pos, event=e["record"]["event"], sha256=e["sha256"]) for pos, e in events
            ],
        )
        bundles[rid] = canonical_json(bundle) + b"\n"
        items.append(
            dict(
                id=rid,
                paperID=row["paperID"],
                custom_id=cid,
                digest=sha(bundles[rid]),
                delivery=number,
                originalBodySha256=count["bodySha256"],
                bodySha256=body_hash,
                inputTokens=count["provider"]["input_tokens"],
            )
        )
        lines.append(
            canonical_json(dict(custom_id=cid, method="POST", url="/v1/responses", body=body)) + b"\n"
        )
    data = b"".join(lines)
    tokens = sum(i["inputTokens"] for i in items)
    require(
        len(set(i["custom_id"] for i in items)) == 7
        and tokens <= run.LIMITS["operational"]
        and len(data) <= batch.MAX_BYTES,
        "BATCH_LIMIT",
    )
    manifest = dict(
        version=VERSION,
        stage=WORK.name,
        parentSha256=PARENT,
        exception=EXCEPTION,
        model=MODEL,
        requests=7,
        jobs=[dict(digest=sha(data), items=items)],
        inputTokens=tokens,
        bytes=len(data),
        policySha256=v1.file_hash(base.acceptance.POLICY_PATH),
        pricing=batch.PRICING,
    )
    return manifest, bundles, data


def prepare(write: bool) -> dict:
    """Materialize only during prepare. All other operations verify exact sealed bytes."""
    rows, targets, m = parent()
    manifest, bundles, data = rebuild(run.plan.authorities(), rows, targets, m)
    job = manifest["jobs"][0]
    require(sha(canonical_json(manifest) + b"\n") == PLAN, "SCOPED_PLAN_DRIFT")
    if write:
        for rid, raw in bundles.items():
            save(WORK / "requests" / (rid + ".json"), raw)
        save(WORK / (job["digest"] + ".jsonl"), data)
        run.sealed(WORK / "manifest.json", manifest)
    require(
        run.sealed(WORK / "manifest.json") == manifest
        and (WORK / (job["digest"] + ".jsonl")).read_bytes() == data,
        "PLAN_DRIFT",
    )
    for item in job["items"]:
        run.load_item(WORK, item)
    return manifest


def validate(a, item: dict, bundle: dict, row: dict, batch_id: str) -> dict:
    """Apply native acceptance once. Never invoke the historical retry loop."""
    original = bundle["original"]
    body = bundle["body"]
    require(
        sha(canonical_json(bundle) + b"\n") == item["digest"]
        and sha(canonical_json(body)) == item["bodySha256"]
        and row["custom_id"] == item["custom_id"]
        and canonical_json(body) == canonical_json(amended(original))
        and original["request"]["requestID"] == item["id"]
        and item["delivery"] == len(bundle["prior"]["history"]) + 1,
        "UNAUTHORIZED_DELIVERY",
    )
    number = item["delivery"]
    p = dict(
        original, body=body, binding=bundle["binding"], providerInput=original["providerInputUTF8"].encode()
    )
    receipt = batch.response_record(row, p, a.paired, batch_id, number)
    response = receipt["providerResponse"]
    delivery = dict(
        batchID=batch_id,
        customID=item["custom_id"],
        number=number,
        requestID=item["id"],
        bodySha256=item["bodySha256"],
        bundleSha256=item["digest"],
        rowSha256=sha(canonical_json(row)),
        usage=receipt["usage"],
        cost=receipt["cost"],
        providerMetadata=receipt["providerMetadata"],
    )
    out = dict(
        processable=False, retryEligible=False, productionResult=None, delivery=delivery, exception=EXCEPTION
    )
    if (
        row.get("error")
        or (row.get("response") or {}).get("status_code") != 200
        or not isinstance(response, dict)
    ):
        return dict(out, terminalReason="provider_error")
    if receipt["metadataError"] or receipt["cost"]["estimatedUSD"] is None:
        return dict(out, terminalReason="unverified_provider_metadata_or_usage")
    try:
        a.paired.rebind(base.provider.validate_provider_response, REQUESTED_MODEL=MODEL)(response)
        require(
            response.get("service_tier") in ("default", "batch")
            and response.get("max_output_tokens", LIMIT) == LIMIT,
            "RESPONSE_CONFIG",
        )
        raw = base.provider.extract_model_output(response)
    except (ValueError, base.provider.OpenAIProviderError):
        return dict(out, terminalReason="invalid_or_incomplete_response")
    bind = a.paired.rebind(pipeline.bind_response_metadata, REQUESTED_MODEL=MODEL)
    semantic = a.paired.rebind(
        pipeline.semantic_attempt, bind_response_metadata=partial(bind, max_output_tokens=LIMIT)
    )
    meta = receipt["providerMetadata"]
    q = p["request"]
    try:
        parser, _, validation, usable = semantic(
            raw, q, provider_metadata=meta, production=True, attempt_number=number
        )
    except (TypeError, KeyError, AttributeError):
        # A malformed collection can prevent native usable-output construction.
        # Only a separately demonstrated schema violation can disposition it here.
        if Draft202012Validator(p["schema"]).is_valid(run.decode(raw)):
            raise
        return dict(out, terminalReason="schema_invalid_unmaterializable", rawOutputSha256=sha(raw))
    attempt = dict(
        attemptNumber=number,
        requestInputSha256=q["requestInputSha256"],
        providerInputSha256=sha(p["providerInput"]),
        authorityBundleID=q["authorityBundleID"],
        requestedModel=MODEL,
        reasoningEffort="medium",
        maxOutputTokens=LIMIT,
        modelAuthorableSchemaSha256=sha(canonical_json(p["schema"])),
        provider=base.provider.PROVIDER_NAME,
        toolConfiguration="none",
        store=False,
        status="processed",
        parserResult=parser,
        validation=validation,
        usablePipelineOutput=usable,
        rawOutputSha256=sha(raw),
        providerResponseSha256=sha(canonical_json(response)),
        providerMetadataSha256=sha(canonical_json(meta)),
    )
    out["attempt"] = attempt
    policy = base.acceptance
    if (
        not policy._is_processable(attempt)
        or validation["envelopeStatus"] not in ("valid", "partially_valid")
        or any(f.get("severity") == "error" for f in validation.get("globalFindings", []))
    ):
        return dict(out, terminalReason="unaccepted_semantic_envelope")
    selection = policy._hash_record(
        dict(
            controllerVersion=VERSION,
            policyID=policy.POLICY_ID,
            policyVersion=policy.POLICY_VERSION,
            exception=EXCEPTION,
            priorHistorySha256=sha(canonical_json(bundle["prior"])),
            attempts=[attempt],
            selectedAttemptNumber=number,
            selectionDisposition="authorized_terminal_recovery_selected",
        ),
        "attemptSelectionHash",
    )
    out.update(
        processable=True,
        productionResult=dict(
            attemptSelection=selection,
            acceptedSemanticProjection=policy.derive_accepted_semantic_projection(selection, q),
            unresolvedIdentitySidecar=policy.derive_unresolved_identity_sidecar(selection, q),
        ),
    )
    v1.checked_outcome(p, receipt, out, number)
    return out


def receipt(job: dict) -> dict:
    """Bind the durable acknowledgment to this exact upload and create intent."""
    state = WORK / job["digest"]
    meta = dict(recovery=job["digest"], stage=WORK.name)
    uploaded = read(state / "upload.json")
    ack = read(state / "created.json")
    require(
        read(state / "upload-intent.json") == meta
        and read(state / "create-intent.json") == dict(file=uploaded["id"], metadata=meta)
        and ack["metadata"] == meta
        and ack["input_file_id"] == uploaded["id"]
        and ack["id"]
        and uploaded["filename"] == job["digest"] + ".jsonl"
        and uploaded["bytes"] == (WORK / uploaded["filename"]).stat().st_size,
        "ACK_DRIFT",
    )
    return ack


def remote(api, job: dict) -> dict:
    """Retrieve the existing job only. Never create or reconcile a missing acknowledgment by POST."""
    ack = receipt(job)
    response = api.retrieve(ack["id"])
    require(all(ack[k] == response[k] for k in ("id", "metadata", "input_file_id")), "REMOTE_DRIFT")
    return {k: response.get(k) for k in ("id", "status", "request_counts")}


def submit(api, job: dict) -> None:
    """Conservatively guard the one authorized creation under the exclusive lock."""
    state = WORK / job["digest"]
    if (
        (WORK / "outcomes").exists()
        or (WORK / "result.json").exists()
        or (state / "terminal.json").exists()
        or (DEST / "manifest.json").exists()
    ):
        receipt(job)
        return
    if (state / "upload.json").exists():
        upload = read(state / "upload.json")
        require(
            upload["filename"] == job["digest"] + ".jsonl"
            and upload["bytes"] == (WORK / upload["filename"]).stat().st_size,
            "UPLOAD_DRIFT",
        )
    run.submit(api, WORK, job["digest"])
    receipt(job)


def collect(api, job: dict, verify=False) -> dict:
    """Keep terminal provider files intact and account for every custom ID exactly once."""
    ack = receipt(job)
    state = WORK / job["digest"]
    terminal = state / "terminal.json"
    if not terminal.exists():
        require(not verify, "NO_TERMINAL_RECEIPT")
        current = api.retrieve(ack["id"])
        require(all(current[k] == ack[k] for k in ("id", "metadata", "input_file_id")), "REMOTE_DRIFT")
        if current["status"] not in batch.TERMINAL:
            return dict(status=current["status"], request_counts=current.get("request_counts"))
        save(terminal, current)
    end = read(terminal)
    require(
        end["status"] in batch.TERMINAL
        and all(end[k] == ack[k] for k in ("id", "metadata", "input_file_id")),
        "TERMINAL_DRIFT",
    )
    rows = {}
    files = {}
    response_ids = set()
    expected = {i["custom_id"] for i in job["items"]}
    for field in ("output_file_id", "error_file_id"):
        if not end.get(field):
            continue
        path = state / (field + ".jsonl")
        if not path.exists():
            require(not verify, "MISSING_PROVIDER_FILE")
            save(path.with_suffix(".sha256"), save(path, api.content(end[field])))
        data = path.read_bytes()
        require(sha(data) == read(path.with_suffix(".sha256")), "PROVIDER_FILE_DRIFT")
        files[field] = sha(data)
        for line in data.splitlines():
            row = run.decode(line)
            cid = row["custom_id"]
            require(cid in expected and cid not in rows, "UNEXPECTED_BATCH_ROW")
            response_id = ((row.get("response") or {}).get("body") or {}).get("id")
            if response_id:
                require(response_id not in response_ids, "DUPLICATE_RESPONSE")
                response_ids.add(response_id)
            rows[cid] = row
    require(set(rows) == expected or end["status"] in ("expired", "cancelled", "failed"), "INCOMPLETE_BATCH")
    a = run.plan.authorities()
    digests = {}
    costs = []
    count = 0
    for item in job["items"]:
        row = rows.get(item["custom_id"])
        bundle = run.load_item(WORK, item)
        if row is None:
            result = dict(
                processable=False,
                retryEligible=False,
                productionResult=None,
                terminalReason="no_provider_row",
                batchID=ack["id"],
                customID=item["custom_id"],
                requestID=item["id"],
            )
        else:
            result = validate(a, item, bundle, row, ack["id"])
            cost = result["delivery"]["cost"]["estimatedUSD"]
            if cost is not None:
                costs.append(cost)
        count += int(result["processable"])
        path = WORK / "outcomes" / (item["id"] + ".json")
        digest = sha(canonical_json(result) + b"\n")
        if verify:
            require(v1.file_hash(path) == digest, "OUTCOME_DRIFT")
        else:
            save(path, result)
        digests[item["id"]] = digest
    result = dict(
        manifest=v1.file_hash(WORK / "manifest.json"),
        terminalSha256=v1.file_hash(terminal),
        files=files,
        outcomes=digests,
        accepted=count,
        terminal=len(digests) - count,
        knownUSD=round(sum(costs), 9),
        unknownUsage=len(digests) - len(costs),
    )
    if verify:
        require(run.sealed(WORK / "result.json") == result, "RESULT_DRIFT")
    else:
        run.sealed(WORK / "result.json", result)
    return {k: v for k, v in result.items() if k in ("accepted", "terminal", "knownUSD", "unknownUsage")}


def merge(rows: list, results: dict) -> list:
    """Keep every v1 selection identical. Only the seven exceptions may have successors."""
    require(
        set(results) == {r["requestID"] for r in rows if r["status"] == "terminal_review"}
        and len(results) == 7,
        "V2_SELECTION_SCOPE",
    )
    extended = []
    for r in rows:
        rid = r["requestID"]
        if rid not in results:
            extended.append(r)
            continue
        native = results[rid]
        require(not native["retryEligible"], "NO_FURTHER_ATTEMPT")
        row = dict(
            requestID=rid,
            population="terminal_recovery",
            predecessor=r,
            path=v1.rel(WORK / "outcomes" / (rid + ".json")),
            recordSha256=sha(canonical_json(native) + b"\n"),
            **{k: r[k] for k in v1.FIELDS},
        )
        extended.append(
            v1.selected(row, native)
            if native["processable"]
            else dict(row, status="terminal_review", terminalReason=native["terminalReason"])
        )
    return extended


def publish(job: dict, verify: bool) -> dict:
    """Build or verify v2 only from a completed and independently revalidated local collection."""
    collect(None, job, verify=True)
    prior, _, _ = parent()
    result = run.sealed(WORK / "result.json")
    outcomes = {k: run.outcome(WORK, k, v) for k, v in result["outcomes"].items()}
    rows = merge(prior, outcomes)
    counts = v1.summarize(rows)
    coverage = counts.pop("coverage")
    require(
        counts["processable"] == 11542 + result["accepted"] and counts["requests"] == 11549, "V2_COVERAGE"
    )
    original = read(v1.DEST / "summary.json")
    summary = dict(
        extended={**original["extended"], **counts},
        parent=original,
        amendment={k: result[k] for k in ("accepted", "terminal", "knownUSD", "unknownUsage")},
        combinedKnownExtractionUSD=round(
            original["accounting"]["combinedKnownExtractionUSD"] + result["knownUSD"], 9
        ),
        finalInvoiceVerified=False,
    )
    manifest = dict(
        version="publications-extended/2.0.0",
        amendmentManifestSha256=PLAN,
        parentSha256=PARENT,
        parentPath=v1.rel(v1.DEST),
        resultSha256=v1.file_hash(WORK / "result.json"),
        resultPath=v1.rel(WORK / "result.json"),
        implementationSha256=v1.file_hash(Path(__file__)),
        exception=EXCEPTION,
        outputs={},
    )
    files = {
        "requests.jsonl": b"".join(canonical_json(r) + b"\n" for r in rows),
        "units.jsonl": (v1.DEST / "units.jsonl").read_bytes(),
        "coverage.json": coverage,
        "summary.json": summary,
    }
    for name, value in files.items():
        data = value if isinstance(value, bytes) else canonical_json(value) + b"\n"
        manifest["outputs"][name] = sha(data)
        if verify:
            require((DEST / name).read_bytes() == data, "V2_FILE_DRIFT")
        else:
            save(DEST / name, data)
    if verify:
        require(run.sealed(DEST / "manifest.json") == manifest, "V2_MANIFEST_DRIFT")
    else:
        run.sealed(DEST / "manifest.json", manifest)
    return summary["extended"]


def iter_selected():
    """Yield the v1 reader contract in request order including only accepted successors."""
    m = run.sealed(DEST / "manifest.json")
    require(
        m["parentSha256"] == PARENT
        and v1.file_hash(v1.DEST / "manifest.json") == PARENT
        and v1.file_hash(DEST / "requests.jsonl") == m["outputs"]["requests.jsonl"],
        "V2_INDEX_DRIFT",
    )
    previous = iter(v1.iter_selected())
    with (DEST / "requests.jsonl").open("rb") as stream:
        for line in stream:
            row = run.decode(line)
            if row["population"] != "terminal_recovery":
                saved = next(previous)
                require(saved[0] == row, "V1_SELECTION_DRIFT")
                yield saved
            elif row["status"] != "terminal_review":
                native = run.outcome(WORK, row["requestID"], row["recordSha256"])
                require(v1.selected(row, native) == row, "V2_SELECTION_DRIFT")
                prod = native["productionResult"]
                yield row, prod["acceptedSemanticProjection"], prod["unresolvedIdentitySidecar"]
    require(next(previous, None) is None, "MISSING_V1_SELECTION")


def main() -> None:
    """Only submit, remote-status and collect can access the provider."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("prepare", "submit", "remote-status", "collect", "build-v2", "verify-v2")
    )
    action = parser.parse_args().action
    key = run.personal_key(ROOT / ".env")
    WORK.mkdir(parents=True, exist_ok=True)
    with (WORK / "writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest = prepare(action == "prepare")
        [job] = manifest["jobs"]
        if action == "prepare":
            result = {k: manifest[k] for k in ("requests", "bytes", "inputTokens")}
        elif action in ("build-v2", "verify-v2"):
            result = publish(job, action == "verify-v2")
        else:
            api = run.BatchAPI(key)
            if action == "submit":
                submit(api, job)
                result = dict(batchID=receipt(job)["id"], requests=7)
            elif action == "remote-status":
                result = remote(api, job)
            else:
                result = collect(api, job)
        print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
