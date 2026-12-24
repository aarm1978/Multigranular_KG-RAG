"""R4.7 offline partition reconciliation and preparation of remaining whole-scope questions."""
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from src.evaluation import publications_component_batch as b
from src.evaluation.build_step13_pre_alignment import read, require

p = b.source
m, r, w = p.m, p.r, p.w
rows, indexed, emit = p.rows, p.indexed, p.emit
DEST = w.BASE / "partition-extension/v1"
RESULTS = "adfe6c44b13f681d4c3776454fe21dbac4b971ad16e2e9601ef08d36ec5c1329"


def context(pin):
    """Replay prior opposition and verify both accepted execution inventories."""
    parent = r.authority(pin, p.DEST, b.PARENT)
    base = r.authority(pin, m.DEST, p.PARENT)
    delta = r.authority(pin, p.c.DEST, m.batch.PARENT)
    first = r.authority(pin, p.component.ROOT, p.FIRST)
    root = b.DEST / "results"
    hashes = read(pin(root / "manifest.json", RESULTS))
    result = b.run("verify")
    cases = list(rows(parent("cases.jsonl")))
    reports = {
        x["unitID"]: read(pin(root / k, hashes[k]))
        for x in cases
        if x["status"] == "prepared"
        for k in ["execution/" + x["custom_id"] + ".validation.json"]
    }
    require(result["partitions"] == {"complete_prediction": len(reports)}, "INCOMPLETE")
    members, proj = r.population(pin)
    rep = {o: x["representative"] for o, x in proj.items()}
    groups, target, sample, excluded, links, originals = m.historical(pin, rep)
    _, pairs, changed, _, endpoints, _ = r.recommendations(pin, proj)
    current = r.authority(pin, r.DEST, p.c.amended.batch.PARENT)
    extensions = {x["representative"]: x["targets"] for x in rows(current("extensions.jsonl"))}
    scopes = list(rows(delta("scopes.jsonl")))
    with TemporaryDirectory() as tmp:
        _, _, _, opposition = m.replay(
            Path(tmp), pin, r.authority(pin, m.coll.PRIOR, p.c.PRIOR), delta, members, changed, scopes
        )
        require(
            (Path(tmp) / "collective.jsonl").read_bytes() == base("collective.jsonl").read_bytes(),
            "COLLECTIVE_DRIFT",
        )
    projected = defaultdict(set)
    for key, refs in opposition.items():
        if set(key) <= rep.keys():
            projected[m.projection(key, rep)].update(refs)
    prior = p.prior_readings(pin, first, delta)
    return SimpleNamespace(
        pin=pin,
        parent=parent,
        base=base,
        first=first,
        cases=cases,
        reports=reports,
        members=members,
        rep=rep,
        groups=groups,
        target=target,
        sample=sample,
        excluded=excluded,
        links=links,
        originals=originals,
        pairs=pairs,
        endpoints=endpoints,
        extensions=extensions,
        projected=projected,
        prior=prior,
    )


def conflicts(s, reps):
    """Index actual opposition separately from projected self conflicts."""
    ids = set(reps)
    return [dict(pair=k, refs=sorted(v)) for k, v in sorted(s.projected.items()) if set(k) <= ids]


def relation_context(s, targets):
    """Preserve frozen relation endpoints, status and sampled object identity."""
    return [dict(v, triple=k) for k, v in s.links.items() if set(k[::2]) & set(targets)]


