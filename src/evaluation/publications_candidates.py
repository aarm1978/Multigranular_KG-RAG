"""R4.2 full occurrence screening and frozen-pair reconciliation. No provider transport."""
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from src.evaluation import publications_retrieval as cache
from src.evaluation import step14_unified_review_queue as queue
from src.evaluation.build_step13_pre_alignment import read, require

emb, rows, emit = cache.emb, cache.rows, cache.emit
screen = queue.e
rec = screen.reconciliation
token = queue.r.candidates.token
ROOT = cache.DEST.parent.parent
DEST = ROOT / "candidate-extension/v1"
DECISION = ROOT / "decision-stage/v1"
FINAL = ROOT / "final-alignment/v1"
UNIFIED = queue.ROOT / "v1"
PINS = {
    rec.OUTPUT: "04f2ebf3904c35c832d2eef5e5a74c4aa8d2ef31b5c1e6e92c264d822bef9ef9",
    queue.alias.SOURCE: "b1f8c3023222564c7ba3c2733d4d95924685cf7e4361423c7b6756ff9377a568",
    queue.ALIAS: "6834018689bf364a873c1dc88b3f9037dc9bb8530edf327414b278b6cdaab566",
    UNIFIED: "8f73a9a4bc23587203a1ba4151bf73f21aee9cb863a46dce0a059a9f471afb7d",
    DECISION: "a49cd91a89d68a9b57f06924aa0adb126147293634540425749cfadad0903433",
    FINAL: "3c81df6cd3c15ab4a41ba851cf85a3861e863d0936087dc774a4bcd18ca19935",
}
RETRIEVAL = "95570eaa18e2aad7e116b2f94817f324c5a8e5e342397ff1bffb9b508c00ce5c"


def source(pin, folder, name):
    """Bind only consumed outputs to frozen parents."""
    manifest = read(pin(folder / "manifest.json", PINS[folder]))
    return pin(folder / name, manifest["outputHashes"][name])


def population():
    """New occurrences have no historical review memberships."""
    prior = rec.load_occurrences(emb.PRIOR)
    occ = {}
    for row in rows(emb.DEST / "projections.jsonl"):
        if not row["eligible"]:
            continue
        oid = row["occurrenceID"]
        if row["origin"] == "historical":
            old = prior.pop(oid)
            require(
                old["textHashes"] == row["textHashes"]
                and old["originalReference"]["recordSha256"] == row["originalReference"]["recordSha256"],
                "OLD_BINDING",
            )
            row["priorMemberships"] = old["priorMemberships"]
        else:
            row["priorMemberships"] = {
                k: [] for k in ("approved", "queued", "reviewed", "reserved", "blocks")
            }
        occ[oid] = row
    require(not prior and len(occ) == 14348, "MISSING_ELIGIBLE")
    return occ


def historical(pin):
    """Reconcile the screened union with queue dispositions and actual assessment coverage."""
    with sqlite3.connect(
        source(pin, queue.alias.SOURCE, "accounting.sqlite").resolve().as_uri() + "?mode=ro", uri=True
    ) as db:
        routes = {
            k: "alias_extended" for k, in db.execute("SELECT pairkey FROM pairs WHERE alias_extended=1")
        }
    for row in rows(source(pin, queue.ALIAS, "incremental-pairs.jsonl")):
        key = row["pairKeySha256"]
        require(key not in routes and row["incrementalEligible"], "ALIAS_OVERLAP")
        routes[key] = "explicit_alias"
    with sqlite3.connect(
        source(pin, UNIFIED, "coverage.sqlite").resolve().as_uri() + "?mode=ro", uri=True
    ) as db:
        pool = {
            k: (route, status, unit)
            for k, route, status, unit in db.execute("SELECT pairkey,origin,disposition,unit FROM candidates")
        }
    require(len(routes) == 74051 and routes == {k: v[0] for k, v in pool.items()}, "SCREENING_DRIFT")
    result = {}
    for line, row in enumerate(rows(source(pin, DECISION, "pair-inventory.jsonl")), 1):
        key = row["pairKeySha256"]
        route, status, uid = pool.pop(key)
        state = row["coverageState"]
        require(
            key == token(row["occurrenceIDs"])
            and (
                status == state
                or (
                    status == "queued"
                    and uid == row["unitID"]
                    and state in ("validated_recommendation", "invalid_unresolved")
                )
            ),
            "HISTORY_DRIFT",
        )
        result[key] = dict(
            route=route, coverage=state, inventoryLine=line, category=row["category"], unit=uid
        )
    remaining = {k for k, v in result.items() if v["coverage"] == "validated_recommendation"}
    for line, row in enumerate(rows(source(pin, FINAL, "pair-coverage.jsonl")), 1):
        key = row["pairID"]
        remaining.remove(key)
        result[key].update(finalLine=line, alignment=row["finalAlignment"])
    require(not remaining and not pool, "HISTORY_COVERAGE")
    return result


def directions(ids, nominations):
    """Keep separate query direction and view membership for displacement accounting."""
    return sorted(str(ids.index(n["queryID"])) + "/" + v for n in nominations for v in n["nominatedBy"])


def reconcile(pair, occ, queued, freq):
    """Run both original screening routes and exclude exact protected subsets."""
    left, right = (occ[x] for x in pair["occurrenceIDs"])
    a = screen.assess(pair, occ, queued, freq)
    detail = dict(pair, assessment=a, originalPriorReview=pair["review"], originalReference=pair["lines"])
    decision = queue.alias.inspect_row(detail, occ, a["eligible"]["alias_extended"])
    route = (
        "alias_extended"
        if decision["baselineEligible"]
        else "explicit_alias"
        if decision["incrementalEligible"]
        else None
    )
    return route, a, decision["alias"]


