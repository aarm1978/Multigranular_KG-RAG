"""R4.10 final recovery identities. No graph writes or relation adjudication."""
from collections import Counter
from pathlib import Path

from src.evaluation import publications_remaining_batch as batch
from src.evaluation.build_step13_pre_alignment import read, require

d = batch.source
r, w, m = d.r, d.w, d.m
DEST = w.BASE / "identity-final-extension/v1"
RESULTS = "09c7bea9e868c110d4edc7ca4dd1492b308bc135dec7f97d7b2f1fd78354164c"
FRAME = "Frame comparator"


def verified_item(case, report, binding):
    """Require one native strict assignment with direct evidence for every occurrence."""
    require(report["status"] == "complete_prediction" and len(report["assignments"]) == 1, "PARTITION")
    a = report["assignments"][0]
    require(
        a["category"] == "strict_identity"
        and a["status"] == batch.replay.VALID
        and not a["reasons"]
        and not report["mechanicallyUnresolved"],
        "STRICT",
    )
    ids = a["occurrenceIDs"]
    require(
        sorted(ids) == case["ids"]
        and len(ids) == len(set(ids))
        and ids == [binding["aliases"][v] for v in a["occurrenceAliases"]],
        "MEMBERSHIP",
    )
    support = {
        v["binding"]["occurrenceID"]
        for v in a["citations"]
        if v["location"] == "member" and v["field"] == "supportingEvidenceIDs" and v["binding"]
    }
    require(support == set(ids), "SUPPORT")
    return dict(
        reference=[case["custom_id"], a["itemIndex"]], partition=report["status"], assignment=a, ids=ids
    )


def automatic(pin, parent, c, inventory):
    """Verify authentic receipts and replay the R4.8 opposition and membership gates."""
    root = batch.DEST / "results"
    hashes = read(pin(root / "manifest.json", RESULTS))
    result = batch.run("verify")

    def receipt(key):
        """Bind every consumed validation or source binding to its sealed result."""
        return pin(root / key, hashes[key])

    units = d.s.indexed(receipt("unit-summaries.jsonl"), "unitID")
    cases = d.s.indexed(parent("cases.jsonl"), "custom_id")
    require(
        units.keys() == cases.keys() == {"R491-" + k for k in d.SOFTWARE}
        and result["providerOutcomes"] == {"completed": len(cases)},
        "BATCH_COVERAGE",
    )
    items = []
    for uid, q in cases.items():
        item = verified_item(
            q, read(receipt(f"execution/{uid}.validation.json")), read(receipt(f"bindings/{uid}.json"))
        )
        item["receipt"] = units[uid]
        item["responsePath"] = str(receipt(f"execution/{uid}.response.json"))
        item["authority"] = "automatic_prediction"
        items.append(item)
    d.prior.reconcile(c, items, inventory)
    earlier = r.authority(pin, d.prior.DEST, d.PARENT)
    previous = {tuple(v["reference"]): v for v in d.rows(earlier("assignments.jsonl"))}
    for x in items:
        q = cases[x["reference"][0]]
        require(
            x["disposition"] == "extension"
            and x["historical"] == q["prior"]
            and list(x["members"]) == q["representatives"]
            and len(x["prior"]) == 1,
            "EXTENSION_GATE",
        )
        require(
            all(v["internalMaterialized"] and not v["incoming"] for v in x["opposition"])
            and r.token([dict(pair=v["pair"], refs=v["refs"]) for v in x["opposition"]])
            == r.token(q["opposition"]),
            "OPPOSITION_DRIFT",
        )
        old = previous[tuple(x["prior"][0])]
        require(
            set(old["ids"]) < set(x["ids"]) and r.token(x["opposition"]) == r.token(old["opposition"]),
            "PREDECESSOR_DRIFT",
        )
        x["inheritedPairEvidence"] = [
            c.pairs[k] for v in x["opposition"] for kind, k in v["refs"] if kind == "pair"
        ]
    return items


def frame(c, parent, inventory):
    """Apply the exact production approval while retaining the prior training-regime objections."""
    packet = read(parent("frame-proposal.json"))
    proposal = packet["combined"]
    (old,) = [x for x in inventory if x["reference"] == FRAME]
    require(
        old["authority"] == "researcher_production"
        and old["kind"] == "new"
        and set(old["members"]).isdisjoint(packet["extra"])
        and set(old["members"]) | set(packet["extra"]) == set(proposal["members"]),
        "FRAME_SCOPE",
    )
    check = d.audit(c, proposal["ids"], inventory)
    require(
        check["members"] == proposal["members"]
        and len(check["members"]) == len(check["ids"])
        and not any(check[k] for k in ("protected", "historical", "excluded", "incident"))
        and check["provisional"] == [old]
        and r.token(check["opposition"]) == r.token(proposal["opposition"]),
        "FRAME_BOUNDARY",
    )
    require(
        sorted(packet["completeEvidence"]) == check["ids"]
        and all(
            c.endpoints[o]["sourceArtifacts"] in ([d.P87], [d.P87 + "-corrigendum"]) for o in check["ids"]
        ),
        "FRAME_EVIDENCE",
    )
    return dict(
        name=FRAME,
        decision="approve_exact",
        authority="researcher_production",
        scope="Frame et al. study-specific unconstrained LSTM experimental comparator",
        exclusions="Keep architecture, MC-LSTM, training regimes, fitted instances, results and correction provenance separate.",
        source=str(parent("frame-proposal.json")),
        sourceSha256=r.review.cache.old.file_hash(parent("frame-proposal.json")),
        audit=check,
        evidence=packet["completeEvidence"],
        humanEvaluationTransferred=False,
    )


