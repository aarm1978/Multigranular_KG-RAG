"""R4.8 offline reconciliation of complete and partial partition predictions."""
from collections import Counter, defaultdict
from pathlib import Path

from src.evaluation import publications_partition_batch as batch
from src.evaluation import step14_identity_closure as closure
from src.evaluation.build_step13_pre_alignment import read, require

s = batch.source
r, m, w = s.r, s.m, s.w
rows, emit = s.rows, s.emit
DEST = w.BASE / "partition-reconciliation/v1"
RESULTS = {
    "oversized": "89485f8646d6de05457555501acdc773c49567d20f886b5e08df6fd3e4a45107",
    "additional": "3d16bab76b6d6bef33cc4d2ab4364ad96630cbe4e2c4339c054daacc4d69a39a",
}
RELATIONS = "0a35f255b718ef0a0eedcf385a7d126c3e4216304ef48be045b80410cb1108ad"
NWM = "R47-R46-001"
LSTM = "R47-R46-007"


def consume(pin, parent):
    """Verify sealed provider files and native replay before resolving any local alias."""
    items = []
    leads = []
    units = {}
    for lane, digest in RESULTS.items():
        root = batch.DEST / lane / "results"
        hashes = read(pin(root / "manifest.json", digest))
        verified = batch.run(lane, "verify")
        cases = list(rows(parent(lane + "-cases.jsonl")))
        require(verified["providerOutcomes"] == {"completed": len(cases)}, "INCOMPLETE")
        for q in cases:
            uid = q["custom_id"]
            require(uid not in units, "DUPLICATE_UNIT")
            key = "execution/" + uid + ".validation.json"
            report = read(pin(root / key, hashes[key]))
            key = "bindings/" + uid + ".json"
            binding = read(pin(root / key, hashes[key]))
            aliases = binding["aliases"]
            corrected = [closure.corrected(a) if q["second"] else a for a in report["assignments"]]
            require(sorted(o for a in corrected for o in a["occurrenceIDs"]) == q["ids"], "PARTITION_DRIFT")
            units[uid] = dict(case=q, binding=binding, partition=report["status"])
            for a in corrected:
                require([aliases[k] for k in a["occurrenceAliases"]] == a["occurrenceIDs"], "ALIAS_DRIFT")
                items.append(
                    dict(
                        reference=[uid, a["itemIndex"]],
                        partition=report["status"],
                        assignment=a,
                        ids=a["occurrenceIDs"],
                        label=binding["members"][a["occurrenceIDs"][0]]["labels"][0],
                        nativeStatus=report["assignments"][a["itemIndex"]]["status"],
                    )
                )
            for lead in report["relationLeads"]:
                resolved = closure.resolve_lead(lead, corrected, binding)
                require(lead["status"] != "evidence_lead" or not resolved["reasons"], "LOST_LEAD")
                named = {o for side in resolved["sides"] if side for o in side["membership"]}
                outside = [
                    v["evidenceID"]
                    for v in resolved["citations"]
                    if v["binding"] and v["binding"]["occurrenceID"] not in named
                ]
                leads.append(
                    dict(
                        outsideResolvedSides=outside,
                        reference=[uid, lead["index"]],
                        nativeStatus=lead["status"],
                        **resolved,
                    )
                )
    return units, items, leads


def opposition(c, reps):
    """Only opposition contained in a previously materialized object can be inherited."""
    result = []
    for row in s.conflicts(c, reps):
        groups = {c.target[o] for o in row["pair"]}
        old = len(groups) == 1 and c.groups.get(next(iter(groups)), {}).get("disposition") == "materialized"
        row["internalMaterialized"] = old
        row["incoming"] = [
            ref
            for ref in row["refs"]
            if ref[0] in ("incoming", "collective", "typed")
            or (ref[0] == "assessment" and str(ref[1]).startswith("R44-"))
        ]
        row["owners"] = sorted(groups)
        result.append(row)
    return result


def disposition(item):
    """Terminal singleton outcomes never imply identity with their historical neighbors."""
    a = item["assignment"]
    if a["reasons"]:
        return "validation_hold"
    if a["category"] != "strict_identity":
        return a["category"]
    if item["flags"]:
        return "boundary_review"
    if not item["historical"]:
        return "new"
    return "extension" if item["added"] else "unchanged"


