"""R4.6 offline collective and extension review. No membership allocation."""
from collections import Counter, defaultdict
import csv
import json
from itertools import combinations
from pathlib import Path

from src.evaluation import publications_collective_batch as batch
from src.evaluation import step14_component_adjudication as component
from src.evaluation.build_step13_pre_alignment import read, require

c = batch.source
r, w, coll = c.r, c.w, c.collective
rows, emit, indexed = c.rows, c.emit, c.indexed
DEST = w.BASE / "membership-extension/v1"
RESULTS = "5782da5d754505f285b27c081e0d78c36e4ab1c494dfefda5b0e20e9a8575fbf"
ACCEPT = c.d.ab.ACCEPTED


def projection(ids, rep):
    """Retain each whole claim as one set, never a union across claims."""
    return tuple(sorted({rep[o] for o in ids}))


def historical(pin, rep):
    """Recover exact pre-deduplication scopes and verify every frozen projection."""
    groups, target, sample, excluded, links = c.frozen(pin, rep)
    final = {}
    for name in ("historical-approvals", "automatic-identity-frame"):
        for x in rows(r.discovery.source(pin, r.discovery.FINAL, name + ".jsonl")):
            final[x["groupID"]] = x["occurrenceIDs"]
    originals = {}
    for x in rows(r.history.ALIGN / "identity-dispositions.jsonl"):
        if x["disposition"] in ("unchanged", "reprojected"):
            gid = x["groupID"]
            ids = sorted({o for k in x["originalGroups"] for o in final[k]})
            require(
                gid not in originals and {rep.get(o, o) for o in ids} == set(groups[gid]["members"]),
                "FROZEN_DRIFT",
            )
            originals[gid] = ids
    require(originals.keys() == groups.keys(), "GROUP_DRIFT")
    return groups, target, sample, excluded, links, originals


def replay(out, pin, base, delta, members, changed, scopes):
    """Reproduce the v4 dispatch gate and apply prior opposition and complete A/C/B precedence."""
    folder = batch.DEST / "results"
    pin(folder / "manifest.json", RESULTS)
    report = batch.run("verify")
    items = list(rows(pin(folder / "item-ledger.jsonl")))
    units = indexed(pin(folder / "unit-summaries.jsonl"), "unitID")
    require(len(units) == report["received"] and all(x["decoded"] for x in units.values()), "INCOMPLETE")
    prior = coll.prior_index(lambda _, name: rows(base(name)))
    opposition = prior[-1]
    for k, x in changed.items():
        if x["category"] == r.NEG or x["assessment"]["conflictEvidenceIDs"]:
            opposition[tuple(sorted(x["occurrenceIDs"]))].add(("incoming", k))
    for x in rows(delta("incoming-opposition.jsonl")):
        opposition[tuple(x["occurrenceIDs"])].update(tuple(v) for v in x["references"])
    old = r.authority(pin, coll.replay.ROOT, c.ITEMS)
    _, _, old_strict, previous = coll.collective_index(
        rows(old("item-ledger.jsonl")), indexed(old("unit-summaries.jsonl"), "unitID")
    )
    for k, refs in previous.items():
        opposition[k].update(("historical_collective", *v) for v in refs)
    # Reuse only independently supported open competitors. A pair lead cannot
    # extend an existing group or create a new decision-stage container.
    exact, alternatives = prior[3:5]
    for x in scopes:
        if x["status"] not in (
            "unresolved_equal_support",
            "held_stronger_competing_scope",
            "represented_by_complete_superset",
            "projected_competition",
        ):
            continue
        ids = tuple(x["occurrenceIDs"])
        if x["holds"] or any(opposition.get(k) for k in combinations(ids, 2)):
            continue
        ab = [s for s in x["routes"] if s in ("A", "B")]
        exact[ids] = dict(id=x["id"], routes=ab, contextualHolds=[])
        alternatives[ids] = dict(
            simulationID=x["id"],
            occurrenceIDs=list(ids),
            savedGroup=dict(safeguards={s: {"complete": True} for s in ab}),
            routeC=[dict(reasons=[])] if "C" in x["routes"] else [],
        )
    decisions = coll.reconcile(items, units, members, prior, check_v4=True)
    _, _, _, local = coll.collective_index(items, units)
    for k, refs in local.items():
        opposition[k].update(("collective", *v) for v in refs)
    emit(out / "collective.jsonl", decisions.values())
    return items, decisions, old_strict, opposition