def disposition(key, route, history, previous, pair, occ):
    """Preserve the frozen queue even when current membership or discovery route changes."""
    if key in history:
        return "retained_history" if route else "outside_current_pool"
    if not route:
        return "unselected"
    return queue.disposition(pair, occ, previous)


def build(out, pin):
    """Compare each historical and extended pair, including nominations lost in both directions."""
    cache.verify(cache.DEST, RETRIEVAL)
    for mod in (cache, queue, screen, rec, queue.alias, screen.b):
        pin(Path(mod.__file__).resolve().relative_to(emb.ROOT))
    pin(Path(__file__).resolve().relative_to(emb.ROOT))
    pin(cache.DEST / "manifest.json", RETRIEVAL)
    pin(emb.DEST / "projections.jsonl")
    occ = population()
    hist = historical(pin)
    previous = queue.prior_assessments(read(pin(queue.r.preflight.approvals.DOCUMENT)), {})
    queued = {x["pairKeySha256"]: x for x in read(pin(screen.PRIOR_BATCH / "cases.json"))["cases"]}
    freq = Counter(w for x in occ.values() for w in screen.b.name_tokens(x))
    prior = {}
    for x in rows(source(pin, rec.OUTPUT, "pairs.jsonl")):
        prior[x["pairKeySha256"]] = directions(x["occurrenceIDs"], [d["nomination"] for d in x["directions"]])
    require(len(prior) == 512024 and hist.keys() <= prior.keys(), "PRIOR_NOMINATIONS")
    print("Frozen reconciliation complete", flush=True)
    current = defaultdict(list)
    counts = Counter()
    for line, n in enumerate(rows(pin(cache.DEST / "candidates.jsonl")), 1):
        ids = rec.validate_nomination(n, occ)
        q, t = n["queryID"], n["targetID"]
        direction = ("H" if occ[q]["origin"] == "historical" else "N") + (
            "H" if occ[t]["origin"] == "historical" else "N"
        )
        counts["directed/" + direction] += 1
        current[ids].append((line, q == ids[1], n["nominatedBy"], n["scores"]))
    require(
        sum(counts.values())
        == sum(c["directedNominations"] for c in read(cache.DEST / "summary.json")["scopes"].values()),
        "DIRECTED_COVERAGE",
    )
    strata = Counter()
    print("Extended nominations indexed", len(current), flush=True)
    with (out / "pairs.jsonl").open("xb") as stream:
        for ids in sorted(current):
            left, right = (occ[x] for x in ids)
            nominations = []
            lines = []
            for line, i, vs, scores in current.pop(ids):
                lines.append(line)
                nominations.append(dict(queryID=ids[i], targetID=ids[not i], nominatedBy=vs, scores=scores))
            require(len({n["queryID"] for n in nominations}) == len(nominations), "DUPLICATE_DIRECTION")
            key = token(ids)
            pair = dict(
                pairKeySha256=key,
                occurrenceIDs=list(ids),
                scope=queue.r.pair_scope(left, right),
                ontologyClass=left["ontologyClass"],
                sourceFamilyPair=" | ".join(sorted(r["sourceFamilies"][0] for r in (left, right))),
                directions=[dict(nomination=n) for n in nominations],
                lines=lines,
                nominationViews=sorted({v for n in nominations for v in n["nominatedBy"]}),
                review=rec.review_status(left, right),
            )
            route, a, alias = reconcile(pair, occ, queued, freq)
            origin = ["HH", "HN", "NN"][sum(x["origin"] != "historical" for x in (left, right))]
            status = disposition(key, route, hist, previous, pair, occ)
            old = prior.pop(key, [])
            new = directions(ids, nominations)
            counts["nominated/" + origin] += 1
            counts["lostDirectedViews"] += len(set(old) - set(new))
            if origin == "HH" and not old:
                counts["newHH"] += 1
            counts[status] += 1
            if route:
                counts[route] += 1
            if key in hist and route and hist[key]["route"] != route:
                counts["routeChanges"] += 1
            strata[(origin, pair["ontologyClass"], pair["scope"], a["pathway"], route or "none", status)] += 1
            record = dict(
                pairKeySha256=key,
                occurrenceIDs=ids,
                representatives=[r["representative"] for r in (left, right)],
                origin=origin,
                ontologyClass=pair["ontologyClass"],
                scope=pair["scope"],
                lines=lines,
                route=route,
                disposition=status,
                prior=hist.get(key),
                historicalViews=old,
                currentViews=new,
                priorStatus=a["priorStatus"],
                reason=a["reasons"]["alias_extended"],
                explicitAlias=alias["nominated"],
            )
            stream.write(emb.old.canonical(record) + b"\n")
    counts["displacedPairs"] = len(prior)
    counts["lostDirectedViews"] += sum(map(len, prior.values()))
    counts["displacedSelected"] = len(prior.keys() & hist.keys())
    require(
        counts["retained_history"] + counts["outside_current_pool"] + counts["displacedSelected"]
        == len(hist),
        "HISTORY_LOSS",
    )
    emit(
        out / "displaced.jsonl",
        (dict(pairKeySha256=k, historicalViews=v, prior=hist.get(k)) for k, v in prior.items()),
    )
    emit(
        out / "strata.jsonl",
        (
            dict(origin=o, ontologyClass=c, scope=s, views=v, route=r, disposition=d, count=n)
            for (o, c, s, v, r, d), n in sorted(strata.items())
        ),
    )
    return dict(
        counts=counts, historicalCoverage=Counter(v["coverage"] for v in hist.values()), providerCalls=0
    )


if __name__ == "__main__":
    cache.cli(DEST, build)
