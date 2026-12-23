"""Retrospective Publications v3 scope binding. Offline, with immutable v2 ancestry."""
from __future__ import annotations

import json
import subprocess
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from src.evaluation import publications_order50 as order
from src.evaluation import publications_terminal_recovery as v2
from src.evaluation.build_step13_pre_alignment import require, read
from src.extraction.llm.pilot_preflight import canonical, digest
from src.extraction.llm.publications import candidate_validation as cv
from src.extraction.llm.publications import production_acceptance as policy
from src.extraction.llm.publications import recovery_plan as plan

v1 = v2.v1
DEST = order.AUTH.with_name("v3")
VERSION = "publications-endpoint-scope/1.0.0"
SPEC = "227f53eca9e6e4f487de06219bf954464ec07ccc"
PARENT = order.PINS[order.AUTH / "manifest.json"]


def sole(result: dict) -> bool:
    """Never treat V7 artifact metadata or another rejection as a scope correction."""
    findings = result["findings"]
    return (
        result["recordType"] == "candidate_edge"
        and result["candidateValidationStatus"] == "rejected"
        and len(findings) == 1
        and findings[0]["stage"] == "V8"
        and findings[0]["code"] == "RELATION_SCOPE_MISMATCH"
        and findings[0]["severity"] == "error"
        and findings[0]["jsonPointer"].endswith("/relationScope")
    )


def changes(attempt: dict, q: dict) -> list:
    """Independently verify the only allowed edit against exact, active endpoint owners."""
    val = attempt["validation"]
    parser = attempt["parserResult"]
    if parser["parseStatus"] != "parsed" or any(f["severity"] == "error" for f in val["globalFindings"]):
        return []
    env = parser["parsedEnvelope"]
    nodes = {n["candidateID"]: n for n in env["candidateNodes"]}
    counts = Counter(n["candidateID"] for n in env["candidateNodes"] + env["candidateEdges"])
    status = {
        r["recordID"]: r["candidateValidationStatus"]
        for r in val["recordResults"]
        if r["recordType"] == "candidate_node"
    }
    edits = []
    for r in filter(sole, val["recordResults"]):
        f = r["findings"][0]
        i = int(f["jsonPointer"].split("/")[2])
        edge = env["candidateEdges"][i]
        cid = edge["candidateID"]
        if (
            f["jsonPointer"] != f"/candidateEdges/{i}/relationScope"
            or cid != r["recordID"]
            or counts[cid] != 1
            or edge["operationalRelationID"] not in q["eligibleOperationalTargetIDs"]
        ):
            continue
        owners = []
        for side in ("source", "target"):
            ref = edge[side]
            key, cls, owner, errors = cv._resolve_endpoint(ref, "", q, nodes, status)
            if errors or not key or not cls or not owner:
                break
            if ref["referenceType"] == "candidate_node":
                if (
                    counts[key] != 1
                    or status.get(key) != "validated"
                    or nodes[key].get("artifactScope") != "source_artifact"
                    or owner != q["sourceArtifactID"]
                ):
                    break
            elif ref["referenceType"] != "deterministic_node" or ref.get("artifactID") != owner:
                break
            owners.append(owner)
        if len(owners) != 2:
            continue
        scope = "intra_source" if owners[0] == owners[1] else "inter_source"
        authored = edge["relationScope"]
        original = [e for e in parser["parsedDocument"]["candidateEdges"] if e["candidateID"] == cid]
        if (
            len(original) == 1
            and original[0].get("relationScope") == authored == f["observed"]
            and {authored, scope} == {"intra_source", "inter_source"}
            and scope == f["expected"]
        ):
            edits.append(
                dict(
                    index=i,
                    candidateID=cid,
                    relation=edge["relationName"],
                    sourceOwner=owners[0],
                    targetOwner=owners[1],
                    authored=authored,
                    derived=scope,
                    originalFinding=f,
                )
            )
    return edits


