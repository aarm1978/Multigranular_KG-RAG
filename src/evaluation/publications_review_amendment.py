"""R4.3.1 retrospective assessment validation. No execution or alignment actions."""
import base64
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError

from src.evaluation import publications_review_batch as run
from src.evaluation import step14_live_recovery as history
from src.evaluation.build_step13_pre_alignment import read, require
from src.evaluation.source_family_production_verification import read_only_log

review, production = run.review, run.production
token, rows, emit = review.token, review.rows, review.emit
DEST = run.DEST.parents[1] / "review-amendment/v1"
VERSION = "incremental-review-amendment/1.0.0"
# Bind the scientific review to the complete authored envelopes, including prose.
REVIEWED = "06fd2a9111b1aa296d088feccc7658053892662569309b902716ec188ba98a56"
DIAGNOSTIC = "23642c1bcc102b8b244fa581cba944bad643b563ee3a80eb8fb92d58f02efb67"
DIFFERENT = "different_entities_candidate"
ENTITY = {"same_entity_candidate", DIFFERENT}


def bindings(p: dict, value: dict) -> dict:
    """Validate the original envelope and a bijection to explicitly bound occurrence pairs."""
    body, binding = p["body"], p["binding"]
    schema = deepcopy(body["text"]["format"]["schema"])
    item = schema["properties"]["assessments"]["items"]
    # Defer only item fields other than pairID to the individual native pass.
    schema["properties"]["assessments"]["items"] = dict(
        type="object", required=["pairID"], properties={"pairID": item["properties"]["pairID"]}
    )
    Draft202012Validator(schema).validate(value)
    uid = binding["unitID"]
    require(value["caseID"] == uid and p["request"]["requestID"] == "step14:" + uid, "CASE_DRIFT")
    mapping = binding["pairs"]
    payload = json.loads(body["input"])
    pairs = {x["id"]: x for x in payload["pairs"]}
    authored = [a["pairID"] for a in value["assessments"]]
    entities = [e["id"] for e in payload["entities"]]
    require(
        len(entities) == len(set(entities)) and set(entities) == binding["entities"].keys(), "ENTITY_BINDING"
    )
    require(
        len(authored) == len(mapping) == len(set(mapping.values())) == len(payload["pairs"])
        and set(authored) == pairs.keys() == mapping.keys(),
        "AMBIGUOUS_PAIRS",
    )
    for pid, pair in pairs.items():
        ids = sorted(binding["entities"][e]["occurrenceID"] for e in pair["entities"])
        require(len(set(ids)) == len(ids) == 2 and token(ids) == mapping[pid], "ENDPOINT_BINDING")
    return pairs


def native_error(p, value, pair, a):
    """Run the original wire and scientific checks on one explicit pair with unchanged evidence."""
    body = p["body"]
    payload = dict(json.loads(body["input"]), pairs=[pair])
    single = dict(
        body,
        input=json.dumps(payload),
        text={"format": {"schema": production.c.p.schema_for(value["caseID"], payload)}},
    )
    try:
        production.c.p.validate(dict(value, assessments=[a]), single)
    except ValidationError as error:
        return "SCHEMA:" + error.json_path
    except ValueError as error:
        return str(error)
    return None


def assess(p, value, pair, a, reviewed_hash):
    """Apply only authorized exceptions. A changed justification loses review clearance."""
    error = native_error(p, value, pair, a)
    reason = error
    operational = a
    steps = []
    if token(a) != reviewed_hash:
        reason = "SUBSTANTIVE_REVIEW_REQUIRED"
    else:
        if (
            error == "RECOMMENDATION_SCOPE_MISMATCH"
            and a["recommendation"] in ENTITY
            and a["identityLevel"] == "conceptual"
        ):
            operational = dict(a, identityLevel="entity")
            steps.append("derive_entity_level")
            reason = native_error(p, value, pair, operational)
        if (
            reason == "PAIR_ENDPOINT_EVIDENCE_MISSING"
            and a["recommendation"] == DIFFERENT
            and not a["evidenceIDs"]
            and a["conflictEvidenceIDs"]
        ):
            # Only the validator sees this witness for its nonempty-list guard.
            # Both original lists already passed locality and duplicate checks.
            witness = dict(operational, evidenceIDs=a["conflictEvidenceIDs"])
            reason = native_error(p, value, pair, witness)
            if not reason:
                steps.append("bilateral_conflict_only")
    return dict(
        originalError=error,
        heldReason=reason,
        transformations=steps,
        operational=None if reason else operational,
    )