def reconcile(c, items, previous):
    """Separate retained scopes, extensions, boundary changes and internalized relations."""
    posting = defaultdict(list)
    for x in items:
        x["members"] = m.projection(x["ids"], c.rep)
        for o in x["members"]:
            posting[o].append(x["reference"])
    for x in items:
        ids, reps = set(x["ids"]), set(x["members"])
        a = x["assignment"]
        old = sorted({c.target[o] for o in reps} & c.groups.keys())
        flags = []
        opposition_rows = opposition(c, reps)
        targets = sorted({t for o in reps for t in c.extensions.get(o, {})} - set(old))
        touched = [z for z in previous if set(z["members"]) & reps]
        prior = set().union(*(set(c.groups[t]["members"]) for t in old))
        impacted = sorted({c.target[o] for o in reps})
        links = s.relation_context(c, impacted)
        internal = [v for v in links if set(v["triple"][::2]) <= set(impacted)]
        if internal:
            flags.append("typed_collapse")
        if any(not v["internalMaterialized"] or v["incoming"] for v in opposition_rows):
            flags.append("new_internal_opposition")
        if len(old) > 1:
            flags.append("multiple_groups")
        if any(c.groups[t]["disposition"] != "materialized" for t in old):
            flags.append("held_group")
        if any(not set(c.originals[t]) <= ids for t in old):
            flags.append("partial_history")
        if any(c.excluded[o] for o in reps):
            flags.append("exclusion")
        if any(len(posting[o]) > 1 for o in reps):
            flags.append("projected_overlap")
        if any(not set(v["members"]) <= reps for v in touched) or len(touched) > 1:
            flags.append("provisional_overlap")
        # A whole partition can separate an intact target from its pair-only witnesses.
        separated = [
            t
            for t in targets
            if any(
                z["reference"][0] == x["reference"][0]
                and z["assignment"]["status"] == batch.replay.VALID
                and z["assignment"]["category"] == "strict_identity"
                and set(c.originals[t]) <= set(z["ids"])
                and set(z["members"]).isdisjoint(reps)
                for z in items
            )
        ]
        if set(targets) - set(separated):
            flags.append("other_target")
        if a["category"] == "strict_identity":
            if len(reps) < 2:
                flags.append("collapsed")
            if a["status"] != batch.replay.VALID:
                flags.append("inadmissible")
            flags.extend(s.p.c.d.route_c(dict(a["modelItem"], occurrenceIDs=sorted(ids)), c.members))
        for t in old:
            if c.groups[t]["authority"] == "researcher_approved_exact":
                require(
                    ids == set(c.originals[t]) and a["category"] == "strict_identity" and not flags,
                    "PROTECTED_CHANGE",
                )
        x.update(
            historical=old,
            added=sorted(reps - prior),
            opposition=opposition_rows,
            targets=targets,
            separatelyPartitioned=separated,
            flags=sorted(set(flags)),
            internalLinks=internal,
            links=links,
            sampledOriginal=sorted(set(old) & c.sample),
            prior=[z["reference"] for z in touched],
            humanVerified=False,
        )
        x["disposition"] = disposition(x)
    return posting


def lineage(c, units, items, out):
    """Track every historical occurrence, including old members receiving no replacement."""
    history = []
    for u, data in units.items():
        for t, ids in data["binding"]["priorTargets"].items():
            require(c.originals[t] == ids, "OLD_SCOPE")
            hits = [x for x in items if x["reference"][0] == u and set(ids) & set(x["ids"])]
            parts = [
                dict(reference=x["reference"], old=sorted(set(x["ids"]) & set(ids)), outcome=x["disposition"])
                for x in hits
            ]
            require(sorted(o for part in parts for o in part["old"]) == sorted(ids), "HISTORY_GAP")
            state = "review"
            if len(hits) == 1 and hits[0]["disposition"] in ("unchanged", "extension"):
                state = hits[0]["disposition"]
            history.append(
                dict(
                    target=t,
                    production=c.groups[t],
                    sampled=t in c.sample,
                    parts=parts,
                    state=state,
                    exactStrict=any(
                        set(x["ids"]) == set(ids) and x["assignment"]["category"] == "strict_identity"
                        for x in hits
                    ),
                    incident=s.relation_context(c, [t]),
                )
            )
    require(len({x["target"] for x in history}) == len(history), "REPEATED_TARGET")
    emit(out / "history.jsonl", history)
    return history


