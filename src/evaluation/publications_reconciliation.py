"""R4.4 offline incremental recommendation reconciliation and contextual hypotheses."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import subprocess
import yaml

from src.evaluation import publications_review_amendment as amendment
from src.evaluation import step14_alignment_workflow as workflow
from src.evaluation import step14_automatic_acceptance_preview as auto
from src.evaluation import step14_multigranular_preview as multi
from src.evaluation.build_step13_pre_alignment import read, require

review, run = amendment.review, amendment.run
discovery, history = review.discovery, review.history
rows, emit, token = amendment.rows, amendment.emit, amendment.token
triage = auto.triage
DEST = workflow.BASE / "reconciliation-extension/v1"
AMENDED = "6d051352700c46c8fdf73d04b13428cb08e00ef351f25d1e162257949861961a"
ONTOLOGY = "eb1bc51f427f0f52be97986d5ecee097ed47961b"
WORKFLOW = "78369b35d44af0db494dc70c4d659ca4c3055d2df49c139c575cdf8802722ecb"
PREVIEW = auto.ROOT / "v2-null-summary-fix"
BASELINE = "1237e8f74b2fc275512de4d93b85b65329087c8c11e30ddb5703f1271dccdfaf"
POS = "same_entity_candidate"
NEG = amendment.DIFFERENT


def authority(pin, root, stamp):
    """Bind only consumed outputs to their accepted parent."""
    mf = read(pin(root / "manifest.json", stamp))

    def file(name):
        """Verify an authority member before reading."""
        return pin(root / name, mf["outputHashes"][name])

    return file


def indexed(path, key="occurrenceID"):
    """Reject duplicate source IDs."""
    result = {}
    for row in rows(path):
        require(row[key] not in result, "DUPLICATE_ID")
        result[row[key]] = row
    return result


def population(pin):
    """Keep historical endpoint bindings and add source-local R4.1 member records."""
    source = authority(pin, review.emb.DEST, review.cache.STAMP)
    projections = {
        x["occurrenceID"]: x for x in rows(source("projections.jsonl")) if x["lane"] == "comparison"
    }
    members = {}
    for line, x in enumerate(rows(source("occurrences.jsonl")), 1):
        oid = x["occurrenceID"]
        if oid in projections:
            m = triage.referents.member(x, line)
            m["originalReference"]["file"] = str(review.emb.DEST / "occurrences.jsonl")
            require(
                m["originalReference"]["recordSha256"]
                == projections[oid]["originalReference"]["recordSha256"],
                "OCCURRENCE_DRIFT",
            )
            m["normalizedLabels"] = x["normalizedLabels"]
            members[oid] = m
    require(len(members) == 14371 and members.keys() == projections.keys(), "COMPARISON_LANE")
    return members, projections


def direct(members):
    """Reconstruct Step 14 direct comparison keys without expanding oversized blocks."""
    blocks = defaultdict(list)
    for oid, m in members.items():
        if set(m["preparationFlags"]) & {
            "missing_provenance",
            "ontology_class_inventory_mismatch",
            "abstract_class_retained_not_retyped",
        }:
            continue
        if len(m["normalizedLabels"]) == 1:
            blocks["lexical_similarity_only", m["ontologyClass"], m["normalizedLabels"][0]].append(oid)
        for d in m["identifierDeclarations"]:
            if d.get("evidenceBound") is not False:
                blocks["identifier_declaration_only", m["ontologyClass"], d["scheme"], d["value"]].append(oid)
    result = []
    for key, ids in sorted(blocks.items()):
        ids = sorted(set(ids))
        if len(ids) < 2:
            continue
        big = len(ids) > 32
        result.append(
            dict(
                key=list(key),
                blockID=token(key),
                memberCount=len(ids),
                membershipSha256=token(ids),
                occurrenceIDs=[] if big else ids,
                status="oversized_not_expanded" if big else "ambiguous_candidates_only",
            )
        )
    return result


def containers(blocks, pairs):
    """Intersect explicit comparisons with direct keys, retaining unrepresented pairs."""
    coverage, represented = triage.reconcile_blocks(blocks, list(pairs.values()))
    groups = []
    for row in coverage:
        block = row["originalBlock"]
        if block["occurrenceIDs"]:
            groups.append(
                dict(
                    groupID=block["blockID"],
                    occurrenceIDs=block["occurrenceIDs"],
                    originalKey=block["key"],
                    selectedPairKeys=row["selectedPairKeys"],
                )
            )
    for key in sorted(pairs.keys() - represented):
        groups.append(
            dict(groupID="pair:" + key, occurrenceIDs=pairs[key]["occurrenceIDs"], selectedPairKeys=[key])
        )
    return auto.combine_containers(groups)


def recommendations(pin, projections):
    """Overlay only the authorized six invalid slots, retaining the frozen queue and deferrals."""
    source = authority(pin, amendment.DEST, AMENDED)
    old = authority(pin, discovery.UNIFIED, discovery.PINS[discovery.UNIFIED])
    new = authority(pin, run.SOURCE, run.PARENT)
    decisions = list(rows(old("prior-decisions.jsonl")))
    require(len(decisions) == 29, "APPROVAL_DRIFT")
    endpoints = indexed(old("endpoint-provenance.jsonl"))
    bindings = indexed(old("unit-bindings.jsonl"), "unitID")
    pairs = {}
    for x in rows(discovery.source(pin, discovery.DECISION, "pair-inventory.jsonl")):
        k = x["pairKeySha256"]
        pairs[k] = {
            f: x[f]
            for f in (
                "pairKeySha256",
                "occurrenceIDs",
                "coverageState",
                "category",
                "modelIdentityLevel",
                "nominationOrigin",
                "assessment",
                "unitID",
            )
        }
    require(len(pairs) == 74051, "FROZEN_PAIRS")
    original = dict(pairs)
    fresh = indexed(new("endpoint-provenance.jsonl"))
    for oid, x in fresh.items():
        if oid in endpoints:
            for field in ("labels", "ontologyClass", "sourceArtifacts", "versions", "granularity"):
                require(x[field] == endpoints[oid][field], "HISTORICAL_ENDPOINT")
            require(
                [q["literalExcerpt"] for q in x["selectedEvidence"]]
                == [q["literalExcerpt"] for q in endpoints[oid]["selectedEvidence"]],
                "QUOTE_DRIFT",
            )
    endpoints.update(fresh)
    prepared = {p["binding"]["unitID"]: p for p in rows(new("prepared.jsonl"))}
    routes = {
        x["pairKeySha256"]: x["route"]
        for x in rows(authority(pin, discovery.DEST, review.CANDIDATES)("pairs.jsonl"))
        if x["disposition"] == "queued"
    }
    deferred = {x["pairKeySha256"] for x in rows(new("deferred.jsonl"))}
    changed = {}
    for name in ("comparisons.jsonl", "historical-diagnostic.jsonl"):
        supplemental = name.startswith("historical")
        path = source(name)
        for line, x in enumerate(rows(path), 1):
            key = x["pairKeySha256"]
            uid = x["requestID"].split(":")[1]
            require(
                x["operational"] and not x["heldReason"] and key not in changed and key not in deferred,
                "INELIGIBLE",
            )
            if supplemental:
                require(
                    x["diagnosticOnly"]
                    and pairs[key]["coverageState"] == "invalid_unresolved"
                    and pairs[key]["unitID"] == uid
                    and x["operational"]["recommendation"] == NEG,
                    "HISTORICAL_SCOPE",
                )
                ids = pairs[key]["occurrenceIDs"]
                route = pairs[key]["nominationOrigin"]
            else:
                require(key not in pairs, "HISTORICAL_REPLACEMENT")
                p = prepared[uid]
                binding = bindings.setdefault(uid, p["binding"])
                require(binding == p["binding"], "UNIT_COLLISION")
                local = next(
                    pair for pair in json.loads(p["body"]["input"])["pairs"] if pair["id"] == x["pairID"]
                )
                ids = sorted(binding["entities"][e]["occurrenceID"] for e in local["entities"])
                route = routes[key]
            require(
                bindings[uid]["pairs"][x["pairID"]] == key and x["operational"]["pairID"] == x["pairID"],
                "PAIR_DRIFT",
            )
            row = triage.pair_triage(
                dict(occurrenceIDs=ids, pairKeySha256=key, origin=route),
                endpoints,
                x["operational"],
                decisions,
            )
            row.update(
                coverageState="validated_recommendation",
                unitID=uid,
                assessment=x["operational"],
                representatives=[projections[o]["representative"] for o in ids],
                historicalSupplement=supplemental,
                recommendationReference=triage.reference(path, line, x),
            )
            pairs[key] = changed[key] = row
    require(
        set(changed) & original.keys()
        == {k for k, x in original.items() if x["coverageState"] == "invalid_unresolved"}
        and len(changed) == 7235
        and len(pairs) == 81280
        and not deferred.intersection(pairs),
        "DELTA_COVERAGE",
    )
    return original, pairs, changed, decisions, endpoints, bindings


def simulate(out, pin, members, projections, original, pairs, changed, decisions, endpoints, bindings):
    """Replay the saved A/B policy on exact extended scopes. Preserve original decisions separately."""
    old = authority(pin, PREVIEW, BASELINE)
    baseline = indexed(old("group-simulations.jsonl"), "simulationID")
    old_members = {k: v for k, v in members.items() if projections[k]["origin"] == "historical"}
    prior = containers(direct(old_members), original)
    for group in prior:
        frozen = baseline[group["simulationID"]]
        require(
            all(
                sorted(group[k]) == sorted(frozen[k])
                for k in ("selectedPairKeys", "originalGroupIDs", "occurrenceIDs")
            ),
            "BASELINE_CONTAINER",
        )
    require(
        len(prior)
        == sum(
            bool(g["occurrenceIDs"]) and set(g["occurrenceIDs"]) <= old_members.keys()
            for g in baseline.values()
        ),
        "SCOPE_COVERAGE",
    )
    blocks = direct(members)
    emit(out / "oversized.jsonl", (x for x in blocks if not x["occurrenceIDs"]))
    groups = []
    for g in containers(blocks, pairs):
        row = auto.simulate(g, pairs, members, endpoints, decisions, bindings)
        oldrow = baseline.get(row["simulationID"])
        row["deltaKeys"] = sorted(set(g["selectedPairKeys"]) & changed.keys())
        row["previousState"] = oldrow["state"] if oldrow else None
        if oldrow and not row["deltaKeys"] and oldrow["selectedPairKeys"] == row["selectedPairKeys"]:
            require(oldrow["preOverlapState"] == row["preOverlapState"], "UNEXPLAINED_GUARD_DRIFT")
        groups.append(row)
    auto.prevent_overlaps(groups)
    current = {g["simulationID"] for g in groups}
    by_key = {bid: g["simulationID"] for g in groups for bid in g["originalGroupIDs"]}
    emit(
        out / "prior-scopes-outside-replay.jsonl",
        (
            dict(
                simulationID=g["simulationID"],
                originalGroupIDs=g["originalGroupIDs"],
                state=baseline[g["simulationID"]]["state"],
                occurrenceIDs=g["occurrenceIDs"],
                currentKeyScopes={bid: by_key.get(bid) for bid in g["originalGroupIDs"]},
                historicalDispositionPreserved=True,
            )
            for g in prior
            if g["simulationID"] not in current
        ),
    )
    emit(
        out / "affected-scopes.jsonl",
        (x for x in groups if x["deltaKeys"] or x["previousState"] != x["state"]),
    )
    return groups


def shape(reps, groups):
    """Classify exact support relative to frozen memberships without completing a union."""
    if len(set(reps)) == 1:
        return "same_representative"
    targets = {groups[o] for o in reps if o in groups}
    if not targets:
        return "new_scope"
    if len(targets) > 1:
        return "cross_group"
    return "within_group" if all(o in groups for o in reps) else "extension"


def conflicts_with_identity(ids, targets, prior, approvals):
    """Check pre-deduplication groups, projected targets and complete protected subsets independently."""
    return (
        targets[0] == targets[1]
        or prior.get(ids[0], ids[0]) == prior.get(ids[1], ids[1])
        or any(d["entireCandidateWithinSubset"] for d in approvals)
    )


def reconcile(out, pin, projections, pairs, changed, scopes):
    """Check explicit opposition at occurrence, representative and frozen target levels."""
    prod = authority(pin, history.PROD, history.FROZEN[history.PROD / "manifest.json"])
    frozen = indexed(prod("groups.jsonl"), "group")
    owner = {o: g for g, r in frozen.items() for o in r["members"]}
    require(len(owner) == sum(len(g["members"]) for g in frozen.values()), "FROZEN_OVERLAP")
    protected = {k for k, v in frozen.items() if v["authority"] == "researcher_approved_exact"}
    require(len(protected) == 29, "PROTECTED_DRIFT")
    prior = {}
    for name in ("automatic-identity-frame.jsonl", "historical-approvals.jsonl"):
        for g in rows(discovery.source(pin, discovery.FINAL, name)):
            for o in g["occurrenceIDs"]:
                require(o not in prior, "PRE_DEDUP_OVERLAP")
                prior[o] = g["groupID"]
    disposition_path = history.ALIGN / "identity-dispositions.jsonl"
    pin(disposition_path, read(review.emb.DEST / "manifest.json")["inputHashes"][str(disposition_path)])
    conflicts = defaultdict(set)
    for x in rows(disposition_path):
        if x["disposition"] == "membership_conflict":
            for oid in x["occurrenceIDs"]:
                conflicts[oid].add(x["groupID"])
    incident = defaultdict(list)
    for line, r in enumerate(rows(prod("relations.jsonl")), 1):
        for target in r["triple"][::2]:
            incident[target].append(line)
    sample = history.EVAL / "private/design.json"
    pin(sample, read(review.emb.DEST / "manifest.json")["inputHashes"][str(sample)])
    reviewed = {
        x["frameKey"] if isinstance(x["frameKey"], str) else tuple(x["frameKey"])
        for x in read(sample)["assignments"]
    }
    require(len(reviewed) == 240, "SAMPLE_DRIFT")
    relations = list(rows(prod("relations.jsonl")))
    evidence = defaultdict(lambda: defaultdict(list))
    for key, x in pairs.items():
        reps = [projections[o]["representative"] for o in x["occurrenceIDs"]]
        targets = tuple(sorted(owner.get(o, o) for o in reps))
        evidence[targets][x["category"]].append(key)
    positive = Counter()
    holds = Counter()
    alternatives = defaultdict(lambda: defaultdict(list))
    touched = set()
    typed = set()
    for key, x in changed.items():
        reps = x["representatives"]
        ids = x["occurrenceIDs"]
        targets = sorted(owner.get(o, o) for o in reps)
        existing = set(targets) & frozen.keys()
        touched.update(existing)
        category = x["category"]
        reasons = []
        excluded = sorted({g for o in reps for g in conflicts[o]})
        if excluded:
            reasons.append("excluded_membership_incidence")
        if existing & protected or x["exactApprovalSubsets"]:
            reasons.append("protected_endpoint")
        if any(frozen[g]["disposition"] == "held" for g in existing):
            reasons.append("held_group")
        if category == NEG and conflicts_with_identity(ids, targets, prior, x["exactApprovalSubsets"]):
            reasons.append("distinction_inside_membership")
        other = NEG if category == POS else POS if category == NEG else None
        opposition = sorted(evidence[tuple(targets)].get(other, []))
        if opposition:
            reasons.append("opposing_recommendations")
        lines = sorted({l for t in targets for l in incident[t]})
        typed.update(lines)
        direct_lines = [l for l in lines if sorted(relations[l - 1]["triple"][::2]) == targets]
        if category == POS:
            positive[shape(reps, owner)] += 1
            if direct_lines:
                reasons.append("existing_typed_link")
            if x["assessment"]["conflictEvidenceIDs"]:
                reasons.append("authored_conflict")
            for r, s in (reps, reps[::-1]):
                if r not in owner and s in owner:
                    alternatives[r][owner[s]].append(key)
        x.update(
            frozenTargets=targets,
            endpointTargets=[owner.get(o, o) for o in reps],
            preDedupGroups=[prior.get(o) for o in ids],
            excludedGroups=excluded,
            sampledGroups=sorted(existing & reviewed),
            endpointGroups=sorted(existing),
            protectedGroups=sorted(existing & protected),
            directRelationLines=direct_lines,
            incidentRelationLines=lines,
            opposingPairKeys=opposition,
            positiveShape=shape(reps, owner) if category == POS else None,
            holds=reasons,
        )
        holds.update(reasons)
    competing = {k for k, v in alternatives.items() if len(v) > 1}
    for k in sorted(competing):
        for keys in alternatives[k].values():
            for key in keys:
                changed[key]["holds"].append("competing_targets")
                holds["competing_targets"] += 1
    emit(
        out / "extensions.jsonl",
        (
            dict(
                representative=k,
                targets={g: sorted(keys) for g, keys in sorted(v.items())},
                competing=k in competing,
            )
            for k, v in sorted(alternatives.items())
        ),
    )
    proposals = Counter()
    with (out / "proposals.jsonl").open("xb") as stream:
        for scope in scopes:
            if not scope["deltaKeys"] or scope["preOverlapState"] != auto.ACCEPTED:
                continue
            reps = sorted({projections[o]["representative"] for o in scope["occurrenceIDs"]})
            groups = sorted({owner[o] for o in reps if o in owner})
            kind = shape(reps, owner)
            proposals[kind] += 1
            reasons = sorted({reason for key in scope["deltaKeys"] for reason in changed[key]["holds"]})
            stream.write(
                workflow.live.encode(
                    dict(
                        simulationID=scope["simulationID"],
                        representatives=reps,
                        groups=groups,
                        kind=kind,
                        holds=reasons,
                        simulationState=scope["state"],
                        identityApproved=False,
                    )
                )
                + b"\n"
            )
    emit(
        out / "typed-incidence.jsonl",
        (
            dict(line=l, **relations[l - 1], sampled=tuple(relations[l - 1]["triple"]) in reviewed)
            for l in sorted(typed)
        ),
    )
    return dict(
        positiveComparisons=positive,
        eligibleScopes=proposals,
        extensionRepresentatives=len(alternatives),
        competingRepresentatives=len(competing),
        holds=holds,
        groupsTouched=len(touched),
        materializedTouched=sum(frozen[g]["disposition"] == "materialized" for g in touched),
        protectedGroups=len(touched & protected),
        sampledIdentities=len(touched & reviewed),
        sampledRelations=sum(tuple(relations[l - 1]["triple"]) in reviewed for l in typed),
        typedIncidence=Counter(relations[l - 1]["disposition"] for l in typed),
        historicalSupplementHolds=sum(
            bool(x["holds"]) for x in changed.values() if x["historicalSupplement"]
        ),
    )


def route(changed, groups, endpoints):
    """Apply the original held-identity and affirmative typed-lead screens to the delta."""
    leads = set()
    for g in groups:
        if not g["deltaKeys"] or g["preOverlapState"] == auto.ACCEPTED:
            continue
        if (
            len(g["ontologyClass"]) == 1
            and not g["modelNegativePairPresent"]
            and not g["exactApprovalSubsets"]
            and not g["evidenceInterpretation"]["demonstratedConflicts"]
            and all(endpoints.get(o, {}).get("selectedEvidence") for o in g["occurrenceIDs"])
        ):
            leads.update(k for k in g["deltaKeys"] if changed[k]["category"] == POS)
    relations = set()
    for key, x in changed.items():
        refs = workflow.affirmative_lead(x, endpoints) if x["category"] in (NEG, "abstain") else []
        if x["category"] in workflow.PRIORITY or refs:
            relations.add(key)
        x.update(
            identityReconciliationLead=key in leads,
            typedRelationLead=key in relations,
            affirmativeLiteralLeads=refs,
        )
    return leads, relations


def units_for(groups, changed, endpoints):
    """Use the historical bounded component and edge algorithms, skipping old-only work."""
    eligible = {g["simulationID"]: g for g in groups if g["preOverlapState"] == auto.ACCEPTED}
    units = []
    components = []
    for c in multi.overlap_components(list(eligible.values())):
        if c["groups"] < 2:
            continue
        gs = [eligible[k] for k in c["groupIDs"]]
        delta = [g for g in gs if g["deltaKeys"]]
        if not delta:
            continue
        component = token(c["groupIDs"])
        # Keep full neighborhoods only where an incremental comparison is present.
        edges = {tuple(changed[k]["occurrenceIDs"]) for g in delta for k in g["deltaKeys"]}
        local = [ids for ids in workflow.component_units(gs) if any(set(e) <= set(ids) for e in edges)]
        for ids in local:
            units.append(dict(occurrenceIDs=ids, origin="overlap_component", component=component))
        components.append(
            dict(
                c,
                component=component,
                deltaGroups=[g["simulationID"] for g in delta],
                units=len(local),
                spanningDeltaScopes=[
                    g["simulationID"]
                    for g in delta
                    if not any(set(g["occurrenceIDs"]) <= set(ids) for ids in local)
                ],
                outsideLocalUnits=sorted({o for e in edges for o in e} - {o for ids in local for o in ids}),
            )
        )
    identity, relations = route(changed, groups, endpoints)
    index = defaultdict(set)

    def register(start):
        """Index actual co-presence only."""
        for i in range(start, len(units)):
            for o in units[i]["occurrenceIDs"]:
                index[o].add(i)

    register(0)
    remaining = set()
    for k in relations:
        a, b = changed[k]["occurrenceIDs"]
        if not index[a] & index[b]:
            remaining.add((a, b))
    start = len(units)
    for ids in workflow.pack_edges(remaining):
        units.append(dict(occurrenceIDs=ids, origin="held_identity_or_typed_relation"))
    register(start)
    for i, u in enumerate(units):
        u.update(unitID=f"R44-W{i+1:05}", nominationPairKeys=[], coPresentDeltaKeys=[])
    for k, x in sorted(changed.items()):
        a, b = x["occurrenceIDs"]
        matches = index[a] & index[b]
        for i in sorted(matches):
            units[i]["coPresentDeltaKeys"].append(k)
        require(k not in relations or matches, "UNCOVERED_TYPED_LEAD")
        nominated = bool(matches and (k in identity or k in relations))
        if nominated:
            units[min(matches)]["nominationPairKeys"].append(k)
        x["unitIDForReview"] = units[min(matches)]["unitID"] if nominated else None
        x["coPresentUnits"] = [units[i]["unitID"] for i in sorted(matches)]
    return units, components


def body_for(ids, provenance, spec):
    """Compose the historical refresh, alias and artifact-context transformations."""
    require(2 <= len(ids) <= 12 and ids == sorted(set(ids)), "UNIT_MEMBERSHIP")
    occurrences = []
    for i, o in enumerate(ids, 1):
        e = provenance[o]["endpoint"]
        require(e["selectedEvidence"], "MISSING_QUOTE")
        occurrences.append(
            dict(
                occurrenceID=o,
                names=e["labels"],
                ontologyClass=e["ontologyClass"],
                sourceFamilies=e["sourceFamilies"],
                versions=e["versions"],
                granularity=e["granularity"],
                evidence=[
                    dict(evidenceID=f"E{i}Q{j}", text=q["literalExcerpt"])
                    for j, q in enumerate(e["selectedEvidence"], 1)
                ],
            )
        )
    body = dict(
        model=workflow.live.MODEL,
        reasoning=dict(effort="medium"),
        store=False,
        max_output_tokens=16384,
        input=workflow.live.encode(dict(occurrences=occurrences)).decode(),
        text=dict(format=dict(type="json_schema", name="alignment_hypotheses", strict=True)),
    )
    clean, aliases = workflow.clean_body(workflow.refresh_body(body, spec))
    result, sources = workflow.source_context_body(clean, aliases, provenance)
    return result, aliases, sources


def contract(pin):
    """Verify original request bytes and estimate by historical usage at each unit size."""
    old = authority(pin, workflow.ROOT, WORKFLOW)
    raw = subprocess.check_output(["git", "show", ONTOLOGY + ":" + str(workflow.SPEC)])
    require(
        run.base.digest(raw) == read(workflow.ROOT / "manifest.json")["inputHashes"][str(workflow.SPEC)],
        "ONTOLOGY_DRIFT",
    )
    spec = yaml.safe_load(raw)
    require(spec["ontology"]["version"] == "0.1.8", "ONTOLOGY_VERSION")
    provenance = indexed(old("occurrence-provenance.jsonl"))
    aliases = read(old("alias-bindings.json"))
    sources = read(old("source-artifact-bindings.json"))
    units = indexed(old("units.jsonl"), "unitID")
    sizes = {}
    frozen = set()
    for row in rows(old("requests.jsonl")):
        uid = row["custom_id"]
        ids = units[uid]["occurrenceIDs"]
        body, a, s = body_for(ids, provenance, spec)
        require((body, a, s) == (row["body"], aliases[uid], sources[uid]), "WORKFLOW_DRIFT:" + uid)
        sizes[uid] = len(ids), len(workflow.live.encode(body))
        frozen.add(tuple(ids))
    require(len(sizes) == 1795, "CONTRACT_COVERAGE")
    stats = defaultdict(Counter)
    path = pin(
        workflow.ROOT / "execution/output_file_id.jsonl",
        "c0f2d88756e7a7da44e5c28dee3f2cca7def26c4cb4ae13de983b5c78b2cacac",
    )
    for row in rows(path):
        size, n = sizes.pop(row["custom_id"])
        usage = row["response"]["body"]["usage"]
        stats[size].update(count=1, inputs=usage["input_tokens"], outputs=usage["output_tokens"], size=n)
    require(len(sizes) == 3, "BATCH_USAGE")
    return spec, stats, frozen


def prepare(out, pin, units, members, endpoints, projections):
    """Prepare only fresh contextual hypotheses, with aliases outside model input."""
    spec, stats, frozen = contract(pin)
    used = sorted({o for unit in units for o in unit["occurrenceIDs"]})
    provenance = {
        o: dict(
            occurrenceID=o,
            member=members[o],
            endpoint=endpoints[o],
            representative=projections[o]["representative"],
        )
        for o in used
    }
    emit(out / "occurrence-provenance.jsonl", provenance.values())
    inputs = outputs = 0
    seen = set()
    eligible = Counter()
    with (out / "requests.jsonl").open("xb") as stream:
        for unit in units:
            ids = unit["occurrenceIDs"]
            require(tuple(ids) not in frozen | seen and unit["coPresentDeltaKeys"], "REDISPATCH")
            seen.add(tuple(ids))
            body, aliases, sources = body_for(ids, provenance, spec)
            unit.update(aliases=aliases, sources=sources, bodySha256=token(body))
            stream.write(
                workflow.live.encode(
                    dict(custom_id=unit["unitID"], method="POST", url="/v1/responses", body=body)
                )
                + b"\n"
            )
            eligible.update({r["name"] for r in json.loads(body["input"])["allowedPredicates"]})
            stat = stats[len(ids)]
            inputs += len(workflow.live.encode(body)) * stat["inputs"] / stat["size"]
            outputs += stat["outputs"] / stat["count"]
    workflow.live.save(out / "alias-bindings.json", {u["unitID"]: u.pop("aliases") for u in units})
    workflow.live.save(out / "source-artifact-bindings.json", {u["unitID"]: u.pop("sources") for u in units})
    emit(out / "units.jsonl", units)
    return dict(
        occurrences=len(used),
        requests=len(units),
        requestsByOrigin=Counter(u["origin"] for u in units),
        sizes=Counter(str(len(u["occurrenceIDs"])) for u in units),
        predicateAvailability=eligible,
        estimatedInputTokens=round(inputs),
        estimatedOutputTokens=round(outputs),
        estimatedBatchUSD=round((inputs * 1.25 + outputs * 5) / 1e6, 4),
        ontologyCommit=ONTOLOGY,
    )


def build(out, pin):
    """Keep frozen decisions independent of an incremental A/B simulation and review package."""
    for module in (triage, auto, multi, workflow, workflow.pilot, triage.referents):
        pin(Path(module.__file__).resolve().relative_to(run.ROOT))
    pin(Path(__file__).resolve().relative_to(run.ROOT))
    members, projections = population(pin)
    original, pairs, changed, decisions, endpoints, bindings = recommendations(pin, projections)
    groups = simulate(
        out, pin, members, projections, original, pairs, changed, decisions, endpoints, bindings
    )
    impact = reconcile(out, pin, projections, pairs, changed, groups)
    units, components = units_for(groups, changed, endpoints)
    require(
        all(projections[o]["origin"] == "historical" for c in components for o in c["outsideLocalUnits"]),
        "NEW_OVERLAP_ENDPOINT_MISSING",
    )
    work = prepare(out, pin, units, members, endpoints, projections)
    require(
        len(units) <= run.batch.MAX_REQUESTS
        and (out / "requests.jsonl").stat().st_size <= run.batch.MAX_BYTES,
        "BATCH_SIZE",
    )
    emit(
        out / "endpoint-provenance.jsonl",
        (endpoints[o] for o in sorted({o for x in changed.values() for o in x["occurrenceIDs"]})),
    )
    emit(out / "components.jsonl", components)
    emit(out / "pair-routing.jsonl", (changed[k] for k in sorted(changed)))
    emit(
        out / "review-flags.jsonl",
        (
            dict(
                pairKeySha256=k,
                holds=x["holds"],
                groups=x["endpointGroups"],
                opposingPairKeys=x["opposingPairKeys"],
                directRelationLines=x["directRelationLines"],
            )
            for k, x in sorted(changed.items())
            if x["holds"]
        ),
    )
    emit(
        out / "review-bindings.jsonl", (bindings[k] for k in sorted({x["unitID"] for x in changed.values()}))
    )
    delta = [g for g in groups if g["deltaKeys"]]
    eligible = [g for g in delta if g["preOverlapState"] == auto.ACCEPTED]
    return dict(
        version="incremental-reconciliation/1.0.0",
        extendedOnlyDistinctions=sum(x["historicalSupplement"] for x in changed.values()),
        flaggedComparisons=sum(bool(x["holds"]) for x in changed.values()),
        categories=Counter(x["category"] for x in changed.values()),
        pool=Counter(x["category"] for x in pairs.values()),
        impact=impact,
        workload=work,
        deltaScopes=Counter(g["state"] for g in delta),
        components=len(components),
        coveredOverlapScopes=sum(
            any(set(g["occurrenceIDs"]) <= set(u["occurrenceIDs"]) for u in units)
            for g in eligible
            if g["state"] == auto.HELD
        ),
        identityLeads=sum(x["identityReconciliationLead"] for x in changed.values()),
        deferredIdentityLeads=sum(
            x["identityReconciliationLead"] and not x["unitIDForReview"] for x in changed.values()
        ),
        typedLeads=Counter(x["category"] for x in changed.values() if x["typedRelationLead"]),
        identityApprovals=0,
        providerCalls=0,
    )


if __name__ == "__main__":
    review.cache.cli(DEST, build)
