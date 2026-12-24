"""R4.11 offline directed relation overlay and evidence-bound final questions."""
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

import json

import yaml

from src.evaluation import publications_final_identity as identity
from src.evaluation import step14_residual_relations as residual
from src.evaluation.build_step13_pre_alignment import read, require

d, r, m = identity.d, identity.r, identity.m
rows, emit = d.rows, d.emit
prep, w = residual.prep, residual.w
DEST = w.BASE / "relation-extension/v1"
PARENT = "5c28bf53f340aa2a50c281261b7c70cd41639d193acb03fb7bf4b48546a32249"


def ownership(c, parent):
    """Join original witnesses through Order 55 to the sealed R4.10 scopes."""
    mapping = r.indexed(parent("representatives.jsonl"), "representative")
    sizes = {g: len(x["members"]) for g, x in c.groups.items()}
    used = set()
    for x in rows(parent("inventory.jsonl")):
        key = r.token({k: x[k] for k in ("reference", "members", "kind")})
        for o in x["members"]:
            require(o not in used and mapping[o]["scope"] == key and c.rep[o] == o, "INVALID_SCOPE")
            used.add(o)
        for g in x["original"]:
            require(
                c.groups[g]["authority"] == "automatic_prediction"
                and c.groups[g]["disposition"] == "materialized"
                and set(c.groups[g]["members"]) < set(x["members"]),
                "PROTECTED_SCOPE",
            )
        sizes[key] = len(x["members"])
    require(used == mapping.keys(), "MAPPING_DRIFT")
    owner = {o: mapping[k]["scope"] if k in mapping else c.target[k] for o, k in c.rep.items()}
    root = w.BASE / "order55-extended/v1"
    crosswalk = r.authority(c.pin, root, "37718e0ef04a8ca6977eb5a8b50f18749fe8049323c77d742140e616112f7112")
    needed = {o for ids in c.originals.values() for o in ids} | c.rep.keys()
    reps = {
        x["original"]: x["representative"]
        for x in rows(crosswalk("graph/node-mapping.jsonl"))
        if x["original"] in needed
    }
    require(reps.keys() == needed and all(reps[o] == k for o, k in c.rep.items()), "ORDER55_DRIFT")
    for g, ids in c.originals.items():
        for o in ids:
            if o not in owner:
                require(reps[o] in c.groups[g]["members"] and reps[o] not in mapping, "OTHER_LANE")
                owner[o] = g
        require(len({owner[o] for o in ids}) == 1, "HISTORICAL_SPLIT")
    require(
        all(
            owner[o] == g
            for g, x in c.groups.items()
            if x["authority"] == "researcher_approved_exact"
            for o in c.originals[g]
        ),
        "APPROVAL_DRIFT",
    )
    return owner, sizes


def citations(evidence):
    """Recover the source quotation rather than authored citation text."""
    return [
        dict(binding=dict(occurrenceID=b["occurrenceID"], **b["quote"]))
        for e in evidence
        if (b := e["binding"])
    ]


def project(sides, owner):
    """Refuse silent fallback to a provisional endpoint outside the crosswalk."""
    require(all(o in owner for side in sides for o in side), "UNKNOWN_OCCURRENCE")
    return prep.project(sides, owner)


