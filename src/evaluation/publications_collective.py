"""R4.5 offline, occurrence-first reconciliation. No identity adoption."""
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path

from src.evaluation import publications_contextual_amendment as amended
from src.evaluation import step14_collective_identity_reconciliation as collective
from src.evaluation import step14_collective_coverage as coverage
from src.evaluation import step14_final_relations as relations
from src.evaluation.build_step13_pre_alignment import read, require

r, w = amended.source, amended.w
rows, emit, indexed = r.rows, r.emit, r.indexed
d, overlap = collective.d, collective.recovery
DEST = w.BASE / "collective-extension/v1"
AMENDMENT = "2d79684774f3bd6e96cbeef91c142a23666e15fa59e9159d89fe1aee1d2cb56b"
PRIOR = "853271576f93754b24efffc56f3bc321c840211b89dae4cc812b587224632777"
WINDOWS = "4bf661fda0007d0ada1839102890373ee3fb8f09eedf3e6d1810d1dfd1b46389"
ITEMS = "b7af287e2a66be080e6d84ced8dd9a6d0d83cd56da7fc18fcd74e23e64db70cb"
CLOSURE = "0a35f255b718ef0a0eedcf385a7d126c3e4216304ef48be045b80410cb1108ad"


def contextual(out, pin, current, prior, members, rep, spec):
    """Join each authorized appearance to its request, native quotes and earlier decision."""
    parent = r.authority(pin, amended.DEST, AMENDMENT)
    historical = indexed(parent("historical-diagnostic.jsonl"), "custom_id")
    fresh = indexed(parent("responses.jsonl"), "custom_id")
    require({u for u, x in historical.items() if x["status"] != amended.VALID} == {"W01371"}, "HOLD_DRIFT")
    del historical["W01371"]
    require(
        len(historical) == 80 and len(fresh) == 204 and not historical.keys() & fresh.keys(), "POPULATION"
    )
    saved = defaultdict(list)
    for x in rows(prior("assessment-inventory.jsonl")):
        saved[x["unitID"]].append(x["value"])
    earlier = {
        (t["subject"], t["predicate"], t["object"]): t["proposalID"]
        for t in rows(prior("typed-relation-proposals.jsonl"))
    }
    signatures = {s["id"]: s for s in spec["relations"]}
    hierarchy = w.ancestors(spec)
    strict, typed, opposition = defaultdict(list), defaultdict(list), defaultdict(set)
    ledger = []
    for records, source in [(historical, r.authority(pin, w.ROOT, r.WORKFLOW)), (fresh, current)]:
        bodies = indexed(source("requests.jsonl"), "custom_id")
        provenance = indexed(source("occurrence-provenance.jsonl"))
        aliases = read(source("alias-bindings.json"))
        sources = read(source("source-artifact-bindings.json"))
        for uid, x in records.items():
            body = bodies[uid]["body"]
            require(
                x["status"] == amended.VALID
                and x["bodySha256"] == r.token(body)
                and aliases[uid] == x["aliasBindings"],
                "REQUEST_DRIFT",
            )
            w.validate(x["hypotheses"], body)
            value = w.resolve_output(x["hypotheses"], aliases[uid])
            require(value == x["resolved"], "RESOLUTION_DRIFT")
            bindings = collective.replay.bind(
                json.loads(body["input"]), aliases[uid], sources[uid], provenance
            )
            ledger.append(
                dict(
                    unitID=uid,
                    responseSha256=x["responseSha256"],
                    historical=uid in historical,
                    previousConsolidatedResponse=uid in saved,
                    bindings=bindings,
                    representatives={o: rep[o] for o in aliases[uid].values()},
                    amendmentFile="historical-diagnostic.jsonl" if uid in historical else "responses.jsonl",
                    assessments=value["assessments"],
                    typedRelations=value["typedRelations"],
                    ontologyGaps=value["ontologyGaps"],
                )
            )
            for i, a in enumerate(value["assessments"]):
                ids = tuple(sorted(a["occurrenceIDs"]))
                if a["category"] == "strict_identity":
                    require(
                        {bindings[q]["occurrenceID"] for q in a["supportingEvidenceIDs"]} == set(ids),
                        "INCOMPLETE",
                    )
                    strict[d.membership(ids)].append(
                        dict(
                            unitID=uid,
                            index=i,
                            reasons=d.route_c(a, members),
                            previousExactStrict=any(
                                s["category"] == "strict_identity" and sorted(s["occurrenceIDs"]) == list(ids)
                                for s in saved[uid]
                            ),
                        )
                    )
                if a["category"] in ("related_nonidentical", "distinct") or a["contradictoryEvidenceIDs"]:
                    for pair in combinations(ids, 2):
                        opposition[pair].add(("assessment", uid, i))
            for i, t in enumerate(value["typedRelations"]):
                a, b = t["subject"], t["object"]
                sig = signatures[t["signatureID"]]
                require(
                    w.fits(members[a]["ontologyClass"], sig["domain"], hierarchy)
                    and w.fits(members[b]["ontologyClass"], sig["range"], hierarchy),
                    "ONTOLOGY_SIGNATURE",
                )
                typed[a, sig["name"], b].append((uid, i))
                if sig["id"] in ("D-27", "D-28"):
                    opposition[tuple(sorted((a, b)))].add(("typed", uid, i))
    emit(out / "contextual.jsonl", ledger)
    return strict, typed, earlier, opposition


