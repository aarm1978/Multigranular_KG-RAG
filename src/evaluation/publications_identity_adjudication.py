"""Researcher-directed identity decisions and documentary checks after R4.8."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from src.evaluation import publications_partition_reconciliation as prior
from src.evaluation.build_step13_pre_alignment import read, require

r, s, w, m = prior.r, prior.s, prior.w, prior.m
rows, emit = prior.rows, prior.emit
DEST = w.BASE / "identity-directions/v1"
PARENT = "df861c808262f0071d2d3e6c057edd068bc3aa6a8d2c02570d77962dbc0aade0"
R47 = prior.batch.PARENT
P85 = "https://doi.org/10.1002/hyp.14847"
P87 = "https://doi.org/10.5194/hess-26-3377-2022"
SOFTWARE = ("X-a2660c96b290e0eb", "X-f201a53864d5eedb")


def audit(c, ids, provisional):
    """Compare an exact question against production, evidence and approved boundaries."""
    ids = set(ids)
    reps = set(m.projection(ids, c.rep))
    groups = sorted({c.target[o] for o in reps} & c.groups.keys())
    targets = sorted({t for o in reps for t in c.extensions.get(o, {})})
    pairs = []
    for key, x in c.pairs.items():
        if set(x["occurrenceIDs"]) <= ids:
            pairs.append(
                dict(key=key, ids=x["occurrenceIDs"], category=x["category"], assessment=x["assessment"])
            )
    return dict(
        ids=sorted(ids),
        members=sorted(reps),
        historical=groups,
        targets=targets,
        protected=[
            t
            for t in sorted(set(groups + targets))
            if c.groups[t]["authority"] == "researcher_approved_exact"
        ],
        excluded={o: sorted(c.excluded[o]) for o in sorted(reps) if c.excluded[o]},
        sampled=sorted(set(groups) & c.sample),
        opposition=prior.opposition(c, reps),
        comparisons=sorted(pairs, key=lambda x: x["key"]),
        incident=s.relation_context(c, reps | set(groups)),
        targetLinks=s.relation_context(c, targets),
        provisional=[x for x in provisional if set(x["members"]) & reps],
    )


def adopt_exact(frame, inventory):
    """Supersede only the explicit R46-004 subset of the authorized seven members."""
    require(
        len(frame["ids"]) == len(frame["members"]) == 7
        and not frame["historical"]
        and not frame["excluded"]
        and not frame["incident"]
        and not frame["protected"],
        "FRAME_BOUNDARY",
    )
    hits = [x for x in inventory if set(x["members"]) & set(frame["members"])]
    require(
        len(hits) == 1
        and hits[0]["reference"] == ["R461-R46-004", 0]
        and set(hits[0]["members"]) < set(frame["members"]),
        "UNEXPECTED_OVERLAP",
    )
    return [x for x in inventory if x not in hits]


def documentary(c, source, items, inventory):
    """Bind the explicit paper findings to the exact prior assignments, never to labels alone."""
    records = []
    for key, aliases, state, basis in [
        (4, ["E158"], "retain_hold", "Paper 38. General NWM and release-specific evidence coexist."),
        (
            5,
            ["E270"],
            "reject_extension",
            "Paper 38 Figures 5–7. S2 channel-geometry simulation baseline is distinct from retrospective hydrograph forcing.",
        ),
        (
            26,
            ["E179", "E306"],
            "reject_merger",
            "Paper 185 §§2.8.5, 3.5 and Table 6 distinguish v2.1 and v3.0.",
        ),
    ]:
        x = items[prior.NWM, key]
        members = dict(zip(x["assignment"]["occurrenceAliases"], x["ids"]))
        ids = [members[a] for a in aliases]
        require(set(ids) == set(x["added"]) and x["disposition"] == "boundary_review", "NWM_SCOPE")
        if key == 26:
            (link,) = x["internalLinks"]
            require(
                link["line"] == 51
                and link["status"] == "materialized"
                and link["triple"] == [ids[0], "isVersionOf", ids[1]],
                "VERSION_DRIFT",
            )
        records.append(
            dict(
                decision=state,
                basis=basis,
                aliases=aliases,
                reference=x["reference"],
                affected=ids,
                audit=audit(c, x["ids"], inventory),
            )
        )
    y = items[prior.LSTM, 31]
    (target,) = y["historical"]
    require(
        len(y["ids"]) == 9
        and set(y["ids"]) == set(c.originals[target])
        and y["disposition"] == "unchanged"
        and all(c.endpoints[o]["sourceArtifacts"] == [P85] for o in y["ids"]),
        "PAPER85",
    )
    records.append(
        dict(
            decision="preserve_exact",
            basis="Paper 85 study comparator",
            reference=y["reference"],
            audit=audit(c, y["ids"], inventory),
        )
    )
    f = read(source("frame.json"))
    frame = audit(c, f["ids"], inventory)
    require(
        len({(c.members[o]["ontologyClass"], c.members[o]["inventoryId"]) for o in frame["ids"]}) == 1
        and {tuple(ref) for entry in frame["opposition"] for ref in entry["refs"]}
        == {("collective", "R45-P00045", "assessments", 9)},
        "FRAME_DRIFT",
    )
    retained = adopt_exact(frame, inventory)
    require(set(frame["members"]).isdisjoint(m.projection(f["generic"], c.rep)), "GENERAL_ARCHITECTURE")
    records.append(
        dict(
            decision="approve_exact",
            basis=f["scope"],
            audit=frame,
            excludedArchitecture=f["generic"],
            references=[["R461-R46-004", 0], ["R461-R46-008", 0], [prior.LSTM, 43]],
        )
    )
    return records, retained, target, frame


def frame_extension(c, source, target, frame, inventory):
    """Review both complete source records at study comparator granularity only."""
    (x,) = [v for v in rows(source("remaining.jsonl")) if v["unit"] == "X-521c5aace2612f30"]
    extra = sorted(set(x["scope"]) - set(c.originals[target]))
    require(
        x["target"] == target
        and len(extra) == 2
        and all(c.endpoints[o]["sourceArtifacts"] == [P87] for o in extra),
        "FRAME_DELTA",
    )
    (strict,) = [
        a
        for x in c.prior[3]
        if x["unitID"] == "R44-W00120"
        for a in x["assessments"]
        if a["category"] == "strict_identity" and set(a["occurrenceIDs"]) == set(extra)
    ]
    combined = audit(c, frame["ids"] + extra, inventory)
    require(len(combined["members"]) == 9 and not combined["historical"], "EXTENSION_OVERLAP")
    return dict(
        decision="review_only",
        extra=extra,
        priorPair=strict,
        combined=combined,
        deltaPairs=[x for x in combined["comparisons"] if set(x["ids"]) & set(extra)],
        previousQuestion=audit(c, x["scope"], inventory),
        basis="Figure C1 identifies the standard comparator under the fixed temporal split. The other record contrasts pure and constrained LSTM. Review the distinct training regimes before extending the study-level identity. No checkpoint equivalence.",
    )


def adam_review(c, inventory):
    """Audit explicit optimizer records separately from learning-rate schedules and variants."""
    (o,) = [
        o
        for o in c.extensions
        if c.endpoints[o]["sourceArtifacts"] == [P87] and c.endpoints[o]["labels"] == ["Adam"]
    ]
    # Named optimizer groups identified in the frozen partitions. Check the smaller SGD-labelled group too.
    groups = []
    for suffix in ("fac3428", "9afb68c", "525763d"):
        (t,) = [k for k in c.groups if k.endswith(suffix)]
        ids = c.originals[t]
        require(
            all(
                c.endpoints[k]["ontologyClass"] == "Algorithm"
                and "adam" in c.endpoints[k]["labels"][0].lower()
                for k in ids
            ),
            "ADAM_DRIFT",
        )
        group = audit(c, ids + [o], inventory)
        group["group"] = t
        group["crossPairs"] = [x for x in group["comparisons"] if o in x["ids"]]
        groups.append(group)
    return dict(
        occurrence=o,
        groups=groups,
        decision="compatible_at_algorithm_level",
        basis="Paper 85 p. 5 and Paper 87 p. 3 disagree about learning rates. These qualify training runs. The six direct Adam comparisons support compatibility at optimizer granularity only. No automatic group merger.",
    )


REVIEW = w.BASE / "researcher-review/Study2_R48_adjudicacion.md"
DOCUMENT = "b718cb73495c90bf8f3d69f56a48d4b2756d11537697017097618d7147b0802d"
APPROVED = {
    "CFE": ("R47-X-2dfdf5a2b1e27069", 13, 1, "§1 named CFE model"),
    "AutoRoute": ("R47-X-f5641ca655fede2b", 5, 9, "§1 named AutoRoute model"),
    "Random Forest": ("R47-X-85cf817fc4d5c613", 19, 1, "§1 algorithm family"),
    "hsclient": ("R461-E-30e20bb1f5736245", 8, 2, "§3 hsclient library including E5/E8 and E9/E10"),
    "FaSTMECH": ("R47-X-13ad04527bac7e65", 2, 1, "§4 solver only"),
    "FEMA portal": ("08a35da682d5", 2, 1, "§4 Flood Map Service Center portal"),
    "Adam": ("6e430b2a5e5c", 6, 1, "§4 named algorithm, independent of training schedule"),
}


def extension(c, name, ids, inventory):
    """Check class, exact historical scope, protections, competing owners and directed edges."""
    key, n, k, scope = APPROVED[name]
    check = audit(c, ids, inventory)
    require(len(check["historical"]) == 1, "OWNER_CONFLICT")
    (t,) = check["historical"]
    require(
        c.groups[t]["authority"] == "automatic_prediction"
        and c.groups[t]["disposition"] == "materialized"
        and not check["protected"]
        and not check["excluded"]
        and not check["provisional"]
        and set(check["targets"]) <= {t},
        "EXTENSION_BOUNDARY",
    )
    require(
        len(c.originals[t]) == n
        and len(set(ids) - set(c.originals[t])) == k
        and set(c.originals[t]) < set(ids)
        and len(set(check["members"]) - set(c.groups[t]["members"])) == k,
        "INCOMPLETE_EXTENSION",
    )
    require(
        len({(c.members[o]["ontologyClass"], c.members[o]["inventoryId"]) for o in ids}) == 1, "CLASS_DRIFT"
    )
    cross = [x for x in check["opposition"] if not x["internalMaterialized"]]
    if name == "Adam":
        added = set(ids) - set(c.originals[t])
        comparisons = [x for x in check["comparisons"] if added.intersection(x["ids"])]
        require(
            len(comparisons) == 6
            and all(x["category"] == r.POS for x in comparisons)
            and {x["key"] for x in comparisons if x["assessment"]["conflictEvidenceIDs"]}
            == {ref[1] for z in cross for ref in z["refs"] if ref[0] == "incoming"}
            and len(cross) == 2,
            "ADAM_CONFLICT",
        )
    else:
        require(not cross, "CROSS_OPPOSITION")
    require(
        not any(set(v["triple"][::2]) <= set(check["members"]) | {t} for v in check["incident"]),
        "SELF_RELATION",
    )
    return dict(name=name, decision="approve_extension", reference=key, basis=scope, audit=check)


def simulate(c, active, approvals):
    """Produce a membership index only. Retain original edge records for future typed review."""
    additions = [
        dict(
            kind="new" if x["decision"] == "approve_exact" else "extension",
            reference=x["name"],
            members=x["audit"]["members"],
        )
        for x in approvals
    ]
    mappings = {}
    incidence = []
    inventory = []
    for authority, records in [("automatic_prediction", active), ("researcher_production", additions)]:
        for x in records:
            reps = set(x["members"])
            owners = {c.target[o] for o in reps} & c.groups.keys()
            require(len(owners) == int(x["kind"] == "extension"), "OWNER_COUNT")
            for t in owners:
                require(
                    c.groups[t]["authority"] == "automatic_prediction"
                    and c.groups[t]["disposition"] == "materialized"
                    and set(c.groups[t]["members"]) < reps,
                    "FROZEN_BOUNDARY",
                )
            for o in reps | owners:
                require(o not in mappings, "MEMBERSHIP_OVERLAP")
                mappings[o] = r.token(x)
            inventory.append(
                dict(x, authority=authority, original=sorted(owners), humanEvaluationTransferred=False)
            )
    for triple, link in c.links.items():
        a, predicate, b = triple
        projected = [mappings.get(a, a), predicate, mappings.get(b, b)]
        require(projected[0] != projected[2], "SELF_RELATION")
        if projected != list(triple):
            incidence.append(dict(link, triple=triple, simulated=projected))
    return inventory, incidence


def boundaries(items, document):
    """Apply the 22 row-specific limits, including the later paper 38 finding."""
    states = {
        (prior.NWM, 1): "reject_union",
        (prior.NWM, 5): "reject_extension",
        (prior.NWM, 26): "reject_merger",
        (prior.LSTM, 0): "reject_union",
        ("R47-R46-005", 2): "context_only_tool_held",
    }
    result = []
    for k, x in items.items():
        if x["disposition"] != "boundary_review":
            continue
        (row,) = [line for line in document.splitlines() if line.startswith(f"| {k[0]} [{k[1]}] |")]
        result.append(
            dict(
                reference=k,
                ids=x["ids"],
                decision=states.get(k, "retain_boundary"),
                instruction=row,
                flags=x["flags"],
                historical=x["historical"],
                opposition=x["opposition"],
                incident=x["links"],
            )
        )
    require(len(result) == 22 and states.keys() <= items.keys(), "DOCUMENT_COVERAGE")
    return result


def anchors(c, items, bounded, out):
    """Inspect the original source-local node roles and simulate both conditional table readings."""
    root = w.BASE / "order55-extended/v1"
    mf = read(
        c.pin(root / "manifest.json", "37718e0ef04a8ca6977eb5a8b50f18749fe8049323c77d742140e616112f7112")
    )
    graph = read(c.pin(root / "graph/snapshot.json", mf["outputHashes"]["graph/snapshot.json"]))
    hec = "R461-E-c7b4bb4f160b91f1"
    selections = [
        items["R47-R46-005", 2],
        items[prior.LSTM, 40],
        items["R47-X-78c94e5322eae1bb", 1],
        items["R47-X-dd46e5fcb9a78287", 1],
        bounded[hec, 1],
    ]
    selected = {
        o: (x["reference"], alias)
        for x in selections
        for alias, o in zip(x["assignment"]["occurrenceAliases"], x["assignment"]["occurrenceIDs"])
    }
    system = bounded[hec, 0]["historical"][0]
    links = s.relation_context(c, [system])
    (component,) = [x["triple"][2] for x in links if x["line"] == 167]
    require(r.token(component).startswith("52eb9e7c69"), "COMPONENT_ENDPOINT")
    selected[component] = ("historical", "component")
    lines = [dict(v, triple=k) for k, v in c.links.items() if v["line"] in (44, 95, 96, 167)]
    require(len(lines) == 4, "HEC_LINKS")
    reps = {c.rep[o] for o in selected}
    edges = [x for x in graph["edges"] if x["source"] in reps or x["target"] in reps]
    emit(
        out / "anchors.jsonl",
        (
            dict(
                reference=v,
                evidence=prior.evidence(c, o),
                className=c.members[o]["ontologyClass"],
                edges=[x for x in edges if c.rep[o] in (x["source"], x["target"])],
            )
            for o, v in selected.items()
        ),
    )
    table = next(o for o, v in selected.items() if v[1] == "E1")
    general = set(bounded[hec, 0]["ids"])
    two = set(bounded[hec, 1]["ids"])
    scenarios = []
    for tabulated in (True, False):
        g = m.projection(general if tabulated else general | {table}, c.rep)
        h = m.projection(two if tabulated else two - {table}, c.rep)
        require(not set(g) & set(h) and c.rep[component] not in g, "HEC_PROJECTED_OVERLAP")

        def endpoint(o):
            """Test the hypothetical boundary without moving system-level links to the formulation."""
            if o == system or o in g:
                return "general"
            if o in h:
                return "formulation"
            return o

        simulated = [[endpoint(a), p, endpoint(b)] for a, p, b in (x["triple"] for x in lines)]
        scenarios.append(
            dict(
                table2D=tabulated,
                simulatedLinks=simulated,
                loops=[v for v in simulated if v[0] == v[2]],
                system=g,
                formulation=h,
                existingComponent=c.rep[component],
                shared=sorted(set(g) & set(h)),
                sameRepresentative=c.rep[component] in h,
                historicalMoved=sorted(set(h) & set(c.groups[system]["members"])),
            )
        )
    w.live.save(
        out / "hec.json",
        dict(
            scenarios=scenarios,
            links=lines,
            decision="hold_split",
            reason="The model name and 2D column share one row. Neither projection establishes whether the formulation duplicates the existing component. Preserve all four links.",
        ),
    )


def questions(c, source, old, items):
    """Extend the two software questions to their complete R4.8 supported scopes."""
    audit_rows = {x["unitID"]: x for x in rows(old("extension-audit.jsonl"))}
    pending = {x["unit"]: x for x in rows(source("remaining.jsonl"))}
    result = []
    for key in SOFTWARE:
        x = pending[key]
        q = audit_rows[key]
        (ref,) = x["affected"]
        supported = items[tuple(ref)]
        require(
            supported["disposition"] == "extension"
            and x["status"] == "whole_scope"
            and not x["seen"]
            and not x["current"]
            and not q["protected"]
            and q["holds"] == ["oversized_dependency"],
            "INELIGIBLE",
        )
        require(
            set(x["scope"]) == set(q["ids"]) | set(supported["ids"])
            and set(supported["members"]) < set(m.projection(x["scope"], c.rep)),
            "NO_NEW_SCOPE",
        )
        result.append(
            dict(
                unitID="R491-" + key,
                ids=x["scope"],
                prior=q["prior"],
                protected=[],
                scopes=q["scopes"] + [dict(ids=supported["ids"], origins=[ref])],
                origin=key,
            )
        )
    return result


def local_decisions(c, items, bounded, leads, inventory):
    """Preserve local distinctions and abstentions without creating new identities."""
    cases = [
        (
            prior.NWM,
            31,
            "retain_version_mention",
            "§1 E330. Keep line 94. No new trained instance or equivalence to output.",
        ),
        ("R47-R46-003", 1, "separate_deployment", "§1 E60 and E59 are distinct referents of one passage."),
        (
            prior.LSTM,
            40,
            "separate_local",
            "§1 E123 remains separate from the paired applications and general architecture. Both levels occur in its sole span. No rename or relation.",
        ),
        (prior.LSTM, 43, "frame_only", "§2 E177 belongs only to the approved seven."),
        ("R47-R46-005", 0, "retain_prediction", "§3 general product"),
        ("R47-R46-005", 1, "retain_prediction", "§3 HydroShare service"),
        (
            "R47-R46-005",
            2,
            "context_only",
            "§3 shared experimental role. E5/E30/E31 describe input data. No canonical Tool promotion.",
        ),
        ("R47-R46-005", 3, "separate_data", "§3 E33 dataset"),
        (
            "R461-R46-010",
            0,
            "reject_file_group",
            "§3 HS 2 distinct from HS 7 and HS 8. No technology or deployment merger.",
        ),
        (
            "R461-E-c7b4bb4f160b91f1",
            0,
            "hold_split",
            "§3 retain general system scope pending component boundary",
        ),
        ("R461-E-c7b4bb4f160b91f1", 1, "hold_split", "§3 separate 2D meaning, no version or group change"),
        (
            "R47-X-78c94e5322eae1bb",
            1,
            "keep_abstention",
            "§4 E5 only names ArcPy parenthetically in an environment title.",
        ),
        (
            "R47-X-dd46e5fcb9a78287",
            1,
            "retain_historical",
            "§5 E4 names model performance without explicitly identifying the postprocessor.",
        ),
    ]
    records = []
    for u, i, state, basis in cases:
        x = (bounded if u.startswith("R461") else items)[u, i]
        z = audit(c, x["ids"], inventory)
        if (u, i) == (prior.NWM, 31):
            require(
                any(v["line"] == 94 and v["triple"][1] == "isVersionOf" for v in z["incident"]),
                "VERSION_LINK",
            )
        records.append(dict(reference=[u, i], decision=state, basis=basis, audit=z))
    for name, state in [
        ("automatic differentiation (AD)", "technique_only"),
        ("HydroServer STA", "preserve_component"),
        ("kriging", "protected"),
        ("Jupyter notebooks", "opposed"),
    ]:
        (x,) = [
            v
            for v in leads
            if v["origin"] == "pair_lead_only"
            and v["label"] == name
            and v["disposition"] in ("boundary_review", "diagnostic_B_review")
        ]
        t = x["targets"][0]["target"]
        z = audit(c, c.originals[t] + [x["representative"]], inventory)
        context = []
        if state == "technique_only":
            context = [v for q in c.prior[3] if q["unitID"] == "R44-W00074" for v in q["assessments"]]
            require(
                len(z["ids"]) == 9
                and any(
                    v["category"] == "broader_correspondence" and set(v["occurrenceIDs"]) == set(z["ids"])
                    for v in context
                ),
                "AD_SCOPE",
            )
        if state == "preserve_component":
            require(any(v["triple"][1] == "hasComponent" for v in z["incident"]), "STA_LINK")
        if state == "protected":
            require(t in z["protected"], "KRIGING_LOCK")
        records.append(dict(reference=name, decision=state, audit=z, context=context))
    return records


def lead_checks(c, source, inventory):
    """Trace cited endpoints through the overlay without repairing or typing any lead."""
    owner = {o: x["reference"] for x in inventory for o in x["members"]}
    notes = {
        ("R47-R46-003", 0): "Separate deployment and software. No deployment predicate.",
        ("R47-R46-005", 0): "Product and service distinguished. No explicit endpoint aliases.",
        ("R47-R46-005", 1): "Context-only distribution approach. Descriptive endpoint names.",
        ("R47-R46-005", 2): "Dataset and service remain separate. Service endpoint lacks an alias.",
        (
            prior.LSTM,
            0,
        ): "Both citations map to the same baseline assignment. No independent variant endpoint.",
        (prior.LSTM, 6): "Groundwater application is locally distinct but E123 remains ambiguous.",
    }
    for x in rows(source("optional-leads.jsonl")):
        endpoints = []
        for side in x["sides"]:
            endpoints.append(
                None
                if not side
                else [
                    dict(occurrence=o, representative=c.rep[o], owner=owner.get(c.rep[o], c.target[o]))
                    for o in side["membership"]
                ]
            )
        note = notes.get(tuple(x["reference"]))
        require(bool(x["reasons"]) == bool(note), "LEAD_DRIFT")
        yield dict(
            reference=x["reference"],
            originalStatus=x["status"],
            endpoints=endpoints,
            review=note or "Evidence only. Recheck scope and direction before typed adjudication.",
            adopted=False,
        )


def prepare(c, out, qs):
    """Reuse the exact R4.7 builder and change only the execution namespace."""
    with TemporaryDirectory() as tmp:
        stage = Path(tmp)
        plan = s.prepare(c, stage, qs, "additional")
        requests = list(rows(stage / "additional.jsonl"))
        bindings = read(stage / "additional-bindings.json")
        renamed = {}
        for q, request in zip(qs, requests, strict=True):
            uid = q["unitID"]
            require(
                request["custom_id"] == q["custom_id"]
                and request["body"]["instructions"] == s.p.final.INSTRUCTIONS,
                "REQUEST_DRIFT",
            )
            renamed[uid] = bindings[q["custom_id"]]
            request["custom_id"] = q["custom_id"] = uid
        emit(out / "requests.jsonl", requests)
        emit(out / "cases.jsonl", qs)
        w.live.save(out / "bindings.json", renamed)
    return plan


def compact(out, new, local):
    """Show the remaining choices with documentary anchors and scope limits."""
    with (out / "review.md").open("w") as f:
        print("# R4.9 production review\n\n## Frame comparator extension · pending\n", new["basis"], file=f)
        for o in new["extra"]:
            print("\n-", o, file=f)
            for e in new["completeEvidence"][o]:
                print(" ", e["evidenceText"], file=f)
        for v in new["deltaPairs"]:
            if v["category"] == r.NEG:
                print("\nOpposition.", v["assessment"]["rationale"], file=f)
        print(
            "\nR44-W00120 separately supported the pair. Decide whether to include both at study level, preserving the original experiment and correction. No trained-instance identity. Paper 85 is outside this proposal.",
            file=f,
        )
        print("\n## Conditional holds and exclusions", file=f)
        for x in local:
            print("\n-", x["reference"], x["decision"], x.get("basis", ""), file=f)
        print(
            "\nHEC-RAS E1 remains ambiguous between model name and tabulated formulation. Both projections move old members and could duplicate the existing 2D component. Inspect hec.json and anchors.jsonl. Keep lines 44, 95, 96 and 167.",
            file=f,
        )
        print(
            "\nR44-W00074 covers the full AD method family, including mode-specific applications. Strict extension remains pending. Preserve Q001/T15, C032, E158 and competing SAC-SMA and MC-LSTM targets. See boundaries.jsonl for each disposition.",
            file=f,
        )
        print(
            "\nAdam has compatible algorithm evidence in parallel historical groups of 6, 16 and 2. Extend only the specified group of six. Any consolidation across these groups requires a separate decision. No correction to the printed rates.",
            file=f,
        )


def build(out, pin):
    """Publish a separately sourced production overlay and two offline readings."""
    for module in (__file__, prior.__file__, s.__file__, s.p.__file__, prior.batch.__file__):
        pin(Path(module).relative_to(Path.cwd()))
    document = pin(REVIEW, DOCUMENT).read_text()
    source = r.authority(pin, prior.DEST, PARENT)
    old = r.authority(pin, s.DEST, R47)
    c = s.context(pin)
    items = {tuple(x["reference"]): x for x in rows(source("assignments.jsonl"))}
    bounded = {tuple(x["reference"]): x for x in rows(old("assignments.jsonl"))}
    leads = list(rows(old("leads.jsonl")))
    inventory = list(rows(source("provisional.jsonl")))
    records, retained, target, frame = documentary(c, source, items, inventory)
    records[-1].update(
        name="Frame comparator",
        supersedes=frame["provisional"],
        scope="Study-specific comparator only. Retain incompatible training configurations and correction provenance.",
    )
    require(
        all(c.endpoints[o]["sourceArtifacts"][0] in (P87, P87 + "-corrigendum") for o in frame["ids"]),
        "FRAME_SOURCE",
    )
    require(all(f"`{o}`" in document for o in frame["ids"]), "FRAME_DOCUMENT")
    new = frame_extension(c, source, target, frame, inventory)
    new[
        "recommendation"
    ] = "Extend only at the standard experimental comparator level, subject to researcher approval. Keep the Figure C1 temporal split and corrected return-period selection distinct."

    all_records = r.authority(pin, r.review.emb.DEST, r.review.cache.STAMP)
    new["completeEvidence"] = {
        v["occurrenceID"]: v["evidenceReferences"]
        for v in rows(all_records("occurrences.jsonl"))
        if v["occurrenceID"] in new["combined"]["ids"]
    }
    require(sorted(new["completeEvidence"]) == new["combined"]["ids"], "DOCUMENTARY_GAP")
    w.live.save(out / "frame-proposal.json", new)
    adam = adam_review(c, inventory)
    adam["evidence"] = {o: prior.evidence(c, o) for v in adam["groups"] for o in v["ids"]}
    w.live.save(out / "adam.json", adam)
    for name, (key, n, k, scope) in APPROVED.items():
        if key.startswith("R4"):
            selected = [x for ref, x in {**items, **bounded}.items() if ref[0] == key]
            ids = sorted(o for x in selected for o in x["ids"])
        else:
            (lead,) = [
                x
                for x in leads
                if len(x["targets"]) == 1
                and x["targets"][0]["target"].startswith("step14-provisional:" + key)
            ]
            ids = sorted(c.originals[lead["targets"][0]["target"]] + [lead["representative"]])
        record = extension(c, name, ids, inventory)
        record["evidence"] = [prior.evidence(c, o) for o in ids]
        records.append(record)
    accepted = [x for x in records if x["decision"].startswith("approve_")]
    combined, impact = simulate(c, retained, accepted)
    for record in records:
        record.update(
            authority="researcher_production", humanEvaluationTransferred=False, documentSha256=DOCUMENT
        )
    emit(out / "researcher.jsonl", records)
    emit(out / "inventory.jsonl", combined)
    emit(out / "typed-impact.jsonl", impact)
    owners = {o: r.token(x["reference"]) for x in combined for o in x["members"] + x["original"]}
    effects = []
    for x in rows(source("typed-impact.jsonl")):
        a, pred, b = x["triple"]
        endpoints = [owners.get(c.rep.get(o, o), c.target.get(o, o)) for o in (a, b)]
        effects.append(
            dict(
                triple=x["triple"],
                predictedEndpoints=endpoints,
                collapse=endpoints[0] == endpoints[1],
                adopted=False,
            )
        )
    emit(out / "prior-typed.jsonl", effects)
    emit(
        out / "held-alternatives.jsonl",
        (
            x
            for x in rows(source("alternatives.jsonl"))
            if x["kind"] == "candidate"
            and x["disposition"] in ("conflict", "boundary_review")
            and not x["intersections"]
        ),
    )
    emit(out / "competing.jsonl", (x for x in leads if x["origin"] == "competing_targets"))
    emit(out / "boundaries.jsonl", boundaries(items, document))
    anchors(c, items, bounded, out)
    qs = questions(c, source, old, items)
    local = local_decisions(c, items, bounded, leads, inventory)
    sac = [x for x in rows(old("full-extension-audit.jsonl")) if x["disposition"] == "boundary_review"]
    emit(out / "held-complete.jsonl", sac)
    for x in local:
        x.update(authority="researcher_production", documentSha256=DOCUMENT, humanEvaluationTransferred=False)
    emit(out / "local.jsonl", local)
    emit(out / "optional-leads.jsonl", lead_checks(c, source, combined))
    compact(out, new, local)
    require(
        not any(
            set(x["members"]) & set(m.projection(q["ids"], c.rep))
            for q in qs
            for x in combined
            if x["authority"] == "researcher_production"
        ),
        "READING_OVERLAP",
    )
    plan = prepare(c, out, qs)
    ids = {o for q in qs for o in q["ids"]}
    emit(
        out / "provenance.jsonl",
        (
            dict(occurrenceID=o, member=c.members[o], endpoint=c.endpoints[o], representative=c.rep[o])
            for o in sorted(ids)
        ),
    )
    return dict(
        inventory=Counter(x["kind"] for x in combined),
        researcher=Counter(x["decision"] for x in accepted),
        automatic=Counter(x["kind"] for x in retained),
        additional=plan,
        typedIncidence=len(impact),
    )


if __name__ == "__main__":
    r.review.cache.cli(DEST, build)