def reconcile(s, out):
    """Require exact strict coverage of old and proposed members without opposition."""
    records = []
    previous = list(rows(s.parent("provisional.jsonl")))
    claims = list(rows(s.base("candidates.jsonl")))
    for q in s.cases:
        if q["second"]:
            continue
        unit = q["unitID"]
        if q["status"] == "prior_partition_hold":
            (uid,) = [v["unitID"] for v in q["priorPresentations"] if v.get("completeStrict")]
            items = [a for a in s.prior[2] if a["unitID"] == uid and a["category"] == "strict_identity"]
            require(len(items) == 1 and set(items[0]["occurrenceIDs"]) == set(q["ids"]), "PRIOR_SCOPE")
        else:
            uid = q["custom_id"]
            items = s.reports[unit]["assignments"]
        for a in items:
            ids = sorted(a["occurrenceIDs"])
            reps = m.projection(ids, s.rep)
            old = sorted({s.target[o] for o in reps if s.target[o] in s.groups})
            options = sorted({t for o in reps for t in s.extensions.get(o, {})})
            contra = conflicts(s, reps)
            flags = []
            prior = [x["reference"] for x in previous if set(x["members"]) & set(reps)]
            if any(set(k[::2]) <= set(reps) | set(old) for k in s.links):
                flags.append("internal_typed_relation")
            if prior:
                flags.append("provisional_overlap")
            if any(s.excluded[o] for o in reps):
                flags.append("excluded")
            if contra:
                flags.append("opposition")
            if set(old) != set(q["prior"]) or any(not set(s.originals[t]) <= set(ids) for t in old):
                flags.append("historical_boundary")
            if any(
                s.groups[t]["authority"] != "automatic_prediction"
                or s.groups[t]["disposition"] != "materialized"
                for t in old
            ):
                flags.append("protected_or_held")
            if set(options) - set(old):
                flags.append("open_target")
            if len(old) > 1:
                flags.append("multiple_groups")
            if a["category"] == "strict_identity":
                require(a["status"] == b.replay.VALID, "ASSIGNMENT")
                flags.extend(p.c.d.route_c(dict(a["modelItem"], occurrenceIDs=ids), s.members))
                if len(reps) < 2:
                    flags.append("collapsed")
                if old and set(ids) != set(q["ids"]):
                    flags.append("partial_scope")
                state = "review" if flags else "extension" if old else "new"
            else:
                state = "abstention"
            records.append(
                dict(
                    unit=unit,
                    reference=[uid, a["itemIndex"]],
                    assignment=a,
                    ids=ids,
                    representatives=reps,
                    historical=old,
                    targets=options,
                    flags=flags,
                    incidence=relation_context(s, old),
                    opposition=contra,
                    previous=prior,
                    sampledOriginal=sorted(set(old) & s.sample),
                    disposition=state,
                    humanVerified=False,
                )
            )
    for x in records:
        x["overlaps"] = [
            z["reference"]
            for z in records
            if x is not z and set(x["representatives"]) & set(z["representatives"])
        ]
        if x["overlaps"] and x["disposition"] in ("new", "extension"):
            x["flags"].append("projection_overlap")
            x["disposition"] = "review"
    # Partition outcomes supersede no production object. Reconcile prior hypotheses in both directions.
    mapping = []
    for a in claims:
        ids = set(a["representatives"])
        hits = [
            dict(reference=x["reference"], covered=ids <= set(x["representatives"]), state=x["disposition"])
            for x in records
            if ids & set(x["representatives"])
        ]
        mapping.append(
            dict(
                candidate=a["candidate"],
                prior=a["disposition"],
                hits=hits,
                components=a["components"],
                holds=a["holds"],
            )
        )
    emit(out / "candidate-crosswalk.jsonl", mapping)
    crosswalk = []
    for q in s.cases:
        if q["second"]:
            continue
        for proposal in q["scopes"]:
            ids = set(proposal["ids"])
            hits = [x for x in records if x["unit"] == q["unitID"] and ids.intersection(x["ids"])]
            require(ids <= set().union(*(x["ids"] for x in hits)), "PARTITION_COVERAGE")
            crosswalk.append(
                dict(
                    unit=q["unitID"],
                    proposal=proposal,
                    assignments=[x["reference"] for x in hits],
                    comparison="abstention"
                    if any(x["disposition"] == "abstention" for x in hits)
                    else "split_prediction"
                    if len(hits) > 1
                    else "exact"
                    if ids == set(hits[0]["ids"])
                    else "nested",
                )
            )
    emit(out / "scope-crosswalk.jsonl", crosswalk)
    emit(out / "assignments.jsonl", records)
    emit(
        out / "provisional.jsonl",
        previous
        + [
            dict(kind=x["disposition"], reference=x["reference"], members=x["representatives"])
            for x in records
            if x["disposition"] in ("new", "extension")
        ],
    )
    return records, claims