def frozen(pin, rep):
    """Keep production and confirmatory objects distinct from all proposed projections."""
    h = r.history
    prod = r.authority(pin, h.PROD, h.FROZEN[h.PROD / "manifest.json"])
    groups = indexed(prod("groups.jsonl"), "group")
    owner = {o: k for k, v in groups.items() for o in v["members"]}
    require(len(owner) == sum(len(v["members"]) for v in groups.values()), "GROUP_OVERLAP")
    targets = {o: owner.get(k, k) for o, k in rep.items()}
    frame = read(pin(r.review.emb.DEST / "manifest.json", r.review.cache.STAMP))["inputHashes"]
    design = h.EVAL / "private/design.json"
    sample = {
        x["frameKey"] if isinstance(x["frameKey"], str) else tuple(x["frameKey"])
        for x in read(pin(design, frame[str(design)]))["assignments"]
    }
    require(
        len(sample) == 240
        and sum(g["authority"] == "researcher_approved_exact" for g in groups.values()) == 29,
        "FROZEN_FRAME",
    )
    dispositions = h.ALIGN / "identity-dispositions.jsonl"
    exclusions = defaultdict(set)
    for x in rows(pin(dispositions, frame[str(dispositions)])):
        if x["disposition"] == "membership_conflict":
            for o in x["occurrenceIDs"]:
                exclusions[o].add(x["groupID"])
    links = {
        tuple(x["triple"]): dict(line=i, status=x["disposition"], sampled=tuple(x["triple"]) in sample)
        for i, x in enumerate(rows(prod("relations.jsonl")), 1)
    }
    return groups, targets, sample, exclusions, links


def typed_inventory(out, pin, typed, earlier, rep, target, links):
    """Project directed claims once. Prior removals and all review restrictions survive."""
    closure = r.authority(pin, w.BASE / "relation-closure/v1", CLOSURE)
    judged = defaultdict(list)
    for j in rows(closure("judgments.jsonl")):
        sides = [{target.get(o, o) for o in side} for side in j["originalSides"]]
        if all(len(s) == 1 for s in sides):
            judged[tuple(sorted(next(iter(s)) for s in sides))].append(
                [j["unit"], j["case"], j["disposition"]]
            )
    projected = defaultdict(list)
    for key, support in sorted(typed.items()):
        a, p, b = key
        left, right = relations.project([[a], [b]], target)
        projected[left, p, right].append(
            dict(
                original=key,
                representatives=[rep[a], rep[b]],
                support=support,
                previousProposal=earlier.get(key),
            )
        )
    ledger = []
    for triple, claims in sorted(projected.items()):
        a, p, b = triple
        prior = links.get(triple)
        others = [dict(v, triple=k) for k, v in links.items() if k != triple and set(k[::2]) == {a, b}]
        decisions = judged.get(tuple(sorted((a, b))), [])
        status = (
            prior["status"]
            if prior
            else "internal_hold"
            if a == b
            else "prior_review"
            if others or decisions
            else "pending_identity_closure"
        )
        ledger.append(
            dict(
                triple=triple,
                claims=claims,
                prior=prior,
                otherLinks=others,
                priorJudgments=decisions,
                status=status,
                adopted=False,
            )
        )
    emit(out / "typed.jsonl", ledger)
    return Counter(x["status"] for x in ledger)