def historical(c, parent, owner, signatures, out):
    """Reproject ordered cited witnesses and check the independent incidence simulation."""
    path = r.history.ALIGN / "typed-relation-frame.jsonl"
    hashes = read(c.pin(r.review.emb.DEST / "manifest.json", r.review.cache.STAMP))["inputHashes"]
    inventory = {}
    changes = {}
    for x in rows(c.pin(path, hashes[str(path)])):
        old = x["subject"], x["predicate"], x["object"]
        meta = c.links[old]
        support = []
        projections = set()
        for s in x["support"]:
            sides = s["citedEndpoints"]
            require(
                project(sides, c.target) == old[::2]
                and [sorted({c.rep[o] for o in side}) for side in sides] == s["projectedCitedOccurrences"],
                "WITNESS_DRIFT",
            )
            a, b = project(sides, owner)
            require(a != b and signatures[s["signature"]]["name"] == old[1], "HISTORICAL_SIGNATURE")
            projections.add((a, old[1], b))
            support.append(
                dict(
                    kind="earlier_relation",
                    predicate=old[1],
                    occurrenceEndpoints=sides,
                    support=[dict(sourceJudgment=s, citations=citations(s["evidence"]))],
                )
            )
        (key,) = projections
        require(key not in inventory, "HISTORICAL_COLLISION")
        if key != old:
            changes[meta["line"]] = list(key)
        inventory[key] = dict(
            **meta,
            original=old,
            projected=key,
            support=support,
            changed=key != old,
            humanEvaluationTransferred=False,
        )
    require(
        len(inventory) == len(c.links)
        and changes == {x["line"]: x["simulated"] for x in rows(parent("typed-incidence.jsonl"))},
        "INCIDENCE",
    )
    emit(out / "historical.jsonl", inventory.values())
    return inventory


def questions(pin, owner, out):
    """Index historical readings by final witness pair, retaining the old case and scope."""
    index = defaultdict(list)
    log = []
    for root, stamp in [
        (w.BASE / "relation-closure/v1", d.prior.RELATIONS),
        (r.discovery.FINAL, r.discovery.PINS[r.discovery.FINAL]),
    ]:
        file = r.authority(pin, root, stamp)
        hashes = read(root / "manifest.json")["inputHashes"]
        for x in rows(file("judgments.jsonl")):
            sides = x["originalSides"]
            key = project(sides, owner)
            record = dict(
                unit=x["unit"],
                case=x["case"],
                index=x["index"],
                status=x["disposition"],
                source=str(root),
                projection=key,
            )
            log.append(record)
            if key and key[0] != key[1]:
                index[tuple(sorted(key))].append((record, x, hashes))
        if root == r.discovery.FINAL:
            folder = w.BASE / "residual-relations/v2"
            leads = r.authority(pin, folder, hashes[str(folder / "manifest.json")])("leads.jsonl")
        else:
            leads = prep.ROOT / "unresolved-leads.jsonl"
            pin(leads, hashes[str(leads)])
        audit = []
        for x in rows(leads):
            if root == r.discovery.FINAL:
                inputs = read(folder / "manifest.json")["inputHashes"]
                path = residual.identity.ROOT / "bindings" / (x["unit"] + ".json")
                aliases = read(pin(path, inputs[str(path)]))["aliases"]
                sides = residual.projected_lead(x, aliases, owner)
            else:
                version, uid, _ = x["reference"]
                path = (
                    (prep.final.ROOT if version == "v2" else prep.final.previous.ROOT)
                    / "bindings"
                    / (uid + ".json")
                )
                pin(path, hashes[str(path)])
                sides = prep.recover(x, owner)
            audit.append(
                dict(
                    original=x,
                    sides=sides,
                    projection=project(sides, owner) if sides else None,
                    newlyBound=bool(sides and not x.get("projectedSides")),
                )
            )
        emit(out / (root.parent.name + "-leads.jsonl"), audit)
    emit(out / "judgments.jsonl", log)
    return index


def prior_cases(pin, entries, row):
    """Compare the evidence actually offered to each earlier case, including abstentions."""
    current = {(o, b["fullQuoteSha256"], r.token(b["reference"])) for o, b in prep.cited(row)}
    for record, x, hashes in entries:
        path = x["sourceBinding"]
        binding = read(pin(Path(path), hashes[path]))
        case = binding["cases"][x["case"]]
        offered = [binding["evidence"][k] for k in case["evidence"]]
        previous = {
            (b["occurrenceID"], b["quote"]["fullQuoteSha256"], r.token(b["quote"]["reference"]))
            for b in offered
        }
        yield dict(record, additionalQuotes=len(current - previous))


