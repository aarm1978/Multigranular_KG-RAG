"""Offline evidence joins for the Step 15 assembly. Never infer evidence from adjacency."""
from __future__ import annotations

from pathlib import Path

from src.evaluation import step14_deduplicated_alignment as dedup
from src.evaluation import step14_materialization as production
from src.evaluation.step14_extraction_duplicates import Sources, digest
from src.evaluation.step14_identity_preview import require
from src.evaluation.step14_semantic_candidates import token
from src.extraction.llm.coderepos import purpose_validation as purposes


def deterministic(record: dict, family: str, papers: dict) -> dict:
    """Resolve a Phase B declaration, including all original bibliographic owners."""
    evidence = record["evidence"]
    require(
        all(evidence.get(k) for k in ("sourceArtifact", "sourceLocation", "evidenceText")),
        "MISSING_DETERMINISTIC_EVIDENCE",
    )
    result = dict(family=family, record=record)
    if family == "publications":
        declarations = record.get("attributes", {}).get("sourceDeclarations", [])
        if record.get("class") == "Tool" and record.get("curationStatus") == "referenced":
            require(declarations, "MISSING_REFERENCE_DECLARATION")
        owners = {}
        for item in declarations:
            require(item["phaseAField"] and item["evidenceText"], "EMPTY_DECLARATION")
            artifact = item["sourceArtifact"]
            require(artifact in papers, "UNRESOLVED_DECLARING_PAPER:" + artifact)
            owners[artifact] = papers[artifact]
        result["declaringPapers"] = owners
    return result


def native(row: dict, sources: Sources, pin) -> dict:
    """Bind a native record to its own literal evidence or frozen vocabulary entry."""
    record, pr = row["nativeRecord"], row["provenance"]
    require(token(record) == row["nativeRecordSha256"], "NATIVE_RECORD_DRIFT")
    if pr.get("origin") == "controlled_vocabulary_seed":
        authority = pin(Path(pr["authority"]))
        require(
            authority == Path("src/extraction/llm/coderepos/purpose_validation.py")
            and row["kind"] == "nodes"
            and row["graphID"] == record["nodeID"]
            and (record["categoryKey"], record["label"], record["definition"]) in purposes.CATEGORIES
            and all(
                pr[k] == record[k] == value
                for k, value in (
                    ("contractID", purposes.CONTRACT),
                    ("schemeID", purposes.SCHEME),
                    ("schemeVersion", purposes.VERSION),
                )
            ),
            "VOCABULARY_DRIFT",
        )
        return dict(record=row, category=record["categoryKey"], vocabulary=pin.ref(authority))
    evidence = record.get("evidenceOccurrences", record.get("boundEvidence"))
    require(evidence, "MISSING_NATIVE_EVIDENCE")
    return dict(record=row, spans=[sources.span(e, pr) for e in evidence])


def derived(row: dict, sources: Sources, owners: dict, version: str) -> dict:
    """Resolve explicit derivation bindings, preserving paired spans and request boundaries."""
    pr, evidence = row["provenance"], row["evidence"]
    require(
        row["derivationVersion"] == version and row["disposition"] in ("emitted", "duplicate") and evidence,
        "INVALID_DERIVATION",
    )
    if "constructionInputs" in pr:
        sha = pr["ownerReportSha256"]
        spans, bound = [], []
        for part in pr["constructionInputs"]:
            assertion = part["assertion"]
            view = sources.owner(owners[sha], sha)[part["requestID"]]
            require(
                view["projectionSha256"] == part["requiredAcceptedProjectionSha256"]
                and assertion in view["derivedConstructionInput"]["assertions"]
                and assertion["boundEvidence"],
                "CONSTRUCTION_INPUT_DRIFT",
            )
            for e in assertion["boundEvidence"]:
                bound.append(e)
                spans.append(
                    sources.span(
                        e,
                        dict(
                            family=e["artifactFamily"],
                            path=owners[sha],
                            sha256=sha,
                            requestID=part["requestID"],
                        ),
                    )
                )
        require(bound == evidence, "DERIVED_EVIDENCE_DRIFT")
    elif row["rule"] == "D26-discourse":
        spans = [
            {role: sources.span(pair[role + "Evidence"], pr[role]) for role in ("discourse", "entity")}
            for pair in evidence
        ]
    else:
        spans = [sources.span(e, pr) for e in evidence]
    return dict(record=row, spans=spans)


