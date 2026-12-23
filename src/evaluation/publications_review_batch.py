"""R4.3. One immutable incremental review Batch, with no semantic retries."""
import argparse
import json
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from src.evaluation import publications_review as review
from src.evaluation import step14_production_batch as production
from src.evaluation.build_step13_pre_alignment import read, require
from src.extraction.llm.publications.publications_recovery import personal_key

batch = production.b
base = review.emb.old
ROOT = review.emb.ROOT
SOURCE = Path("var/study2_step14/review-extension/v1")
DEST = SOURCE.parents[1] / "review-batch-extension/v1"
PARENT = "0c2ea9d7f1662223da367fcf35a17d07ef287b910159f93c0ad02a064004c0d4"
INPUT = "139677a6c2bff54ebb643fb5797e49316940b18ef214d773547da02fe007e785"
CAPACITY = 180_000_000
ONLINE = ("count", "submit", "remote", "collect")
CATEGORIES = (
    "same_entity_candidate",
    "shared_reference_target_only",
    "conceptual_similarity_only",
    "different_entities_candidate",
    "abstain",
)


def workload() -> tuple[dict, list]:
    """Check the authorized bytes, native identities, occurrence bindings and exact pair set."""
    require(
        Path.cwd() == ROOT and SOURCE.resolve() == ROOT / SOURCE and DEST.resolve() == ROOT / DEST,
        "WRONG_ROOT",
    )
    base.check(SOURCE / "manifest.json", PARENT)
    manifest = read(SOURCE / "manifest.json")
    require(
        manifest["authority"] == str(SOURCE) and manifest["outputHashes"]["batch-input.jsonl"] == INPUT,
        "WRONG_SOURCE",
    )
    for name, h in manifest["inputHashes"].items():
        if name.startswith("src/") or name.startswith("docs/"):
            base.check(Path(name), h)
    for name, h in manifest["outputHashes"].items():
        path = SOURCE / name
        require(not path.is_symlink(), "SOURCE_LINK")
        base.check(path, h)
    deferred = {x["pairKeySha256"] for x in review.rows(SOURCE / "deferred.jsonl")}
    expected = set()
    for group in review.rows(SOURCE / "representatives.jsonl"):
        expected.update(group["fresh"])
    require(len(deferred) == 1 and deferred <= expected and len(expected) == 7230, "DEFERRAL")
    expected -= deferred
    endpoints = {
        x["occurrenceID"]: review.token(x) for x in review.rows(SOURCE / "endpoint-provenance.jsonl")
    }
    records = {}
    ids = set()
    entries = []
    with (SOURCE / "batch-input.jsonl").open("rb") as stream:
        for p, line in zip(review.rows(SOURCE / "prepared.jsonl"), stream, strict=True):
            item, encoded = batch.input_line(p, 1, production.fingerprint)
            rid = item["rid"]
            require(line == encoded and rid not in records and item["custom_id"] not in ids, "BATCH_DRIFT")
            ids.add(item["custom_id"])
            body, binding = p["body"], p["binding"]
            uid = binding["unitID"]
            payload = json.loads(body["input"])
            require(
                rid == "step14:" + uid
                and uid.startswith("R42-")
                and body["model"] == "gpt-6.1-sol"
                and body["reasoning"] == {"effort": "medium"}
                and body["max_output_tokens"] == 16384
                and body["instructions"] == production.INSTRUCTIONS
                and body["store"] is False
                and body["text"]["format"]["schema"] == production.c.p.schema_for(uid, payload),
                "CONTRACT_DRIFT",
            )
            for ref in binding["entities"].values():
                require(endpoints[ref["occurrenceID"]] == ref["endpointRecordSha256"], "ENDPOINT_DRIFT")
            for pair in payload["pairs"]:
                key = binding["pairs"][pair["id"]]
                occurrences = sorted(binding["entities"][x]["occurrenceID"] for x in pair["entities"])
                require(key == review.token(occurrences) and key in expected, "PAIR_DRIFT")
                expected.remove(key)
            require(len(binding["pairs"]) == len(payload["pairs"]), "PAIR_COUNT")
            records[rid] = p
            estimate = (len(production.encode(body)) + 3) // 4
            entries.append(
                dict(
                    identity=item["identity"],
                    customID=item["custom_id"],
                    pairs=len(binding["pairs"]),
                    estimatedCostUSD=(estimate * 1.25 + 16384 * 5) / 1e6,
                )
            )
    require(len(records) == 2185 and not expected, "WORKLOAD_COVERAGE")
    require(
        len(entries) <= batch.MAX_REQUESTS
        and (SOURCE / "batch-input.jsonl").stat().st_size <= batch.MAX_BYTES,
        "BATCH_FILE_LIMIT",
    )
    return records, entries