def granular(p, value, clearance):
    """Check request integrity before isolating siblings. Never repair authored text."""
    pairs = bindings(p, value)
    result = {}
    for i, a in enumerate(value["assessments"]):
        pid = a["pairID"]
        result[pid] = dict(
            assess(p, value, pairs[pid], a, clearance.get(pid)),
            assessmentIndex=i,
            authoredSha256=token(a),
            authoredIdentityLevel=a.get("identityLevel"),
            pairKeySha256=p["binding"]["pairs"][pid],
        )
    return result


def clearance(values, expected):
    """No open-ended semantic heuristic. Only the inspected snapshots are cleared."""
    require(token(values) == expected, "UNREVIEWED_OR_CONTRADICTORY_CONTENT")
    return {rid: {a["pairID"]: token(a) for a in value["assessments"]} for rid, value in values.items()}


def originals(pin, records, entries):
    """Replay the locked journal read-only and reproduce the entire frozen comparison ledger."""
    root = run.DEST
    summary = read(
        pin(
            root / "reconciliation/summary.json",
            "f8e9bd2500819e4d34bcc6d7eb1686a052668c1349d8e79a067b1e6076cdb96e",
        )
    )
    wire = pin(root / "run-manifest.json", summary["runManifestSha256"]).read_bytes()
    manifest = json.loads(wire)
    require(manifest["requests"] == entries and manifest["sourceSha256"] == run.PARENT, "REQUEST_AUTHORITY")
    for name, h in manifest["implementationPins"].items():
        pin(Path(name), h)
    pin(root / "execution.jsonl", "a1248801037626952db0bff1046dba375790718de257967d8166b528ceaaf53a")
    pin(root / "head.json")
    paired, native, _ = production.shared.infrastructure()
    journal, _ = run.controller(paired, native)
    with read_only_log(root, native, journal, wire) as log:
        run.check_plan(log)
        ledger = []
        report = run.report(log, records, ledger)
        require(
            report["settled"]
            and log.head == summary["journalHead"]
            and log.seq == summary["journalSeq"]
            and all(summary[k] == v for k, v in report.items()),
            "FROZEN_ACCOUNTING",
        )
        path = pin(root / "reconciliation/comparisons.jsonl", summary["comparisonLedgerSha256"])
        require(ledger == list(rows(path)), "FROZEN_COMPARISONS")
        for job in log.jobs:
            for file in log.job(job, "downloads")["files"]:
                pin(root / file["filename"], file["sha256"])
        accepted = {}
        rejected = {}
        for rid, p in records.items():
            out = log.payload_at(log.outcomes[rid, 1])["native"]
            if out["processable"]:
                accepted[rid] = out["recommendations"]
                continue
            receipt = log.payload_at(log.receipts[rid, 1])
            require(
                out["status"] == "validation_failed" and receipt["providerResponse"]["status"] == "completed",
                "UNEXPECTED_FAILURE",
            )
            rejected[rid] = production.transport.decode(
                base64.b64decode(receipt["rawModelOutputBase64"], validate=True)
            )
    return ledger, accepted, rejected


def historical(out, pin):
    """Diagnose the final unsuccessful live attempt for each historical unresolved unit only."""
    pin(Path(history.__file__).resolve().relative_to(run.ROOT))
    root = history.ROOT
    summary = read(
        pin(
            root / "consolidated-v1/summary.json",
            "19ee0c8cd306f31af73fe04e1288c6c643f7342379cfd0272b4cc9dd9d9a4155",
        )
    )
    mf = read(pin(root / "manifest.json", summary["recoveryManifestSha256"]))
    pin(root / "consolidated-v1/recommendations.jsonl", summary["datasetSha256"])
    cases = {x["requestID"]: x for x in mf["cases"]}
    parent = read(pin(production.ROOT / "run-manifest.json", review.PRODUCTION))
    entries = {e["identity"]["requestID"]: e for e in parent["requests"]}
    records = {}
    values = {}
    sources = {}
    for unit in summary["remaining"]:
        rid = unit["requestID"]
        entry = entries[rid]
        p = read(pin(Path(entry["path"]), entry["preparedSha256"]))
        case = cases[rid]
        require(
            production.fingerprint(p) == entry["identity"]
            and p["body"] == read(pin(Path(case["requestPath"])))
            and len(p["binding"]["pairs"]) == unit["pairs"],
            "HISTORICAL_BINDING",
        )
        folder = root / "attempts" / case["unitID"]
        outcome, _ = production.c.result(folder, p["body"])
        pin(folder / "outcome.json")
        for name, h in outcome["artifactHashes"].items():
            pin(folder / name, h)
        response = read(folder / "response.json")
        raw = production.c.live.provider.extract_model_output(response)
        require(
            outcome["status"] == unit["status"] == "validation_failed"
            and response["status"] == "completed"
            and raw == (folder / "model-output.txt").read_bytes(),
            "HISTORICAL_RESPONSE",
        )
        values[rid] = production.transport.decode(raw)
        records[rid] = p
        sources[rid] = dict(
            file=str(folder / "model-output.txt"),
            outcome=str(folder / "outcome.json"),
            originalRequestFailure=outcome["failureCode"],
            prepared=entry["path"],
        )
    checked = clearance(values, DIAGNOSTIC)
    results = []
    for rid, value in values.items():
        for pid, row in granular(records[rid], value, checked[rid]).items():
            results.append(dict(row, requestID=rid, pairID=pid, diagnosticOnly=True, source=sources[rid]))
    emit(out / "historical-diagnostic.jsonl", results)
    return dict(
        requests=len(values),
        comparisons=len(results),
        recoverable=sum(not r["heldReason"] for r in results),
        causes=Counter(r["originalError"] or "valid_sibling" for r in results),
        adopted=0,
    )


