"""Offline, source-local Publications authority. No provider or graph operations."""
from __future__ import annotations

import argparse
from collections import Counter
from functools import partial
import hashlib
import json
from pathlib import Path

from src.evaluation.publications_production_verification import checked_outcome, file_hash
from src.extraction.llm.publications import publications_recovery as recovery
from src.extraction.llm.publications import recovery_retry as retry
from src.extraction.llm.publications import publication_semantic_pipeline as pipeline
from src.extraction.llm.publications.recovery_plan import (
    ROOT,
    D,
    OUT,
    MODEL,
    batch,
    base,
    read,
    require,
    canonical_json,
    sha,
    save,
)

DEST = D / "publications-extended/v1"
VERIFICATION = D / "publications-production-verification/v1"
THIRD = OUT / "batch-276-attempt-3"
THIRD_MANIFEST = "c1d7efcbcbc871ee549ea1700a6c52816ef7545d1567a1251361f05d64f7ff20"
THIRD_FILE = "a6093be8d88c85ccddb5c688be56ed05f545be1d9d70b562acfdbad8f7f0557f"
EXCEPTIONS = "de5ebd5a42fce75fb1f6f3d2518aa91791c257d2f0fbaf35178a494107af57b5"
FIELDS = ("paperID", "sourceUnitID", "passIdentity")
VERSION = "publications-extended/1.0.0"


def rel(path: Path) -> str:
    """Return a portable path for each retained private authority."""
    return str(path.relative_to(ROOT))


def hashed(value: dict, field: str) -> None:
    """Check a self-hashed native record without altering it."""
    require(
        value[field] == sha(canonical_json({k: v for k, v in value.items() if k != field})), field + "_DRIFT"
    )


def batch_rows(folder: Path, job: dict):
    """Join immutable Batch inputs to exact terminal rows without invoking collection."""
    digest = job["digest"]
    state = folder / digest
    meta = dict(recovery=digest, stage=folder.name)
    upload = read(state / "upload.json")
    ack = read(state / "created.json")
    terminal = read(state / "terminal.json")
    require(
        read(state / "upload-intent.json") == meta
        and read(state / "create-intent.json") == dict(file=upload["id"], metadata=meta)
        and ack["metadata"] == terminal["metadata"] == meta
        and ack["id"] == terminal["id"]
        and ack["input_file_id"] == terminal["input_file_id"] == upload["id"]
        and terminal["status"] == "completed"
        and terminal["endpoint"] == "/v1/responses"
        and terminal["model"] == MODEL
        and not terminal["error_file_id"]
        and terminal["request_counts"]
        == dict(completed=len(job["items"]), failed=0, total=len(job["items"])),
        "BATCH_LINEAGE",
    )
    data = (folder / (digest + ".jsonl")).read_bytes()
    path = state / "output_file_id.jsonl"
    raw = path.read_bytes()
    output_hash = sha(raw)
    require(
        sha(data) == digest
        and upload["bytes"] == len(data)
        and sha(raw) == read(path.with_suffix(".sha256"))
        and (folder != THIRD or sha(raw) == THIRD_FILE),
        "BATCH_BYTES",
    )
    outputs = {}
    for n, line in enumerate(raw.splitlines(), 1):
        row = recovery.decode(line)
        require(
            row["custom_id"] not in outputs and not row["error"] and row["response"]["status_code"] == 200,
            "BATCH_RESULT_DRIFT",
        )
        outputs[row["custom_id"]] = (n, row)
    require(len(outputs) == len(job["items"]), "BATCH_CARDINALITY")
    usage = Counter()
    for item, line in zip(job["items"], data.splitlines(), strict=True):
        cid = item["custom_id"]
        entry = recovery.decode(line)
        require(
            entry["custom_id"] == cid
            and entry["method"] == "POST"
            and entry["url"] == "/v1/responses"
            and cid in outputs,
            "BATCH_REQUEST_JOIN",
        )
        n, row = outputs.pop(cid)
        body = row["response"]["body"]
        require(body["model"] == MODEL and body["service_tier"] in ("default", "batch"), "MODEL_DRIFT")
        usage.update({k: body["usage"][k] for k in ("input_tokens", "output_tokens", "total_tokens")})
        yield item, entry["body"], row, dict(
            batchID=terminal["id"],
            customID=cid,
            rowSha256=sha(canonical_json(row)),
            responseID=body["id"],
            path=rel(path),
            line=n,
            fileSha256=output_hash,
        )
    require(not outputs and all(terminal["usage"][k] == v for k, v in usage.items()), "BATCH_USAGE_DRIFT")