def incoming(c, review):
    """Restore all original contextual, collective and component witnesses."""
    delta = r.authority(c.pin, d.s.p.c.DEST, m.batch.PARENT)
    context = r.indexed(delta("contextual.jsonl"), "unitID")
    for x in rows(delta("typed.jsonl")):
        for claim in x["claims"]:
            a, p, b = claim["original"]
            support = []
            for uid, i in claim["support"]:
                unit = context[uid]
                t = unit["typedRelations"][i]
                require([t["subject"], t["object"]] == [a, b], "CONTEXT_DRIFT")
                support.append(
                    dict(
                        reference=[uid, i],
                        hypothesis=t,
                        citations=[dict(binding=unit["bindings"][k], evidenceID=k) for k in t["evidenceIDs"]],
                    )
                )
            yield dict(
                source="R4.5",
                kind="typed",
                predicate=p,
                occurrenceEndpoints=[[a], [b]],
                support=support,
                prior=claim,
            )
    for x in rows(c.base("typed.jsonl")):
        a, b = x["occurrences"]
        require([a, b] == x["triple"][::2], "COLLECTIVE_DRIFT")
        yield dict(
            source="R4.6", kind="typed", predicate=x["triple"][1], occurrenceEndpoints=[[a], [b]], support=[x]
        )
    uid = "E-c7b4bb4f160b91f1"
    (lead,) = c.reports[uid]["relationLeads"]
    require(
        lead["status"] == "evidence_lead" and read(review("hec.json"))["decision"] == "hold_split",
        "HEC_BOUNDARY",
    )
    yield dict(
        source="R4.6.1",
        kind="lead",
        predicate=None,
        occurrenceEndpoints=[[o] for o in lead["endpoints"]],
        support=[dict(lead, reference=[uid, lead["index"]])],
        restriction="hold_split",
    )
    source = r.authority(c.pin, d.prior.DEST, d.PARENT)
    decisions = {tuple(x["reference"]): x for x in rows(review("optional-leads.jsonl"))}
    for x in rows(source("optional-leads.jsonl")):
        decision = decisions.pop(tuple(x["reference"]))
        cited = {v["binding"]["occurrenceID"] for v in x["citations"] if v["binding"]}
        sides = [sorted(set(side["membership"]) & cited) if side else [] for side in x["sides"]]
        yield dict(
            source="R4.7",
            kind="lead",
            predicate=None,
            occurrenceEndpoints=sides,
            support=[x],
            review=decision["review"],
            restriction=None if x["status"] == "evidence_lead" else "unresolved_lead",
        )
    require(not decisions, "LEAD_DRIFT")


def disposition(row, endpoints, exact, others, prior, held):
    """Apply frozen restrictions before testing for a substantively new question."""
    if row.get("restriction"):
        return row["restriction"]
    if not endpoints:
        return "ambiguous_projection"
    if endpoints[0] == endpoints[1]:
        return "self_projection"
    if exact:
        return "redundant_support" if exact["status"] == "materialized" else exact["status"]
    if held.intersection(endpoints):
        return "held_endpoint"
    if others:
        return "prior_pair_review"
    if any(not x["additionalQuotes"] and x["status"] != "mechanically_unresolved" for x in prior):
        return "prior_reading"
    return "eligible"


def check_support(row, records, signatures, hierarchy):
    """Verify documentary coordinates and directional compatibility even for held claims."""
    sides = row["occurrenceEndpoints"]
    cited = set()
    for o, b in prep.cited(row):
        matches = [
            q
            for q in records[o]["selectedEvidence"]
            if q["reference"] == b["reference"] and q["fullQuoteSha256"] == b["fullQuoteSha256"]
        ]
        require(
            len(matches) == 1
            and b.get("literalExcerpt", matches[0]["literalExcerpt"]) == matches[0]["literalExcerpt"],
            "QUOTE_DRIFT",
        )
        cited.add(o)
    require(all(set(side) <= cited for side in sides), "UNCITED_ENDPOINT")
    for s in row["support"]:
        if row["predicate"]:
            sig = signatures[
                s["hypothesis"]["signatureID"] if "hypothesis" in s else s["sourceJudgment"]["signature"]
            ]
            require(
                sig["name"] == row["predicate"]
                and all(
                    w.fits(records[o]["ontologyClass"], sig[k], hierarchy)
                    for side, k in zip(sides, ("domain", "range"))
                    for o in side
                ),
                "SIGNATURE_DRIFT",
            )


