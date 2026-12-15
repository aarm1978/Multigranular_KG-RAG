"""Bounded prospective Step 15 source assertions from frozen accepted occurrences."""
from __future__ import annotations

from collections import Counter, defaultdict
import re
from urllib.parse import urlsplit

from src.assembly import provenance
from src.evaluation.step14_extraction_duplicates import Signatures, Sources
from src.evaluation.step14_semantic_candidates import token
from src.evaluation.step14_identity_preview import require
from src.extraction.deterministic.extract_ciroh_hub import (
    extract_hydroshare_resource_id,
    normalize_github_repo_url,
)
from src.extraction.deterministic.extract_publication import make_tool_id, normalize_doi

POLICY = "study2-source-links/1"
HUB = "ciroh_hub"
OWNERS = {
    HUB: "DocumentationPage",
    "github": "Repository",
    "hydroshare": "DatasetResource",
    "publications": "Paper",
}
SCOPE = {
    HUB: {
        "Tool": "D-26",
        "Concept": "C-DC08",
        "DatasetMention": "C-DC25",
        "DatasetResource": "C-DC25",
        "Repository": "D-26",
    },
    "github": {"Repository": "D-26", "Tool": "C-C22", "DatasetResource": "D-26"},
    "hydroshare": {"Variable": "D-26"},
}
# Reviewed native record hashes, never a general authorization for Procedure or Paper.
REVIEW = {
    "ecd04560f9ea741a05ebb89b775d7c5a19721207f0f64cd7c40242aa1eff1a00": ("Procedure", "e-page-jupyter"),
    "86bc84c58d0ccc51e37a68a858169669ac19150e2af1e4d18b3089a2db7f6052": ("Procedure", "hp-linux"),
    "e3f06683484ba018582a49c198bd5d3b591599251ea0ddbea781e2af4a861ed0": ("Procedure", "has-procedure-multi"),
    "87bc1eed3c54eb4c909e33db5a7cc4e37bec2b3df3f3932984dff54ed5ac944d": ("Paper", None),
}


def literal(value: str, quotes: list[str]) -> bool:
    """Reject identifier prefixes and embedded substrings."""
    pattern = r"(?<![\w.-])" + re.escape(value) + r"(?=$|[\s<>\x60\[\]()\"']|[.,;:!](?:\s|$))"
    return any(re.search(pattern, q, re.I) for q in quotes)


def reference(family: str, candidate: dict, quotes: list[str]) -> str | None:
    """Require a target-specific literal, never an arbitrary link in the same passage."""
    cls = candidate["class"]
    exact = candidate.get("exactIdentifier")
    if exact:
        require(any(exact in q for q in quotes), "UNBOUND_IDENTIFIER")
    if cls not in ("Repository", "DatasetResource"):
        return None
    if cls == "DatasetResource":
        require(exact, "MISSING_DATASET_IDENTIFIER")
    if exact and literal(exact, quotes):
        url = urlsplit(exact)
        web = url.scheme in ("http", "https") and url.hostname and not re.search(r"\s", exact)
        if cls == "DatasetResource":
            if family == "github" and (web or normalize_doi(exact)):
                return "C-C19"
            if family == HUB and extract_hydroshare_resource_id(exact):
                return "C-DC15"
        elif web:
            if family == "github" and (
                url.hostname not in ("github.com", "www.github.com") or normalize_github_repo_url(exact)
            ):
                return "C-C27"
            if normalize_github_repo_url(exact):
                return "C-DC14"
    if family == HUB and cls == "DatasetResource" and exact:
        for quote in quotes:
            for link in re.findall(r"https?://[^\s<>()]+", quote):
                if extract_hydroshare_resource_id(link) == exact:
                    return "C-DC15"
    if cls == "Repository":
        # Bind quoted repository subpaths only to the same normalized target.
        name = re.sub(r"\s+(?:repository|repo)$", "", candidate["label"], flags=re.I).strip()
        for quote in quotes:
            for link in re.findall(r"https?://[^\s<>()]+", quote):
                canonical = normalize_github_repo_url(link.rstrip(".,;"))
                if canonical and exact and canonical == normalize_github_repo_url(exact):
                    return "C-DC14" if family == HUB else "C-C27"
        if not exact and name:
            # A labelled Markdown link binds its own target, unlike an adjacent URL.
            targets = {
                normalize_github_repo_url(link)
                for q in quotes
                for link in re.findall(r"\[" + re.escape(name) + r"\]\((https?://[^\s()]+)\)", q, re.I)
            }
            if len(targets) == 1 and None not in targets:
                return "C-DC14" if family == HUB else "C-C27"
    if family == "github" and cls == "Repository":
        # An accepted Repository may have a prose name without any global identifier.
        prose = [re.sub(r"https?://\S+", " ", q) for q in quotes]
        if name and literal(name, prose):
            return "C-C27"
    return None