def third_selection(a, p: dict, row: dict, source: dict, manifest: dict) -> dict:
    """Select only submission three. No model response or validation is inferred for two."""
    policy = base.acceptance
    require(
        sha(canonical_json(p) + b"\n") == retry.PREPARED and source["rowSha256"] == sha(canonical_json(row)),
        "EXCEPTION_INPUT",
    )
    receipt = batch.response_record(row, p, a.paired, source["batchID"], 3)
    response = receipt["providerResponse"]
    a.paired.rebind(base.provider.validate_provider_response, REQUESTED_MODEL=MODEL)(response)
    require(
        response["max_output_tokens"] == retry.LIMIT
        and not receipt["metadataError"]
        and receipt["cost"]["estimatedUSD"] is not None,
        "THIRD_RESPONSE",
    )
    raw = base.provider.extract_model_output(response)
    meta = receipt["providerMetadata"]
    bind = a.paired.rebind(pipeline.bind_response_metadata, REQUESTED_MODEL=MODEL)
    semantic = a.paired.rebind(
        pipeline.semantic_attempt, bind_response_metadata=partial(bind, max_output_tokens=retry.LIMIT)
    )
    parser, _, validation, usable = semantic(
        raw, p["request"], provider_metadata=meta, production=True, attempt_number=3
    )
    first = p["first"]
    require(
        policy._retry_processing_code(first)
        and first["attemptNumber"] == 1
        and validation["envelopeStatus"] == "valid"
        and parser["parseStatus"] == "parsed"
        and len(validation["evidenceResults"]) == 35
        and all(e["valid"] for e in validation["evidenceResults"]),
        "THIRD_VALIDATION",
    )
    attempt = dict(
        policy._attempt_identity(first),
        maxOutputTokens=retry.LIMIT,
        attemptNumber=3,
        status="processed",
        parserResult=parser,
        validation=validation,
        usablePipelineOutput=usable,
        rawOutputSha256=sha(raw),
        providerResponseSha256=sha(canonical_json(response)),
        providerMetadataSha256=sha(canonical_json(meta)),
    )
    second = dict(
        attemptNumber=2,
        status=manifest["liveDisposition"],
        transport="synchronous",
        intentSha256=manifest["liveIntentSha256"],
        bodySha256=retry.SECOND,
        usageKnown=False,
    )
    selection = policy._hash_record(
        dict(
            controllerVersion=VERSION,
            policyID=policy.POLICY_ID,
            policyVersion=policy.POLICY_VERSION,
            maximumProviderAttempts=3,
            attempts=[first, second, attempt],
            selectedAttemptNumber=3,
            selectionDisposition="researcher_exception_third_submission_selected",
            exceptionManifestSha256=THIRD_MANIFEST,
        ),
        "attemptSelectionHash",
    )
    projection = policy.derive_accepted_semantic_projection(selection, p["request"])
    require((len(projection["acceptedNodes"]), len(projection["acceptedEdges"])) == (122, 118), "THIRD_YIELD")
    result = dict(
        attemptSelection=selection,
        acceptedSemanticProjection=projection,
        unresolvedIdentitySidecar=policy.derive_unresolved_identity_sidecar(selection, p["request"]),
    )
    native = dict(
        attempt=attempt,
        productionResult=result,
        processable=True,
        retryEligible=False,
        delivery=dict(source, transport="batch", cost=receipt["cost"], providerMetadata=meta),
        submissions=[p["generationBudgetException"]["firstDelivery"], second, source],
        generationBudgetException=p["generationBudgetException"],
        thirdSubmissionException=manifest,
    )
    checked_outcome(p, receipt, native, 3)
    return native