def reconcile(c, owner, inventory, prior, review, out, signatures, hierarchy):
    """Keep directed support distinct even when one unordered reading covers several claims."""
    cases = defaultdict(list)
    held = {k for k, x in c.groups.items() if x["disposition"] != "materialized"}
    for k, x in inventory.items():
        for support in x["support"]:
            check_support(support, c.endpoints, signatures, hierarchy)
        if x["changed"]:
            require(x["status"] == "materialized", "CHANGED_HOLD")
            cases[tuple(sorted(k[::2]))].extend(x["support"])
    log = []
    for row in incoming(c, review):
        check_support(row, c.endpoints, signatures, hierarchy)
        sides = row["occurrenceEndpoints"]
        endpoints = project(sides, owner)
        key = tuple(sorted(endpoints)) if endpoints else None
        triple = (endpoints[0], row["predicate"], endpoints[1]) if endpoints and row["predicate"] else None
        exact = inventory.get(triple)
        others = [x["line"] for k, x in inventory.items() if tuple(sorted(k[::2])) == key and k != triple]
        history = list(prior_cases(c.pin, prior.get(key, []), row))
        status = disposition(row, endpoints, exact, others, history, held)
        if row["source"] == "R4.7" and not row["restriction"]:
            bound = residual.projected_lead(row["support"][0], {}, owner)
            require(bound == (sides if endpoints and endpoints[0] != endpoints[1] else None), "LEAD_SCOPE")
        if status == "eligible":
            require(not any(c.excluded.get(c.rep[o]) for side in sides for o in side), "EXCLUDED_WITNESS")
        if status == "eligible" or (status == "redundant_support" and exact["changed"]):
            cases[key].append(row)
        log.append(
            dict(
                row,
                representatives=[[c.rep[o] for o in side] for side in sides],
                projectedSides=[[owner[o] for o in side] for side in sides],
                endpoints=endpoints,
                triple=triple,
                priorCases=history,
                exactLine=exact and exact["line"],
                otherLines=others,
                status=status,
            )
        )
    emit(out / "claims.jsonl", log)
    return log, cases


def build(out, pin):
    """Seal the complete original-to-final crosswalk and the incremental Batch."""
    for module in (
        __file__,
        identity.__file__,
        residual.__file__,
        prep.__file__,
        residual.base.__file__,
        w.__file__,
        d.s.__file__,
    ):
        pin(Path(module).relative_to(Path.cwd()))
    parent = r.authority(pin, identity.DEST, PARENT)
    review = r.authority(pin, d.DEST, identity.batch.PARENT)
    for path in read(parent("inherited.json"))["files"]:
        review(Path(path).name)
    c = d.s.context(pin)
    owner, sizes = ownership(c, parent)
    spec = yaml.safe_load(
        pin(w.SPEC, "6df101620e6931195b1fe5eb665ff15293f702004ca155c3cdba65d63c2dd2b5").read_text()
    )
    signatures = {x["id"]: x for x in spec["relations"]}
    inventory = historical(c, parent, owner, signatures, out)
    prior = questions(pin, owner, out)
    log, cases = reconcile(c, owner, inventory, prior, review, out, signatures, w.ancestors(spec))
    emit(
        out / "crosswalk.jsonl",
        (
            dict(occurrence=o, representative=c.rep[o], historical=c.target[o], final=owner[o])
            for o in sorted(c.rep)
        ),
    )
    typed = [tuple(x["triple"]) for x in log if x["triple"]]
    stats = dict(
        historical=Counter(x["status"] for x in inventory.values()),
        changed=sum(x["changed"] for x in inventory.values()),
        changedSampled=sum(x["changed"] and x["sampled"] for x in inventory.values()),
        bySource={
            k: Counter(x["status"] for x in log if x["source"] == k)
            for k in sorted({x["source"] for x in log})
        },
        typedClaims=len(typed),
        uniqueDirected=len(set(typed)),
        selfProjections=sum(bool(x["endpoints"] and x["endpoints"][0] == x["endpoints"][1]) for x in log),
        priorLeadRebindings=sum(x["newlyBound"] for path in out.glob("*-leads.jsonl") for x in rows(path)),
    )
    require(not stats["priorLeadRebindings"], "HISTORICAL_LEAD_REVIEW")
    return dict(
        **stats,
        status=Counter(x["status"] for x in log),
        cases=len(cases),
        **prepare(c, owner, sizes, cases, spec, out),
    )


