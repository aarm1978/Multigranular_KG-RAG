"""Materialize only the authorized scope delta against the sealed extended Order 50."""
import argparse
from collections import defaultdict
from io import StringIO
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import yaml

from src.evaluation import publications_order50 as old
from src.evaluation import publications_scope as scope
from src.evaluation.build_step13_pre_alignment import Snapshot, read, require
from src.extraction.llm.pilot_preflight import canonical, digest

PUBLICATIONS = "88fbc0bcb7b8bf0b63dd781d1c60e3f63009b7e48d2851e38a7d0562a4311b4a"
DEST = old.DEST.with_name("v2")
PARENT = "0f9d080b0eadc3b0f73890a1fe234460aee4e60fbd87dcd116e7f612d70d109a"


def dispositions(existing: list, additions: list, papers: set, weaker: dict, strong: set) -> tuple:
    """Apply precedence solely on exact directed pairs touched by the amendment."""
    pairs = defaultdict(list)
    for e in additions:
        pairs[e["source"], e["target"]].append(e)
    for e in existing:
        pair = (e["source"], e["target"])
        if pair in pairs:
            pairs[pair].append(e)
    suppressed = {}
    replaced = {}
    for e in additions:
        source = e["source"]
        group = pairs[source, e["target"]]
        role = e["relation"]
        require(sum(x["relation"] == role for x in group) == 1, "UNEXPECTED_EXACT_DUPLICATE")
        blockers = [x["id"] for x in group if source in papers and x["relation"] == weaker.get(role)]
        if blockers:
            suppressed[e["id"]] = sorted(blockers)
        elif role in strong:
            for x in group:
                if (
                    x["inventoryId"] == "D-26"
                    and x["relation"] == "mentions"
                    and x["id"].startswith("step13:derived:")
                ):
                    replaced.setdefault(x["id"], []).append(e["id"])
    return suppressed, replaced


def project(folder: Path, rows: list, graph: dict, out: Path):
    """Map new occurrences using the original exact-ID adapter and retain old provenance."""
    evidence = StringIO()
    snapshot = Snapshot(dict(nodes=graph["nodes"], edges=[]), evidence)
    owners = snapshot.paper_lineage
    require(set(owners) == {r["paperID"] for r in rows}, "OWNER_DRIFT")
    with (old.DEST / "selections.jsonl").open() as source, (out / "selections.jsonl").open("xb") as ledger:
        for row in rows:
            changed = row["population"] == "scope_normalized"
            prior = row["predecessor"] if changed else row
            owner = owners[row["paperID"]]["id"]
            if prior["status"] != "terminal_review":
                require(json.loads(next(source)) == dict(prior, ownerGraphID=owner), "PARENT_SELECTION_DRIFT")
            if row["status"] == "terminal_review":
                continue
            ledger.write(canonical(dict(row, ownerGraphID=owner)) + b"\n")
            if not changed:
                continue
            prod = scope.amended(folder, row)
            p = prod["acceptedSemanticProjection"]
            edit_ids = {e["candidateID"] for e in prod["attemptSelection"]["changes"]}
            fresh = [e for e in p["acceptedEdges"] if e["candidateID"] in edit_ids]
            require(
                len(fresh) == len(edit_ids)
                and all(
                    e["evidenceOccurrences"]
                    and all(
                        ev["valid"] and ev["canonicalPaperID"] == p["sourceArtifactID"]
                        for ev in e["evidenceOccurrences"]
                    )
                    for e in fresh
                ),
                "EVIDENCE_DRIFT",
            )
            provenance = dict(
                family="publications",
                population=row["population"],
                requestID=row["requestID"],
                outcomePath=row["path"],
                recordSha256=row["recordSha256"],
                projectionSha256=row["projectionSha256"],
                selectedAttemptNumber=row["selectedAttemptNumber"],
                transformation=scope.VERSION,
            )
            snapshot.publication(
                dict(p, acceptedNodes=[], acceptedEdges=fresh), provenance, paper_id=row["paperID"]
            )
        require(next(source, None) is None, "MISSING_PARENT_SELECTION")
    require(
        snapshot.finish() is not None and snapshot.counts["edges_repeated_exact_id"] == 0, "ENDPOINT_DRIFT"
    )
    native = {r["graphID"]: r for r in map(json.loads, evidence.getvalue().splitlines())}
    return list(snapshot.edges.values()), native, {p["id"] for p in owners.values()}


def compare(before: dict, after: dict, added: dict, removed: set):
    """Compare independent ID maps, rejecting any collateral alteration or ID reuse."""
    old.rel.metrics.validate_snapshot(after)
    require(before["nodes"] == after["nodes"], "NODE_CHANGE")
    a = {e["id"]: e for e in before["edges"]}
    b = {e["id"]: e for e in after["edges"]}
    require(
        a.keys() - b.keys() == removed
        and b.keys() - a.keys() == added.keys()
        and all(b[i] == added[i] for i in added)
        and all(a[i] == b[i] for i in a.keys() & b.keys()),
        "EDGE_CHANGE",
    )