def provisional(previous, items, out):
    """Nest a prior prediction only under an independently supported complete strict superset."""
    superseded = []
    kept = []
    for old in previous:
        hits = [
            x for x in items if old["reference"] in x["prior"] and x["disposition"] in ("extension", "new")
        ]
        if hits:
            (x,) = hits
            require(set(old["members"]) < set(x["members"]), "NOT_SUPERSET")
            superseded.append(dict(previous=old, replacement=x["reference"]))
        else:
            kept.append(old)
    kept.extend(
        dict(kind=x["disposition"], reference=x["reference"], members=x["members"])
        for x in items
        if x["disposition"] in ("extension", "new")
    )
    counts = Counter(o for x in kept for o in x["members"])
    require(max(counts.values()) == 1, "OVERLAP")
    emit(out / "provisional.jsonl", kept)
    emit(out / "supersessions.jsonl", superseded)
    return Counter(x["kind"] for x in kept), len(superseded)


def crosswalk(out, c, parent, items, posting, units):
    """Carry all prior proposals and unresolved alternatives through exact representative incidence."""
    delta = r.authority(c.pin, s.p.c.DEST, m.batch.PARENT)
    proposals = []

    def add(kind, ref, members, state):
        """Keep the actual former proposal and every intersection, including splits."""
        reps = set(members)
        hits = [
            dict(reference=x["reference"], state=x["disposition"], covered=reps <= set(x["members"]))
            for x in items
            if reps.intersection(x["members"])
        ]
        proposals.append(
            dict(kind=kind, reference=ref, members=sorted(reps), disposition=state, intersections=hits)
        )

    for x in rows(delta("scopes.jsonl")):
        add("context", x["id"], x["representatives"], x["status"])
    for x in rows(c.base("projection.jsonl")):
        add("collective", x["groupID"], x["representatives"], x["state"])
    for x in rows(c.base("candidates.jsonl")):
        add("candidate", x["candidate"], x["representatives"], x["disposition"])
    for x in rows(parent("assignments.jsonl")):
        add("bounded", x["reference"], x["representatives"], x["disposition"])
    for x in rows(parent("full-extension-audit.jsonl")):
        add(
            "historical_extension",
            x["scopeID"],
            m.projection(x["completeMembership"], c.rep),
            x["disposition"],
        )
    for u, data in units.items():
        for i, x in enumerate(data["case"]["scopes"]):
            add("question", [u, i], m.projection(x["ids"], c.rep), "proposed")
    emit(out / "alternatives.jsonl", proposals)
    typed = []
    for x in [*rows(delta("typed.jsonl")), *rows(c.base("typed.jsonl"))]:
        claims = [v["original"] for v in x["claims"]] if "claims" in x else [x["triple"]]
        for k in claims:
            hits = [posting.get(c.rep.get(o, o), []) for o in k[::2]]
            typed.append(
                dict(triple=k, prior=x, assignments=hits, collapse=[a for a in hits[0] if a in hits[1]])
            )
    emit(out / "typed-impact.jsonl", typed)
    leads = []
    for x in rows(parent("leads.jsonl")):
        o = x["representative"]
        outcomes = []
        for t in x["targets"]:
            target = t["target"]
            for a in items:
                if o not in a["members"]:
                    continue
                unit = units[a["reference"][0]]["case"]
                outcomes.append(
                    dict(
                        reference=a["reference"],
                        target=target,
                        disposition=a["disposition"],
                        fullQuestion=set(c.originals[target]) <= set(unit["ids"]),
                        sameAssignment=set(c.originals[target]) <= set(a["ids"]),
                    )
                )
        leads.append(
            dict(
                representative=o,
                label=x["label"],
                previous=x["disposition"],
                origin=x["origin"],
                outcomes=outcomes,
            )
        )
    emit(out / "lead-coverage.jsonl", leads)
    return proposals


def evidence(c, o):
    """Point back to source-local documentary quotes without altering the record."""
    e = c.endpoints[o]
    return dict(
        occurrence=o,
        representative=c.rep[o],
        sources=e["sourceArtifacts"],
        labels=e["labels"],
        quotes=e["selectedEvidence"],
    )