def shape(reps, targets, groups):
    """Require every frozen representative before describing a complete extension."""
    existing = targets & groups.keys()
    if len(reps) == 1:
        return "source_local_duplicate"
    if len(targets) == 1:
        return "within_existing"
    if len(existing) > 1:
        return "multiple_groups"
    if existing:
        return (
            "complete_extension"
            if set(groups[next(iter(existing))]["members"]) <= reps
            else "partial_extension"
        )
    return "new_group"


def lane(reasons):
    """Apply the historical collective eligibility vocabulary to held scopes."""
    if overlap.OVERLAP in reasons:
        return "overlap"
    if any(
        t in reason.lower()
        for reason in reasons
        for t in ("missing", "incomplete", "information", "unresolved", "evidence", "comparison")
    ):
        return "missing_information"


def adjudicate(scopes, alternatives, protected, rep):
    """Rank explicit complete memberships only. Never union overlapping projected winners."""
    rows = []
    for key, x in scopes.items():
        if x["status"] == "candidate":
            rows.append(
                dict(
                    simulationID=x["id"],
                    occurrenceIDs=list(key),
                    savedGroup=dict(safeguards={s: {"passed": True} for s in x["routes"] if s in ("A", "B")}),
                    routeC=[dict(reasons=[])] if "C" in x["routes"] else [],
                )
            )
    active = {o for x in rows for o in x["occurrenceIDs"]}
    for key, a in alternatives.items():
        if key not in scopes and active.intersection(key):
            rows.append(a)
    _, notes = overlap.reconcile(rows, protected)
    decisions = {n["simulationID"]: n for n in notes}
    postings = defaultdict(set)
    for key, x in scopes.items():
        if x["status"] != "candidate":
            continue
        note = decisions[x["id"]]
        x["precedence"] = note
        x["status"] = note["status"]
        if x["status"] == "recovered":
            for o in key:
                postings[rep[o]].add(tuple(x["representatives"]))
    for x in scopes.values():
        if x["status"] == "recovered":
            x["status"] = (
                "projected_competition"
                if any(len(postings[o]) > 1 for o in x["representatives"])
                else "compatible_" + x["shape"]
            )
    return notes