def client() -> production.API:
    """Never read environment credentials or invoke the historical credential loader."""
    return production.API(personal_key(ROOT / ".env"))


def process(p, receipt, n, first=None):
    """Guard the provider envelope before applying the original semantic validator."""
    row = receipt["row"]
    wrapper = row.get("response") or {}
    if (
        row.get("error")
        or wrapper.get("status_code") != 200
        or (receipt["providerResponse"] or {}).get("error")
    ):
        return dict(processable=False, retryEligible=False, status="provider_error", identityApproved=False)
    return production.process(p, receipt, n, first)


def controller(paired, native):
    """Recompute every receipt and outcome during locked journal replay."""

    def record(row, p, bid, n):
        """Associate authentic wrapper and price using the original Batch adapter."""
        require(
            n == 1 and row["custom_id"] == batch.input_line(p, 1, production.fingerprint)[0]["custom_id"],
            "RESPONSE_BINDING",
        )
        return batch.response_record(row, p, paired, bid, n)

    def prepared(p, entry):
        """Bind body and full evidence sidecar."""
        require(production.fingerprint(p) == entry["identity"], "PREPARED_DRIFT")

    def receipt(p, value):
        """Verify provider provenance and usage."""
        require(value == record(value["row"], p, value["batchID"], value["number"]), "RECEIPT_DRIFT")

    def outcome(p, r, value, n):
        """Preserve native rejection and abstention outcomes."""
        require(value == process(p, r, n), "OUTCOME_DRIFT")

    return production.batch_journal(native, prepared, production.fingerprint, outcome, receipt), record


def count(log, api, records, native):
    """Resume uncounted bodies under the journal lock, one read-only call per body."""
    for rid, p in records.items():
        if rid not in log.state:
            log.append("prepared", rid, native.bundle(p))
        if rid not in log.tokens:
            log.append(
                "token_count",
                rid,
                dict(provider=api.count(p["body"]), bodySha256=production.fingerprint(p)["bodySha256"]),
            )
            if len(log.tokens) % 100 == 0:
                print(f"Counted {len(log.tokens)}/{len(records)}", flush=True)


def check_plan(log):
    """Require one complete byte-identical file and one attempt per request."""
    require(log.queue_capacity == CAPACITY and len(log.jobs) <= 1, "EXECUTION_DRIFT")
    for jid in log.jobs:
        plan = log.job(jid, "plan")
        require(
            plan["sha256"] == log.manifest["batchSha256"]
            and len(plan["items"]) == len(log.entries)
            and all(i["number"] == 1 for i in plan["items"]),
            "PLAN_DRIFT",
        )
        base.check(log.path.parent / plan["filename"], plan["sha256"])


def submit(log, api, native):
    """Never split, repack, retry a rejection or issue a second creation POST."""
    require(log.tokens.keys() == log.entries.keys(), "COUNT_FIRST")
    require(sum(log.tokens.values()) <= CAPACITY, "QUEUE_CAPACITY")
    if not log.jobs:
        # The shared packer prints an intermediate snapshot every hundred lines.
        with redirect_stdout(StringIO()):
            batch.make_job(log, api, None, native, production.fingerprint, CAPACITY, batch.MAX_REQUESTS)
    check_plan(log)
    jid, events = next(iter(log.jobs.items()))
    require("submission_rejected" not in events, "REJECTED_STOP")
    if "submitted" not in events:
        require(batch.submit(log, jid, api), "FOREIGN_ACTIVE_BATCH_STOP")
    with redirect_stdout(StringIO()):
        batch.save_status(log)


def remote(log, api):
    """Refresh status only, without downloading, creating or submitting anything."""
    require(log.jobs, "NO_PLAN")
    for jid, events in log.jobs.items():
        require("submitted" in events, "NO_CONFIRMED_BATCH")
        if "downloads" in events:
            continue
        bid = log.job(jid, "submitted")["id"]
        value = api.retrieve(bid)
        batch.check_batch_binding(log, jid, value)
        require(value["id"] == bid, "BATCH_ID_DRIFT")
        if "snapshot" not in events or log.job(jid, "snapshot") != value:
            log.append("snapshot", jid, value)