def scan(rows: list) -> dict:
    """Scan only the pinned outcome for each request, including the last terminal delivery."""
    hits = {}
    with (v2.batch.RUN / "execution.jsonl").open("rb") as stream:
        for row in rows:
            rid = row["requestID"]
            if row["population"] == "historical":
                stream.seek(row["byteOffset"])
                outer = json.loads(stream.readline())
                require(outer["sha256"] == row["recordSha256"], "JOURNAL_DRIFT")
                native = outer["record"]["payload"]["native"]
            else:
                path = Path(row["path"])
                order.check(path, row["recordSha256"])
                native = read(path)
            a = native["attempt"]
            require(a["validation"]["requestID"] == rid, "REQUEST_DRIFT")
            if row["status"] == "terminal_review":
                require(
                    not native["processable"] and a["attemptNumber"] == native["delivery"]["number"],
                    "FINAL_ATTEMPT",
                )
            else:
                require(v1.selected(row, native) == row, "SELECTION_DRIFT")
            if any(map(sole, a["validation"]["recordResults"])):
                hits[rid] = native
    return hits


def inputs(row: dict, native: dict, events: list) -> tuple:
    """Recover authentic request and receipt for the affected selected attempt."""
    a = native["attempt"]
    if row["population"] == "historical":
        require(events[-1][0] == row["byteOffset"], "FINAL_EVENT")
        q = events[0][1]["record"]["payload"]["request"]
        receipt = events[-2][1]["record"]["payload"]
        payload = events[-1][1]["record"]["payload"]
        require(
            receipt["number"] == payload["number"]
            and digest(canonical(receipt)) == payload["receiptSha256"]
            and payload["native"] == native,
            "JOURNAL_RECEIPT_DRIFT",
        )
        response = receipt["providerResponse"]
    elif row["population"] == "recovery":
        folder = plan.OUT / "extract"
        delivery = native["delivery"]
        original = read(folder / "requests" / (row["requestID"] + ".json"))
        q = original["request"]
        if a["attemptNumber"] == 3:
            folder = v1.THIRD
            original = v2.run.retry_bundle(plan.OUT / "retry")
        matches = [
            line
            for job in v2.run.sealed(folder / "manifest.json")["jobs"]
            for item, _, line, _ in v1.batch_rows(folder, job)
            if item["id"] == row["requestID"]
        ]
        require(len(matches) == 1 and digest(canonical(matches[0])) == delivery["rowSha256"], "RECOVERY_ROW")
        response = matches[0]["response"]["body"]
        raw = v2.base.provider.extract_model_output(response)
        receipt = dict(
            number=a["attemptNumber"],
            providerMetadata=v2.base.provider.provider_response_record(
                response, original["body"], raw, execution_mode="batch"
            ),
        )
    else:
        require(row["population"] == "terminal_recovery", "UNSUPPORTED_RECEIPT_SOURCE")
        receipt = native["delivery"]
        bundle = v2.WORK / "requests" / (row["requestID"] + ".json")
        order.check(bundle, receipt["bundleSha256"])
        q = read(bundle)["original"]["request"]
        records = [
            x
            for path in v2.WORK.glob("*/output_file_id.jsonl")
            for x in map(json.loads, path.read_bytes().splitlines())
            if x["custom_id"] == receipt["customID"]
        ]
        require(len(records) == 1 and digest(canonical(records[0])) == receipt["rowSha256"], "BATCH_ROW")
        response = records[0]["response"]["body"]
    meta = receipt["providerMetadata"]
    raw = v2.base.provider.extract_model_output(response)
    require(
        q["requestID"] == row["requestID"]
        and q["requestInputSha256"] == a["requestInputSha256"]
        and (row["population"] == "historical" or receipt["number"] == a["attemptNumber"])
        and digest(raw) == a["rawOutputSha256"]
        and digest(canonical(meta)) == a["providerMetadataSha256"]
        and digest(canonical(response)) == a["providerResponseSha256"],
        "RECEIPT_DRIFT",
    )
    return q, meta, raw, receipt["number"]


