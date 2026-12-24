"""R4.12 offline final directed relations and frozen-to-recovery lineage."""
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import yaml

from src.evaluation import publications_relation_batch as batch
from src.evaluation import step14_final_alignment as final
from src.evaluation.build_step13_pre_alignment import read, require

f = batch.source
r, w, rows, emit = f.r, f.w, f.rows, f.emit
DEST = w.BASE / "relation-final-extension/v1"
RESULTS = "f3b806ef59122d422e25757ac51076e270921abca97aaa9f7f20f23aaacca2d6"
GAP = ("R411-0005", "P2")
HOLD = ("R411-0018", "P1")


def replay(pin, source):
    """Verify raw Batch association and receipts before final case-local alias replay."""
    root = batch.DEST / "results"
    hashes = read(pin(root / "manifest.json", RESULTS))
    report = batch.run("verify")
    require(report["provider"]["status"] == "completed" and not report["unresolvedCases"], "INCOMPLETE")
    for name, digest in hashes.items():
        pin(root / name, digest)
    cases = list(rows(source("cases.jsonl")))
    pending = {(x["unit"], x["case"]): x for x in cases}
    require(len(pending) == len(cases), "DUPLICATE_CASE")
    bindings = read(source("bindings.json"))
    judgments = []
    for request in rows(source("requests.jsonl")):
        uid = request["custom_id"]
        raw_path = root / "execution" / (uid + ".response.json")
        path = root / "bindings" / (uid + ".json")
        raw, binding = read(raw_path), read(path)
        require(binding == bindings.pop(uid) and raw["status"] == "completed", "BINDING")
        value = w.transport.decode(w.live.provider.extract_model_output(raw))
        receipt = read(root / "execution" / (uid + ".validation.json"))
        require(
            Counter(x["case"] for x in value["items"]) == Counter(binding["cases"].keys()), "CASE_ACCOUNTING"
        )
        for x, old in zip(final.replay(value, binding), receipt["items"], strict=True):
            key = uid, x["case"]
            require(
                pending.pop(key)["key"] == x["candidateKey"] and x["original"] == old["originalModelItem"],
                "CASE_DRIFT",
            )
            require(
                not x["reasons"]
                and not old["reasons"]
                and all(e["caseBound"] and e["binding"] for e in x["evidence"]),
                "INVALID_JUDGMENT",
            )
            judgments.append(
                dict(
                    x,
                    unit=uid,
                    rawResponse=str(raw_path),
                    sourceBinding=str(path),
                    priorReasons=old["reasons"],
                    disposition=x["original"]["outcome"],
                )
            )
    require(
        not pending
        and not bindings
        and Counter(x["disposition"] for x in judgments) == report["itemOutcomes"],
        "COVERAGE",
    )
    return judgments


def population(pin, source):
    """Reconstruct ownership independently and check every R4.11 scope binding."""
    members, proj = r.population(pin)
    rep = {o: x["representative"] for o, x in proj.items()}
    groups, target, _, excluded, links, originals = f.m.historical(pin, rep)
    parent = r.authority(pin, f.identity.DEST, f.PARENT)
    context = SimpleNamespace(pin=pin, groups=groups, target=target, rep=rep, originals=originals)
    owner, sizes = f.ownership(context, parent)
    cross = r.indexed(source("crosswalk.jsonl"), "occurrence")
    require(
        cross.keys() == rep.keys()
        and all(
            (x["representative"], x["historical"], x["final"]) == (rep[o], target[o], owner[o])
            for o, x in cross.items()
        ),
        "CROSSWALK",
    )
    classes = {}
    for o, x in members.items():
        cls = x["ontologyClass"]
        require(classes.setdefault(owner[o], cls) == cls, "MIXED_CLASSES")
    inputs = read(f.DEST / "manifest.json")["inputHashes"]
    spec = yaml.safe_load(pin(w.SPEC, inputs[str(w.SPEC)]).read_text())
    return SimpleNamespace(
        owner=owner,
        rep=rep,
        members=members,
        classes=classes,
        sizes=sizes,
        links=links,
        held={g for g, x in groups.items() if x["disposition"] != "materialized"},
        excluded=excluded,
        signatures={s["id"]: s for s in spec["relations"]},
        hierarchy=w.ancestors(spec),
    )