def prior(view: dict, native: dict, owner: str, reviewed: str | None) -> list[dict]:
    """Keep target-specific decisions and any reviewed misdirected parent assertion separate."""
    decisions = {d["candidateID"]: d for d in view["decisions"]}
    result = []
    for check in view["originalReplay"]["validationResult"]["candidateChecks"]:
        if check["kind"] != "edge":
            continue
        edge = check["originalCandidate"]
        cid = check["candidateID"]
        source = (check.get("resolvedSource") or {}).get("endpointID")
        target = (check.get("resolvedTarget") or {}).get("endpointID")
        same = (
            target == native["resolvedEndpoint"]["endpointID"]
            or (edge.get("target") or {}).get("referenceID") == native["candidateID"]
        )
        if cid == reviewed or same:
            result.append(
                dict(
                    candidateID=cid,
                    relation=edge.get("relation"),
                    source=source,
                    target=target,
                    samePair=same and source in (None, owner),
                    decision=decisions.get(cid),
                    disposition=check.get("disposition"),
                )
            )
    return result


def occurrence(entry: dict, sources: Sources, profiles: dict, reps: dict, target: str) -> dict | None:
    """Rebind a v2 native occurrence to its request owner and original documentary coordinates."""
    row = entry["record"]
    family = row["provenance"]["family"]
    if family not in SCOPE:
        return None
    native = row["nativeRecord"]
    endpoint = native["resolvedEndpoint"]
    cls = endpoint["class"]
    digest = row["nativeRecordSha256"]
    review = REVIEW.get(digest)
    if cls not in SCOPE[family] and not review:
        return None
    if endpoint.get("identityScope") != "source_local_no_global_equivalence":
        return None
    original = entry["original"]
    candidate = native["originalCandidate"]
    require(
        original == row["graphID"] == endpoint["endpointID"] == native["sourceLocalCandidateID"]
        and reps[original] == target
        and candidate["class"] == cls
        and endpoint["inventoryId"] == candidate["inventoryId"] in profiles[family]["entities"]
        and endpoint.get("exactIdentifier") == candidate.get("exactIdentifier"),
        "LOCAL_BINDING:" + original,
    )
    spans = provenance.native(row, sources, sources.pin)["spans"]
    require(spans == entry["spans"], "SPAN_DRIFT:" + original)
    owner = spans[0][0][1]
    require(all(s[0][:2] == [family, owner] for s in spans), "MIXED_OWNERS")
    pr = row["provenance"]
    view = sources.owner(pr["path"], pr["sha256"])[pr["requestID"]]
    require(native in view["projection"]["nodes"], "UNACCEPTED_OCCURRENCE:" + original)
    history = prior(view, native, owner, review[1] if review else None)
    evidence = native["boundEvidence"]
    support = dict(
        authority=entry["authority"],
        mapping=entry["mapping"],
        original=original,
        originalOwner=owner,
        provenance=pr,
        nativeRecordSha256=digest,
        candidateID=native["candidateID"],
        evidence=evidence,
        spans=spans,
        identifier=endpoint.get("exactIdentifier"),
        prior=history,
    )
    result = dict(family=family, source=reps[owner], target=target, targetClass=cls, support=support)
    if review:
        require(family == HUB and review[0] == cls, "REVIEW_DRIFT")
        if cls == "Paper":
            return dict(result, inventoryId="C-DC26", reason="NO_PUBLICATION_LINK_DOI_OR_CITATION")
        require(
            any(h["candidateID"] == review[1] and not h["samePair"] and h["target"] for h in history),
            "PROCEDURE_HISTORY_DRIFT",
        )
        return dict(result, inventoryId="C-DC20")
    fallback = SCOPE[family][cls]
    strong = reference(family, candidate, [e["evidenceText"] for e in evidence])
    if strong in ("C-C27", "C-DC14") and not endpoint.get("exactIdentifier"):
        support["quotedNameCandidate"] = candidate["label"]
    return dict(result, inventoryId=strong or fallback, fallback=fallback if strong else None)


def declarations(entry: dict, reps: dict, target: str, papers: dict):
    """Preserve each N10 declaration, including repeated declarations from a single Paper."""
    node = entry["record"]
    if node.get("identityRegime") != "software_doi" or node["class"] != "Tool":
        return
    attrs = node["attributes"]
    doi = attrs["doi"]
    require(
        doi
        and normalize_doi(doi) == doi
        and node["id"] == entry["original"] == make_tool_id(doi)
        and reps[node["id"]] == target
        and node["inventoryId"] == "A-DOM02"
        and node["curationStatus"] == "referenced"
        and attrs["referenceStub"] is True
        and attrs["canonicalArtifactId"] == "https://doi.org/" + doi
        and attrs["sourceDeclarations"],
        "N10_BINDING:" + target,
    )
    for i, d in enumerate(attrs["sourceDeclarations"]):
        artifact = d["sourceArtifact"]
        owner = entry["declaringPapers"][artifact]
        require(
            owner == papers[artifact]
            and d["phaseAField"]
            and d["evidenceText"].strip()
            and normalize_doi(d.get("doi") or d.get("identifierValue")) == doi
            and literal(doi, [d["evidenceText"]]),
            "DECLARATION_DRIFT:" + target + ":" + str(i),
        )
        yield dict(
            family="publications",
            source=reps[owner],
            target=target,
            targetClass="Tool",
            inventoryId="C-P31",
            support=dict(
                authority=entry["authority"],
                original=node["id"],
                mapping=entry["mapping"],
                originalOwner=owner,
                identifier=doi,
                declarationIndex=i,
                evidence=[d],
            ),
        )