def review(s, out, records):
    """Package source-bound exceptions without reinterpreting historical memberships."""
    packets = []
    for q in s.cases:
        u = q["unitID"]
        if q["second"]:
            continue
        rec = [x for x in records if x["unit"] == u]
        report = s.reports.get(u, {})
        if not (
            any(x["flags"] for x in rec)
            or q["priorPresentations"]
            or report.get("relationLeads")
            or len(rec) > 1
        ):
            continue
        context = [a for a in s.prior[3] if set(a["representatives"]) == set(q["ids"])]
        links = relation_context(s, q["prior"])
        direct = {o for link in links for o in link["triple"][::2] if o in s.endpoints}
        links = relation_context(s, set(q["prior"]) | direct)
        endpoints = sorted({o for link in links for o in link["triple"][::2] if o in s.endpoints})
        evidence = []
        for a in rec:
            for alias, o in zip(a["assignment"]["occurrenceAliases"], a["assignment"]["occurrenceIDs"]):
                e = s.endpoints[o]
                evidence.append(
                    dict(
                        alias=alias,
                        occurrence=o,
                        labels=e["labels"],
                        source=e["sourceArtifacts"],
                        old=s.target[o] if s.target[o] in s.groups else None,
                        assignment=a["reference"],
                        quotes=[v["literalExcerpt"] for v in e["selectedEvidence"]],
                    )
                )
        packets.append(
            dict(
                unit=u,
                assignments=[
                    dict(
                        reference=x["reference"],
                        flags=x["flags"],
                        model=x["assignment"]["modelItem"],
                        opposition=x["opposition"],
                    )
                    for x in rec
                ],
                context=[dict(unit=a["unitID"], items=a["assessments"]) for a in context],
                members=evidence,
                links=links,
                typedEndpoints={
                    o: s.endpoints[o]["labels"]
                    if o in s.endpoints
                    else s.endpoints[s.originals[o][0]]["labels"]
                    for link in links
                    for o in link["triple"][::2]
                    if o in s.endpoints or o in s.originals
                },
                relationLeads=report.get("relationLeads", []),
                earlierTyped=[
                    a
                    for a in rows(s.base("typed.jsonl"))
                    if set(a["occurrences"]) & set(q["ids"]) or set(endpoints) & set(a["occurrences"])
                ],
            )
        )
    emit(out / "review.jsonl", packets)
    with (out / "review.md").open("w") as f:
        for a in packets:
            if not a["links"] and not any(v["model"]["category"] == "abstention" for v in a["assignments"]):
                continue
            print("##", a["unit"], file=f)
            if a["relationLeads"]:
                print(
                    "Does the HECRAS table row describe a mode of the system or a separate referent? Review existing endpoints before considering any split or new link.",
                    file=f,
                )
            elif a["unit"].startswith("E-"):
                print(
                    "Do the two generic library passages distinguish hsclient from hs_restclient? Preserve the historical group pending review.",
                    file=f,
                )
            for v in a["assignments"]:
                i = v["model"]
                print(
                    "\n",
                    i["category"],
                    " ".join(i["occurrenceIDs"]),
                    i["rationale"],
                    i["uncertainty"],
                    file=f,
                )
            for k in a["links"]:
                print(
                    "\n- Frozen line",
                    k["line"],
                    k["status"],
                    " ".join(
                        "/".join(a["typedEndpoints"][o]) + " [" + r.token(o)[:10] + "]"
                        if o in a["typedEndpoints"]
                        else o
                        for o in k["triple"]
                    ),
                    file=f,
                )
            for item in a["earlierTyped"]:
                print("\nEarlier hypothesis", item["reference"][0], item["reason"], file=f)
            for l in a["relationLeads"]:
                print("\nLead only.", l["modelItem"]["explanation"], file=f)
            for e in a["members"]:
                if e["old"] and (
                    e["labels"][0] == "HECRAS"
                    or (a["relationLeads"] and e["alias"] in ("E10", "E18"))
                    or any(
                        i["model"]["category"] == "abstention" and i["reference"] == e["assignment"]
                        for i in a["assignments"]
                    )
                ):
                    print("\n- Historical", e["alias"], e["source"][0], *e["quotes"], file=f)
    joint = []
    for keys in (["R46-004", "R46-008"], ["R46-002", "E-272b3d2960655933"]):
        sets = [
            set(x["ids"])
            for x in records
            if x["unit"] in keys and x["assignment"]["category"] == "strict_identity"
        ]
        scope = set.union(*sets)
        prior = []
        for (kind, u), seen in sorted(s.prior[0].items()):
            if scope <= seen:
                items = [a for a in s.prior[2] if a["unitID"] == u and scope.intersection(a["occurrenceIDs"])]
                strict = [
                    set(a["occurrenceIDs"])
                    for a in items
                    if a["category"] == "strict_identity" and a["status"] == b.replay.VALID
                ]
                prior.append(
                    dict(
                        kind=kind,
                        unit=u,
                        items=items,
                        separate=all(g in strict for g in sets),
                        joint=scope in strict,
                    )
                )
        joint.append(
            dict(
                units=keys,
                ids=sorted(scope),
                history=prior,
                opposition=conflicts(s, m.projection(scope, s.rep)),
            )
        )
    emit(out / "joint.jsonl", joint)