def reconcile(out, pin, current, prior, strict, opposition, groups, target, sample, excluded, links, rep):
    """Index historical and incoming counterevidence before overlap precedence."""
    _, approvals, protected, exact, alternatives, negative = collective.prior_index(
        lambda _, name: rows(prior(name))
    )
    replay = r.authority(pin, collective.replay.ROOT, ITEMS)
    windows = indexed(replay("unit-summaries.jsonl"), "unitID")
    _, memberships, _, local = collective.collective_index(rows(replay("item-ledger.jsonl")), windows)
    for key, refs in local.items():
        negative[key].update(("collective", *v) for v in refs)
    for key, refs in opposition.items():
        negative[key].update(refs)
    closure = r.authority(
        pin,
        w.BASE / "identity-closure/v1",
        "38552f0c4b03772462d7fe47732eb266b92a94b787a85654a44843b9a7558c1f",
    )
    terminal = indexed(closure("terminal-occurrences.jsonl"))
    previous_typed = set()
    for row in rows(closure("relation-inputs.jsonl")):
        if row["kind"] == "typed":
            a, b = row["occurrenceEndpoints"]
            require(len(a) == len(b) == 1, "TYPED_ENDPOINTS")
            previous_typed.add((a[0], row["predicate"], b[0]))
    changed = indexed(current("pair-routing.jsonl"), "pairKeySha256")
    for k, x in changed.items():
        if x["category"] == r.NEG or x["assessment"]["conflictEvidenceIDs"]:
            negative[tuple(sorted(x["occurrenceIDs"]))].add(("incoming", k))
    projected = defaultdict(set)
    for key, refs in negative.items():
        if len(key) == 2:
            projected[tuple(sorted(target[o] for o in key))].update(refs)
    incident = defaultdict(list)
    for triple, link in links.items():
        for t in triple[::2]:
            incident[t].append(link)
    proposals = indexed(current("proposals.jsonl"), "simulationID")
    affected = {d.membership(x["occurrenceIDs"]): x for x in rows(current("affected-scopes.jsonl"))}
    require(len(affected) == 4862, "SCOPE_COLLISION")
    scopes = {}
    for key in sorted(affected.keys() | strict.keys()):
        ab = affected.get(key, {})
        before = exact.get(key, {})
        supports = strict.get(key, [])
        routes = set(before.get("routes", [])) if not ab else set()
        if ab.get("preOverlapState") == d.ab.ACCEPTED:
            routes.update(
                s
                for s in ("A", "B")
                if ab["safeguards"].get(s) and all(v is True for v in ab["safeguards"][s].values())
            )
            require(routes, "MISSING_ROUTE")
        if any(not s["reasons"] for s in supports):
            routes.add("C")
        uid = ab.get("simulationID", "anchor:" + w.live.token(key))
        reps = {rep[o] for o in key}
        targets = {target[o] for o in key}
        frozenIDs = targets & groups.keys()
        kind = shape(reps, targets, groups)
        holds = set(before.get("contextualHolds", []))
        holds.update(reason for s in supports for reason in s["reasons"])
        refs = set(negative.get(key, ()))
        for pair in combinations(key, 2):
            refs.update(negative.get(pair, ()))
        cross = set()
        for pair in combinations(sorted(targets), 2):
            cross.update(projected.get(pair, ()))
        if refs:
            holds.add("direct_opposition")
        if cross - refs:
            holds.add("projected_opposition")
        internal = [dict(v, triple=t) for t, v in links.items() if t[0] in targets and t[2] in targets]
        if internal:
            holds.add("typed_boundary")
        blocked = sorted({e for o in reps for e in excluded[o]})
        if blocked:
            holds.add("excluded")
        previous = {o: terminal[o]["status"] for o in key if o in terminal}
        if "mechanically_unresolved" in previous.values():
            holds.add("previous_unresolved")
        if any(groups[g]["authority"] == "researcher_approved_exact" for g in frozenIDs) or any(
            set(key) & set(a["occurrenceIDs"]) for a in approvals
        ):
            holds.add("protected")
        if any(groups[g]["disposition"] == "held" for g in frozenIDs):
            holds.add("held_group")
        if kind in ("multiple_groups", "partial_extension"):
            holds.add(kind)
        if not ab.get("deltaKeys") and not supports:
            holds.add("historical_only")
        conflicts = sorted({k for o in key for k in memberships[o] if k != key})
        if conflicts and not frozenIDs:
            holds.add("collective_competition")
        if uid in proposals:
            holds.update(proposals[uid]["holds"])
        if kind in ("within_existing", "source_local_duplicate"):
            status = "redundant"
        elif holds:
            status = "held"
        elif routes:
            status = "candidate"
        elif ab.get("state") == d.ab.HELD:
            status = "unresolved"
        else:
            status = "nonidentity"
        scopes[key] = dict(
            id=uid,
            occurrenceIDs=key,
            representatives=sorted(reps),
            targets=sorted(targets),
            shape=kind,
            status=status,
            priorDecision=before.get("id"),
            componentOutcomes=previous,
            abState=ab.get("state"),
            abReasons=ab.get("holdReasons", []),
            routes=sorted(routes),
            routeC=supports,
            groups=sorted(frozenIDs),
            excluded=blocked,
            holds=sorted(holds),
            priorCollectiveAlternatives=conflicts,
            opposition=sorted(refs),
            additionalTargetOpposition=sorted(cross - refs),
            internalLinks=internal,
            sampledGroups=sorted(frozenIDs & sample),
            sampledRelationLines=sorted({v["line"] for t in targets for v in incident[t] if v["sampled"]}),
            humanVerified=False,
        )
    notes = adjudicate(scopes, alternatives, protected, rep)
    emit(out / "precedence.jsonl", notes)
    emit(out / "scopes.jsonl", scopes.values())
    emit(
        out / "incoming-opposition.jsonl",
        (
            dict(occurrenceIDs=k, targets=[target[o] for o in k], references=sorted(v))
            for k, v in sorted(opposition.items())
        ),
    )
    require(len({x["id"] for x in scopes.values()}) == len(scopes), "REPEATED_SCOPE_ID")
    return scopes, changed, protected, windows, previous_typed


