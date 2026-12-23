"""Read-only R4.1 checks of historical decisions, sources and confirmatory bindings."""
from collections import Counter
from pathlib import Path

from src.annotation.alignment_review import confirmatory as evaluation
from src.evaluation import publications_order55 as r3
from src.evaluation import step14_materialization as production
from src.evaluation.build_step13_pre_alignment import read, require
from src.evaluation.step14_semantic_candidates import token
from src.evaluation.publications_order55 import rows

ALIGN = r3.HIST / "alignment"
EVAL = evaluation.ROOT
RESULTS = EVAL.parent / "confirmatory-results/v1"
PROD = production.ROOT
FROZEN = {
    PROD / "manifest.json": "ee99da268cb9fb0dcabdbcd1b76af24012bac4f15642fec45cf6b02c4f9fd422",
    RESULTS
    / "quality-review-v1/input-hashes.json": "02fd56b791c11a1dd890a2b632d7a1810e2a27475826aa6230c124a4071ae7a6",
    RESULTS / "initial.json": "4e2a3288eaeb097c067844938498228c7484bbf37c66419d335a5c68ec46411a",
    RESULTS / "revised.json": "fec04bb5c813e33227e60013f2cff67764b51249329f6d50aa54c25fabc1cbc5",
    EVAL / "private/Reviewer-1.json": "c696a40ce8022d13f84ec8f035d9c55527a50ab08de11ee6bbfd51c3b76df93e",
    EVAL / "private/Reviewer-2.json": "e6e884b294eb8ea0b030240da2a9cb86bf66e7672ff202c489491549fff0214c",
    EVAL / "private/Reviewer-3.json": "0702e4dd80ac6214caf7a86f67fcec8e41da7552ce2670018e80e33bfe087001",
}


def evidence_index():
    """Index the frozen line, record and individual evidence hashes."""
    return {
        r["occurrenceID"]: (
            line,
            token(r),
            {f"/evidenceReferences/{i}": token(e) for i, e in enumerate(r["evidenceReferences"])},
        )
        for line, r in enumerate(rows(r3.prep.OUTPUT / "occurrences.jsonl"), 1)
    }


def witness(index, oid, source, pointer, h):
    """Require the original occurrence line and literal evidence record."""
    line, record, spans = index[oid]
    require(
        source["file"] == str(r3.prep.OUTPUT / "occurrences.jsonl")
        and source["line"] == line
        and source["recordSha256"] == record
        and spans[pointer] == h,
        "EVIDENCE_DRIFT",
    )


def samples(pin, frames, reps, index):
    """Join frozen sample aliases without drawing samples or reanalyzing outcomes."""
    hashes = read(RESULTS / "quality-review-v1/input-hashes.json")
    design = read(pin(EVAL / "private/design.json", hashes["design"]))
    for file, h in design["inputHashes"].items():
        pin(Path(file), h)
    for file, h in hashes["exports"].items():
        pin(RESULTS / "inputs" / file, h)
    maps = {}
    for name, expected in design["reviewers"].items():
        pin(EVAL / (name + ".zip"), expected["zip"])
        cross = read(EVAL / "private" / (name + ".json"))
        require(
            cross["packageSha256"] == expected["package"]
            and cross["frameManifestSha256"] == hashes["frameManifest"] == r3.FROZEN,
            "PACKAGE_DRIFT",
        )
        maps.update({(name, k): v for k, v in cross["cases"].items()})
    counts = Counter()
    seen = set()
    for row in design["assignments"]:
        m = maps.pop((row["reviewer"], row["case"]))
        key = row["frameKey"]
        identity = isinstance(key, str)
        k = key if identity else tuple(key)
        f = frames[k]
        require(
            k not in seen
            and row["phase"] == ("Identity" if identity else "Typed relation")
            and m["frameKey"] == key
            and m["frameRecordSha256"] == token(f)
            and (
                m["sourceRecords"] == f["sourceRecords"] if identity else m["directedSupport"] == f["support"]
            ),
            "SAMPLE_BINDING",
        )
        seen.add(k)
        if identity:
            require(list(m["representatives"].values()) == f["occurrenceIDs"], "SAMPLE_MEMBERSHIP")
        for ext in m["extractions"].values():
            oid = ext["occurrenceID"]
            require(
                reps[oid] == ext["representativeID"] == m["representatives"][ext["displayAlias"]],
                "SAMPLE_ALIAS",
            )
            for ev in ext["evidence"]:
                witness(index, oid, ext["source"], ev["pointer"], ev["recordSha256"])
        counts[row["phase"]] += 1
    require(not maps and len(seen) == 240, "SAMPLE_COVERAGE")
    return counts