def frame(c, parent, units, items, proposals, out):
    """Test the researcher's exact seven-member candidate separately from generic architecture."""
    prior = [x for x in rows(parent("assignments.jsonl")) if x["unit"] in ("R46-004", "R46-008")]
    aliases = units[LSTM]["binding"]["aliases"]
    ids = sorted([o for x in prior for o in x["ids"]] + [aliases["E177"]])
    general = [aliases[k] for k in ("E179", "E181")]
    reps = set(m.projection(ids, c.rep))
    require(len(ids) == len(reps) == 7 and reps.isdisjoint(m.projection(general, c.rep)), "FRAME_SCOPE")
    require(
        any(
            set(general) <= set(x["ids"]) and x["assignment"]["category"] == "strict_identity" for x in items
        ),
        "ARCHITECTURE_DRIFT",
    )
    index = s.p.assessment_index(c.pin, c.prior, c.rep)
    alternatives = {tuple(a["reference"]): a for o in reps for a in index[o]}
    pairrefs = [
        dict(key=k, ids=v["occurrenceIDs"], category=v["category"], internal=set(projected) <= reps)
        for k, v in sorted(c.pairs.items())
        for projected in (tuple(c.rep.get(o, o) for o in v["occurrenceIDs"]),)
        if reps.intersection(projected)
    ]
    packet = dict(
        ids=ids,
        scope="Frame et al. study-specific experimental LSTM comparator",
        status="researcher_review_only",
        generic=general,
        prior=prior,
        history=[x for x in rows(parent("joint.jsonl")) if "R46-004" in x["units"]],
        evidence=[evidence(c, o) for o in ids + general],
        pairs=pairrefs,
        opposition=opposition(c, reps),
        memberships={o: c.target[o] for o in sorted(reps) if c.target[o] in c.groups},
        exclusions={o: sorted(c.excluded[o]) for o in sorted(reps) if c.excluded[o]},
        targets={o: c.extensions.get(o, {}) for o in sorted(reps)},
        links=s.relation_context(c, reps),
        assessments=[alternatives[k] for k in sorted(alternatives)],
        alternatives=[x for x in proposals if reps.intersection(x["members"])],
        exactStrict=[
            a["reference"]
            for a in alternatives.values()
            if a["category"] == "strict_identity" and set(a["ids"]) == set(ids)
        ],
        current=[x["reference"] for x in items if set(ids + general).intersection(x["ids"])],
    )
    w.live.save(out / "frame.json", packet)
    return packet


def residual(c, parent, items, out):
    """Check deferred scopes against the complete replacement, including added evidence."""
    pending = []
    for x in rows(parent("extension-audit.jsonl")):
        if x["holds"] != ["oversized_dependency"]:
            continue
        (t,) = x["prior"]
        hits = [a for a in items if t in a["historical"]]
        ids = set(x["ids"]).union(*(a["ids"] for a in hits))
        seen = [k for k, v in c.prior[0].items() if ids <= v]
        present = [x["reference"] for x in items if ids <= set(x["ids"])]
        require(all(o in c.endpoints and c.endpoints[o]["selectedEvidence"] for o in ids), "MISSING_EVIDENCE")
        status = "boundary_first"
        if len(hits) == 1 and hits[0]["disposition"] in ("unchanged", "extension"):
            status = "prior_reading" if seen or present else "whole_scope"
        pending.append(
            dict(
                unit=x["unitID"],
                target=t,
                label=c.endpoints[c.originals[t][0]]["labels"][0],
                previous=x["ids"],
                affected=[a["reference"] for a in hits],
                scope=sorted(ids) if status == "whole_scope" else [],
                seen=seen,
                current=present,
                status=status,
            )
        )
    emit(out / "remaining.jsonl", pending)
    return pending