def candidates(scopes, changed, protected, groups, target, rep, excluded, done, windows, endpoints):
    """Apply collective lanes only to open, unprotected, whole incremental scopes."""
    resolved = {rep[o] for o in protected if o in rep}
    resolved.update(
        o for x in scopes.values() if x["status"].startswith("compatible") for o in x["representatives"]
    )
    previous = coverage.index_units({u: list(x["aliasBindings"].values()) for u, x in windows.items()})
    existing = {frozenset(t[::2]) for t in done}
    ledger = []

    def add(uid, kind, key):
        """Record all boundary decisions, including requests never prepared."""
        ids = sorted(key)
        ts = {target[o] for o in ids}
        reps = {rep[o] for o in ids}
        witnessed = sorted(set.intersection(*(previous[o] for o in ids)))
        status = "prepared"
        if kind == "typed_relation" and frozenset(ids) in existing:
            status = "existing_relation_proposal"
        elif len(reps) == 1:
            status = "source_local_duplicate"
        elif ts & groups.keys() or reps & resolved:
            status = "protected_resolved_membership_boundary"
        elif any(excluded[o] for o in reps):
            status = "excluded"
        elif witnessed:
            status = "previous_collective_presentation"
        elif len(ids) > coverage.LIMIT:
            status = "over_limit"
        elif any(
            o not in endpoints
            or not endpoints[o].get("selectedEvidence")
            or len(endpoints[o]["sourceArtifacts"]) != 1
            for o in ids
        ):
            status = "missing_source_evidence"
        ledger.append(
            dict(candidateID=uid, lane=kind, status=status, occurrenceIDs=ids, priorUnits=witnessed)
        )

    for key, x in scopes.items():
        if x["status"] in (
            "unresolved_equal_support",
            "projected_competition",
            "held_stronger_competing_scope",
            "represented_by_complete_superset",
        ):
            add(x["id"], "overlap", key)
        elif x["status"] == "unresolved" and lane(x["abReasons"]):
            add(x["id"], lane(x["abReasons"]), key)
        elif x["holds"] == ["collective_competition"] and x["routes"]:
            add(x["id"], "overlap", key)
    for k, x in changed.items():
        if x["category"] in w.PRIORITY:
            add(k, "typed_relation", x["occurrenceIDs"])
    return ledger


def estimate(pin, windows, original):
    """Use authentic historical collective usage and bytes, stratified by window size."""
    stats = defaultdict(Counter)
    for uid, x in windows.items():
        response = read(pin(Path(x["rawResponse"]), x["rawSha256"]))
        usage = response["usage"]
        body = original[uid]["body"]
        require(collective.replay.digest(w.live.encode(body)) == x["requestBodySha256"], "REQUEST_HASH_DRIFT")
        n = len(x["aliasBindings"])
        stats[n].update(
            count=1,
            inputs=usage["input_tokens"],
            outputs=usage["output_tokens"],
            size=len(w.live.encode(body)),
        )
    return stats