class Alignment:
    """Read only pinned decisions, original memberships and directed citation witnesses."""

    def __init__(self, pin, frames: Path, representatives: dict, groups: dict):
        """Index the subset of candidate records needed for the frozen frames."""
        self.groups = groups
        self.pin = pin
        self.reps = representatives
        self.originals = {}
        self.decisions = {}
        for name in (dedup.AUTO, dedup.HIST):
            for group in dedup.rows(pin(frames / name)):
                self.originals[group["groupID"]] = group
        self.frames = {}
        for name in (dedup.AUTO, "historical-projections.jsonl", dedup.REL):
            path = pin(dedup.ROOT / "alignment" / name)
            self.frames[str(path)] = list(dedup.rows(path))
        self.members = {
            r["occurrenceID"]: r
            for r in dedup.rows(pin(dedup.ROOT / "alignment/occurrence-provenance.jsonl"))
        }
        self.occurrences = {}
        path = pin(dedup.CANDIDATES / "occurrences.jsonl")
        for line, row in enumerate(dedup.rows(path), 1):
            oid = row["occurrenceID"]
            if self.reps[oid] in self.members:
                self.occurrences[oid] = (
                    dict(file=str(path), line=line, recordSha256=token(row)),
                    row["evidenceReferences"],
                )

    def frame(self, row: dict) -> dict:
        """Dereference a one-based production ledger pointer."""
        ref = row["source"]
        require(ref["line"] > 0, "INVALID_FRAME_LINE")
        return self.frames[ref["file"]][ref["line"] - 1]

    def group(self, row: dict) -> dict:
        """Check the approved projection against every original group and member."""
        frame = self.frame(row)
        require(
            (frame["groupID"], frame["occurrenceIDs"], frame["authority"])
            == (row["group"], row["members"], row["authority"])
            and frame["sourceRecords"],
            "GROUP_FRAME_DRIFT",
        )
        for ref in frame["sourceRecords"]:
            original = self.originals[ref["groupID"]]
            require(
                token(original) == ref["recordSha256"]
                and original["decisionEvidence"]
                and original["occurrenceIDs"] == ref["originalMembers"]
                and sorted({self.reps[o] for o in ref["originalMembers"]}) == row["members"],
                "ORIGINAL_GROUP_DRIFT",
            )
            for pointer in original["decisionEvidence"]:
                path = self.pin(Path(pointer["file"]))
                if path not in self.decisions:
                    self.decisions[path] = list(dedup.rows(path))
                decision = self.decisions[path][pointer["line"] - 1]
                ids = decision.get("assessment", decision)["occurrenceIDs"]
                require(
                    pointer["line"] > 0 and set(ids) == set(original["occurrenceIDs"]),
                    "IDENTITY_DECISION_DRIFT",
                )
        for oid in row["members"]:
            source, evidence = self.occurrences[oid]
            member = self.members[oid]
            require(
                member["originalReference"] == source
                and evidence
                and member["evidencePointers"]
                == [
                    dict(jsonPointer=f"/evidenceReferences/{i}", recordSha256=token(e))
                    for i, e in enumerate(evidence)
                ],
                "MEMBER_EVIDENCE_DRIFT:" + oid,
            )
        return dict(record=row, frame=frame)

    def citation(self, binding: dict) -> dict:
        """Resolve a typed witness or quality citation at its original coordinates."""
        quote = binding.get("quote")
        if quote:
            oid = binding["occurrenceID"]
            pointer = quote["reference"]["jsonPointer"]
            expected = quote["reference"]["evidenceRecordSha256"]
            start, end = quote["quoteStart"], quote["quoteEnd"]
        else:
            oid = binding["occurrence"]
            pointer = binding["pointer"]
            expected = binding["evidenceRecordSha256"]
            start, end = binding["start"], binding["end"]
        source, evidence = self.occurrences[oid]
        i = int(pointer.split("/")[-1])
        require(
            i >= 0
            and pointer == f"/evidenceReferences/{i}"
            and all(binding["source"][k] == v for k, v in source.items()),
            "CITATION_SOURCE_DRIFT",
        )
        e = evidence[i]
        text = e["evidenceText"]
        require(token(e) == expected and 0 <= start < end <= len(text), "CITATION_RANGE_DRIFT")
        if quote:
            require(
                digest(text) == quote["fullQuoteSha256"] and text[start:end] == quote["literalExcerpt"],
                "CITATION_TEXT_DRIFT",
            )
        return dict(original=oid, representative=self.reps[oid], evidence=e, start=start, end=end)

    def review(self, decisions: list[dict]) -> list[dict]:
        """Keep review references separate from the assertion's own citations."""
        return [
            dict(record=row, citations={k: self.citation(v) for k, v in row["citations"].items()})
            for row in decisions
        ]

    def relation(self, row: dict, canonical: dict, signatures, classes: dict) -> dict:
        """Retain the full prediction as assertion support, even for a reused triple."""
        frame = self.frame(row)
        a, p, b = row["triple"]
        require(
            [frame[k] for k in ("subject", "predicate", "object")] == row["triple"] and frame["support"],
            "RELATION_FRAME_DRIFT",
        )
        citations = []
        for support in frame["support"]:
            self.pin(Path(support["rawResponse"]))
            bindings = production.load(self.pin(Path(support["sourceBinding"])))["evidence"]
            require(
                signatures.valid(
                    support["signature"], p, classes[canonical.get(a, a)], classes[canonical.get(b, b)]
                ),
                "SUPPORT_SIGNATURE",
            )
            cited = set()
            for item in support["evidence"]:
                require(bindings[item["alias"]] == item["binding"], "BINDING_DRIFT")
                citations.append(self.citation(item["binding"]))
                cited.add(item["binding"]["occurrenceID"])
            for end, original, projected in zip(
                (a, b), support["citedEndpoints"], support["projectedCitedOccurrences"], strict=True
            ):
                require(
                    original
                    and set(original) <= cited
                    and sorted({self.reps[o] for o in original}) == projected
                    and all(
                        o in self.members and (o in self.groups[end] if end in canonical else o == end)
                        for o in projected
                    ),
                    "DIRECTED_WITNESS_DRIFT",
                )
        return dict(record=row, frame=frame, citations=citations)
