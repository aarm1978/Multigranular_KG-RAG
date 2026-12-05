"""Archive both frozen analyses and prepare the single local pre-materialization review."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import tempfile
import unicodedata

from . import confirmatory as release
from . import projected
from .prepare import selected_originals, write, require
from zipfile import ZipFile

BASE = release.ROOT.parent / "confirmatory-results/v1"
SPECIAL = {
    "C41": "named release versus general NWM",
    "C70": "identity versus composition",
    "C31": "local near-duplicate extraction check",
}


def forms(label):
    """Conservative surface variants for screening only. Keep release numbers and Greek letters."""
    text = unicodedata.normalize("NFKC", label).casefold()
    variants = {text, re.sub(r"\s+(model|framework|software|tool)$", "", text)}
    for m in re.finditer(r"\(([A-Z][A-Za-z0-9-]{1,12})\)", label):
        variants.update((m[1], label.replace(m[0], "")))
    return {
        v for s in variants if (v := "".join(c for c in s.casefold() if c.isalnum()))
    }


def screen(left, right):
    """Return the exact matching member labels, including nominal variants."""
    return [
        [a, b, "identical" if a == b else "nominal"]
        for a in sorted(set(left))
        for b in sorted(set(right))
        if forms(a) & forms(b)
    ]


def run():
    """Join reviewed cases, their referents and one hop of directed relations without modifying inputs."""
    out = BASE / "quality-review-v1"
    initial = sorted((BASE / "inputs").glob("alignment-review-results_*.json"))
    require(len(initial) == 2, "Expected two original external reviewer returns")
    files = {
        "initial": ["results.json", *(p.name for p in initial)],
        "revised": [
            "results.json",
            "alignment-review-results-3.json",
            "alignment-review-results (1).json",
        ],
    }
    selected = set()
    design = json.loads((release.ROOT / "private/design.json").read_bytes())
    by_case = {(r["reviewer"], r["case"]): r["frameKey"] for r in design["assignments"]}
    flags = defaultdict(list)
    analyses = {}
    inputs = {}
    for version, names in files.items():
        paths = [BASE / "inputs" / name for name in names]
        analyses[version] = release.results(release.ROOT, paths)
        for path in paths:
            inputs[path.name] = release.sha(path)
            export = json.loads(path.read_bytes())
            for r in export["cases"]:
                who = export["evaluator"]
                k = by_case[who, r["case"]]
                k = tuple(k) if isinstance(k, list) else k
                note = r["comment"].strip()
                issue = r["problematic"].strip()
                if (
                    note
                    or issue
                    or r["judgment"] in ("Unsupported", "Insufficient evidence")
                    or (who == "Reviewer-1" and r["case"] in SPECIAL)
                ):
                    selected.add(k)
                flags[k].append(
                    dict(
                        version=version,
                        reviewer=who,
                        case=r["case"],
                        judgment=r["judgment"],
                        comment=note,
                        problematic=issue,
                        focus=SPECIAL.get(r["case"]) if who == "Reviewer-1" else None,
                    )
                )
    flags = {k: v for k, v in flags.items() if k in selected}
    align = projected.authority.ROOT / "alignment"
    manifest = json.loads(release.MANIFEST.read_bytes())

    def read(name):
        path = align / name
        require(
            release.sha(path) == manifest["outputHashes"]["alignment/" + name],
            "Frame drift",
        )
        return list(projected.rows(path))

    provenance = {r["occurrenceID"]: r for r in read("occurrence-provenance.jsonl")}
    groups = {
        r["groupID"]: r
        for n in (projected.authority.AUTO, "historical-projections.jsonl")
        for r in read(n)
    }

    def members(k):
        return groups[k]["occurrenceIDs"] if k in groups else [k]

    def labels(k):
        return Counter(
            label for oid in members(k) for label in provenance[oid]["labels"]
        )

    inventory = []
    relations = {}
    for r in read(projected.authority.REL):
        k = r["subject"], r["predicate"], r["object"]
        relations[k] = r
        a, b = labels(k[0]), labels(k[2])
        matches = screen(a, b)
        inventory.append(
            dict(
                triple=k,
                endpointLabels=[a.most_common(1)[0][0], b.most_common(1)[0][0]],
                matches=matches,
            )
        )
    require(len(inventory) == len(relations) == 221, "Relation coverage drift")
    matched = {tuple(i["triple"]) for i in inventory if i["matches"]}
    primary = matched | {k for k in flags if isinstance(k, tuple)}
    focal = {k for k in flags if isinstance(k, str)} | {
        v for k in primary for v in k[::2]
    }
    incident = {k for k in relations if focal.intersection(k[::2])}
    ends = focal | {v for k in incident for v in k[::2]}
    evidence_ids = {o for k in focal for o in members(k)}
    links = []
    for k in sorted(incident):
        supports = []
        for s in relations[k]["support"]:
            bindings = [e["binding"] for e in s["evidence"]]
            evidence_ids.update(b["occurrenceID"] for b in bindings)
            supports.append(
                dict(
                    endpoints=s["citedEndpoints"],
                    projected=s["projectedCitedOccurrences"],
                    signature=s["signature"],
                    citations=bindings,
                )
            )
        links.append(dict(triple=k, primary=k in primary, support=supports))
    # Cited extraction IDs may differ from the representative even when the quotation is identical.
    native = projected.review.frozen.w.BASE / "referent-groups/v1/members.jsonl"
    require(
        release.sha(native) == manifest["inputHashes"][str(native)],
        "Original provenance drift",
    )
    refs = {
        r["occurrenceID"]: r
        for r in projected.rows(native)
        if r["occurrenceID"] in evidence_ids
    }
    require(set(refs) == evidence_ids, "Missing source reference")
    originals = selected_originals(refs)
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        stage = Path(tmp) / "bundle"
        stage.mkdir()

        def emit(name, records):
            with (stage / name).open("x") as f:
                for row in records:
                    print(
                        json.dumps(row, ensure_ascii=False, separators=(",", ":")),
                        file=f,
                    )

        emit("screen.jsonl", inventory)
        emit("relations.jsonl", links)
        emit(
            "referents.jsonl",
            (
                dict(
                    referent=k,
                    focal=k in focal,
                    memberLabels={o: provenance[o]["labels"] for o in members(k)},
                    ontologyClass=provenance[members(k)[0]]["ontologyClass"],
                )
                for k in sorted(ends)
            ),
        )
        emit(
            "evidence.jsonl",
            (
                dict(
                    occurrence=o,
                    source=refs[o]["originalReference"],
                    **{
                        p: originals[o][p]
                        for p in (
                            "sourceArtifacts",
                            "labels",
                            "versions",
                            "granularity",
                            "evidenceReferences",
                        )
                    },
                )
                for o in sorted(originals)
            ),
        )
        emit(
            "reviewer-flags.jsonl",
            (dict(frameKey=k, observations=v) for k, v in flags.items()),
        )
        # Preserve exact case-local O/Q/S aliases for interpreting comments and problematic occurrences.

        for who in sorted(design["reviewers"]):
            ids = {r["case"] for v in flags.values() for r in v if r["reviewer"] == who}
            with ZipFile(release.ROOT / (who + ".zip")) as z:
                data = json.loads(z.read(who + "/cases.json"))
            mapping = json.loads(
                (release.ROOT / "private" / (who + ".json")).read_bytes()
            )
            emit(
                who + "-bindings.jsonl",
                (
                    dict(
                        case=c["id"],
                        frameKey=mapping["cases"][c["id"]]["frameKey"],
                        representatives=mapping["cases"][c["id"]]["representatives"],
                        extractions=mapping["cases"][c["id"]]["extractions"],
                        contexts=c["contexts"],
                        excerpts=c["excerpts"],
                        artifacts=c["artifacts"],
                        occurrences=c["occurrences"],
                    )
                    for c in data["cases"]
                    if c["id"] in ids
                ),
            )
        summary = dict(
            screened=len(inventory),
            labelFlagged=len(matched),
            flaggedIdentityCases=sum(isinstance(k, str) for k in flags),
            flaggedRelationCases=sum(isinstance(k, tuple) for k in flags),
            primaryRelationCases=len(primary),
            focalReferents=len(focal),
            additionalIncidentRelations=len(incident - primary),
            sourceOccurrences=len(originals),
        )
        write(stage / "summary.json", summary)
        write(
            stage / "input-hashes.json",
            dict(
                exports=inputs,
                design=release.sha(release.ROOT / "private/design.json"),
                frameManifest=release.sha(release.MANIFEST),
            ),
        )
        (stage / "TASK.md").write_text(
            "Review only flagged cases and primary triples. Use other incident triples as context. "
            "For each issue return exact endpoints, original labels, source occurrence and evidence pointers, and a short justification. "
            "Distinguish display-label refinement, possible membership/granularity change, typed predicate/direction change, "
            "local extraction redundancy, no change, and abstention. Surface matches and reviewer comments are leads. "
            "Keep all suggestions prospective. Do not infer identity from equal labels or broaden C31 into global deduplication.\n"
        )
        for v, r in analyses.items():
            p = BASE / (v + ".json")
            if p.exists():
                require(json.loads(p.read_bytes()) == r, "Archived result drift")
            else:
                write(p, r)
        if out.exists():
            require(
                {p.name: release.sha(p) for p in stage.iterdir()}
                == {p.name: release.sha(p) for p in out.iterdir()},
                "Archived quality review drift",
            )
        else:
            stage.rename(out)
    return summary


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