def plan(graph: dict, candidates: list[dict], signatures: Signatures, weaker: dict) -> tuple:
    """Apply precedence per pair before allocating stable IDs, independent of degree."""
    classes = {n["id"]: n["class"] for n in graph["nodes"]}
    pairs = defaultdict(dict)
    ids = set()
    for e in graph["edges"]:
        a, p, b = e["source"], e["relation"], e["target"]
        require(p not in pairs[a, b], "AMBIGUOUS_TRIPLE")
        pairs[a, b][p] = e["id"]
        ids.add(e["id"])
    before = set(classes).difference(x for pair in pairs for x in pair)
    counts = defaultdict(Counter)
    added = []
    held = defaultdict(set)
    for c in candidates:
        for h in c["support"].get("prior", []):
            if h["samePair"] and (h["decision"] or {}).get("disposition") != "accepted":
                held[c["source"], c["target"]].add(h["relation"])
    # Stronger references first, specialized mentions next, generic parents last.
    def order(c):
        """Use support content to break ties between independently authorized records."""
        pred = signatures.sigs[c["inventoryId"]]["name"]
        return (pred == "mentions", pred.startswith("mentions"), c["source"], c["target"], token(c))

    delta = []
    for c in sorted(candidates, key=order):
        a, b = c["source"], c["target"]
        sig = c["inventoryId"]
        pred = signatures.sigs[sig]["name"]
        row = dict(c)
        if pred in held[a, b] and pred not in pairs.get((a, b), {}):
            if c.get("fallback"):
                row["withheld"] = sig
                sig = row["inventoryId"] = c["fallback"]
                pred = signatures.sigs[sig]["name"]
            if pred in held[a, b]:
                row["reason"] = "PRIOR_HOLD_OR_REJECTION"
        require(
            a != b
            and classes.get(b) == c["targetClass"]
            and classes.get(a) == OWNERS[c["family"]]
            and signatures.valid(sig, pred, classes[a], classes[b]),
            "SOURCE_SIGNATURE:" + a + ":" + b,
        )
        require(
            c["support"]["evidence"] and all(e["evidenceText"].strip() for e in c["support"]["evidence"]),
            "EMPTY_SOURCE_EVIDENCE",
        )
        row.update(relation=pred, rule=c["family"] + ":" + c["targetClass"] + ":" + sig)
        forward = pairs.get((a, b), {})
        reverse = pairs.get((b, a), {})
        blockers = []
        if pred == "mentions":
            blockers = [eid for side in (forward, reverse) for p, eid in side.items() if p != "mentions"]
        elif pred in ("mentionsDataset", "referencesDataset", "mentionsTool", "referencesRepository"):
            stronger = {
                "mentionsDataset": {"referencesDataset", "usesDataset", "describesDataset"},
                "referencesDataset": {"usesDataset"},
                "mentionsTool": {"usesTool"},
                "referencesRepository": {"dependsOnRepository", "forkedFrom", "archivedAs"},
            }[pred]
            if classes[a] == "Paper":
                stronger = {weaker[pred]}
            blockers = [eid for p, eid in forward.items() if p in stronger]
        if row.get("reason"):
            row.update(disposition="unresolved")
        elif blockers:
            row.update(disposition="suppressed", blockedBy=sorted(blockers))
        elif pred in forward:
            row.update(disposition="reused", edgeID=forward[pred])
        else:
            eid = "step15:source:" + token([POLICY, a, pred, b])
            require(eid not in ids, "SOURCE_ID_COLLISION")
            ids.add(eid)
            pairs[a, b][pred] = eid
            added.append(dict(id=eid, source=a, target=b, relation=pred, inventoryId=sig))
            row.update(disposition="added", edgeID=eid)
        counts[row["rule"]][row["disposition"]] += 1
        delta.append(row)
    after = before.difference(x for e in added for x in (e["source"], e["target"]))
    scoped = {(r["source"], r["target"]) for r in delta}
    direct = {(r["source"], r["target"]) for r in delta if "edgeID" in r}
    return (
        added,
        delta,
        dict(
            byRule=dict(counts),
            isolatesBefore=len(before),
            isolatesAfter=len(after),
            remainingIsolates=sorted(after),
            scopedPairs=len(scoped),
            supportedPairs=len(direct),
            unresolvedRecords=[
                dict(line=i, source=r["source"], target=r["target"], reason=r["reason"])
                for i, r in enumerate(delta, 1)
                if r["disposition"] == "unresolved"
            ],
            withoutDirectPolicySupport=sorted([list(k) for k in scoped - direct]),
            unresolvedCases=sum(r["disposition"] == "unresolved" for r in delta),
        ),
    )