def historical_review(c, items, out):
    """Join frozen quality cases and original relation exceptions by exact IDs only."""
    prod = r.history.PROD
    quality = r.authority(c.pin, prod, r.history.FROZEN[prod / "manifest.json"])
    rel = r.authority(c.pin, w.BASE / "relation-closure/v1", RELATIONS)
    final = r.authority(c.pin, r.discovery.FINAL, r.discovery.PINS[r.discovery.FINAL])
    judgments = []
    for stage, path in [("closure", rel), ("final", final)]:
        for j in rows(path("judgments.jsonl")):
            key = j["candidateKey"]
            if len(key) == 4 and j["disposition"] == "material_exception":
                hits = [x["reference"] for x in items if set(key[-2:]) <= set(x["ids"])]
                if hits:
                    judgments.append(dict(stage=stage, assignments=hits, original=j))
    emit(out / "material-exceptions.jsonl", judgments)
    affected = []
    for v in rows(quality("quality-decisions.jsonl")):
        hits = [
            x["reference"]
            for x in items
            if set(v["affected"]).intersection([*x["historical"], *x["members"]])
        ]
        if hits:
            mapped = {
                k: [x["reference"] for x in items if e["occurrence"] in x["ids"]]
                for k, e in v["citations"].items()
            }
            affected.append(dict(original=v, intersections=hits, citationAssignments=mapped))
    emit(out / "quality.jsonl", affected)
    return judgments


QUESTIONS = {
    (
        NWM,
        31,
    ): "Does the 495-basin training exercise identify a study instance? Missing qualification citation.",
    (
        "R47-R46-003",
        1,
    ): "Software and operational deployment are coordinated in the same sentence. Check the contrast across two separately owned citations.",
    (
        LSTM,
        40,
    ): "Does the named groundwater model warrant separate scope from the paired family? Missing qualification citation.",
    (
        LSTM,
        43,
    ): "Check the standard experimental comparator against the Frame packet. Missing qualification citation.",
    (
        "R47-X-2dfdf5a2b1e27069",
        0,
    ): "Is Conventional versus Conceptual a naming error or a different CFE model?",
    (
        "R47-X-f5641ca655fede2b",
        0,
    ): "Does conflicting stage–discharge wording describe one AutoRoute model differently?",
    (
        "R47-X-85cf817fc4d5c613",
        0,
    ): "Does calling random forest a neural network change the intended algorithm family?",
}