def exceptional(a) -> dict:
    """Check the researcher-supplied chain and fail on competing local evidence."""
    folder = OUT / "retry"
    m = recovery.sealed(THIRD / "manifest.json")
    require(
        file_hash(THIRD / "manifest.json") == THIRD_MANIFEST
        and m["requestID"] == retry.RID
        and m["originalOutcomeSha256"] == retry.FIRST
        and m["bodySha256"] == retry.SECOND
        and m["submissionNumber"] == 3
        and m["priorManifestSha256"] == file_hash(folder / "manifest.json"),
        "EXCEPTION_SCOPE",
    )
    state = folder / "live" / retry.RID
    require(
        set(state.iterdir()) == {state / "intent.json"}
        and not (folder / "outcomes").exists()
        and not (folder / "result.json").exists()
        and file_hash(state / "intent.json") == m["liveIntentSha256"],
        "TIMEOUT_STATE_DRIFT",
    )
    prepared = recovery.retry_bundle(folder)
    require(
        recovery.load_item(folder, recovery.manifest_for(folder)["jobs"][0]["items"][0]) == prepared,
        "RETRY_INPUT_DRIFT",
    )
    [job] = m["jobs"]
    [(item, body, row, source)] = list(batch_rows(THIRD, job))
    require(
        item["id"] == retry.RID and canonical_json(body) == canonical_json(prepared["body"]),
        "THIRD_BODY_DRIFT",
    )
    return third_selection(a, prepared, row, source, m)


def selected(row: dict, native: dict) -> dict:
    """Summarize one selected projection with request-qualified occurrence counts."""
    require(native["processable"] and not native["retryEligible"], "UNPROCESSABLE_SELECTION")
    result = native["productionResult"]
    projection = result["acceptedSemanticProjection"]
    sidecar = result["unresolvedIdentitySidecar"]
    selection = result["attemptSelection"]
    hashed(projection, "acceptedSemanticProjectionHash")
    hashed(sidecar, "unresolvedIdentitySidecarHash")
    number = selection["selectedAttemptNumber"]
    require(
        projection["requestID"] == row["requestID"]
        and projection["sourceUnitID"] == row["sourceUnitID"]
        and projection["selectedProviderAttempt"]["attemptNumber"]
        == number
        == sidecar["selectedAttemptNumber"]
        and native["attempt"]["attemptNumber"] == number,
        "SELECTED_IDENTITY",
    )
    return dict(
        row,
        selectedAttemptNumber=number,
        projectionSha256=projection["acceptedSemanticProjectionHash"],
        sidecarSha256=sidecar["unresolvedIdentitySidecarHash"],
        unresolved=len(sidecar["records"]),
        nodes=len(projection["acceptedNodes"]),
        edges=len(projection["acceptedEdges"]),
        status=native["attempt"]["validation"]["envelopeStatus"],
    )


def historical(v: dict) -> list:
    """Read only final outcome offsets under the frozen full-journal digest, without replay."""
    path = batch.RUN / "execution.jsonl"
    exceptions = VERIFICATION / "exceptions.json"
    require(file_hash(exceptions) == EXCEPTIONS and not v["discrepancies"], "HISTORICAL_EXCEPTIONS")
    terminal = {x["requestID"]: x for x in read(exceptions)}
    entries = {e["identity"]["requestID"]: e for e in read(batch.RUN / "run-manifest.json")["requests"]}
    for name, digest in v["inputHashes"].items():
        if name != "execution.jsonl":
            require(file_hash(batch.RUN / name) == digest, "HISTORICAL_FILE_DRIFT")
    offsets = {}
    h = hashlib.sha256()
    offset = 0
    with path.open("rb") as stream:
        for line in stream:
            h.update(line)
            if b'"event":"outcome"' in line[:256]:
                rid = line.rsplit(b'"requestID":"', 1)[1].split(b'"', 1)[0].decode()
                offsets[rid] = offset
            offset += len(line)
        require(
            h.hexdigest() == v["inputHashes"][path.name] and offsets.keys() == entries.keys(),
            "HISTORICAL_INDEX",
        )
        rows = []
        for rid, pos in sorted(offsets.items(), key=lambda x: x[1]):
            stream.seek(pos)
            outer = json.loads(stream.readline())
            event = outer["record"]
            require(event["requestID"] == rid and event["event"] == "outcome", "HISTORICAL_LOCATOR")
            entry = entries[rid]
            row = dict(
                requestID=rid,
                population="historical",
                path=rel(path),
                byteOffset=pos,
                recordSha256=outer["sha256"],
                **{k: entry[k] for k in FIELDS},
            )
            if rid in terminal:
                require(all(row[k] == terminal[rid][k] for k in FIELDS), "TERMINAL_BINDING")
                rows.append(dict(row, status="terminal_review", exceptionPath=rel(exceptions)))
            else:
                rows.append(selected(row, event["payload"]["native"]))
    return rows