def build(out, pin):
    """Publish one operational record per occurrence comparison with a separate historical diagnostic."""
    pin(Path(__file__).resolve().relative_to(run.ROOT))
    pin(run.SOURCE / "manifest.json", run.PARENT)
    for name in ("prepared.jsonl", "endpoint-provenance.jsonl"):
        pin(run.SOURCE / name, read(run.SOURCE / "manifest.json")["outputHashes"][name])
    records, entries = run.workload()
    lines = {rid: line for line, rid in enumerate(records, 1)}
    ledger, accepted, rejected = originals(pin, records, entries)
    checked = clearance(rejected, REVIEWED)
    changes = {rid: granular(records[rid], v, checked[rid]) for rid, v in rejected.items()}
    kept = {rid: {a["pairID"]: (i, a) for i, a in enumerate(v["assessments"])} for rid, v in accepted.items()}
    counts = Counter()
    added = Counter()
    routes = Counter()
    held = set()
    with (out / "comparisons.jsonl").open("xb") as stream:
        for prior in ledger:
            rid, pid = prior["requestID"], prior["pairID"]
            if rid in kept:
                index, a = kept[rid][pid]
                require(
                    prior["status"] == "validated" and a["recommendation"] == prior["recommendation"],
                    "ACCEPTED_DRIFT",
                )
                row = dict(
                    operational=a,
                    authoredSha256=token(a),
                    assessmentIndex=index,
                    authoredIdentityLevel=a["identityLevel"],
                    transformations=[],
                    originalError=None,
                    heldReason=None,
                )
                route = "preserved"
            else:
                row = changes[rid].pop(pid)
                require(
                    prior["status"] == "invalid" and row["pairKeySha256"] == prior["pairKeySha256"],
                    "RECOVERY_BINDING",
                )
                route = "+".join(row["transformations"]) or "valid_sibling"
                if row["heldReason"]:
                    route = "held"
                    held.add(rid)
                else:
                    added[row["operational"]["recommendation"]] += 1
            routes[route] += 1
            if row["operational"]:
                counts[row["operational"]["recommendation"]] += 1
            result = dict(
                row,
                requestID=rid,
                pairID=pid,
                pairKeySha256=prior["pairKeySha256"],
                preparedLine=lines[rid],
                original=prior,
                disposition=route,
                identityApproved=False,
            )
            stream.write(production.encode(result) + b"\n")
    require(not any(changes.values()) and sum(counts.values()) + routes["held"] == len(ledger), "COVERAGE")
    return dict(
        version=VERSION,
        prepared=str(run.SOURCE / "prepared.jsonl"),
        execution=str(run.DEST / "execution.jsonl"),
        originalComparisons=str(run.DEST / "reconciliation/comparisons.jsonl"),
        originalRejectedRequests=len(rejected),
        requests=len(records),
        fullyValidated=len(records) - len(held),
        comparisons=len(ledger),
        validated=sum(counts.values()),
        dispositions=routes,
        recommendations=counts,
        added=added,
        historicalDiagnostic=historical(out, pin),
        providerCalls=0,
        identityApprovals=0,
    )


if __name__ == "__main__":
    review.cache.cli(DEST, build)