def provider_status(log):
    """Expose remote counts independently from local receipt and validation counts."""
    total = len(log.entries)
    if not log.jobs:
        return dict(status="not_submitted", total=total)
    jid, events = next(iter(log.jobs.items()))
    if "submitted" not in events:
        state = next(
            k
            for k in ("submission_rejected", "submit_intent", "uploaded", "upload_intent", "plan")
            if k in events
        )
        return dict(status=state, total=total)
    value = log.job(jid, "snapshot" if "snapshot" in events else "submitted")
    result = dict(batchID=value["id"], status=value["status"], total=total)
    counts = value.get("request_counts")
    if counts is not None:
        done, failed = counts["completed"], counts["failed"]
        require(
            counts["total"] in (0, total) and min(done, failed) >= 0 and done + failed <= total,
            "REMOTE_COUNTS",
        )
        result.update(completed=done, failed=failed, pending=total - done - failed)
    return result


def report(log, records, ledger=None):
    """Partition every request and comparison, preserving unresolved results explicitly."""
    states = (
        "pending",
        "validated",
        "invalid",
        "incomplete",
        "provider_error",
        "provider_failed_or_unresolved",
        "missing",
        "unvalidated",
    )
    requests = Counter(dict.fromkeys(states, 0))
    pairs = requests.copy()
    provider_responses = Counter()
    categories = Counter(dict.fromkeys(CATEGORIES, 0))
    usage = Counter()
    downloaded = any("downloads" in ev for ev in log.jobs.values())
    for rid, p in records.items():
        key = (rid, 1)
        values = {}
        state = "missing" if downloaded else "pending"
        if key in log.receipts:
            receipt = log.payload_at(log.receipts[key])
            state = "unvalidated"
            provider_responses[(receipt["providerResponse"] or {}).get("status") or "no_response_status"] += 1
            for name in ("input_tokens", "output_tokens", "total_tokens"):
                amount = (receipt["usage"] or {}).get(name)
                if type(amount) is int and amount >= 0:
                    usage[name] += amount
        if key in log.outcomes:
            native = log.payload_at(log.outcomes[key])["native"]
            status = (receipt["providerResponse"] or {}).get("status")
            if native["processable"]:
                state = "validated"
                values = {a["pairID"]: a["recommendation"] for a in native["recommendations"]["assessments"]}
                require(values.keys() == p["binding"]["pairs"].keys(), "VALIDATION_COVERAGE")
            elif native["status"] == "provider_error":
                state = "provider_error"
            elif status == "completed":
                state = "invalid"
            elif status == "incomplete":
                state = "incomplete"
            else:
                state = "provider_failed_or_unresolved"
        requests[state] += 1
        for pid, k in p["binding"]["pairs"].items():
            pairs[state] += 1
            if pid in values:
                categories[values[pid]] += 1
            if ledger is not None:
                ledger.append(
                    dict(
                        requestID=rid,
                        pairID=pid,
                        pairKeySha256=k,
                        status=state,
                        recommendation=values.get(pid),
                        customID=log.entries[rid]["customID"],
                        receiptOffset=log.receipts.get(key),
                        outcomeOffset=log.outcomes.get(key),
                    )
                )
    require(
        sum(categories.values()) == pairs["validated"]
        and set(categories) == set(CATEGORIES)
        and sum(pairs.values()) == sum(e["pairs"] for e in log.entries.values()),
        "ACCOUNTING",
    )
    local = batch.summary(log)
    return dict(
        provider=provider_status(log),
        providerResponseStatuses=provider_responses,
        runManifestSha256=log.pin,
        requestCount=len(records),
        comparisonCount=sum(pairs.values()),
        unresolvedComparisons=sum(pairs.values()) - pairs["validated"],
        requests=requests,
        comparisons=pairs,
        recommendations=categories,
        counted=len(log.tokens),
        inputTokens=sum(log.tokens.values()),
        usage=usage,
        queueCapacity=log.queue_capacity,
        reserved=log.reserved_tokens(),
        receipts=len(log.receipts),
        settled=any("settled" in ev for ev in log.jobs.values()),
        accounting={
            k: local[k]
            for k in (
                "actualUSD",
                "actualFullyCategorizedUSD",
                "cumulativeUsagePricedUSD",
                "unknownUsageAttempts",
                "conservativeCostAttempts",
                "submittedAttemptsAwaitingUsage",
                "uncertainSubmissionRequests",
            )
        },
    )