def summarize(rows: list) -> dict:
    """Recompute request, owner, routed-unit and pass denominators from distinct requests."""
    require(
        len({r["requestID"] for r in rows}) == len({r["passIdentity"] for r in rows}) == len(rows),
        "DUPLICATE_REQUEST_OR_PASS",
    )
    coverage = {k: {} for k in FIELDS}
    for row in sorted(rows, key=lambda x: x["requestID"]):
        require(
            row["sourceUnitID"].startswith("pub:" + row["paperID"] + ":")
            and row["passIdentity"].startswith(row["sourceUnitID"] + "/"),
            "OWNER_UNIT_PASS",
        )
        for key in FIELDS:
            group = coverage[key].setdefault(row[key], dict(requests=0, accepted=0, exceptionRequestIDs=[]))
            group["requests"] += 1
            if row["status"] == "terminal_review":
                group["exceptionRequestIDs"].append(row["requestID"])
            else:
                group["accepted"] += 1
    for groups in coverage.values():
        for g in groups.values():
            g["coverage"] = (
                "complete" if g["requests"] == g["accepted"] else "partial" if g["accepted"] else "uncovered"
            )
    denominators = {
        k: dict(uniqueTotal=len(g), **Counter(x["coverage"] for x in g.values())) for k, g in coverage.items()
    }
    counts = Counter(r["status"] for r in rows)
    require(set(counts) <= {"valid", "partially_valid", "terminal_review"}, "UNEXPECTED_STATUS")
    return dict(
        requests=len(rows),
        processable=len(rows) - counts["terminal_review"],
        statuses=dict(counts),
        coverage=coverage,
        coverageDenominators=denominators,
        **{k: sum(r.get(k, 0) for r in rows) for k in ("nodes", "edges", "unresolved")},
    )


def classification(a) -> float:
    """Verify all 72 synchronous receipts, classifier associations and priced usage."""
    folder = OUT / "classify"
    result = recovery.verified_result(folder)
    export = read(folder / "export.json")
    require(
        result["counts"] == {"associated": 72}
        and export["resultSha256"] == file_hash(folder / "result.json"),
        "CLASSIFIER_PARENT",
    )
    records = []
    cost = 0.0
    for job in recovery.sealed(folder / "manifest.json")["jobs"]:
        for item in job["items"]:
            rid = item["id"]
            state = folder / "live" / rid
            p = recovery.load_item(folder, item)
            response = read(state / "response.json")
            saved = recovery.outcome(folder, rid, result["outcomes"][rid])
            delivery = saved.pop("delivery")
            require(
                file_hash(state / "response.json")
                == read(state / "response.sha256")
                == delivery["responseSha256"]
                and delivery["usage"] == response["usage"]
                and delivery["cost"] == a.paired.usage_cost(response, base.PRICING)
                and recovery.associate(a, p, response) == saved,
                "CLASSIFIER_RECEIPT",
            )
            cost += delivery["cost"]["estimatedUSD"]
            records.extend(
                dict(requestID=rid, sourceUnitID=r["classification"]["sourceUnitID"], outcome=r)
                for r in saved["records"]
            )
    require(
        sorted(records, key=lambda r: r["requestID"]) == export["records"]
        and abs(cost - result["usagePricedUSD"]) < 1e-9,
        "CLASSIFIER_RECONCILIATION",
    )
    return round(cost, 9)