def replay(row: dict, native: dict, events: list, rebind, spec: Path):
    """Reproduce the original native run before binding scope in a separate parsed envelope."""
    q, meta, raw, delivery = inputs(row, native, events)
    a = native["attempt"]
    order.check(spec, q["authorities"]["ontology"]["specSha256"])
    validate = rebind(cv.validate_candidate_envelope, ONTOLOGY_SPEC_PATH=spec)
    bind = rebind(v2.pipeline.bind_response_metadata, REQUESTED_MODEL=a["requestedModel"])
    view = bind(
        q, meta, production=True, attempt_number=a["attemptNumber"], max_output_tokens=a["maxOutputTokens"]
    )
    semantic = rebind(v2.pipeline.semantic_attempt, validate_candidate_envelope=validate)
    parser, _, validation, usable = semantic(raw, view)
    require(
        parser == a["parserResult"] and validation == a["validation"] and usable == a["usablePipelineOutput"],
        "ORIGINAL_REPLAY_DRIFT",
    )
    edits = changes(a, view)
    if not edits:
        return None
    parsed = deepcopy(parser)
    envelope = deepcopy(parsed["parsedEnvelope"])
    parsed["parsedEnvelope"] = envelope
    for edit in edits:
        envelope["candidateEdges"][edit["index"]]["relationScope"] = edit["derived"]
    val = validate(parsed, view)
    usable = cv.materialize_usable_pipeline_output(envelope, val)
    transformed = dict(a, parserResult=parsed, validation=val, usablePipelineOutput=usable)
    require(
        policy._is_processable(transformed)
        and val["envelopeStatus"] in ("valid", "partially_valid")
        and not any(f["severity"] == "error" for f in val["globalFindings"]),
        "UNACCEPTABLE_REPLAY",
    )
    selection = policy._hash_record(
        dict(
            transformation=VERSION,
            deliveryNumber=delivery,
            predecessor=row,
            changes=edits,
            originalValidationSha256=validation["validationResultsHash"],
            attempts=[transformed],
            selectedAttemptNumber=a["attemptNumber"],
        ),
        "attemptSelectionHash",
    )
    proj = policy.derive_accepted_semantic_projection(selection, q)
    side = policy.derive_unresolved_identity_sidecar(selection, q)
    prior = native["productionResult"] or {}
    before = prior.get("acceptedSemanticProjection", {})
    old = before.get("acceptedEdges", [])
    added = [e for e in proj["acceptedEdges"] if e not in old]
    require(
        proj["acceptedNodes"] == before.get("acceptedNodes", [])
        and side["records"] == prior.get("unresolvedIdentitySidecar", {}).get("records", [])
        and all(e in proj["acceptedEdges"] for e in old)
        and {e["candidateID"] for e in added} == {e["candidateID"] for e in edits},
        "UNRELATED_PROJECTION_DELTA",
    )
    return dict(
        processable=True,
        retryEligible=False,
        attempt=transformed,
        productionResult=dict(
            attemptSelection=selection, acceptedSemanticProjection=proj, unresolvedIdentitySidecar=side
        ),
    )