def finalize(log, records, record):
    """Recheck downloaded file hashes, IDs and original outcomes offline before sealing reconciliation."""
    check_plan(log)
    require(log.jobs, "NO_BATCH")
    jid, events = next(iter(log.jobs.items()))
    require("downloads" in events, "COLLECT_FIRST")
    errors = []
    try:
        batch.reconcile_results(log, jid, process, record)
    except ValueError as exc:
        if not str(exc).startswith(("MISSING_BATCH_RESULTS_STOP", "FAILED_OR_CANCELLED_BATCH_STOP")):
            raise
        errors.append(str(exc))
    ledger = []
    summary = report(log, records, ledger)
    summary.update(errors=errors, journalHead=log.head, journalSeq=log.seq, runManifestSha256=log.pin)
    root = log.path.parent / "reconciliation"
    data = b"".join(production.encode(row) + b"\n" for row in ledger)
    summary["comparisonLedgerSha256"] = production.sha(data)
    for path, content in (
        (root / "comparisons.jsonl", data),
        (root / "summary.json", production.encode(summary) + b"\n"),
    ):
        if path.exists():
            require(path.read_bytes() == content, "RECONCILIATION_DRIFT")
        else:
            root.mkdir(exist_ok=True)
            batch.replace_atomic(path, content)
    return summary


def run(action: str) -> dict:
    """Only the fixed private root can be initialized or operated."""
    records, entries = workload()
    paired, native, pins = production.shared.infrastructure()
    journal, record = controller(paired, native)
    modules = (
        production,
        production.c.p,
        batch,
        production.transport,
        production.shared,
        batch.baseline,
        batch.baseline.provider,
    )
    files = [Path(m.__file__).resolve().relative_to(ROOT) for m in modules]
    files.extend(
        [
            Path(__file__).resolve().relative_to(ROOT),
            Path("src/extraction/llm/publications/publications_recovery.py"),
            Path("src/extraction/llm/publications/batch_journal.py"),
            Path("src/extraction/llm/publications/resumable_production_journal.py"),
        ]
    )
    manifest = dict(
        version="incremental-assessment/1",
        source=str(SOURCE),
        sourceSha256=PARENT,
        batchSha256=INPUT,
        generatorPins=pins,
        implementationPins={str(f): base.file_hash(f) for f in files},
        requests=entries,
        maximumAttemptsPerRequest=1,
        meaningfulSampleRequests=100,
        queuedTokenLimit=CAPACITY,
        kgAuthorized=False,
    )
    data = production.encode(manifest) + b"\n"
    if action == "prepare" and not DEST.exists():
        DEST.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=DEST.parent) as tmp:
            stage = Path(tmp) / "run"
            stage.mkdir()
            batch.replace_atomic(stage / "run-manifest.json", data)
            with journal(stage / "execution.jsonl", data, production.sha(data)):
                pass
            stage.rename(DEST)
    for name in ("run-manifest.json", "head.json", "execution.jsonl"):
        path = DEST / name
        require(path.is_file() and not path.is_symlink(), "MISSING_EXECUTION_AUTHORITY")
    require((DEST / "run-manifest.json").read_bytes() == data, "EXECUTION_MANIFEST_DRIFT")
    with journal(DEST / "execution.jsonl", data, production.sha(data)) as log:
        check_plan(log)
        if action in ONLINE:
            api = client()
            if action == "count":
                count(log, api, records, native)
            elif action == "submit":
                submit(log, api, native)
            elif action == "remote":
                remote(log, api)
            else:
                require(any("submit_intent" in ev for ev in log.jobs.values()), "NO_SUBMISSION_INTENT")
                errors = batch.collect_once(log, api, process, record)
                with redirect_stdout(StringIO()):
                    batch.save_status(log)
                if errors:
                    return dict(report(log, records), errors=errors)
        if action == "verify":
            return finalize(log, records, record)
        return report(log, records)


def main() -> None:
    """Require an explicit gate for researcher-terminal network operations."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "status", "verify", *ONLINE))
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if args.action in ONLINE and not args.execute:
        parser.error("network operations require --execute")
    result = run(args.action)
    print(json.dumps(result, sort_keys=True, indent=2))
    if result.get("errors") or (args.action in ("collect", "verify") and not result["settled"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