def recovered(a, third: dict) -> tuple:
    """Verify first-response bindings and stored native decisions; select one replacement."""
    folder = OUT / "extract"
    result = recovery.verified_result(folder)
    units = [recovery.decode(line) for line in (OUT / "units.jsonl").read_bytes().splitlines()]
    export = OUT / "classify/export.json"
    env, routes = recovery.plan.route(a, units, read(export)["records"], file_hash(export))
    require(routes == read(OUT / "routing.json"), "ROUTING_DRIFT")
    menus = {m["passIdentity"]: (r, m) for r in routes for m in r["menus"]}
    require(len(menus) == sum(len(r["menus"]) for r in routes) == 656, "MENU_COVERAGE")
    rows = []
    cost = 0.0
    responses = set()
    for job in recovery.sealed(folder / "manifest.json")["jobs"]:
        for item, body, row, source in batch_rows(folder, job):
            rid = item["id"]
            p = recovery.load_item(folder, item)
            q = p["request"]
            b = p["binding"]
            route, menu = menus.pop(b["passIdentity"])
            uid = route["sourceUnitID"]
            require(
                q["requestID"] == rid == b["requestID"]
                and q["sourceUnit"] == env["inv"][uid]
                and q["sourcePublicationID"] == route["paperID"]
                and b["sourceMetadata"] == route["sourceMetadata"]
                and q["menuProvenance"]["passIdentity"] == menu["passIdentity"]
                and set(q["eligibleOperationalTargetIDs"])
                == set(menu["nodeTargetIDs"] + menu["relationTargetIDs"])
                and canonical_json(body) == canonical_json(p["body"])
                and sha(canonical_json(body)) == b["providerEnvelopeSha256"]
                and body["input"] == p["providerInput"]
                and sha(body["input"].encode()) == b["providerInputSha256"]
                and body["text"]["format"]["schema"] == p["schema"]
                and sha(canonical_json(p["schema"])) == b["schemaSha256"]
                and source["responseID"] not in responses,
                "RECOVERY_BINDING",
            )
            responses.add(source["responseID"])
            hashed(q, "requestInputSha256")
            stored = recovery.outcome(folder, rid, result["outcomes"][rid])
            delivery = stored.pop("delivery")
            receipt = batch.response_record(row, p, a.paired, source["batchID"], 1)
            checked_outcome(p, receipt, stored, 1)
            native = stored
            label = "retryEligible" if stored["retryEligible"] else "processed"
            price = receipt["cost"]
            require(
                delivery
                == dict(
                    batchID=source["batchID"],
                    customID=source["customID"],
                    rowSha256=source["rowSha256"],
                    cost=price,
                    disposition=label,
                ),
                "FIRST_ATTEMPT_DRIFT",
            )
            cost += price["estimatedUSD"]
            record = dict(
                requestID=rid,
                population="recovery",
                paperID=route["paperID"],
                sourceUnitID=uid,
                passIdentity=b["passIdentity"],
                originalRequestPath=rel(folder / "requests" / (rid + ".json")),
                originalRequestSha256=item["digest"],
                originalOutcomeSha256=result["outcomes"][rid],
                firstDelivery=source,
            )
            if rid == retry.RID:
                require(
                    label == "retryEligible"
                    and third["productionResult"]["attemptSelection"]["attempts"][0] == stored["attempt"],
                    "EXCEPTION_FIRST_ATTEMPT",
                )
                native = third
                record.update(
                    path=rel(DEST / "third-outcome.json"),
                    recordSha256=sha(canonical_json(third) + b"\n"),
                    selectedRequestPath=rel(OUT / "retry/requests" / (rid + ".json")),
                    selectedRequestSha256=retry.PREPARED,
                )
            else:
                require(label == "processed", "OTHER_UNSELECTED_REQUEST")
                record.update(
                    path=rel(folder / "outcomes" / (rid + ".json")), recordSha256=result["outcomes"][rid]
                )
            prod = native["productionResult"]
            require(
                prod["unresolvedIdentitySidecar"]
                == base.acceptance.derive_unresolved_identity_sidecar(prod["attemptSelection"], q),
                "SIDECAR_DRIFT",
            )
            rows.append(selected(record, native))
    require(
        not menus
        and third["delivery"]["responseID"] not in responses
        and abs(cost - result["usagePricedUSD"]) < 1e-9
        and not result["unknownUsage"],
        "RECOVERY_ACCOUNTING",
    )
    return rows, round(cost, 9)


