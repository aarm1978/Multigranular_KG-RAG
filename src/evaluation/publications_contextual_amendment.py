"""R4.4.2 offline contextual amendment and separate historical diagnostic."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

from src.evaluation import publications_contextual_batch as batch
from src.evaluation.build_step13_pre_alignment import read, require

source, w = batch.source, batch.workflow
DEST = w.BASE / "contextual-amendment/v1"
RESULTS = batch.DEST / "results"
STAMP = "76711956d388f7d4268f3e0aaa4d735f6481052387b23da33d41e8c4da2472c1"
VALID = "validated_hypotheses_only"
FIELDS = ("assessments", "typedRelations", "ontologyGaps")


def native_error(value: dict, body: dict):
    """Report native binding failures only. Schema or structural drift stops the run."""
    try:
        w.validate(value, body)
    except ValueError as exc:
        return str(exc)
    return None


def separate(row, ids, roles, owners, aliases):
    """Extract only known same-request contextual references in their authored roles."""
    context = []
    for role in roles:
        local = []
        for index, ref in enumerate(row[role]):
            owner = owners.get(ref)
            if owner is None or owner in ids:
                local.append(ref)  # Unknown IDs must still fail native validation.
            else:
                context.append(
                    dict(role=role, index=index, evidenceID=ref, alias=owner, occurrenceID=aliases[owner])
                )
        row[role] = local
    return context


def scoped(body, payload, ids):
    """Limit the pilot coverage check to one independently examined membership."""
    subset = [e for e in payload["occurrences"] if e["occurrenceID"] in ids]
    return dict(body, input=json.dumps(dict(payload, occurrences=subset)))


def recover(value: dict, body: dict, aliases: dict) -> dict:
    """Audit independent rows, then validate the complete operational envelope unchanged in scope."""
    failure = native_error(value, body)
    require(failure, "ALREADY_ACCEPTED")
    payload = json.loads(body["input"])
    endpoints = [e["occurrenceID"] for e in payload["occurrences"]]
    require(len(endpoints) == len(aliases) and set(endpoints) == set(aliases), "ALIAS_DRIFT")
    owners = {}
    for e in payload["occurrences"]:
        for q in e["evidence"]:
            ref = q["evidenceID"]
            require(ref not in owners, "AMBIGUOUS_EVIDENCE")
            owners[ref] = e["occurrenceID"]
    candidate = {k: [] for k in FIELDS}
    changes, held, gaps = [], [], []
    assessments = []
    for original in value["assessments"]:
        a = deepcopy(original)
        ids = set(a["occurrenceIDs"])
        if a["category"] != "broader_correspondence":
            a["broaderReferent"] = None
        context = separate(a, ids, ("supportingEvidenceIDs", "contradictoryEvidenceIDs"), owners, aliases)
        one = dict(candidate, assessments=[a])
        reason = native_error(one, scoped(body, payload, ids))
        if ids - {owners.get(q) for q in a["supportingEvidenceIDs"]}:
            reason = reason or "UNSUPPORTED_MEMBER"
        assessments.append((a, context, reason))
    # A nonidentity claim entirely within a strict group opposes that group.
    # A larger distinction does not declare every possible pair distinct.
    strict = [set(a["occurrenceIDs"]) for a, _, _ in assessments if a["category"] == "strict_identity"]
    negative = [
        set(a["occurrenceIDs"])
        for a, _, _ in assessments
        if a["category"] in {"distinct", "related_nonidentical"}
    ]
    for i, (a, context, reason) in enumerate(assessments):
        ids = set(a["occurrenceIDs"])
        if (a["category"] == "strict_identity" and any(group <= ids for group in negative)) or (
            a["category"] in {"distinct", "related_nonidentical"} and any(ids <= group for group in strict)
        ):
            reason = reason or "OPPOSED_MEMBERSHIP"
        original = value["assessments"][i]
        if reason:
            held.append(dict(field="assessments", index=i, original=original, reason=reason))
        else:
            if a != original:
                changes.append(
                    dict(
                        field="assessments",
                        index=i,
                        original=original,
                        context=context,
                        operationalIndex=len(candidate["assessments"]),
                    )
                )
            candidate["assessments"].append(a)

    covered = {o for a in candidate["assessments"] for o in a["occurrenceIDs"]}
    check = body if covered == set(aliases) else scoped(body, payload, covered)
    for field in ("typedRelations", "ontologyGaps"):
        for i, original in enumerate(value[field]):
            row = deepcopy(original)
            context = []
            if field == "typedRelations":
                ids = {row["subject"], row["object"]}
                context = separate(row, ids, ("evidenceIDs",), owners, aliases)
            else:
                ids = set(row["occurrenceIDs"])
            reason = (
                native_error(dict(candidate, **{field: [row]}), check) if ids <= covered else "HELD_ENDPOINT"
            )
            if reason:
                (gaps if field == "ontologyGaps" else held).append(
                    dict(field=field, index=i, reason=reason, original=original)
                )
            else:
                if context:
                    changes.append(
                        dict(
                            field=field,
                            index=i,
                            original=original,
                            context=context,
                            operationalIndex=len(candidate[field]),
                        )
                    )
                candidate[field].append(row)
    error = native_error(candidate, body)
    return dict(
        originalFailure=failure,
        changes=changes,
        held=held,
        gapDiagnostics=gaps,
        finalFailure=error,
        status="held" if error or held else VALID,
        hypotheses=candidate,
        resolved=w.resolve_output(candidate, aliases),
    )


def process(out, pin, historical=False):
    """Bind original execution records and isolate the historical counterfactual."""
    if historical:
        root = w.ROOT
        parent = source.authority(pin, root, source.WORKFLOW)
        requests = source.indexed(parent("requests.jsonl"), "custom_id")
        aliases = read(parent("alias-bindings.json"))
        raw = source.indexed(
            pin(
                root / "execution/output_file_id.jsonl",
                "c0f2d88756e7a7da44e5c28dee3f2cca7def26c4cb4ae13de983b5c78b2cacac",
            ),
            "custom_id",
        )
        require(
            len(requests) == 1795 and len(raw) == 1792 and raw.keys() <= requests.keys(), "HISTORICAL_INPUT"
        )
    else:
        root = RESULTS
        pin(root / "manifest.json", STAMP)
        pin(source.DEST / "manifest.json", batch.PARENT)
        batch.run("verify")
        requests = source.indexed(pin(source.DEST / "requests.jsonl", batch.INPUT), "custom_id")
        aliases = read(pin(root / "alias-bindings.json"))
    require(requests.keys() == aliases.keys(), "ALIAS_COVERAGE")
    totals, causes, context, diagnostics = Counter(), Counter(), Counter(), Counter()
    records = []
    for uid, request in requests.items():
        prefix = root / "execution" / uid
        report = read(pin(prefix.with_suffix(".validation.json")))
        body = request["body"]
        response = read(pin(prefix.with_suffix(".response.json")))
        require(response["status"] == "completed", "INCOMPLETE_RESPONSE")
        if historical:
            if uid in raw:
                require(raw[uid]["response"]["body"] == response, "HISTORICAL_RESPONSE_DRIFT")
            else:
                require(
                    read(pin(prefix.with_suffix(".intent.json"))) == dict(unitID=uid, transport="live"),
                    "LIVE_BINDING",
                )
        if report["status"] == VALID:
            totals["originalAccepted"] += 1
            if historical:
                continue
            value = read(pin(prefix.with_suffix(".hypotheses.json")))
            resolved = read(pin(prefix.with_suffix(".resolved-hypotheses.json")))
            require(w.resolve_output(value, aliases[uid]) == resolved, "ACCEPTED_DRIFT")
            record = dict(status=VALID, hypotheses=value, resolved=resolved)
        else:
            require(report["status"] == "invalid_or_incomplete", "UNEXPECTED_STATUS")
            value = w.transport.decode(w.live.provider.extract_model_output(response))
            record = recover(value, body, aliases[uid])
            causes[record["originalFailure"]] += 1
            diagnostics.update(g["reason"] for g in record["gapDiagnostics"])
            for change in record["changes"]:
                context.update(q["role"] for q in change["context"])
                if (
                    change["field"] == "assessments"
                    and change["original"]["category"] != "broader_correspondence"
                    and change["original"]["broaderReferent"] is not None
                ):
                    totals["clearedReferents"] += 1
            totals["heldRows"] += len(record["held"])
            totals["recovered" if record["status"] == VALID else "heldRequests"] += 1
        record.update(
            custom_id=uid,
            diagnosticOnly=historical,
            originalStatus=report["status"],
            originalPrefix=str(prefix),
            responseSha256=source.token(response),
            bodySha256=source.token(body),
            aliasBindings=aliases[uid],
        )
        records.append(record)
        if record["status"] == VALID:
            v = record["hypotheses"]
            totals.update({k: len(v[k]) for k in FIELDS})
            totals.update(a["category"] for a in v["assessments"])
    source.emit(out / ("historical-diagnostic.jsonl" if historical else "responses.jsonl"), records)
    return dict(
        requests=len(requests),
        counts=totals,
        originalFailures=causes,
        contextualCitations=context,
        gapDiagnostics=diagnostics,
    )


def build(out: Path, pin):
    """Prepare hypotheses only, with no semantic adoption or historical replacements."""
    pin(Path(__file__).relative_to(Path.cwd()))
    return dict(
        incremental=process(out, pin), historicalDiagnosticOnly=process(out, pin, True), identityApprovals=0
    )


if __name__ == "__main__":
    source.review.cache.cli(DEST, build)