def additional(s, out, records, claims):
    """One partition per uncontested automatic target. Pair witnesses define questions only."""
    leads = list(rows(s.parent("lead-review.jsonl")))
    buckets = defaultdict(list)
    for l in leads:
        if l["disposition"] == "whole_scope_review":
            (t,) = l["targets"]
            buckets[t["target"]].append(l)
    partial = defaultdict(list)
    for x in claims:
        if (
            x["disposition"] == "boundary_review"
            and x["kind"] == "partial_only"
            and len(x["alternatives"]) == 1
        ):
            partial[x["alternatives"][0]["group"]].append(x)
    full = list(rows(s.base("full-extensions.jsonl")))
    reserved = {o for x in s.cases if x["second"] for o in m.projection(x["ids"], s.rep)}
    extra = []
    for t in sorted(buckets.keys() | partial.keys()):
        scopes = defaultdict(list)
        scopes[tuple(s.originals[t])].append(["historical", t])
        flags = set()
        if s.groups[t]["authority"] != "automatic_prediction" or s.groups[t]["disposition"] != "materialized":
            flags.add("held_target")
        for x in full:
            if x["group"] == t:
                scopes[tuple(x["completeMembership"])].append(["prior", x["scopeID"]])
                if x["holds"]:
                    flags.add("held_extension")
        for x in records:
            if t in x["historical"]:
                if x["disposition"] != "extension":
                    flags.add("prior_boundary")
                scopes[tuple(x["ids"])].append(x["reference"])
        for l in buckets[t]:
            for k in s.extensions[l["representative"]][t]:
                scopes[tuple(sorted(s.pairs[k]["occurrenceIDs"]))].append(["pair", k])
        for x in partial[t]:
            for a in x["claims"]:
                scopes[tuple(sorted(a["ids"]))].append([a["source"], a["id"]])
        reps = set(m.projection({o for key in scopes for o in key}, s.rep))
        for x in records:
            if set(x["representatives"]) & reps and t not in x["historical"]:
                if (
                    x["assignment"]["category"] != "strict_identity"
                    or set(x["flags"]) - {"open_target"}
                    or x["targets"] != [t]
                ):
                    flags.add("other_partition")
                else:
                    scopes[tuple(x["ids"])].append(x["reference"])
        ids = sorted({o for key in scopes for o in key})
        reps = set(m.projection(ids, s.rep))
        if reserved & reps:
            flags.add("oversized_dependency")
        if any(
            s.target[o] not in (t, o) or s.excluded[o] or set(s.extensions.get(o, {})) - {t} for o in reps
        ):
            flags.add("competing_boundary")
        if any(
            not s.endpoints[o]["selectedEvidence"] or len(s.endpoints[o]["sourceArtifacts"]) != 1 for o in ids
        ):
            flags.add("missing_evidence")
        if any(set(triple[::2]) <= reps | {t} for triple in s.links):
            flags.add("typed_boundary")
        contra = conflicts(s, reps)
        if any(set(x["pair"]) - set(s.groups[t]["members"]) for x in contra):
            flags.add("opposition")
        presentations = [list(k) for k, v in s.prior[0].items() if set(ids) <= v]
        if presentations:
            # A broader family assessment leaves strict membership unspecified.
            for kind, u in presentations:
                if kind != "context" or not any(
                    a["category"] == "broader_correspondence" and set(a["occurrenceIDs"]) == set(ids)
                    for x in s.prior[3]
                    if x["unitID"] == u
                    for a in x["assessments"]
                ):
                    flags.add("prior_reading")
        if any(set(ids) <= set(q["ids"]) for q in s.cases):
            flags.add("already_covered")
        extra.append(
            dict(
                unitID="X-" + r.token(t)[:16],
                prior=[t],
                ids=ids,
                scopes=[dict(ids=k, origins=v) for k, v in sorted(scopes.items())],
                protected=[],
                origin="additional",
                holds=sorted(flags),
                opposition=contra,
                priorPresentations=presentations,
                leads=[l["representative"] for l in buckets[t]],
                partial=[a["candidate"] for a in partial[t]],
            )
        )
    counts = Counter(o for q in extra if not q["holds"] for o in m.projection(q["ids"], s.rep))
    for q in extra:
        if any(counts[o] > 1 for o in m.projection(q["ids"], s.rep)):
            q["holds"].append("shared_member")
    emit(out / "extension-audit.jsonl", extra)
    for x in leads:
        x["oversizedCoverage"] = [
            dict(unit=q["unitID"], target=t["target"])
            for q in s.cases
            if q["second"] and x["representative"] in m.projection(q["ids"], s.rep)
            for t in x["targets"]
            if set(s.originals[t["target"]]) <= set(q["ids"])
        ]
    for l in leads:
        o = l["representative"]
        l["partitions"] = [x["reference"] for x in records if o in x["representatives"]]
        l["plannedCoverage"] = [
            dict(unit=q["unitID"], target=t["target"])
            for q in extra
            if not q["holds"] and o in m.projection(q["ids"], s.rep)
            for t in l["targets"]
            if set(s.originals[t["target"]]) <= set(q["ids"])
        ]
        l["additional"] = [dict(unit=q["unitID"], holds=q["holds"]) for q in extra if o in q["leads"]]
    emit(out / "leads.jsonl", leads)
    emit(
        out / "full-extension-audit.jsonl",
        (
            dict(a, additional=[x["unitID"] for x in extra if not x["holds"] and a["group"] in x["prior"]])
            for a in full
        ),
    )
    return [x for x in extra if not x["holds"]]