def build(folder: Path, out: Path):
    """Write a separate graph, active sidecars and traceable suppression records."""
    old.check(old.DEST / "manifest.json", PARENT)
    for name, h in read(old.DEST / "manifest.json").items():
        old.check(old.DEST / name, h)
    _, _, generic = old.authorities()
    profile = yaml.safe_load((old.rel.PUB / "publication_target_inventory_v0.1.5.yaml").read_bytes())
    old.check(folder / "manifest.json", PUBLICATIONS)
    rows = scope.rows_for(folder)
    counts = scope.v1.summarize(rows)
    require(counts.pop("coverage") == read(folder / "coverage.json"), "COVERAGE_DRIFT")
    before = read(old.DEST / "snapshot.json")
    additions, native, papers = project(folder, rows, before, out)
    suppressed, replaced = dispositions(
        before["edges"],
        additions,
        papers,
        scope.cv._precedence_map(profile),
        set(generic["stronger_role_relations"] + generic["specialized_subproperties"]),
    )
    kept = {e["id"]: e for e in additions if e["id"] not in suppressed}
    require(native.keys() == kept.keys() | suppressed.keys(), "MISSING_NATIVE")
    shutil.copyfile(old.DEST / old.NATIVE, out / old.NATIVE)
    with (out / old.NATIVE).open("ab") as stream:
        for k in sorted(kept):
            stream.write(canonical(native[k]) + b"\n")
    archived = {}
    with (old.DEST / old.DERIVED).open("rb") as source, (out / old.DERIVED).open("xb") as target:
        for line in source:
            record = json.loads(line)
            key = record["edgeID"]
            if key in replaced:
                require(record["disposition"] == "emitted" and key not in archived, "DERIVATION_DRIFT")
                archived[key] = record
            else:
                target.write(line)
    require(archived.keys() == replaced.keys(), "MISSING_DERIVATION")
    delta = dict(
        added=sorted(kept),
        replacedBy=replaced,
        retiredDerivations=archived,
        suppressed=[
            dict(assertion=e, native=native[e["id"]], blockedBy=suppressed[e["id"]])
            for e in additions
            if e["id"] in suppressed
        ],
    )
    old.save(out / "scope-delta.json", delta)
    edges = [e for e in before["edges"] if e["id"] not in replaced] + list(kept.values())
    edges.sort(key=lambda e: (e["id"].startswith("step13:derived:"), e["id"]))
    summary = dict(
        version="order50-extended/2.0.0",
        trajectoryOrder=50,
        transformation=scope.VERSION,
        parentPath=str(old.DEST),
        parentSha256=PARENT,
        publicationsPath=str(scope.DEST),
        publicationsSha256=old.file_hash(folder / "manifest.json"),
        implementationSha256=old.file_hash(Path(__file__)),
        publications=counts,
        owners=len(papers),
        nodes=len(before["nodes"]),
        edges=len(edges),
        derivedEdges=sum(e["id"].startswith("step13:derived:") for e in edges),
        added=len(kept),
        suppressed=len(suppressed),
        replaced=len(replaced),
        classes=old.classes(before["nodes"]),
        nativeProvenanceSha256=old.file_hash(out / old.NATIVE),
        derivationProvenanceSha256=old.file_hash(out / old.DERIVED),
        selectionSha256=old.file_hash(out / "selections.jsonl"),
        deltaSha256=old.file_hash(out / "scope-delta.json"),
    )
    stamp = old.save(out / "summary.json", summary)
    after = dict(
        before,
        edges=edges,
        authorityManifestSha256=stamp,
        provenanceSidecarSha256=summary["nativeProvenanceSha256"],
        derivationProvenanceSha256=summary["derivationProvenanceSha256"],
        components=[
            dict(
                label=scope.VERSION,
                path="summary.json",
                sha256=stamp,
                nodes=summary["nodes"],
                edges=len(edges),
            )
        ],
    )
    old.save(out / "snapshot.json", after)
    del after
    compare(before, read(out / "snapshot.json"), kept, set(replaced))
    old.save(out / "manifest.json", {p.name: old.file_hash(p) for p in sorted(out.iterdir())})


def main():
    """Reproduce both stages or publish each missing immutable stage once."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    verify = parser.parse_args().action == "verify"
    for destination, builder in ((scope.DEST, scope.build), (DEST, lambda out: build(scope.DEST, out))):
        if not verify and destination == scope.DEST and destination.exists():
            old.check(destination / "manifest.json", PUBLICATIONS)
            continue
        require(destination.exists() == verify, "OUTPUT_STATE:" + str(destination))
        with TemporaryDirectory(dir=destination.parent) as tmp:
            out = Path(tmp) / "result"
            out.mkdir()
            builder(out)
            if verify:
                for path in out.rglob("*"):
                    if path.is_file():
                        old.check(destination / path.relative_to(out), old.file_hash(path))
            else:
                out.rename(destination)
            print(destination, old.file_hash(destination / "manifest.json"), flush=True)


if __name__ == "__main__":
    main()
