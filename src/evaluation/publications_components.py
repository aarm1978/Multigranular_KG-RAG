"""R4.6.1 component preparation, prior-reading audit and separate second-pass estimates."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from statistics import quantiles

from src.evaluation import publications_membership as m
from src.evaluation import step14_final_components as final
from src.evaluation.build_step13_pre_alignment import read, require

r, c, w, component = m.r, m.c, m.w, m.component
rows, emit, indexed = m.rows, m.emit, m.indexed
DEST = w.BASE / "components-extension/v1"
PARENT = "9456ad0fd5f536f78ba8d076ead29d9a0cf851c4078ea005c24bcd5a31813dcf"
FIRST = "9bd79c0ba6839d2d321d713966d5ebfbd145c6eac540a74d2d6bf1dbd975b010"
SECOND = "4d67ae1b3617ebf9a0c8fe1b45ea4a7e4c598ef891606012b8e54ca06465f7e8"


def calibration(pin, first):
    """Use the original final-pass algorithm and authentic first-pass usage."""
    manifest = read(pin(final.ROOT / "manifest.json", SECOND))
    total = Counter()
    ratios = []
    for request in rows(first("requests.jsonl")):
        uid = request["custom_id"]
        path = component.ROOT / "execution" / (uid + ".response.json")
        response = read(pin(path, manifest["inputHashes"][str(path)]))
        body = request["body"]
        n = len(json.loads(body["input"])["occurrences"])
        usage = response["usage"]
        require(response["status"] == "completed", "HISTORICAL_RESPONSE")
        total.update(input_tokens=usage["input_tokens"], output_tokens=usage["output_tokens"], occurrences=n)
        ratios.append(usage["output_tokens"] / n)
    require(
        total == read(pin(final.ROOT / "summary.json", manifest["outputHashes"]["summary.json"]))["v1Usage"],
        "USAGE_DRIFT",
    )
    size = sum(len(w.live.encode(x["body"])) for x in rows(first("requests.jsonl")))
    return dict(
        inputs=total["input_tokens"] / size,
        outputs=total["output_tokens"] / total["occurrences"],
        high=quantiles(ratios, n=100, method="inclusive")[94],
    )


def estimate(body, n, rates, second=False):
    """Test serialized sizes, schema, output and context headroom without dispatch."""
    if second:
        body["max_output_tokens"] = min(
            final.MAX_OUTPUT, 1024 * math.ceil((2048 + 2 * rates["high"] * n) / 1024)
        )
    cap = body["max_output_tokens"]
    size = len(w.live.encode(body))
    room = final.CONTEXT - size - 2048 - cap
    schema = body["text"]["format"]["schema"]
    counts = final.pilot_preflight.check_schema_limits(schema)
    final.Draft202012Validator.check_schema(schema)
    failures = []
    if room <= 0:
        failures.append("context")
    if n * rates["high"] >= cap:
        failures.append("output")
    if not second and (n > component.MAX_MEMBERS or size > component.MAX_INPUT_BYTES):
        failures.append("first_pass_size")
    return dict(
        bytes=size,
        outputCap=cap,
        estimatedInput=math.ceil(size * rates["inputs"]),
        estimatedOutput=math.ceil(n * rates["outputs"]),
        headroom=room,
        schemaCounts=counts,
        failures=failures,
    )


def questions(parent):
    """Preserve competing complete scopes and exact locks without proposing their union."""
    objects = indexed(parent("original-objects.jsonl"), "group")
    cases = []
    for q in rows(parent("components.jsonl")):
        cases.append(
            dict(
                unitID=q["case"],
                origin="component",
                ids=q["occurrences"],
                scopes=q["scopes"],
                protected=[objects[t]["originalOccurrences"] for t in q["protected"]],
                prior=q["groups"],
                second=q["aboveFirstPassLimit"],
            )
        )
    for a in rows(parent("candidates.jsonl")):
        if a["disposition"] != "extension_evidence_needed":
            continue
        (t,) = a["common"]
        old = objects[t]
        require(
            old["production"]["authority"] == "automatic_prediction"
            and old["production"]["disposition"] == "materialized"
            and not a["holds"]
            and not a["components"],
            "BOUNDARY_DRIFT",
        )
        scopes = [dict(ids=old["originalOccurrences"], origins=[["original", t]])]
        scopes.extend(dict(ids=k["ids"], origins=[[k["source"], k["id"]]]) for k in a["claims"])
        ids = sorted({o for group in scopes for o in group["ids"]})
        require(len(ids) == a["boundarySize"], "BOUNDARY_SIZE")
        cases.append(
            dict(
                unitID="E-" + a["candidate"][:16],
                origin="extension",
                candidate=a["candidate"],
                ids=ids,
                scopes=scopes,
                protected=[],
                prior=[t],
                sampledOriginal=old["sampledOriginal"],
                second=a["boundaryFit"] != "fits",
            )
        )
    require(
        len({x["unitID"] for x in cases}) == len(cases)
        and sum(len(x["ids"]) for x in cases) == len({o for x in cases for o in x["ids"]}),
        "CASE_COLLISION",
    )
    return cases


def prior_readings(pin, first, delta):
    """Index previous presentations separately from the scientific claims they produced."""
    root = m.batch.DEST / "results"
    hashes = read(pin(root / "manifest.json", m.RESULTS))

    def result(name):
        """Verify a collected ledger before indexing its records."""
        return pin(root / name, hashes[name])

    units = indexed(result("unit-summaries.jsonl"), "unitID")
    items = list(rows(result("item-ledger.jsonl")))
    history = r.authority(pin, w.ROOT, r.WORKFLOW)
    windows = r.authority(pin, c.coverage.ROOT, c.WINDOWS)
    sources = {}
    for label, path in (
        ("historical_context", history("units.jsonl")),
        ("historical_collective", windows("units.jsonl")),
        ("historical_component", first("components.jsonl")),
    ):
        for x in rows(path):
            sources[label, x["unitID"]] = set(x["occurrenceIDs"])
    context = list(rows(delta("contextual.jsonl")))
    for x in context:
        sources["context", x["unitID"]] = set(x["representatives"])
    for u, x in units.items():
        sources["collective", u] = set(x["aliasBindings"].values())
    requests = indexed(delta("requests.jsonl"), "custom_id")
    return sources, units, items, context, requests


def prior_partition(case, body, aliases, prior):
    """Avoid repeating an identical partition with only compatible nested strict evidence."""
    sources, units, items, _, requests = prior
    ids = set(case["ids"])
    matches = []
    for (kind, u), seen in sources.items():
        if not ids <= seen:
            continue
        exact = ids == seen
        matches.append(dict(kind=kind, unitID=u, exact=exact))
        if not exact:
            continue
        require(kind != "historical_component", "PRIOR_COMPONENT")
        if kind != "collective":
            continue
        prev = units[u]
        original = requests[u]["body"]
        require(
            aliases == prev["aliasBindings"]
            and json.loads(body["input"])["occurrences"] == json.loads(original["input"])["occurrences"],
            "PRIOR_EVIDENCE_DRIFT",
        )
        strict = [
            x
            for x in items
            if x["unitID"] == u and x["category"] == "strict_identity" and set(x["occurrenceIDs"]) == ids
        ]
        if (
            prev["v3Status"] == "validated_hypotheses_only"
            and prev["partitionExact"]
            and len(strict) == 1
            and strict[0]["status"] == component.replay.VALID
            and strict[0]["reconciliationFlags"] == ["competing_complete_membership"]
        ):
            matches[-1]["completeStrict"] = True
    return matches


def workload(records):
    """Aggregate token scenarios separately by dispatch disposition."""
    inputs = sum(x["estimate"]["estimatedInput"] for x in records)
    outputs = sum(x["estimate"]["estimatedOutput"] for x in records)
    return dict(
        requests=len(records),
        occurrences=sum(len(x["ids"]) for x in records),
        estimatedInputTokens=inputs,
        estimatedOutputTokens=outputs,
        estimatedBatchUSD=round((inputs * 1.25 + outputs * 5) / 1e6, 5),
    )


def assessment_index(pin, prior, rep):
    """Index actual item references by representative, preserving assessment scope and origin."""
    history = r.authority(pin, m.coll.PRIOR, c.PRIOR)
    old = r.authority(pin, m.coll.replay.ROOT, c.ITEMS)
    closed = r.authority(
        pin,
        w.BASE / "identity-closure/v1",
        "38552f0c4b03772462d7fe47732eb266b92a94b787a85654a44843b9a7558c1f",
    )
    by_rep = defaultdict(list)

    def add(ref, item):
        """Preserve direct membership separately from any group-level inference."""
        ids = item["occurrenceIDs"]
        projected = {rep[o] for o in ids if o in rep}
        row = dict(
            reference=ref,
            category=item["category"],
            ids=ids,
            representatives=sorted(projected),
            status=item.get("status"),
            opposition=bool(item.get("modelItem", item).get("contradictoryEvidenceIDs")),
        )
        for o in sorted(projected):
            by_rep[o].append(row)

    for x in rows(history("assessment-inventory.jsonl")):
        add(["historical", x["unitID"], x["index"]], x["value"])
    for x in prior[3]:
        for i, a in enumerate(x["assessments"]):
            add(["context", x["unitID"], i], a)
    for label, ledger in (("old_collective", rows(old("item-ledger.jsonl"))), ("collective", prior[2])):
        for x in ledger:
            if x["itemType"] == "assessments":
                add([label, *m.coll.ref(x)], x)
    for x in rows(closed("component-assignments.jsonl")):
        add(["old_component", *x["reference"]], x["assessment"])
    return by_rep


def reconcile_leads(out, pin, parent, prior, cases, rep, members, proj):
    """Trace extension opportunities. A partial witness or a local abstention never closes a target."""
    groups, target, sample, excluded, links, originals = m.historical(pin, rep)
    _, pairs, changed, approvals, endpoints, bindings = r.recommendations(pin, proj)
    lookup = {tuple(sorted(x["occurrenceIDs"])): k for k, x in pairs.items()}
    by_rep = assessment_index(pin, prior, rep)
    pair_refs = defaultdict(list)
    for k, x in pairs.items():
        a, b = (rep.get(o, o) for o in x["occurrenceIDs"])
        for left, right in [(a, b), (b, a)]:
            pair_refs[left, target.get(right, right)].append(k)
    questions = {q["unitID"]: (q, set(m.projection(q["ids"], rep))) for q in cases}
    for q, ids in questions.values():
        q["assessmentRefs"] = sorted(
            {
                tuple(a["reference"])
                for o in ids
                for a in by_rep[o]
                if len(set(a["ids"]).intersection(q["ids"])) >= 2
            }
        )
        scope = set(q["ids"])
        q["pairRefs"] = sorted(k for k, p in pairs.items() if set(p["occurrenceIDs"]) <= scope)
    result = []
    for x in rows(parent("other-extension-leads.jsonl")):
        if x["fullScopes"]:
            continue
        o = x["representative"]
        cases_here = [(q, ids) for q, ids in questions.values() if o in ids]
        details = []
        for t, keys in x["targets"].items():
            original = set(originals[t])
            existing = set(groups[t]["members"])
            witnesses = m.cross_support([o], t, {o: x["targets"]}, pairs, groups)
            paired = pair_refs[o, t]
            require(set(keys) <= set(paired), "TARGET_DRIFT")
            refs = [a for a in by_rep[o] if existing.intersection(a["representatives"])]
            full = [
                a["reference"]
                for a in refs
                if original <= set(a["ids"]) and a["category"] == "strict_identity"
            ]
            tests = []
            if witnesses["full"]:
                for occ in sorted({v for k in keys for v in pairs[k]["occurrenceIDs"] if rep[v] == o}):
                    trial = m.route_b(
                        original | {occ}, lookup, pairs, members, endpoints, approvals, bindings
                    )
                    tests.append(dict(occurrence=occ, **trial))
            reasons = []
            if t in x["protected"]:
                reasons.append("approval")
            if groups[t]["disposition"] != "materialized":
                reasons.append("held")
            if excluded[o]:
                reasons.append("excluded")
            if any(
                pairs[k]["category"] == r.NEG or (pairs[k]["assessment"] or {}).get("conflictEvidenceIDs")
                for k in paired
            ):
                reasons.append("pair_opposition")
            if any(a["category"] in ("distinct", "related_nonidentical") or a["opposition"] for a in refs):
                reasons.append("assessment_opposition")
            if any(set(k[::2]) == {o, t} for k in links):
                reasons.append("typed_boundary")
            details.append(
                dict(
                    target=t,
                    sampledOriginal=t in sample,
                    reasons=reasons,
                    fullStrict=full,
                    routeB=tests,
                    assessments=[a["reference"] for a in refs],
                    comparisonKeys=sorted(paired),
                    presentations=[
                        dict(case=q["unitID"], status=q["status"], complete=original <= set(q["ids"]))
                        for q, ids in cases_here
                        if existing & ids
                    ],
                    **witnesses
                )
            )
        result.append(
            dict(
                representative=o,
                label=endpoints[o]["labels"][0],
                origin=x["disposition"],
                priorAssessments=by_rep[o],
                targets=details,
                cases={q["unitID"]: q["status"] for q, _ in cases_here},
                disposition="boundary_review"
                if len(details) > 1 or any(t["reasons"] for t in details)
                else "diagnostic_B_review"
                if any(a["permitted"] for t in details for a in t["routeB"])
                else "second_pass_dependency"
                if any(p["complete"] for t in details for p in t["presentations"])
                else "whole_scope_review",
            )
        )
    emit(out / "lead-review.jsonl", result)

    def counts(sub):
        """Count representatives separately from target-specific co-presentations."""
        return dict(
            total=len(sub),
            withAssessment=sum(bool(x["priorAssessments"]) for x in sub),
            targetAssessment=sum(any(t["assessments"] for t in x["targets"]) for x in sub),
            caseIncidence=Counter(s for x in sub for s in set(x["cases"].values())),
            jointReading=Counter(p["status"] for x in sub for t in x["targets"] for p in t["presentations"]),
            completeReading=sum(
                any(p["complete"] for t in x["targets"] for p in t["presentations"]) for x in sub
            ),
            fullStrict=sum(any(t["fullStrict"] for t in x["targets"]) for x in sub),
            diagnosticB=sum(any(a["permitted"] for t in x["targets"] for a in t["routeB"]) for x in sub),
            disposition=Counter(x["disposition"] for x in sub),
        )

    return {
        origin: counts([x for x in result if x["origin"] == origin])
        for origin in ("pair_lead_only", "competing_targets")
    }


def build(out, pin):
    """Construct a sealed bounded input and separate conditional second-pass scenarios."""
    for path in (
        __file__,
        m.__file__,
        component.__file__,
        final.__file__,
        component.replay.__file__,
        w.__file__,
    ):
        pin(Path(path).relative_to(Path.cwd()))
    parent = r.authority(pin, m.DEST, PARENT)
    delta = r.authority(pin, c.DEST, m.batch.PARENT)
    first = r.authority(pin, component.ROOT, FIRST)
    rates = calibration(pin, first)
    prior = prior_readings(pin, first, delta)
    template = next(rows(first("requests.jsonl")))["body"]
    cases = questions(parent)
    members, projections = r.population(pin)
    rep = {o: x["representative"] for o, x in projections.items()}
    endpoints = indexed(r.discovery.source(pin, r.discovery.UNIFIED, "endpoint-provenance.jsonl"))
    current = r.authority(pin, r.DEST, c.amended.batch.PARENT)
    endpoints.update(indexed(current("endpoint-provenance.jsonl")))
    records = {
        o: dict(occurrenceID=o, endpoint=endpoints[o], member=members[o], representative=rep[o])
        for q in cases
        for o in q["ids"]
    }
    emit(out / "provenance.jsonl", (records[o] for o in sorted(records)))
    retained = [
        dict(kind="new", reference=x["candidate"], members=x["representatives"])
        for x in rows(parent("candidates.jsonl"))
        if x["disposition"] == "new_proposal"
    ]
    retained.extend(
        dict(kind="extension", reference=x["scopeID"], members=m.projection(x["completeMembership"], rep))
        for x in rows(parent("full-extensions.jsonl"))
        if x["disposition"] == "supported_extension"
    )
    emit(out / "provisional.jsonl", retained)
    decisions = indexed(parent("collective.jsonl"), "groupID")
    requests, bindings = [], {}
    for q in cases:
        ids = q["ids"]
        q["provisionalIncidence"] = [
            x["reference"] for x in retained if set(x["members"]).intersection(rep[o] for o in ids)
        ]
        keys = sorted({tuple(sorted(x["ids"])) for x in q["scopes"]})
        require(
            sorted(set(ids)) == ids and all(set(k) <= set(ids) for k in keys + q["protected"]), "SCOPE_DRIFT"
        )
        body, a, s = component.request(ids, keys, endpoints, members, template)
        refs = component.replay.bind(json.loads(body["input"]), a, s, records)
        q["priorPresentations"] = prior_partition(q, body, a, prior)
        uid = "R461-" + q["unitID"]
        if q["second"]:
            body = final.final_body(body, a, q["protected"], [])
            q["status"] = "second_pass_only"
        elif any(x.get("completeStrict") for x in q["priorPresentations"]):
            require(
                all(
                    kind == "collective" and decisions[ref]["reasons"] == ["competing_complete_membership"]
                    for scope in q["scopes"]
                    for kind, ref in scope["origins"]
                ),
                "UNRESOLVED_PRIOR_CONTRAST",
            )
            q["status"] = "prior_partition_hold"
        else:
            q["status"] = "prepared"
        q.update(estimate=estimate(body, len(ids), rates, q["second"]), bodySha256=r.token(body))
        if q["second"]:
            continue
        require(not q["estimate"]["failures"] and not q["protected"], "UNSAFE_FIRST_PASS")
        binding = dict(
            aliases=a,
            sources=s,
            evidence=refs,
            members={o: members[o] for o in ids},
            protectedMemberships=q["protected"],
            priorMappings=q["prior"],
        )
        if q["status"] == "prior_partition_hold":
            w.live.save(out / "prior-partition-hold.json", dict(case=q["unitID"], body=body, binding=binding))
            continue
        require(not q["provisionalIncidence"], "PROVISIONAL_BOUNDARY")
        q["custom_id"] = uid
        requests.append(dict(custom_id=uid, method="POST", url="/v1/responses", body=body))
        bindings[uid] = binding
    emit(out / "requests.jsonl", requests)
    w.live.save(out / "bindings.json", bindings)
    leads = reconcile_leads(out, pin, parent, prior, cases, rep, members, projections)
    emit(out / "cases.jsonl", cases)
    return dict(
        retained=Counter(x["kind"] for x in retained),
        leads=leads,
        bounded=workload([q for q in cases if q["status"] == "prepared"]),
        oversized={
            kind: workload([q for q in cases if q["second"] and q["origin"] == kind])
            for kind in ("component", "extension")
        },
        priorHolds=[q["unitID"] for q in cases if q["status"] == "prior_partition_hold"],
    )


if __name__ == "__main__":
    r.review.cache.cli(DEST, build)