def inventory(decisions, scopes, rep):
    """Separate presentation, eligibility, original-scope disposition and projected duplication."""
    candidates = defaultdict(list)
    for x in scopes:
        if x["status"].startswith("compatible_"):
            require(projection(x["occurrenceIDs"], rep) == tuple(x["representatives"]), "R45_DRIFT")
            candidates[tuple(x["representatives"])].append(
                dict(source="R4.5", id=x["id"], ids=x["occurrenceIDs"], reasons=[])
            )
    for ids, x in decisions.items():
        key = projection(ids, rep)
        if x["collectiveGatePermitted"] and len(key) > 1:
            candidates[key].append(
                dict(
                    source="collective",
                    id=x["groupID"],
                    ids=ids,
                    reasons=x["reasons"],
                    references=x["appearanceReferences"],
                )
            )
    return candidates


def cross_support(ids, target, extensions, pairs, groups):
    """Audit explicit positive witnesses across the entire projected rectangle."""
    expected = set(groups[target]["members"])
    witnesses = {}
    for o in ids:
        hits = defaultdict(list)
        for k in extensions.get(o, {}).get(target, []):
            pair = pairs[k]
            left, right = pair["representatives"]
            other = right if left == o else left
            require(o in (left, right) and other in expected and pair["category"] == r.POS, "EXTENSION_DRIFT")
            hits[other].append(k)
        witnesses[o] = dict(hits)
    return dict(
        witnesses=witnesses,
        observed=sum(map(len, witnesses.values())),
        possible=len(ids) * len(expected),
        common=all(witnesses.values()),
        full=all(set(h) == expected for h in witnesses.values()),
    )


def route_b(ids, lookup, pairs, members, endpoints, approvals, bindings):
    """Test all original comparisons on a proposed boundary without creating a production block."""
    keys = [lookup[k] for k in combinations(sorted(ids), 2) if k in lookup]
    group = dict(occurrenceIDs=sorted(ids), selectedPairKeys=keys, originalKeys=[])
    result = r.auto.simulate(group, pairs, members, endpoints, approvals, bindings)
    return dict(
        pairKeys=keys,
        missing=result["missingExplicitComparisons"],
        failed=result["routeHoldReasons"]["B"],
        permitted="B" in result["acceptedBy"],
    )


def target_sets(ids, extensions):
    """Return every nominated target and the intersection over all members."""
    choices = [set(extensions.get(o, {})) for o in ids]
    return set.union(*choices), set.intersection(*choices)


def audit_candidates(
    out,
    candidates,
    extensions,
    groups,
    originals,
    sample,
    links,
    rep,
    excluded,
    opposition,
    scopes,
    comparison,
):
    """Keep boundary tests distinct from exact collective support and frozen human objects."""
    pairs, members, endpoints, approvals, bindings = comparison
    lookup = {tuple(sorted(x["occurrenceIDs"])): k for k, x in pairs.items()}
    require(len(lookup) == len(pairs), "AMBIGUOUS_PAIR")
    projected = defaultdict(set)
    for k, refs in opposition.items():
        if len(k) == 2:
            projected[projection(k, rep)].update(refs)
    owners = Counter(o for key in candidates for o in key)
    result = []
    for ids, claims in sorted(candidates.items()):
        possible, common = target_sets(ids, extensions)
        alternatives = []
        flags = {reason for x in claims for reason in x["reasons"]}
        if any(set(ids) & set(g["members"]) for g in groups.values()):
            flags.add("existing_membership")
        if any(owners[o] > 1 for o in ids):
            flags.add("projected_overlap")
        if any(excluded[o] for o in ids):
            flags.add("excluded_membership")
        contra = [dict(pair=k, refs=sorted(projected[k])) for k in combinations(ids, 2) if projected.get(k)]
        if contra:
            flags.add("projected_opposition")
        for t in sorted(possible):
            support = cross_support(ids, t, extensions, pairs, groups)
            tests = []
            if support["full"]:
                for claim in claims:
                    raw = set(claim["ids"]) | set(originals[t])
                    tests.append(route_b(raw, lookup, *comparison))
            opposition_refs = sorted(
                {
                    ref
                    for o in ids
                    for h in groups[t]["members"]
                    for ref in projected.get(tuple(sorted((o, h))), ())
                }
            )
            alternatives.append(
                dict(
                    group=t,
                    protected=groups[t]["authority"] == "researcher_approved_exact",
                    disposition=groups[t]["disposition"],
                    sampledOriginal=t in sample,
                    routeBDiagnostics=tests,
                    opposition=opposition_refs,
                    internalLinks=[
                        dict(x, triple=k) for k, x in links.items() if t in k[::2] and set(ids) & set(k[::2])
                    ],
                    **support,
                )
            )
        adjacent = [
            s["id"]
            for s in scopes
            if s["groups"] and s["routeC"] and set(ids).intersection(s["representatives"])
        ]
        if not possible:
            kind = "no_extension_target"
        elif not common:
            kind = "partial_only"
        elif len(possible) > 1:
            kind = "competing"
        else:
            kind = "single_common"
        result.append(
            dict(
                candidate=r.token(ids),
                representatives=ids,
                claims=claims,
                kind=kind,
                common=sorted(common),
                alternatives=alternatives,
                holds=sorted(flags),
                opposition=contra,
                contextualBoundaries=adjacent,
                humanVerified=False,
            )
        )

    return result