def replace(inventory, items, decision):
    """Only strict supersets of the three authorized predecessors may replace them."""
    result = list(inventory)
    changes = []
    updates = [(x["prior"][0], x["reference"], x["members"], "automatic_prediction") for x in items]
    updates.append((FRAME, FRAME, decision["audit"]["members"], "researcher_production"))
    for old_ref, ref, members, authority in updates:
        hits = [i for i, v in enumerate(inventory) if set(v["members"]).intersection(members)]
        require(len(hits) == 1, "COMPETING_MEMBERSHIP")
        i = hits[0]
        old = inventory[i]
        require(
            result[i] is old
            and old["reference"] == old_ref
            and old["authority"] == authority
            and not old["humanEvaluationTransferred"]
            and set(old["members"]) < set(members),
            "SUPERSESSION",
        )
        result[i] = dict(old, reference=ref, members=sorted(members))
        changes.append(
            dict(previous=old, replacement=result[i], added=sorted(set(members) - set(old["members"])))
        )
    return result, changes


def build(out, pin):
    """Publish the disjoint membership overlay and exact replacement lineage."""
    for module in (__file__, batch.__file__, d.__file__, d.s.__file__, d.prior.__file__, d.s.p.c.d.__file__):
        pin(Path(module).relative_to(Path.cwd()))
    parent = r.authority(pin, d.DEST, batch.PARENT)
    inventory = list(d.rows(parent("inventory.jsonl")))
    c = d.s.context(pin)
    items = automatic(pin, parent, c, inventory)
    decision = frame(c, parent, inventory)
    final, changes = replace(inventory, items, decision)
    active = [
        {k: x[k] for k in ("reference", "members", "kind")}
        for x in final
        if x["authority"] == "automatic_prediction"
    ]
    approvals = [
        decision if x.get("name") == FRAME else x
        for x in d.rows(parent("researcher.jsonl"))
        if x["decision"].startswith("approve_")
    ]
    simulated, impact = d.simulate(c, active, approvals)
    require(simulated == final, "INVENTORY_DRIFT")
    mapping = []
    for x in final:
        key = r.token({k: x[k] for k in ("reference", "members", "kind")})
        mapping.extend(
            dict(representative=o, scope=key, reference=x["reference"], authority=x["authority"])
            for o in x["members"]
        )
    counts = Counter(x["representative"] for x in mapping)
    require(all(n == 1 for n in counts.values()), "OVERLAP")
    d.emit(out / "inventory.jsonl", final)
    d.emit(out / "representatives.jsonl", sorted(mapping, key=lambda x: x["representative"]))
    d.emit(out / "supersessions.jsonl", changes)
    d.emit(out / "predictions.jsonl", items)
    w.live.save(out / "frame-decision.json", decision)
    d.emit(out / "typed-incidence.jsonl", impact)
    # Inherit the frozen decision ledgers by reference, including all unresolved cases.
    files = [
        "boundaries.jsonl",
        "local.jsonl",
        "researcher.jsonl",
        "competing.jsonl",
        "held-complete.jsonl",
        "held-alternatives.jsonl",
        "optional-leads.jsonl",
        "prior-typed.jsonl",
    ]
    w.live.save(
        out / "inherited.json",
        dict(
            parent=batch.PARENT,
            files=[str(parent(k)) for k in files],
            supersessions="supersessions.jsonl",
            frameDecision="frame-decision.json",
        ),
    )
    return dict(
        inventory=len(final),
        kinds=Counter(x["kind"] for x in final),
        authorities=Counter(x["authority"] for x in final),
        representatives=len(counts),
        overlaps=sum(n > 1 for n in counts.values()),
        supersessions=len(changes),
        unchanged=len(final) - len(changes),
        relationshipsChecked=len(c.links),
        incident=len(impact),
        selfRelations=sum(v["simulated"][0] == v["simulated"][2] for v in impact),
    )


if __name__ == "__main__":
    r.review.cache.cli(DEST, build)