def prepare(s, out, questions, lane):
    """Rebuild native alias and evidence bindings before any second-pass text compression."""
    template = next(rows(s.first("requests.jsonl")))["body"]
    rates = p.calibration(s.pin, s.first)
    requests = []
    bindings = {}
    for q in questions:
        ids = q["ids"]
        q["sampledTargets"] = sorted(set(q["prior"]) & s.sample)
        q["incidence"] = relation_context(s, q["prior"])
        q["opposition"] = conflicts(s, m.projection(ids, s.rep))
        keys = sorted({tuple(sorted(x["ids"])) for x in q["scopes"]})
        body, a, sources = p.component.request(ids, keys, s.endpoints, s.members, template)
        evidence = {o: dict(endpoint=s.endpoints[o], member=s.members[o]) for o in ids}
        refs = b.replay.bind(json.loads(body["input"]), a, sources, evidence)
        second = (
            lane == "oversized"
            or len(ids) > p.component.MAX_MEMBERS
            or len(w.live.encode(body)) > p.component.MAX_INPUT_BYTES
        )
        if second:
            body = p.final.final_body(body, a, q["protected"], [])
        est = p.estimate(body, len(ids), rates, second)
        require(not est["failures"], "CAPACITY")
        if lane == "oversized":
            require(q["bodySha256"] == r.token(body) and q["estimate"] == est, "SECOND_PASS_DRIFT")
        uid = "R47-" + q["unitID"]
        require(uid not in bindings and all(s.endpoints[o]["selectedEvidence"] for o in ids), "INCOMPLETE")
        locks = [
            s.originals[t] for t in q["prior"] if s.groups[t]["authority"] == "researcher_approved_exact"
        ]
        require(
            q["protected"] == locks and all(set(s.originals[t]) <= set(ids) for t in q["prior"]), "LOCK_DRIFT"
        )
        bindings[uid] = dict(
            aliases=a,
            sources=sources,
            evidence=refs,
            members={o: s.members[o] for o in ids},
            protectedMemberships=locks,
            priorTargets={t: s.originals[t] for t in q["prior"]},
            priorMappings=q["prior"],
        )
        q.update(
            custom_id=uid,
            second=second,
            estimate=est,
            bodySha256=r.token(body),
            representatives=m.projection(ids, s.rep),
        )
        requests.append(dict(custom_id=uid, method="POST", url="/v1/responses", body=body))
    emit(out / (lane + ".jsonl"), requests)
    emit(out / (lane + "-cases.jsonl"), questions)
    w.live.save(out / (lane + "-bindings.json"), bindings)
    return dict(p.workload(questions), secondPass=sum(x["second"] for x in questions))