def decisions(groups, relations, reps, index):
    """Check production membership, directed roles, held endpoints and label decisions in place."""
    summary = production.verify()
    decisions = list(rows(PROD / "quality-decisions.jsonl"))
    require(decisions == list(production.reviewed_findings()), "QUALITY_AUTHORITY")
    labels = {}
    held = set()
    removed = set()
    endpoints = {g["groupID"] for g in groups} | set(reps.values())
    for r in decisions:
        t = r["target"]
        k = t if isinstance(t, str) else tuple(t)
        action = r["disposition"]
        require(set(r["affected"]) <= endpoints, "QUALITY_ENDPOINT")
        if action in ("abstain", "hold_group", "hold_unresolved"):
            held.add(k)
        elif action == "remove_relation":
            removed.add(k)
        elif action == "refine_preferred_label":
            (ref,) = r["affected"]
            label = r["finding"]["proposedPreferredLabel"]
            require(labels.setdefault(ref, label) == label, "LABEL_CONFLICT")
        for b in r["citations"].values():
            witness(index, b["occurrence"], b["source"], b["pointer"], b["evidenceRecordSha256"])
    canonical = {}
    for g, p in zip(groups, rows(PROD / "groups.jsonl"), strict=True):
        gid = g["groupID"]
        require(
            gid == p["group"]
            and g["occurrenceIDs"] == p["members"]
            and g["authority"] == p["authority"]
            and (gid in held) == (p["disposition"] == "held"),
            "PRODUCTION_GROUP",
        )
        if gid not in held:
            require(p["canonical"] == "step14-canonical:" + token(sorted(p["members"])), "CANONICAL_DRIFT")
            canonical[gid] = p["canonical"]
    for r, p in zip(relations, rows(PROD / "relations.jsonl"), strict=True):
        a, role, b = triple(r)
        state = (
            "removed"
            if triple(r) in removed
            else "held_incident"
            if {a, b} & held
            else "held_review"
            if triple(r) in held
            else "materialized"
        )
        require(tuple(p["triple"]) == triple(r) and p["disposition"] == state, "PRODUCTION_RELATION")
    targets = {canonical.get(k, k): v for k, v in labels.items()}
    require(
        {
            n["id"]: n.get("preferredLabel")
            for n in read(PROD / "snapshot.json")["nodes"]
            if n["id"] in targets
        }
        == targets,
        "LABEL_DRIFT",
    )
    return dict(summary=summary, quality=Counter(r["disposition"] for r in decisions))


def triple(r):
    """Keep directed sample keys in their original order."""
    return r["subject"], r["predicate"], r["object"]


def verify(pin, reps):
    """Bind every protected original membership and frozen frame to the extended crosswalk."""
    for path, h in FROZEN.items():
        pin(path, h)
    parent = read(pin(r3.HIST / "manifest.json", r3.FROZEN))
    for name, h in parent["outputHashes"].items():
        pin(r3.HIST / name, h)
    for name, h in parent["inputHashes"].items():
        if "final-alignment/" in name or "referent-groups/" in name:
            pin(Path(name), h)
    index = evidence_index()
    approvals = {
        r["decisionID"]: r
        for r in rows(Path("docs/evaluation/study2_step14_identity_approvals_batch01.jsonl"))
    }
    for r in rows(ALIGN / "historical-approvals.jsonl"):
        a = approvals.pop(r["groupID"])
        require(
            r["approval"] == a and sorted(a["occurrenceIDs"]) == sorted(r["occurrenceIDs"]), "APPROVAL_DRIFT"
        )
        pin(Path(a["audit"]["file"]), a["audit"]["sha256"])
    require(not approvals, "UNBOUND_APPROVAL")
    originals = {
        (name, r["groupID"]): r
        for name in (production.d.AUTO, production.d.HIST)
        for r in rows(r3.HIST.parents[1] / "final-alignment/v1" / name)
    }
    dispositions = Counter()
    for g in rows(ALIGN / "identity-dispositions.jsonl"):
        members = set()
        for s in g["sourceRecords"]:
            prior = originals.pop((s["frame"], s["groupID"]))
            require(
                token(prior) == s["recordSha256"] and prior["occurrenceIDs"] == s["originalMembers"],
                "ORIGINAL_GROUP",
            )
            members.update(reps[k] for k in s["originalMembers"])
        require(members == set(g["occurrenceIDs"]), "MEMBERSHIP_CHANGED")
        dispositions[g["disposition"]] += 1
    require(not originals, "GROUP_COVERAGE")
    auto = list(rows(ALIGN / production.d.AUTO))
    protected = list(rows(ALIGN / "historical-projections.jsonl"))
    groups = auto + protected
    owners = {o: g["groupID"] for g in groups for o in g["occurrenceIDs"]}
    relations = list(rows(ALIGN / production.d.REL))
    for r in relations:
        evaluation.projected.validate_sides(r, reps, owners)
        for s in r["support"]:
            for e in s["evidence"]:
                b = e["binding"]
                ref = b["quote"]["reference"]
                witness(
                    index, b["occurrenceID"], b["source"], ref["jsonPointer"], ref["evidenceRecordSha256"]
                )
    provenance = {m["occurrenceID"]: m for m in rows(ALIGN / "occurrence-provenance.jsonl")}
    evaluation.projected.review.selected_originals(provenance)
    require(set(owners) <= provenance.keys(), "MEMBER_EVIDENCE")
    frames = {r["groupID"]: r for r in auto}
    frames.update({triple(r): r for r in relations})
    return dict(
        automatic=len(auto),
        protected=len(protected),
        typed=len(relations),
        identityDispositions=dispositions,
        sample=samples(pin, frames, reps, index),
        production=decisions(groups, relations, reps, index),
    )
