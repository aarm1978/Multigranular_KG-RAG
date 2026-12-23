"""R4.2 occurrence review preparation with an independent Order 55 impact ledger."""
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from src.evaluation import publications_candidates as discovery
from src.evaluation import step14_production_batch as production
from src.evaluation.build_step13_pre_alignment import read, require

cache, emb, queue = discovery.cache, discovery.emb, discovery.queue
rows, emit, token = cache.rows, cache.emit, discovery.token
history = emb.history
DEST = discovery.ROOT / "review-extension/v1"
CANDIDATES = "4d018e49e3ce48066927812a62a0513d16d69b8b4d4ce93f0b5748a0f8d890fa"
PRODUCTION = "5103d1f2d43505853c8dcefc85a5520544f977c2eef82d6caf51ee21e709a0d1"


def projection(ids, occ):
    """Canonicalize only the source-local projection, never semantic membership."""
    return tuple(sorted({occ[x]["representative"] for x in ids}))


def crosswalk(out, pin, occ):
    """Preserve distinct explicit comparisons, including duplicate or collapsed projections."""
    previous = defaultdict(list)
    for x in rows(discovery.source(pin, discovery.DECISION, "pair-inventory.jsonl")):
        previous[projection(x["occurrenceIDs"], occ)].append((x["pairKeySha256"], x["coverageState"]))
    current = defaultdict(list)
    fresh = {}
    counts = Counter()
    strata = Counter()
    historical = Counter(
        w for x in occ.values() if x["origin"] == "historical" for w in queue.e.b.name_tokens(x)
    )
    extended = Counter(w for x in occ.values() for w in queue.e.b.name_tokens(x))
    changed = Counter()
    for x in rows(pin(discovery.DEST / "pairs.jsonl")):
        if not x["route"]:
            continue
        ids = x["occurrenceIDs"]
        k = x["pairKeySha256"]
        reps = projection(ids, occ)
        require(k == token(ids) and set(reps) == set(x["representatives"]), "PROJECTION_BINDING")
        current[reps].append(k)
        counts["selected"] += 1
        counts["collapsed"] += int(len(reps) == 1)
        if x["disposition"] != "queued":
            continue
        require(k not in fresh and not x["prior"], "REDISPATCH")
        fresh[k] = x
        strata[x["ontologyClass"], x["scope"], x["origin"], x["route"]] += 1
        if x["origin"] == "HH":
            a, b = (occ[i] for i in ids)
            cues = queue.e.b.name_tokens(a) & queue.e.b.name_tokens(b)
            gained = [w for w in cues if historical[w] > 13528 * 0.01 and extended[w] <= len(occ) * 0.01]
            require(
                gained and x["historicalViews"] == x["currentViews"] and len(x["lines"]) == 1,
                "UNEXPLAINED_HH",
            )
            changed.update(gained)
    seen = set()
    with (out / "representatives.jsonl").open("xb") as stream:
        for reps in sorted(current.keys() | previous.keys()):
            keys = current[reps]
            delta = sorted(set(keys) & fresh.keys())
            if len(reps) == 2 and keys:
                counts["distinctNonself"] += 1
            if delta:
                seen.update(delta)
                counts["freshCollapsed" if len(reps) == 1 else "freshDistinctNonself"] += 1
                counts["freshCollapsedOccurrences"] += len(delta) * int(len(reps) == 1)
                counts["freshRepeatNonself"] += (len(delta) - 1) * int(len(reps) == 2)
                if previous[reps]:
                    counts["freshWithPriorProjection"] += len(delta)
            stream.write(
                emb.old.canonical(
                    dict(representatives=reps, current=keys, historical=previous[reps], fresh=delta)
                )
                + b"\n"
            )
    require(seen == fresh.keys(), "FRESH_COVERAGE")
    emit(
        out / "workload.jsonl",
        (
            dict(ontologyClass=c, scope=s, origin=o, route=r, count=n)
            for (c, s, o, r), n in sorted(strata.items())
        ),
    )
    return fresh, dict(projection=counts, changedCues=changed)


LATER = {
    "collective-adjudication/v4": "b7af287e2a66be080e6d84ced8dd9a6d0d83cd56da7fc18fcd74e23e64db70cb",
    "identity-closure/v1": "38552f0c4b03772462d7fe47732eb266b92a94b787a85654a44843b9a7558c1f",
    "residual-relations/v2": "62e5d593bfee7b070ce45fa8246d939548c58348fbff1e1f92d5be24b915837a",
    "alignment-workflow/v1": "a8c93cb838cd56791863ae4d53a0d3b4e6d63da2199619655adfc7d889446407",
}