def unit_inventory(a, rows: list) -> list:
    """Account for every unit, distinguishing abstentions from requested passes."""
    requests = Counter(r["sourceUnitID"] for r in rows)
    ledger = []
    for population, path, export in (
        (
            "historical",
            ROOT / next(k for k in a.pins if "prospective-source-units" in k),
            a.stream.old.EXPORT,
        ),
        ("recovery", OUT / "units.jsonl", OUT / "classify/export.json"),
    ):
        decisions = read(export)["records"]
        by_id = {r["sourceUnitID"]: r for r in decisions}
        require(len(by_id) == len(decisions), "CLASSIFIER_DUPLICATE")
        with path.open("rb") as stream:
            for line in stream:
                u = recovery.decode(line)
                uid = u["sourceUnitID"]
                decision = by_id.pop(uid, None)
                require(
                    bool(decision) == u["requestEligible"] == (u["eligibility"] == "eligible"),
                    "CLASSIFIER_PARTITION",
                )
                status = None
                if decision:
                    outcome = decision["outcome"]
                    require(
                        all(u[k] == v for k, v in outcome["sourceMetadata"].items())
                        and outcome["classification"]["sourceUnitID"] == uid,
                        "UNIT_METADATA",
                    )
                    status = outcome["classification"]["classificationStatus"]
                count = requests.pop(uid, 0)
                require((status == "proposed") == bool(count), "PASS_CLASSIFICATION")
                ledger.append(
                    dict(
                        population=population,
                        paperID=u["paperID"],
                        sourceUnitID=uid,
                        inputHash=u["inputHash"],
                        eligibility=u["eligibility"],
                        classification=status,
                        requests=count,
                    )
                )
        require(not by_id, "UNMATCHED_CLASSIFICATION")
    require(not requests and len({x["sourceUnitID"] for x in ledger}) == len(ledger) == 6265, "UNIT_COVERAGE")
    return ledger


def reconcile(a, old: list, new: list) -> tuple:
    """Compare all historical denominators before reporting the combined population."""
    v = a.verification
    h = summarize(old)
    r = summarize(new)
    total = summarize(old + new)
    require(
        h["coverage"] == v["coverage"]
        and h["coverageDenominators"] == v["coverageDenominators"]
        and h["nodes"] == v["acceptedNodes"]
        and h["edges"] == v["acceptedEdges"]
        and h["unresolved"] == v["selectedEnvelopeCollections"]["unresolvedIdentitySidecarRecords"]
        and h["statuses"] == dict(valid=10257, partially_valid=629, terminal_review=7),
        "FROZEN_TOTALS",
    )
    require(
        r["statuses"] == dict(valid=626, partially_valid=30)
        and r["nodes"] == 10380
        and r["edges"] == 4744
        and r["processable"] == 656,
        "RECOVERY_TOTALS",
    )
    recovery.plan.reconcile(
        [str(x["local_paper_id"]) for x in read(recovery.plan.CORPUS)["publications"]],
        h["coverage"]["paperID"],
        set(r["coverage"]["paperID"]),
    )
    units = unit_inventory(a, old + new)
    require({u["paperID"] for u in units} == set(total["coverage"]["paperID"]), "CURATED_COVERAGE")
    coverage = total["coverage"]
    for name, summary in (("historical", h), ("recovery", r), ("extended", total)):
        subset = [u for u in units if name == "extended" or u["population"] == name]
        summary.pop("coverage")
        summary.update(
            sourceUnits=len(subset),
            eligibility=dict(Counter(u["eligibility"] for u in subset)),
            classifications=dict(Counter(u["classification"] for u in subset if u["classification"])),
        )
    return dict(historical=h, recovery=r, extended=total), coverage, units