def prepare(c, owner, sizes, cases, spec, out):
    """Use the historical five-referent packing, aliases, original text and signature checks."""
    parent = r.authority(c.pin, d.s.DEST, d.R47)
    aliases = {
        uid: x["aliases"]
        for lane in d.prior.RESULTS
        for uid, x in read(parent(lane + "-bindings.json")).items()
    }
    pending = set(cases)
    hierarchy = w.ancestors(spec)
    requests = []
    bindings = {}
    ledger = []
    tin = tout = cap = 0
    prep.final.pilot_preflight.check_schema_limits(prep.SCHEMA)
    for ids in w.pack_edges(pending.copy(), limit=5):
        keys = sorted(k for k in pending if set(k) <= set(ids))
        if not keys:
            continue
        pending.difference_update(keys)
        uid = f"R411-{len(requests)+1:04d}"
        with patch.object(prep, "lead_aliases", lambda x: aliases[x["reference"][0]]):
            body, b = prep.make_request(keys, cases, c.endpoints, owner, sizes, spec, hierarchy, {})
        payload = json.loads(body["input"])
        reverse = {o: k for k, o in b["aliases"].items()}
        for visible, (cid, case) in zip(payload["cases"], b["cases"].items(), strict=True):
            key = case["key"]
            require(project(case["sides"], owner) == key and key[0] != key[1], "CASE_SCOPE")
            for row, hint in zip(cases[key], visible["historical"], strict=True):
                if row["kind"] == "earlier_relation":
                    for side, field in zip(row["occurrenceEndpoints"], ("originalSubject", "originalObject")):
                        del hint[field]
                        hint[field + "Witnesses"] = [reverse[o] for o in side]
                a, z = project(row["occurrenceEndpoints"], owner)
                if row["predicate"]:
                    options = case["options"]["forward" if a == key[0] else "reverse"]
                    for s in row["support"]:
                        sig = (
                            s["hypothesis"]["signatureID"]
                            if "hypothesis" in s
                            else s["sourceJudgment"]["signature"]
                        )
                        require(sig in options, "SIGNATURE")
            ledger.append(dict(unit=uid, case=cid, key=key, support=cases[key]))
        body["input"] = w.live.encode(payload).decode()
        bindings[uid] = b
        requests.append(dict(custom_id=uid, method="POST", url="/v1/responses", body=body))
        size = len(w.live.encode(body))
        require(size + body["max_output_tokens"] + 2048 < prep.final.CONTEXT, "CONTEXT_HEADROOM")
        tin += (size + 3) // 4
        tout += 200 + 250 * len(keys)
        cap += body["max_output_tokens"]
    require(not pending and len(ledger) == len(cases), "PACKING")
    emit(out / "cases.jsonl", ledger)
    emit(out / "requests.jsonl", requests)
    w.live.save(out / "bindings.json", bindings)
    identity.batch.batch.capacity((out / "requests.jsonl").stat().st_size, len(requests), tin)
    return dict(
        requests=len(requests),
        estimatedInputTokens=tin,
        estimatedOutputTokens=tout,
        outputCap=cap,
        estimatedBatchUSD=(tin * 1.25 + tout * 5) / 1e6,
        outputCeilingBatchUSD=(tin * 1.25 + cap * 5) / 1e6,
    )


if __name__ == "__main__":
    r.review.cache.cli(DEST, build)