def ledger(pin, stage, name):
    """Resolve a historical assessment ledger by immutable output digest."""
    folder = discovery.ROOT / stage
    outputs = read(pin(folder / "manifest.json", LATER[stage]))["outputHashes"]
    return pin(folder / name, outputs[name])


def overlap(ids, members):
    """Defer explicit larger assessment overlap without treating it as an individual judgment."""
    if set(ids) <= set(members):
        return (
            "prior_completed_pair_assessment" if len(set(members)) == 2 else "prior_group_assessment_overlap"
        )


def exclusions(out, pin, fresh):
    """Check later explicit assessments independently from queue and canonical memberships."""
    hh = {k: x["occurrenceIDs"] for k, x in fresh.items() if x["origin"] == "HH"}
    prior = defaultdict(list)
    sources = [
        (discovery.source(pin, discovery.DECISION, "assessment-inventory.jsonl"), "value"),
        (ledger(pin, "collective-adjudication/v4", "item-ledger.jsonl"), None),
        (ledger(pin, "identity-closure/v1", "component-assignments.jsonl"), "assessment"),
        (ledger(pin, "residual-relations/v2", "assignments.jsonl"), "assessment"),
    ]
    for path, field in sources:
        for line, row in enumerate(rows(path), 1):
            item = row[field] if field else row
            if not item or not item.get("occurrenceIDs"):
                continue
            for k, ids in hh.items():
                status = overlap(ids, item["occurrenceIDs"])
                if status:
                    prior[k].append(
                        dict(file=str(path), line=line, status=status, size=len(item["occurrenceIDs"]))
                    )
    emit(
        out / "deferred.jsonl",
        (dict(pairKeySha256=k, occurrenceIDs=hh[k], references=v) for k, v in sorted(prior.items())),
    )
    return prior


def prior_incidence(out, pin, fresh):
    """Index prior holds at their original scope, never expand them into pair decisions."""
    incidence = defaultdict(list)
    for path, field in [
        (ledger(pin, "alignment-workflow/v1", "ineligible-inventory.jsonl"), "savedState"),
        (discovery.source(pin, discovery.DECISION, "decision-ledger.jsonl"), "state"),
        (ledger(pin, "identity-closure/v1", "terminal-occurrences.jsonl"), "status"),
    ]:
        for line, row in enumerate(rows(path), 1):
            if field == "state" and row[field] != "held_undetermined":
                continue
            for oid in row["occurrenceIDs"] if field != "status" else [row["occurrenceID"]]:
                incidence[oid].append((path.name, line, row[field]))
    used = {oid for x in fresh.values() for oid in x["occurrenceIDs"] if oid in incidence}
    emit(out / "prior-incidence.jsonl", (dict(occurrenceID=k, references=incidence[k]) for k in sorted(used)))
    labels = {oid: {f + "/" + state for f, _, state in incidence[oid]} for oid in used}
    counts = Counter()
    for x in fresh.values():
        counts.update(set().union(*(labels.get(oid, set()) for oid in x["occurrenceIDs"])))
    return counts