def build(out: Path) -> None:
    """Publish a delta-backed index with unchanged original selection and cost lineage."""
    order.check(order.AUTH / "manifest.json", PARENT)
    for name, h in read(order.AUTH / "manifest.json")["outputs"].items():
        order.check(order.AUTH / name, h)
    order.check(v1.DEST / "manifest.json", v2.PARENT)
    rows = list(map(json.loads, (order.AUTH / "requests.jsonl").read_bytes().splitlines()))
    order.index(rows)
    hits = scan(rows)
    events = v2.journal_records(
        hits, read(v1.DEST / "manifest.json")["inputHashes"][v1.rel(v2.batch.RUN / "execution.jsonl")]
    )
    rebind = plan.authorities().paired.rebind
    files = {}
    with TemporaryDirectory() as tmp:
        spec = Path(tmp) / "spec.yaml"
        spec.write_bytes(subprocess.check_output(["git", "show", SPEC + ":src/ontology/ontology_spec.yaml"]))
        for i, row in enumerate(rows):
            rid = row["requestID"]
            if rid not in hits:
                continue
            result = replay(row, hits[rid], events[rid], rebind, spec)
            if result is None:
                continue
            name = "outcomes/" + rid + ".json"
            files[name] = plan.save(out / name, result)
            successor = dict(
                requestID=rid,
                population="scope_normalized",
                path=str(DEST / name),
                recordSha256=files[name],
                predecessor=row,
                **{k: row[k] for k in v1.FIELDS},
            )
            rows[i] = v1.selected(successor, result)
    counts = v1.summarize(rows)
    coverage = counts.pop("coverage")
    parent = read(order.AUTH / "summary.json")
    summary = dict(
        extended={**parent["extended"], **counts},
        combinedKnownExtractionUSD=parent["combinedKnownExtractionUSD"],
        finalInvoiceVerified=False,
        providerCalls=0,
        amendedRequests=len(files),
    )
    for name, value in {
        "requests.jsonl": b"".join(canonical(r) + b"\n" for r in rows),
        "units.jsonl": (order.AUTH / "units.jsonl").read_bytes(),
        "coverage.json": coverage,
        "summary.json": summary,
    }.items():
        files[name] = plan.save(out / name, value)
    v2.run.sealed(
        out / "manifest.json",
        dict(
            version="publications-extended/3.0.0",
            transformation=VERSION,
            parentPath=str(order.AUTH),
            parentSha256=PARENT,
            ontologyRevision=SPEC,
            implementationSha256=order.file_hash(Path(__file__)),
            outputs=files,
        ),
    )


def rows_for(folder: Path) -> list:
    """Check the entire amended index and its immutable predecessor bindings."""
    m = v2.run.sealed(folder / "manifest.json")
    order.check(order.AUTH / "manifest.json", PARENT)
    require(m["parentSha256"] == PARENT and m["transformation"] == VERSION, "PARENT_DRIFT")
    for name, h in m["outputs"].items():
        order.check(folder / name, h)
    order.check(
        order.AUTH / "requests.jsonl", read(order.AUTH / "manifest.json")["outputs"]["requests.jsonl"]
    )
    rows = list(map(json.loads, (folder / "requests.jsonl").read_bytes().splitlines()))
    for r, p in zip(
        rows, map(json.loads, (order.AUTH / "requests.jsonl").read_bytes().splitlines()), strict=True
    ):
        require((r["predecessor"] if r["population"] == "scope_normalized" else r) == p, "LEDGER_DRIFT")
    return rows


def amended(folder: Path, row: dict) -> dict:
    """Resolve a v3 replacement without modifying its provider record."""
    n = v2.run.outcome(folder, row["requestID"], row["recordSha256"])
    require(
        v1.selected(row, n) == row
        and n["productionResult"]["attemptSelection"]["predecessor"] == row["predecessor"],
        "V3_SELECTION_DRIFT",
    )
    return n["productionResult"]


def iter_selected():
    """Stream each processable v3 request once in v2 order."""
    previous = iter(v2.iter_selected())
    for r in rows_for(DEST):
        changed = r["population"] == "scope_normalized"
        prior = r["predecessor"] if changed else r
        if prior["status"] != "terminal_review":
            item = next(previous)
            require(item[0] == prior, "V2_SELECTION_DRIFT")
            if not changed:
                yield item
        if changed:
            prod = amended(DEST, r)
            yield r, prod["acceptedSemanticProjection"], prod["unresolvedIdentitySidecar"]
    require(next(previous, None) is None, "V2_TRAILING_SELECTION")