def prediction(x, c):
    """Use only the cited witnesses from each side and preserve predicate direction."""
    triple, reason = final.prior.base.triple(x, c.owner, c.classes, c.signatures, c.hierarchy)
    require(triple and not reason and sorted(triple[::2]) == x["candidateKey"], "PROJECTION")
    cited = {e["binding"]["occurrenceID"] for e in x["evidence"]}
    sides = [sorted(cited.intersection(side)) for side in x["originalSides"]]
    if x["original"]["direction"] == "reverse":
        sides.reverse()
    require(f.project(sides, c.owner) == triple[::2], "DIRECTION")
    support = {
        k: x[k] for k in ("unit", "case", "index", "rawResponse", "sourceBinding", "candidateKey", "evidence")
    }
    support.update(
        signature=x["original"]["signature"],
        direction=x["original"]["direction"],
        citedEndpoints=sides,
        projectedCitedOccurrences=[sorted({c.rep[o] for o in side}) for side in sides],
    )
    return triple, support


def frame(key, support, c, line):
    """Check every original or updated directed support before admitting a production row."""
    a, p, b = key
    require(a != b and not c.held.intersection((a, b)) and support, "SELF_OR_HELD")
    ids = set()
    for s in support:
        sides = s["citedEndpoints"]
        require(f.project(sides, c.owner) == (a, b), "ENDPOINT_DRIFT")
        sig = c.signatures[s["signature"]]
        require(
            sig["name"] == p
            and w.fits(c.classes[a], sig["domain"], c.hierarchy)
            and w.fits(c.classes[b], sig["range"], c.hierarchy),
            "SIGNATURE",
        )
        cited = {e["binding"]["occurrenceID"] for e in s["evidence"]}
        for side in sides:
            require(set(side) <= cited and not any(c.excluded.get(c.rep[o]) for o in side), "WITNESS")
            ids.update(c.rep[o] for o in side)
    return dict(
        subject=a,
        predicate=p,
        object=b,
        authority="automatic_prediction",
        humanVerified=False,
        historicalLine=line,
        endpointClasses=[c.classes[a], c.classes[b]],
        endpointSizes=[c.sizes.get(k, 1) for k in (a, b)],
        evidenceScope=final.prep.closure.rec.d.ab.group_scope([c.members[o] for o in sorted(ids)]),
        citedOccurrences=len(ids),
        support=support,
    )


def decide(ref, outcome, line, triple, e158):
    """Bind both researcher decisions to exact cases and guard against scope drift."""
    if ref == GAP or line == 118:
        require(ref == GAP and line == 118 and outcome == "gap" and triple is None, "HYDROSHARE_GAP")
        return "excluded_gap"
    if ref == HOLD:
        require(line is None and outcome == "relation" and triple[:2] == (e158, "isVersionOf"), "E158_SCOPE")
        return "held_E158"
    if line is not None:
        require(outcome == "relation", "HISTORICAL_CONFLICT")
        return "reconfirmed"
    if outcome == "relation":
        require(e158 not in triple[::2], "E158_CONFLICT")
        return "new"
    require(outcome in ("abstain", "gap"), "OUTCOME")
    return outcome