def review(out, c, units, items, leads, frame_packet, history, judgments):
    """Write compact private decision prompts with source excerpts and unabridged evidence pointers."""
    packets = []
    with (out / "review.md").open("w") as f:
        print(
            "# R4.8 researcher inventory\n\nIndices are zero-based. Excerpts are abbreviated. Full quotes and authored roles remain in the ledgers. All decisions are open.",
            file=f,
        )
        for x in items:
            ref = tuple(x["reference"])
            if x["disposition"] != "validation_hold":
                continue
            unit = units[ref[0]]
            a = x["assignment"]
            model = a["modelItem"]
            ids = model["contradictoryEvidenceIDs"] or model["supportingEvidenceIDs"]
            if ref in QUESTIONS and a["category"] == "strict_identity":
                ids = ids + [v for v in model["supportingEvidenceIDs"] if v not in ids][:2]
            quotes = []
            print("\n##", *ref, "\n", QUESTIONS.get(ref, "Check identity evidence."), *a["reasons"], file=f)
            for k in ids:
                binding = unit["binding"]["evidence"][k]
                o = binding["occurrenceID"]
                e = evidence(c, o)
                q = e["quotes"][binding["selectedEvidenceIndex"]]
                require(q["fullQuoteSha256"] == binding["fullQuoteSha256"], "QUOTE_DRIFT")
                quotes.append(dict(alias=k, binding=binding, source=e))
                print("\n-", k, e["sources"][0], q["literalExcerpt"][:450], file=f)
            print("\nAuthored uncertainty.", model["uncertainty"], file=f)
            packets.append(dict(question=QUESTIONS.get(ref), reference=ref, assignment=a, quotes=quotes))
        print(
            "\n## Historical boundaries\n\nReview before any split or merge. See history.jsonl for exact former members, sampled status and incident links.",
            file=f,
        )
        for h in history:
            if h["state"] == "review":
                print(
                    "\n-",
                    h["target"][-12:],
                    h["production"]["disposition"],
                    len(h["production"]["members"]),
                    "representatives.",
                    ", ".join(
                        f"{k['reference'][0]} #{k['reference'][1]} ({len(k['old'])})" for k in h["parts"]
                    ),
                    file=f,
                )
                o = h["parts"][0]["old"][0]
                e = evidence(c, o)
                print("  ", e["labels"][0], e["sources"][0], e["quotes"][0]["literalExcerpt"][:155], file=f)
        print("\n## Opposition and changes of granularity", file=f)
        for j in judgments:
            print(
                "\n-",
                j["original"]["unit"],
                j["original"]["case"],
                j["original"]["original"]["explanation"],
                file=f,
            )
        for x in items:
            if x["disposition"] != "boundary_review":
                continue
            v = x["assignment"]["modelItem"]
            print("\n-", *x["reference"], v["granularity"], ", ".join(x["flags"]), file=f)
        print(
            "\nQ001/T15 remains held. E125 abstains on multiple releases. The five historical v1.2 conflicts concern E158. Review the general mention alongside the explicit geometry scenario. GeoServer approach and dataset were separated in R44-W00155. Its multi-member flag remains.",
            file=f,
        )
        for uid, aliases in [
            (NWM, ["E125", "E158", "E270", "E179", "E306"]),
            ("R47-R46-005", ["E2", "E6", "E31", "E33"]),
        ]:
            for alias in aliases:
                e = evidence(c, units[uid]["binding"]["aliases"][alias])
                print(
                    "\n-",
                    uid,
                    alias,
                    e["sources"][0],
                    *[v["literalExcerpt"][:275] for v in e["quotes"]],
                    file=f,
                )
        print(
            "\n## Frame et al.\n\nTest seven occurrences as one experimental comparator. Check the training condition in R45-P00045. The last two rows refer to architecture only.",
            file=f,
        )
        for e in frame_packet["evidence"]:
            print(
                "\n-",
                "study" if e["occurrence"] in frame_packet["ids"] else "architecture",
                e["occurrence"],
                e["sources"][0],
                e["quotes"][0]["literalExcerpt"][:240],
                file=f,
            )
        print("\n## Prior open boundaries", file=f)
        print(
            "Keep the HEC-RAS split and two HydroShare Python Client abstentions in the R4.7 review packet. Keep SAC-SMA competition, the notebook opposition, protected cases and unexamined competing targets open. See lead-coverage.jsonl and the R4.7 leads ledger for exact targets.",
            file=f,
        )
        print("\n## Optional leads held", file=f)
        for x in leads:
            if x["reasons"]:
                model = x["original"]["modelItem"]
                print(
                    "\n-",
                    *x["reference"],
                    model["subject"],
                    "→",
                    model["object"],
                    *x["reasons"],
                    *model["evidenceIDs"],
                    file=f,
                )
    emit(out / "validation-review.jsonl", packets)


def build(out, pin):
    """Audit both completed lanes without changing any prior identity or evaluation object."""
    for module in (
        __file__,
        batch.__file__,
        s.__file__,
        closure.__file__,
        s.p.final.__file__,
        s.p.component.__file__,
    ):
        pin(Path(module).relative_to(Path.cwd()))
    parent = r.authority(pin, s.DEST, batch.PARENT)
    units, items, leads = consume(pin, parent)
    c = s.context(pin)
    previous = list(rows(parent("provisional.jsonl")))
    posting = reconcile(c, items, previous)
    history = lineage(c, units, items, out)
    proposals = crosswalk(out, c, parent, items, posting, units)
    packet = frame(c, parent, units, items, proposals, out)
    pending = residual(c, parent, items, out)
    judgments = historical_review(c, items, out)
    review(out, c, units, items, leads, packet, history, judgments)
    inventory, superseded = provisional(previous, items, out)
    emit(out / "assignments.jsonl", items)
    emit(out / "optional-leads.jsonl", leads)
    return dict(
        partitions=Counter(v["partition"] for v in units.values()),
        assignments=Counter(x["disposition"] for x in items),
        occurrences=sum(len(x["ids"]) for x in items),
        oppositionScopes=Counter(
            "inherited" if v["internalMaterialized"] else "cross_boundary"
            for x in items
            for v in x["opposition"]
        ),
        historical=Counter(h["state"] for h in history),
        proposed=inventory,
        superseded=superseded,
        optional=Counter((x["nativeStatus"] + " to " + x["status"]) for x in leads),
        remaining=Counter(x["status"] for x in pending),
        adoptions=0,
    )


if __name__ == "__main__":
    r.review.cache.cli(DEST, build)