def prepare(out, pin, ledger, windows, endpoints, members, rep, spec):
    """Pack with the historical v2 algorithm and check the original collective wire contract."""
    old = r.authority(pin, coverage.ROOT, WINDOWS)
    original = {}
    for name in read(old("summary.json"))["packages"]:
        shard = indexed(old(name + "/requests.jsonl"), "custom_id")
        require(original.keys().isdisjoint(shard), "DUPLICATE_HISTORICAL_UNIT")
        original.update(shard)
    require(original.keys() == windows.keys(), "HISTORICAL_WINDOW_DRIFT")
    stats = estimate(pin, windows, original)
    template = next(iter(original.values()))["body"]
    # Reproduce historical bodies from their original endpoint records and ontology.
    first = coverage.collective.ROOT
    parent = r.authority(
        pin, first, read(coverage.ROOT / "manifest.json")["inputHashes"][str(first / "manifest.json")]
    )
    historical = indexed(parent("occurrence-provenance.jsonl"))
    ends = {o: p["endpoint"] for o, p in historical.items()}
    records = {o: p["member"] for o, p in historical.items()}
    for uid, oldrow in original.items():
        aliases = windows[uid]["aliasBindings"]
        reconstructed, a, _ = coverage.collective.make_body(
            sorted(aliases.values()), ends, records, spec, template
        )
        require(a == aliases and reconstructed == oldrow["body"], "HISTORICAL_CONTRACT_DRIFT:" + uid)
    units = {"R45-" + u: ids for u, ids in coverage.pack(ledger).items()}
    postings = coverage.index_units(units)
    assigned = defaultdict(list)
    for x in ledger:
        status, found = coverage.presentation(x, postings)
        require(status in ("fully_co_present", "excluded"), "PARTIAL_SCOPE")
        x["requests"] = found
        for u in found:
            assigned[u].append(x["candidateID"])
    used = sorted(postings)
    provenance = {
        o: dict(occurrenceID=o, endpoint=endpoints[o], member=members[o], representative=rep[o]) for o in used
    }
    requests, bindings, sources, inventory = [], {}, {}, []
    inputs = outputs = 0
    for uid, ids in units.items():
        body, a, s = coverage.collective.make_body(ids, endpoints, members, spec, template)
        collective.replay.bind(json.loads(body["input"]), a, s, provenance)
        require(
            assigned[uid]
            and 2 <= len(ids) <= coverage.LIMIT
            and body["instructions"] == template["instructions"],
            "UNIT_DRIFT",
        )
        bindings[uid] = a
        sources[uid] = s
        inventory.append(
            dict(unitID=uid, occurrenceIDs=ids, candidates=assigned[uid], bodySha256=r.token(body))
        )
        requests.append(dict(custom_id=uid, method="POST", url="/v1/responses", body=body))
        stat = stats[len(ids)]
        inputs += len(w.live.encode(body)) * stat["inputs"] / stat["size"]
        outputs += stat["outputs"] / stat["count"]
    emit(out / "requests.jsonl", requests)
    emit(out / "coverage.jsonl", ledger)
    emit(out / "units.jsonl", inventory)
    emit(out / "occurrence-provenance.jsonl", provenance.values())
    w.live.save(out / "alias-bindings.json", bindings)
    w.live.save(out / "source-artifact-bindings.json", sources)
    return dict(
        requests=len(requests),
        occurrences=len(used),
        inputTokens=round(inputs),
        outputTokens=round(outputs),
        estimatedBatchUSD=round((inputs * 1.25 + outputs * 5) / 1e6, 4),
        coverage=Counter(x["status"] for x in ledger),
        lanes=Counter(x["lane"] for x in ledger if x["status"] == "prepared"),
    )