def full_extensions(scopes, originals, groups, extensions, opposition, sample, links):
    """Recheck complete proposals independently of the earlier operational reservation."""
    result = []
    for x in scopes:
        if x["shape"] != "complete_extension" or not x["routes"]:
            continue
        (t,) = x["groups"]
        ids = set(x["occurrenceIDs"])
        added = sorted(set(x["representatives"]) - set(groups[t]["members"]))
        reasons = set(x["holds"])
        if not set(originals[t]) <= ids:
            reasons.add("partial_original_scope")
        if any(set(extensions.get(o, {})) - {t} for o in added):
            reasons.add("competing_target")
        if groups[t]["authority"] == "researcher_approved_exact":
            reasons.add("protected")
        if groups[t]["disposition"] != "materialized":
            reasons.add("held")
        if x["status"] == "unresolved_equal_support":
            reasons.add("equal_support")
        if any(opposition.get(k) for k in combinations(sorted(ids), 2)):
            reasons.add("opposition")
        # Only set aside the old reservation for the specific exact extension analysis.
        if x["status"] not in (
            "held_protected_membership",
            "compatible_complete_extension",
            "unresolved_equal_support",
        ):
            reasons.add(x["status"])
        result.append(
            dict(
                group=t,
                priorMembers=originals[t],
                completeMembership=sorted(ids),
                additions=added,
                addedOccurrences=sorted(ids - set(originals[t])),
                scopeID=x["id"],
                support=x["routes"],
                routeC=x["routeC"],
                priorState=x["status"],
                holds=sorted(reasons),
                sampledOriginal=t in sample,
                incident=[v["line"] for k, v in links.items() if t in k[::2]],
                disposition="boundary_review" if reasons else "supported_extension",
                humanVerified=False,
            )
        )
    return result


def components(base, decisions, old_strict, scopes, originals, groups, rep, endpoints):
    """Build incidence questions, not identities. Isolate Order 55 collapses and frozen boundaries."""
    proposals = defaultdict(list)
    seeds = set()
    for k, x in decisions.items():
        proposals[k].append(("collective", x["groupID"]))
        if x["state"] != ACCEPT and len(projection(k, rep)) > 1:
            seeds.add(k)
    for k, refs in old_strict.items():
        proposals[k].extend(sorted(refs))
    for x in rows(base("overlap-alternatives.jsonl")):
        if x["support"]:
            proposals[tuple(sorted(x["occurrenceIDs"]))].append(("historical", x["simulationID"]))
    for x in rows(base("assessment-inventory.jsonl")):
        if x["value"]["category"] == "strict_identity":
            proposals[tuple(sorted(x["value"]["occurrenceIDs"]))].append(
                ("assessment", x["unitID"], x["index"])
            )
    for x in scopes:
        if x["routes"] or x["routeC"]:
            k = tuple(sorted(x["occurrenceIDs"]))
            proposals[k].append(("R4.5", x["id"]))
    for gid, ids in originals.items():
        proposals[tuple(ids)].append(("production", gid))
    result = []
    for i, (ids, keys) in enumerate(component.components(proposals, seeds), 1):
        frozen = sorted(v[1] for k in keys for v in proposals[k] if v[0] == "production")
        missing = [
            o
            for o in ids
            if not endpoints.get(o, {}).get("selectedEvidence") or len(endpoints[o]["sourceArtifacts"]) != 1
        ]
        status = "researcher_boundary" if frozen else "missing_evidence" if missing else "component_partition"
        result.append(
            dict(
                case=f"R46-{i:03}",
                status=status,
                occurrences=ids,
                representatives=projection(ids, rep),
                groups=frozen,
                protected=[t for t in frozen if groups[t]["authority"] == "researcher_approved_exact"],
                missing=missing,
                aboveFirstPassLimit=len(ids) > component.MAX_MEMBERS,
                scopes=[dict(ids=k, origins=proposals[k], seed=k in seeds) for k in keys],
            )
        )
    return result