def build(out, pin):
    """Reconcile complete scopes and isolate two independently executable inventories."""
    for module in (
        __file__,
        b.__file__,
        p.__file__,
        m.__file__,
        p.component.__file__,
        p.final.__file__,
        b.replay.__file__,
    ):
        pin(Path(module).relative_to(Path.cwd()))
    s = context(pin)
    records, claims = reconcile(s, out)
    review(s, out, records)
    oversized = [x for x in s.cases if x["second"]]
    extra = additional(s, out, records, claims)
    all_ids = [o for q in oversized + extra for o in q["ids"]]
    require(len(set(all_ids)) == len(all_ids), "OVERLAPPING_REQUESTS")
    emit(
        out / "provenance.jsonl",
        (
            dict(occurrenceID=o, member=s.members[o], endpoint=s.endpoints[o], representative=s.rep[o])
            for o in sorted(all_ids)
        ),
    )
    return dict(
        coverage=Counter(
            "additional"
            if x["plannedCoverage"]
            else "oversized"
            if x["oversizedCoverage"]
            else "dependent"
            if x["additional"]
            else x["disposition"]
            for x in rows(out / "leads.jsonl")
        ),
        assignments=Counter(x["disposition"] for x in records),
        provisional=Counter(x["kind"] for x in rows(out / "provisional.jsonl")),
        oversized=prepare(s, out, oversized, "oversized"),
        additional=prepare(s, out, extra, "additional"),
        identityApprovals=0,
    )


if __name__ == "__main__":
    r.review.cache.cli(DEST, build)