def impact(out, current, scopes, changed, rep, target, groups, links, sample):
    """Cross-reference exact projected proposals, competition and frozen evaluation objects."""
    ledger = list(rows(out / "contextual.jsonl"))
    by_rep = defaultdict(set)
    projections = defaultdict(list)
    for x in scopes.values():
        if x["routes"]:
            key = tuple(x["representatives"])
            projections[key].append(x)
            for o in key:
                by_rep[o].add(key)
    winners = []
    for key, items in sorted(projections.items()):
        if any(x["status"].startswith("compatible") for x in items):
            winners.append(key)
    require(sum(map(len, winners)) == len({o for k in winners for o in k}), "PROJECTED_OVERLAP")
    emit(
        out / "projection.jsonl",
        (
            dict(
                representatives=k,
                scopes=[x["id"] for x in items],
                competing=[r.token(t) for t in sorted(set.union(*(by_rep[o] for o in k)) - {k})],
                projectionID=r.token(k),
                compatible=k in winners,
            )
            for k, items in sorted(projections.items())
        ),
    )
    used = sorted({o for key in scopes for o in key} | {o for x in ledger for o in x["representatives"]})
    emit(
        out / "crosswalk.jsonl",
        (
            dict(occurrenceID=o, representative=rep[o], target=target[o], sampledOriginal=target[o] in sample)
            for o in used
        ),
    )
    issues = defaultdict(list)
    for k, x in changed.items():
        if x["opposingPairKeys"]:
            issues[tuple(sorted(x["endpointTargets"]))].append(k)
    flags = []
    for pair, keys in sorted(issues.items()):
        witnesses = []
        for row in ledger:
            for i, a in enumerate(row["assessments"]):
                if set(pair) <= {target[o] for o in a["occurrenceIDs"]}:
                    witnesses.append((row["unitID"], i, a["category"]))
        flags.append(
            dict(
                targets=pair,
                incoming=sorted(keys),
                opposing=sorted({k for key in keys for k in changed[key]["opposingPairKeys"]}),
                links=[dict(link, triple=k) for k, link in links.items() if tuple(sorted(k[::2])) == pair],
                contextualIncidence=witnesses,
                status="hold",
            )
        )
    emit(out / "opposing-targets.jsonl", flags)
    ext = [x for x in rows(current("extensions.jsonl")) if x["competing"]]
    emit(
        out / "competing-extensions.jsonl",
        (
            dict(
                x,
                scopeIDs=sorted(s["id"] for k in by_rep[x["representative"]] for s in projections[k]),
                status="unresolved_alternatives",
            )
            for x in ext
        ),
    )
    strict = [x for x in scopes.values() if x["routeC"]]
    return dict(
        compatibleProjections=len(winners),
        representatives=sum(map(len, winners)),
        competingTargets=len(ext),
        conflicts=len(flags),
        priorRecoveries=sum(x["previousConsolidatedResponse"] for x in ledger),
        incomingAssessments=sum(len(x["assessments"]) for x in ledger),
        protectedGroups=len(
            {g for x in strict for g in x["groups"] if groups[g]["authority"] == "researcher_approved_exact"}
        ),
        sampledGroups=len({g for x in strict for g in x["sampledGroups"]}),
        sampledRelations=len({l for x in strict for l in x["sampledRelationLines"]}),
    )


def build(out, pin):
    """Reconcile only changed scopes against frozen decisions and prepare collective inputs."""
    for module in (
        __file__,
        r.__file__,
        d.__file__,
        overlap.__file__,
        collective.__file__,
        coverage.__file__,
        coverage.collective.__file__,
        collective.replay.__file__,
        relations.__file__,
        w.__file__,
    ):
        pin(Path(module).relative_to(Path.cwd()))
    current = r.authority(pin, r.DEST, amended.batch.PARENT)
    prior = r.authority(pin, collective.PRIOR, PRIOR)
    members, proj = r.population(pin)
    rep = {o: p["representative"] for o, p in proj.items()}
    spec, _, _ = r.contract(pin)
    groups, target, sample, excluded, links = frozen(pin, rep)
    strict, typed, earlier, opposition = contextual(out, pin, current, prior, members, rep, spec)
    status = typed_inventory(out, pin, typed, earlier, rep, target, links)
    scopes, changed, protected, windows, previous_typed = reconcile(
        out, pin, current, prior, strict, opposition, groups, target, sample, excluded, links, rep
    )
    endpoints = indexed(r.discovery.source(pin, r.discovery.UNIFIED, "endpoint-provenance.jsonl"))
    endpoints.update(indexed(current("endpoint-provenance.jsonl")))
    ledger = candidates(
        scopes,
        changed,
        protected,
        groups,
        target,
        rep,
        excluded,
        previous_typed | earlier.keys() | typed.keys(),
        windows,
        endpoints,
    )
    audit = impact(out, current, scopes, changed, rep, target, groups, links, sample)
    workload = prepare(out, pin, ledger, windows, endpoints, members, rep, spec)
    return dict(
        typed=status,
        scopes=Counter(x["status"] for x in scopes.values()),
        workload=workload,
        routeC=Counter(x["status"] for x in scopes.values() if x["routeC"]),
        routeCShape=Counter(x["shape"] for x in scopes.values() if x["routeC"]),
        routeCAppearances=sum(map(len, strict.values())),
        typedAppearances=sum(map(len, typed.values())),
        impact=audit,
        providerCalls=0,
        identityApprovals=0,
    )


if __name__ == "__main__":
    r.review.cache.cli(DEST, build)