def build(verify: bool) -> dict:
    """Recompute all artifacts; verification compares bytes and never writes."""
    a = recovery.plan.authorities()
    third = exceptional(a)
    classifier_cost = classification(a)
    print("Verified classifier and exceptional submission", flush=True)
    new, initial = recovered(a, third)
    print("Verified recovery responses", flush=True)
    old = historical(a.verification)
    summary, coverage, units = reconcile(a, old, new)
    third_cost = third["delivery"]["cost"]["estimatedUSD"]
    historical_cost = a.verification["accounting"]["cumulativeUsagePricedUSD"]
    summary["accounting"] = dict(
        historicalExtraction=a.verification["accounting"],
        recovery=dict(
            classifierRequests=72,
            classifierUSD=classifier_cost,
            initialBatchRequests=656,
            initialBatchUSD=initial,
            synchronousIntents=1,
            synchronousUSD=None,
            synchronousRemoteDisposition="unknown",
            exceptionalBatchRequests=1,
            exceptionalBatchUSD=third_cost,
            extractionSubmissions=658,
            knownExtractionUSD=round(initial + third_cost, 9),
            knownIncludingClassifierUSD=round(initial + third_cost + classifier_cost, 9),
        ),
        combinedKnownExtractionUSD=round(historical_cost + initial + third_cost, 9),
        finalInvoiceVerified=False,
    )
    pins = [
        ROOT / "src/ontology/ontology_spec.yaml",
        base.acceptance.POLICY_PATH,
        VERIFICATION / "verification.json",
        VERIFICATION / "exceptions.json",
        batch.RUN / "run-manifest.json",
        batch.RUN / "head.json",
        recovery.plan.CORPUS,
        OUT / "source.json",
        OUT / "units.jsonl",
        OUT / "routing.json",
        OUT / "classify/export.json",
        OUT / "classify/result.json",
        OUT / "extract/manifest.json",
        OUT / "extract/result.json",
        OUT / "retry/manifest.json",
        OUT / "retry/live" / retry.RID / "intent.json",
        THIRD / "manifest.json",
        a.stream.old.EXPORT,
        ROOT / next(k for k in a.pins if "prospective-source-units" in k),
    ]
    for folder in (OUT / "extract", THIRD):
        pins.extend(
            sorted(
                p
                for p in folder.glob("*/*.json")
                if p.parent.name != "requests" and p.parent.name != "outcomes"
            )
        )
        pins.extend(sorted(folder.glob("*/*.jsonl")))
        pins.extend(sorted(folder.glob("*.jsonl")))
    manifest = dict(
        version=VERSION,
        scope="source-local accepted occurrences before post-acceptance relationships",
        baseline=recovery.plan.CLOSURE,
        implementationSha256=file_hash(Path(__file__)),
        inputHashes={rel(p): file_hash(p) for p in pins},
        outputs={},
    )
    manifest["inputHashes"][rel(batch.RUN / "execution.jsonl")] = a.verification["inputHashes"][
        "execution.jsonl"
    ]
    records = sorted(old + new, key=lambda r: r["requestID"])
    files = {
        "requests.jsonl": b"".join(canonical_json(r) + b"\n" for r in records),
        "units.jsonl": b"".join(canonical_json(r) + b"\n" for r in units),
        "coverage.json": coverage,
        "summary.json": summary,
        "third-outcome.json": third,
    }
    for name, value in files.items():
        data = value if isinstance(value, bytes) else canonical_json(value) + b"\n"
        manifest["outputs"][name] = sha(data)
        if verify:
            require((DEST / name).read_bytes() == data, "EXTENDED_OUTPUT_DRIFT:" + name)
        else:
            save(DEST / name, data)
    if verify:
        require(recovery.sealed(DEST / "manifest.json") == manifest, "EXTENDED_MANIFEST_DRIFT")
    else:
        recovery.sealed(DEST / "manifest.json", manifest)
    return summary


def iter_selected():
    """Yield ledger row, accepted projection and unresolved sidecar in stable request order."""
    manifest = recovery.sealed(DEST / "manifest.json")
    index = DEST / "requests.jsonl"
    journal = batch.RUN / "execution.jsonl"
    require(
        manifest["version"] == VERSION
        and file_hash(index) == manifest["outputs"][index.name]
        and file_hash(journal) == manifest["inputHashes"][rel(journal)],
        "AUTHORITY_DRIFT",
    )
    with journal.open("rb") as stream, index.open("rb") as ledger:
        for line in ledger:
            row = recovery.decode(line)
            if row["status"] == "terminal_review":
                continue
            if row["population"] == "historical":
                stream.seek(row["byteOffset"])
                outer = recovery.decode(stream.readline())
                require(outer["sha256"] == row["recordSha256"], "JOURNAL_LOCATOR")
                native = outer["record"]["payload"]["native"]
            else:
                path = ROOT / row["path"]
                require(file_hash(path) == row["recordSha256"], "RECOVERY_LOCATOR")
                native = read(path)
            require(selected(row, native) == row, "PROJECTION_DRIFT")
            prod = native["productionResult"]
            yield row, prod["acceptedSemanticProjection"], prod["unresolvedIdentitySidecar"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    result = build(parser.parse_args().action == "verify")
    print(json.dumps(result["extended"], sort_keys=True))