def build(out, pin):
    """Close all changed and unchanged records without modifying a source authority."""
    for module in (__file__, batch.__file__, f.__file__, final.__file__, final.prior.base.__file__):
        pin(Path(module).relative_to(Path.cwd()))
    source = r.authority(pin, f.DEST, batch.PARENT)
    judgments = replay(pin, source)
    c = population(pin, source)
    review = r.authority(pin, f.d.DEST, f.identity.batch.PARENT)
    (hold,) = [
        x
        for x in rows(review("researcher.jsonl"))
        if x["decision"] == "retain_hold" and x["aliases"] == ["E158"]
    ]
    (e158,) = hold["affected"]
    require(c.owner[e158] == e158, "E158_OWNER")
    history = r.indexed(source("historical.jsonl"), "line")
    require(len(history) == len(c.links), "HISTORY")
    path = r.history.ALIGN / "typed-relation-frame.jsonl"
    original = list(rows(pin(path, read(f.DEST / "manifest.json")["inputHashes"][str(path)])))
    changed = {}
    output = {}
    forbidden = set()
    for line, x in history.items():
        key = tuple(x["projected"])
        require(
            c.links[tuple(x["original"])] == {k: x[k] for k in ("line", "status", "sampled")}, "HISTORY_DRIFT"
        )
        for s in x["support"]:
            require(f.project(s["occurrenceEndpoints"], c.owner) == key[::2], "HISTORICAL_ENDPOINT")
        x["final"] = None
        x["decision"] = x["status"]
        if x["changed"]:
            pair = tuple(sorted(key[::2]))
            require(pair not in changed and x["status"] == "materialized", "RECHECK")
            changed[pair] = line
        elif x["status"] == "materialized":
            require(key not in output, "DUPLICATE")
            output[key] = frame(key, [s["support"][0]["sourceJudgment"] for s in x["support"]], c, line)
            require(output[key] == dict(original[line - 1], historicalLine=line), "UNCHANGED_FRAME_DRIFT")
            x.update(final=key, decision="unchanged")
        else:
            forbidden.add(key)
    for x in judgments:
        ref = x["unit"], x["case"]
        line = changed.pop(tuple(x["candidateKey"]), None)
        outcome = x["disposition"]
        key, support = prediction(x, c) if outcome == "relation" else (None, None)
        decision = decide(ref, outcome, line, key, e158)
        x.update(
            prediction=key,
            historicalLine=line,
            productionDecision=decision,
            decisionAuthority="researcher_production" if ref in (GAP, HOLD) else "automatic_prediction",
        )
        if line is not None:
            old = history[line]
            require(key == tuple(old["projected"]) if key else decision == "excluded_gap", "RECONFIRMATION")
            old.update(final=key, decision=decision, reading=ref)
        if key:
            require(key not in output and key not in forbidden, "DUPLICATE_OR_RESTRICTED")
            if decision == "held_E158":
                x.update(holdReference=hold["reference"], basis=hold["basis"])
                forbidden.add(key)
            else:
                output[key] = frame(key, [support], c, line)
    require(not changed and not forbidden.intersection(output), "OPEN_RECHECK")
    require({GAP, HOLD} <= {(x["unit"], x["case"]) for x in judgments}, "DECISION_COVERAGE")
    require(
        {k for k, x in history.items() if x["final"] and e158 in x["final"][::2]} == {8, 221}, "E158_HISTORY"
    )
    require(
        all(history[i]["decision"] == "unchanged" for i in (8, 44, 51, 94, 95, 96, 167, 221))
        and history[103]["decision"] == "removed",
        "PRIOR_DECISION",
    )
    proposed = [x["final"] for x in history.values() if x["final"]]
    proposed.extend(x["prediction"] for x in judgments if x["productionDecision"] == "new")
    require(Counter(proposed) == Counter(output.keys()), "LINEAGE_DRIFT")
    emit(out / "historical-lineage.jsonl", [history[k] for k in sorted(history)])
    emit(out / "judgments.jsonl", judgments)
    emit(out / "relations.jsonl", [output[k] for k in sorted(output)])
    return dict(
        materializable=len(output),
        predicates=Counter(k[1] for k in output),
        historical=Counter(x["decision"] for x in history.values()),
        cases=Counter(x["productionDecision"] for x in judgments),
        sampledChanged=sum(x["changed"] and x["sampled"] for x in history.values()),
        selfRelations=sum(a == b for a, _, b in output),
        duplicateProjections=len(proposed) - len(set(proposed)),
        identityManifest=f.PARENT,
        preparationManifest=batch.PARENT,
        resultsManifest=RESULTS,
    )


if __name__ == "__main__":
    r.review.cache.cli(DEST, build)