def impact(out, pin, occ, fresh):
    """Index direct endpoint incidence only. Reviewed objects keep their frozen frame keys."""
    parent = read(pin(emb.DEST / "manifest.json", cache.STAMP))

    def frozen(path):
        """Require an R4.1 input pin."""
        return pin(path, parent["inputHashes"][str(path)])

    mf = history.PROD / "manifest.json"
    outputs = read(pin(mf, history.FROZEN[mf]))["outputHashes"]

    def production_rows(name):
        """Load exact post-review dispositions."""
        return rows(pin(history.PROD / name, outputs[name]))

    sample = read(frozen(history.EVAL / "private/design.json"))["assignments"]
    reviewed = {k if isinstance(k, str) else tuple(k) for k in (x["frameKey"] for x in sample)}
    require(len(reviewed) == 240, "SAMPLE_KEYS")
    member = {}
    groups = {}
    for g in production_rows("groups.jsonl"):
        gid = g["group"]
        groups[gid] = g
        for oid in g["members"]:
            require(oid not in member, "OVERLAPPING_CANONICAL")
            member[oid] = gid
    objects = defaultdict(list)
    for r in production_rows("relations.jsonl"):
        t = tuple(r["triple"])
        for endpoint in t[::2]:
            objects[endpoint].append(("relation/" + r["disposition"], t))
            if t in reviewed:
                objects[endpoint].append(("sampleRelation", t))
    for r in production_rows("quality-decisions.jsonl"):
        for endpoint in r["affected"]:
            objects[endpoint].append(("quality/" + r["disposition"], r["case"]))
    for r in rows(frozen(history.ALIGN / "identity-dispositions.jsonl")):
        if r["disposition"] == "membership_conflict":
            for oid in r["occurrenceIDs"]:
                objects[oid].append(("membershipConflict", r["groupID"]))
    protected = defaultdict(set)
    for r in rows(frozen(history.ALIGN / "historical-approvals.jsonl")):
        for oid in r["occurrenceIDs"]:
            protected[oid].add(r["groupID"])
    touched = defaultdict(set)
    cases = Counter()
    neighbors = defaultdict(set)
    with (out / "impact.jsonl").open("xb") as stream:
        for key, x in sorted(fresh.items()):
            hits = defaultdict(set)
            for oid in x["occurrenceIDs"]:
                rep = occ[oid]["representative"]
                gid = member.get(rep)
                if protected[oid]:
                    hits["originalApproval"].update(protected[oid])
                if gid:
                    g = groups[gid]
                    hits[g["disposition"]].add(gid)
                    if gid in reviewed:
                        hits["sampleIdentity"].add(gid)
                    if g["authority"] == "researcher_approved_exact":
                        hits["protectedGroup"].add(gid)
                for ref in {rep, gid}:
                    for label, value in objects[ref]:
                        hits[label].add(value)
            for oid in x["occurrenceIDs"]:
                if occ[oid]["origin"] != "historical":
                    neighbors[oid].update(hits.get("materialized", ()))
            for label, values in hits.items():
                touched[label].update(values)
            cases.update(hits.keys())
            stream.write(
                emb.old.canonical(dict(pairKeySha256=key, incidence={k: sorted(v) for k, v in hits.items()}))
                + b"\n"
            )
    emit(
        out / "new-neighbors.jsonl",
        (dict(occurrenceID=k, groups=sorted(v)) for k, v in sorted(neighbors.items())),
    )
    return dict(
        objects={k: len(v) for k, v in touched.items()},
        pairs=cases,
        newWithCandidates=len(neighbors),
        multipleGroups=sum(len(v) > 1 for v in neighbors.values()),
    )


def endpoints(occ, needed, pin, inputs):
    """Apply the native bounded reader to R4.1 and reuse only frozen available incident context."""
    from unittest.mock import patch

    pin(emb.DEST / "occurrences.jsonl")
    with patch.object(queue.r.preflight.review, "INPUT", emb.DEST):
        result = queue.e.b.enrich([dict(occurrenceIDs=list(needed))], occ)
    for oid, e in result.items():
        e["priorMemberships"] = occ[oid]["priorMemberships"]
    path = queue.r.preflight.PILOT / "accepted-relation-context.jsonl"
    for line, r in enumerate(rows(pin(path, inputs[str(path)])), 1):
        for field, other, direction in (
            ("sourceID", "targetID", "outgoing"),
            ("targetID", "sourceID", "incoming"),
        ):
            if r[field] not in result:
                continue
            peer = occ.get(r[other], {})
            fields = dict(
                direction=direction,
                predicate=r["acceptedPredicate"],
                otherClass=peer.get("ontologyClass", "not supplied"),
                otherNames=peer.get("labels", []),
                literalEvidence=[x["excerpt"][:240] for x in r["evidence"][:1]],
            )
            result[r[field]].setdefault("incidentContext", []).append(
                dict(
                    modelFields=fields,
                    originalReference=dict(file=str(path), line=line, recordSha256=token(r)),
                )
            )
    return result


def contract(pin):
    """Reproduce the first authentic request and pin production prompt, model and schema."""
    mf = read(pin(production.ROOT / "run-manifest.json", PRODUCTION))
    schema = production.c.p.SCHEMA
    pin(schema, mf["implementationPins"][str(schema)])
    entry = mf["requests"][0]
    prior = read(pin(Path(entry["path"]), entry["preparedSha256"]))
    context = next(rows(discovery.source(pin, discovery.UNIFIED, "contexts.jsonl")))
    require(
        production.prepared(context["unitID"], context["payload"], prior["binding"]) == prior,
        "PROVIDER_CONTRACT",
    )
    return {e["identity"]["requestID"] for e in mf["requests"]}