def typed(items, rep, target, extensions, links, groups, prior, audit):
    """Compare exact directed keys first, then enumerate conditional matches without substitution."""
    candidates = {o: x for x in audit for o in x["representatives"]}
    ledger = []
    for x in items:
        if x["itemType"] != "typedRelations":
            continue
        require(
            x["modelItem"]["signatureID"] == "D-27" and x["status"] == coll.replay.HELD, "UNEXPECTED_TYPED"
        )
        a, b = x["occurrenceIDs"]
        require(
            {v["binding"]["occurrenceID"] for v in x["citations"] if v["location"] == "member"} == {a, b},
            "SUPPORT",
        )
        left, right = target[a], target[b]
        triple = (left, "isVersionOf", right)
        obj = candidates.get(rep[b])
        choices = []
        for t in sorted(extensions.get(rep[b], {})):
            choices.append(
                dict(
                    group=t,
                    authority=groups[t]["authority"],
                    disposition=groups[t]["disposition"],
                    commonToProposal=t in obj["common"] if obj else None,
                    exactIfExtended=links.get((left, triple[1], t)),
                )
            )
        ledger.append(
            dict(
                reference=coll.ref(x),
                aliases=x["occurrenceAliases"],
                occurrences=[a, b],
                triple=triple,
                exact=links.get(triple),
                subjectLinks=[dict(v, triple=k) for k, v in links.items() if k[:2] == triple[:2]],
                earlierClaims=[y for y in prior if tuple(y["triple"][:2]) == triple[:2]],
                proposal=obj["candidate"] if obj else None,
                options=choices,
                reason=x["reasons"],
                citations=x["citations"],
                hypothesis=x["modelItem"],
                disposition="review_required",
                adopted=False,
            )
        )
    return ledger


def scenario(ids, keys, endpoints, members, template, rate):
    """Test complete first-pass fit in memory. Do not export a dispatch file."""
    if len(ids) > component.MAX_MEMBERS:
        return "above_member_limit"
    if any(
        not endpoints.get(o, {}).get("selectedEvidence") or len(endpoints[o]["sourceArtifacts"]) != 1
        for o in ids
    ):
        return "missing_evidence"
    body, aliases, sources = component.request(ids, keys, endpoints, members, template)
    coll.replay.bind(
        json.loads(body["input"]),
        aliases,
        sources,
        {o: dict(endpoint=endpoints[o], member=members[o]) for o in ids},
    )
    if len(w.live.encode(body)) > component.MAX_INPUT_BYTES or len(ids) * rate > body["max_output_tokens"]:
        return "above_budget"
    return "fits"


def plan(pin, questions, audit, originals, endpoints, members):
    """Measure component workload and optional boundary readings separately."""
    pilot = r.authority(pin, c.coverage.ROOT, c.WINDOWS)
    template = next(rows(pilot("pilot/requests.jsonl")))["body"]
    prior = r.authority(pin, coll.replay.ROOT, c.ITEMS)
    rates = []
    for unit in rows(prior("unit-summaries.jsonl")):
        if unit["package"] == "stress-pilot":
            usage = read(pin(Path(unit["rawResponse"]), unit["rawSha256"]))["usage"]
            rates.append(usage["output_tokens"] / len(unit["aliasBindings"]))
    require(len(rates) == 10, "PILOT_DRIFT")

    def fit(ids, keys):
        """Apply the same conservative bound to proposed whole readings."""
        return scenario(ids, keys, endpoints, members, template, max(rates))

    incident = defaultdict(set)
    for q in questions:
        q["fit"] = fit(q["occurrences"], [s["ids"] for s in q["scopes"]])
        for o in q["representatives"]:
            incident[o].add(q["case"])
    for x in audit:
        x["components"] = sorted({k for o in x["representatives"] for k in incident[o]})
        if x["kind"] == "single_common":
            # No combined membership is asserted or inserted as model evidence.
            keys = [originals[x["common"][0]]] + [s["ids"] for s in x["claims"]]
            ids = sorted({o for k in keys for o in k})
            x.update(boundarySize=len(ids), boundaryFit=fit(ids, keys))
        x["disposition"] = (
            "conflict"
            if x["holds"]
            else "component_dependency"
            if x["components"]
            else "new_proposal"
            if x["kind"] == "no_extension_target"
            else "extension_evidence_needed"
            if x["kind"] == "single_common"
            else "boundary_review"
        )


def review(out, audit, full, questions, new, originals, endpoints, opposing):
    """Write a compact decision index. Names are display fields only."""

    def name(o):
        """Display a source label and a stable shortened reference."""
        original = originals[o][0] if o in originals else o
        labels = endpoints.get(original, {}).get("labels") or [original]
        return str(labels[0])[:55] + " [" + r.token(o)[:10] + "]"

    with (out / "review.tsv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["reference", "case", "subject", "evidence", "decision"])
        for x in audit:
            if x["disposition"] == "new_proposal":
                continue
            choices = []
            for a in x["alternatives"]:
                t = a["group"]
                flags = [k for k in ("common", "protected", "sampledOriginal") if a[k]]
                if a["disposition"] != "materialized":
                    flags.append(a["disposition"])
                choices.append(f'{name(t)} {a["observed"]}/{a["possible"]} ' + " ".join(flags))
            writer.writerow(
                [
                    x["candidate"],
                    x["kind"],
                    name(x["representatives"][0]),
                    " | ".join(choices),
                    ", ".join([x["disposition"], *x["holds"], *x["components"]]),
                ]
            )
        for x in full:
            writer.writerow(
                [
                    x["scopeID"],
                    "exact extension",
                    name(x["group"]),
                    ",".join(a["unitID"] for a in x["routeC"]) or "complete B",
                    x["disposition"] + " " + ",".join(x["holds"]),
                ]
            )
        for q in questions:
            writer.writerow(
                [
                    q["case"],
                    "component",
                    name(q["occurrences"][0]),
                    f'{len(q["occurrences"])} occurrences, {len(q["groups"])} groups, {len(q["protected"])} locked',
                    q["status"],
                ]
            )
        for x in new:
            writer.writerow(
                [
                    x["reference"][0] + " " + ">".join(x["aliases"]),
                    "isVersionOf",
                    name(x["occurrences"][0]),
                    " | ".join(
                        name(l["triple"][2]) + " " + l["status"] + " line " + str(l["line"])
                        for l in x["subjectLinks"]
                    ),
                    "resolve object before typed review",
                ]
            )
        for x in opposing:
            writer.writerow(
                [
                    r.token(x["targets"]),
                    "opposition",
                    " / ".join(map(name, x["targets"])),
                    str(len(x["incoming"])) + " incoming pairs",
                    "preserve distinction and existing links pending review",
                ]
            )


def summary(items, decisions, audit, full, questions, new, old, standalone, rep):
    """Keep appearance, exact membership, projection and workload denominators separate."""
    strict = [x for x in items if x["category"] == "strict_identity"]

    def packs(keys):
        """Conditional pack count under unchanged endpoints, never an execution queue."""
        return len(w.pack_edges({tuple(sorted(k[::2])) for k in keys}, limit=5))

    pending = [x["triple"] for x in old if x["status"] == "pending_identity_closure"]
    return dict(
        strictAppearances=len(strict),
        dispatchPass=sum(x["downstreamPolicyEvaluationPermitted"] for x in strict),
        collapsed=sum(
            x["collectiveGatePermitted"] and len(projection(k, rep)) == 1 for k, x in decisions.items()
        ),
        exact=Counter(x["state"] for x in decisions.values()),
        projected=Counter(claim["source"] for x in audit for claim in x["claims"]),
        candidates=len(audit),
        representatives=len({o for x in audit for o in x["representatives"]}),
        targets=Counter(x["kind"] for x in audit),
        common=sum(bool(x["common"]) for x in audit),
        disposition=Counter(x["disposition"] for x in audit),
        boundaryFit=Counter(x["boundaryFit"] for x in audit if "boundaryFit" in x),
        completeExtensions=Counter(x["disposition"] for x in full),
        otherRepresentatives=Counter(x["disposition"] for x in standalone),
        components=Counter(x["status"] for x in questions),
        typed=len(new),
        exactTyped=sum(bool(x["exact"]) for x in new),
        priorPending=len(pending),
        unchangedEndpointPacks=packs([x["triple"] for x in new]),
        withPriorPending=packs(pending + [x["triple"] for x in new]),
        identityApprovals=0,
        providerCalls=0,
    )


def build(out, pin):
    """Publish separate membership and typed impact inventories only."""
    base = r.authority(pin, coll.PRIOR, c.PRIOR)
    delta = r.authority(pin, c.DEST, batch.PARENT)
    original = r.authority(pin, r.DEST, c.amended.batch.PARENT)
    members, proj = r.population(pin)
    rep = {o: x["representative"] for o, x in proj.items()}
    groups, target, sample, excluded, links, originals = historical(pin, rep)
    scopes = list(rows(delta("scopes.jsonl")))
    _, pairs, changed, approvals, endpoints, bindings = r.recommendations(pin, proj)
    extensions = {x["representative"]: x["targets"] for x in rows(original("extensions.jsonl"))}
    items, decisions, old_strict, opposition = replay(out, pin, base, delta, members, changed, scopes)
    candidates = inventory(decisions, scopes, rep)
    audit = audit_candidates(
        out,
        candidates,
        extensions,
        groups,
        originals,
        sample,
        links,
        rep,
        excluded,
        opposition,
        scopes,
        (pairs, members, endpoints, approvals, bindings),
    )
    full = full_extensions(scopes, originals, groups, extensions, opposition, sample, links)
    emit(out / "full-extensions.jsonl", full)
    emit(
        out / "projection.jsonl",
        (
            dict(
                groupID=x["groupID"],
                occurrences=k,
                representatives=projection(k, rep),
                gate=x["collectiveGatePermitted"],
                state=x["state"],
                reasons=x["reasons"],
                references=x["appearanceReferences"],
            )
            for k, x in decisions.items()
        ),
    )
    questions = components(base, decisions, old_strict, scopes, originals, groups, rep, endpoints)
    # Record component and candidate intersections before publishing.
    prior = list(rows(delta("typed.jsonl")))
    new = typed(items, rep, target, extensions, links, groups, prior, audit)
    plan(pin, questions, audit, originals, endpoints, members)
    review(out, audit, full, questions, new, originals, endpoints, rows(delta("opposing-targets.jsonl")))
    involved = {o for x in audit for o in x["representatives"]}
    standalone = []
    for o in sorted(extensions.keys() - involved):
        evidence = [x["scopeID"] for x in full if o in x["additions"]]
        standalone.append(
            dict(
                representative=o,
                targets=extensions[o],
                fullScopes=evidence,
                protected=sorted(
                    t for t in extensions[o] if groups[t]["authority"] == "researcher_approved_exact"
                ),
                disposition="see_complete_scope"
                if evidence
                else "competing_targets"
                if len(extensions[o]) > 1
                else "pair_lead_only",
            )
        )
    touched = {t for v in extensions.values() for t in v} | {t for q in questions for t in q["groups"]}
    emit(
        out / "original-objects.jsonl",
        (
            dict(
                group=t,
                originalOccurrences=originals[t],
                production=groups[t],
                sampledOriginal=t in sample,
                incidence=[dict(v, triple=k) for k, v in links.items() if t in k[::2]],
            )
            for t in sorted(touched)
        ),
    )
    emit(out / "other-extension-leads.jsonl", standalone)
    emit(out / "components.jsonl", questions)
    emit(out / "candidates.jsonl", audit)
    emit(out / "typed.jsonl", new)
    for path in (
        __file__,
        component.__file__,
        coll.__file__,
        c.__file__,
        batch.__file__,
        r.auto.__file__,
        c.d.__file__,
        c.overlap.__file__,
    ):
        pin(Path(path).relative_to(Path.cwd()))
    return summary(items, decisions, audit, full, questions, new, prior, standalone, rep)


if __name__ == "__main__":
    r.review.cache.cli(DEST, build)