def requests(out, staging, fresh, used):
    """Namespace new units, retain native local bindings and check explicit coverage."""
    seen = set()
    total = 0
    with (out / "prepared.jsonl").open("xb") as stream, (out / "batch-input.jsonl").open("xb") as batch:
        for ctx, binding in zip(
            rows(staging / "contexts.jsonl"), rows(staging / "unit-bindings.jsonl"), strict=True
        ):
            require(ctx["unitID"] == binding["unitID"], "UNIT_DRIFT")
            uid = "R42-" + ctx["unitID"]
            binding["unitID"] = uid
            item = production.prepared(uid, ctx["payload"], binding)
            rid = item["request"]["requestID"]
            require(rid not in used, "UNIT_REUSE")
            used.add(rid)
            for pair in ctx["payload"]["pairs"]:
                ids = sorted(binding["entities"][e]["occurrenceID"] for e in pair["entities"])
                key = binding["pairs"][pair["id"]]
                require(key in fresh and fresh[key]["occurrenceIDs"] == ids and key not in seen, "PAIR_DRIFT")
                seen.add(key)
            _, line = production.b.input_line(item, 1, production.fingerprint)
            stream.write(emb.old.canonical(item) + b"\n")
            batch.write(line)
            total += (len(production.encode(item["body"])) + 3) // 4
    require(seen == fresh.keys(), "UNCOVERED_PAIR")
    return total


def build(out, pin):
    """Build offline request bodies without instantiating a client or execution journal."""
    cache.verify(discovery.DEST, CANDIDATES)
    pin(discovery.DEST / "manifest.json", CANDIDATES)
    for module in (production, production.c, production.c.p, production.c.live, production.b):
        pin(Path(module.__file__).resolve().relative_to(emb.ROOT))
    pin(Path(__file__).resolve().relative_to(emb.ROOT))
    used = contract(pin)
    occ = discovery.population()
    fresh, summary = crosswalk(out, pin, occ)
    summary["impact"] = impact(out, pin, occ, fresh)
    summary["priorIncidence"] = prior_incidence(out, pin, fresh)
    deferred = exclusions(out, pin, fresh)
    summary["deferred"] = len(deferred)
    fresh = {k: x for k, x in fresh.items() if k not in deferred}
    summary["reviewByClass"] = Counter(x["ontologyClass"] for x in fresh.values())
    summary["reviewByScope"] = Counter(x["scope"] for x in fresh.values())
    summary["reviewByOrigin"] = Counter(x["origin"] for x in fresh.values())
    summary["reviewByRoute"] = Counter(x["route"] for x in fresh.values())
    summary["reviewDistinctNonself"] = len(
        {tuple(sorted(x["representatives"])) for x in fresh.values() if len(set(x["representatives"])) == 2}
    )
    inputs = read(discovery.UNIFIED / "manifest.json")["inputHashes"]
    needed = {oid for x in fresh.values() for oid in x["occurrenceIDs"]}
    evidence = endpoints(occ, needed, pin, inputs)
    emit(out / "endpoint-provenance.jsonl", (evidence[k] for k in sorted(evidence)))
    index = defaultdict(set)
    groups = {}
    path = queue.e.GROUPS / "groups.jsonl"
    for group in rows(pin(path, inputs[str(path)])):
        gid = group["proposalID"]
        groups[gid] = group
        for oid in group["occurrenceIDs"]:
            index[oid].add(gid)
    with sqlite3.connect(":memory:") as db, TemporaryDirectory(dir=out) as tmp:
        db.execute(
            "CREATE TABLE candidates(pairkey TEXT PRIMARY KEY, container TEXT, detail TEXT, disposition TEXT, unit TEXT)"
        )
        for key, x in fresh.items():
            db.execute(
                "INSERT INTO candidates VALUES(?,?,?,'queued',NULL)",
                (key, queue.container(x, occ, index, groups), json.dumps(x)),
            )
        work = queue.emit(db, Path(tmp), evidence)
        total = requests(out, Path(tmp), fresh, used)
    require(work["queuedPairs"] == len(fresh), "WORKLOAD")
    return dict(
        summary,
        workload=work,
        estimatedBodyTokens=total,
        model=production.c.live.MODEL,
        scenarioUSD=[
            (total * 1.25 + 5 * output) / 1e6
            for output in (len(fresh) * 64, len(fresh) * 256, work["reviewUnits"] * 16384)
        ],
        providerCalls=0,
    )


if __name__ == "__main__":
    cache.cli(DEST, build)
