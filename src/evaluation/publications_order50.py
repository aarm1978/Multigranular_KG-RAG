"""Offline extended Order 50 from sealed Publications v2 and frozen nonpublication records."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import yaml

from src.evaluation import build_step13_pre_alignment as base
from src.evaluation import materialize_step13_relationships as rel
from src.evaluation import publications_terminal_recovery as v2
from src.evaluation.build_step13_pre_alignment import read, require
from src.extraction.llm.pilot_preflight import canonical, digest

DEST = Path("var/study2_step13/order50-extended/v1")
AUTH = Path("var/study2_step13/publications-extended/v2")
ONTOLOGY = "922177db1d02742e28af509797ae56bb43abad01"
PINS = {
    AUTH / "manifest.json": "fefeb915bf4d96e09f58819418c80a391987f608c08d2d481c91d9e7b3fd46d9",
    rel.SOURCE / "manifest.json": "7e8901af73fbfa7e08a3ada22d940d59b0f0923091f6939a5191deda965fdbde",
    rel.OUTPUT / "summary.json": "6de09a028ca9dde1f0053b4f0e16f3f239ae2efd5dfa3fc78650bd835b7791c5",
    rel.OUTPUT / "snapshot.json": "1f3e3ca0ba8d6e012652ab986875a994aa2ba700cb0cdd8ddb409d99c6238209",
}
CLASSES = "Tool Algorithm Workflow AgentBasedModel ConceptualModel MLModel ProcessBasedModel StatisticalModel".split()
NATIVE = "native-provenance.jsonl"
DERIVED = "derivation-provenance.jsonl"
file_hash = rel.metrics.sha256_file


def check(path: Path, expected: str):
    """Reject changed inputs before composition."""
    require(file_hash(path) == expected, "INPUT_DRIFT:" + str(path))


def authorities():
    """Read the exact signed-off relationship inputs, resolving ontology files from Git."""
    for path, h in PINS.items():
        check(path, h)
    prev = read(rel.OUTPUT / "summary.json")
    check(rel.AUTHORITY, prev["authoritySha256"])
    check(Path(rel.__file__), prev["implementationSha256"])
    check(
        Path(base.__file__),
        read(rel.SOURCE / "manifest.json")["inputHashes"]["src/evaluation/build_step13_pre_alignment.py"],
    )
    check(rel.SOURCE / NATIVE, prev["originalNativeProvenanceSha256"])
    check(rel.OUTPUT / DERIVED, prev["derivationProvenanceSha256"])
    for name, h in read(AUTH / "manifest.json")["outputs"].items():
        check(AUTH / name, h)
    policy = read(rel.AUTHORITY)
    files = {}
    for name, h in policy["inputHashes"].items():
        data = (
            subprocess.check_output(["git", "show", ONTOLOGY + ":" + name])
            if name.startswith("src/ontology/")
            else Path(name).read_bytes()
        )
        require(digest(data) == h, "RELATION_INPUT_DRIFT:" + name)
        files[name] = data
    spec = yaml.safe_load(files["src/ontology/ontology_spec.yaml"])
    require(
        spec["ontology"]["version"] == policy["canonicalOntology"] and policy["version"] == rel.VERSION,
        "VERSION_DRIFT",
    )
    return prev, spec, yaml.safe_load(files[str(rel.PUB / "generic_mentions_policy_v0.1.1.yaml")])


class Provenance:
    """Hash the historical subsequence independently while writing the extended sidecar."""

    def __init__(self, stream):
        self.stream = stream
        self.original = sha256()
        self.historical = True

    def write(self, line: str):
        """Include frozen inputs and regenerated historical rows in original order."""
        data = line.encode()
        self.stream.write(data)
        if self.historical:
            self.original.update(data)


def index(rows):
    """Separate terminal requests and prohibit repeated passes or request IDs."""
    selected = {}
    ids = set()
    passes = set()
    terminal = []
    for r in rows:
        rid = r["requestID"]
        require(rid not in ids and r["passIdentity"] not in passes, "DUPLICATE_REQUEST")
        ids.add(rid)
        passes.add(r["passIdentity"])
        if r["status"] == "terminal_review":
            terminal.append(r)
        else:
            require(r["status"] in ("valid", "partially_valid"), "STATUS_DRIFT")
            selected[rid] = r
    return selected, terminal


def consume(snapshot, selected, stream, ledger):
    """Require a bijection even for selections with no accepted objects."""
    remaining = selected.copy()
    totals = defaultdict(Counter)
    for row, p, side in stream:
        rid = p["requestID"]
        require(remaining.pop(rid, None) == row, "UNEXPECTED_SELECTION")
        paper = snapshot.paper_lineage[row["paperID"]]
        require(
            p["sourceArtifactID"]
            == paper["attributes"]["canonicalArtifactId"]
            == paper["evidence"]["sourceArtifact"],
            "OWNER_DRIFT",
        )
        cohort = row["population"]
        counts = dict(
            nodes=len(p["acceptedNodes"]), edges=len(p["acceptedEdges"]), unresolved=len(side["records"])
        )
        require(
            all(row[k] == v for k, v in counts.items())
            and p["acceptedSemanticProjectionHash"] == row["projectionSha256"]
            and side["unresolvedIdentitySidecarHash"] == row["sidecarSha256"],
            "SELECTION_DRIFT",
        )
        provenance = dict(
            family="publications",
            requestID=rid,
            recordSha256=row["recordSha256"],
            projectionSha256=row["projectionSha256"],
        )
        snapshot.evidence.historical = cohort == "historical"
        if snapshot.evidence.historical:
            provenance.update(journalPath=row["path"], byteOffset=row["byteOffset"])
        else:
            provenance.update(
                outcomePath=row["path"], population=cohort, selectedAttemptNumber=row["selectedAttemptNumber"]
            )
        snapshot.publication(p, provenance, paper_id=row["paperID"])
        totals[cohort].update(requests=1, **counts)
        ledger.write(canonical(dict(row, ownerGraphID=paper["id"])) + b"\n")
    require(not remaining, "MISSING_SELECTION")
    return totals


def classes(nodes):
    """Count pre-deduplication graph nodes, without retrieval eligibility filtering."""
    c = Counter(n["class"] for n in nodes)
    return {k: c[k] for k in CLASSES}


def materialize(out, old, selected, previous, spec, policy):
    """Replace the full publication layer and replay the native consumer over the union."""
    hist = {rid for rid, r in selected.items() if r["population"] == "historical"}

    def retained(r):
        """Exclude all original request objects and post-acceptance edges."""
        return r["id"].partition("#")[0] not in hist and not r["id"].startswith("step13:derived:")

    seed = {k: [r for r in old[k] if retained(r)] for k in ("nodes", "edges")}
    require((len(seed["nodes"]), len(seed["edges"])) == (33398, 37212), "SEED_DRIFT")
    with (out / NATIVE).open("xb") as native, (out / "selections.jsonl").open("xb") as ledger:
        writer = Provenance(native)
        with (rel.SOURCE / NATIVE).open() as source:
            for line in source:
                if json.loads(line)["provenance"].get("family") == "publications":
                    break
                writer.write(line)
        offset = native.tell()
        snapshot = base.Snapshot(seed, writer)
        require(
            set(snapshot.paper_lineage) == {r["paperID"] for r in selected.values()}
            and len(snapshot.paper_lineage) == 228,
            "OWNER_COVERAGE",
        )
        totals = consume(snapshot, selected, v2.iter_selected(), ledger)
        require(
            writer.original.hexdigest() == previous["originalNativeProvenanceSha256"],
            "HISTORICAL_NATIVE_DRIFT",
        )
    require(
        sum(totals.values(), Counter()) == Counter(requests=11548, nodes=193102, edges=94282, unresolved=5)
        and snapshot.counts == Counter(nodes_new=193102, edges_new=94282),
        "OCCURRENCE_DRIFT",
    )
    graph = snapshot.finish()
    require(graph is not None, "EXACT_ENDPOINT_FAILURE")
    contributions = defaultdict(Counter)
    with (out / DERIVED).open("xb") as derived:
        writer = Provenance(derived)
        consumer = rel.Consumer(graph, spec, policy, writer)
        with (out / NATIVE).open("rb") as stream:
            stream.seek(offset)
            for rid, items in groupby(map(json.loads, stream), lambda r: r["provenance"]["requestID"]):
                row = selected[rid]
                cohort = row["population"]
                writer.historical = cohort == "historical"
                nodes = []
                for item in items:
                    require(
                        digest(canonical(item["nativeRecord"])) == item["nativeRecordSha256"], "NATIVE_DRIFT"
                    )
                    if item["kind"] == "nodes":
                        nodes.append(item)
                before = len(consumer.derived)
                consumer.publication(nodes, snapshot.paper_lineage[row["paperID"]])
                contributions[cohort].update(e["inventoryId"] for e in consumer.derived[before:])
        # Other-family derivations have unchanged inputs and endpoints. Preserve their exact evidence.
        writer.historical = True
        other = {
            e["id"]: e
            for e in old["edges"]
            if e["id"].startswith("step13:derived:")
            and retained(dict(id=e["target"]))
            and retained(dict(id=e["source"]))
        }
        require(len(other) == 407, "OTHER_FAMILY_DRIFT")
        with (rel.OUTPUT / DERIVED).open() as source:
            for line in source:
                if line.rstrip().endswith(
                    ('"rule":"D26-github"}', '"rule":"D26-ciroh_hub"}', '"rule":"D26-hydroshare"}')
                ):
                    record = json.loads(line)
                    edge = other.pop(record["edgeID"])
                    require(
                        (edge["source"], edge["target"]) not in consumer.suppress
                        and record["disposition"] == "emitted",
                        "OTHER_SUPPRESSION_DRIFT",
                    )
                    consumer.derived.append(edge)
                    consumer.counts[record["rule"]].update(candidates=1, emitted=1)
                    writer.write(line)
        require(
            not other and writer.original.hexdigest() == previous["derivationProvenanceSha256"],
            "HISTORICAL_DERIVATION_DRIFT",
        )
    graph["edges"].extend(sorted(consumer.derived, key=lambda e: e["id"]))
    rel.metrics.validate_snapshot(graph)
    for key in ("nodes", "edges"):
        records = {r["id"]: r for r in graph[key]}
        require(
            len(records) == len(graph[key]) and all(records.get(r["id"]) == r for r in old[key]),
            "HISTORICAL_RECORD_DRIFT",
        )
    by_class = {"original": classes(old["nodes"]), "extended": classes(graph["nodes"])}
    for cohort in ("terminal_recovery", "recovery"):
        by_class[cohort] = classes(
            n
            for n in graph["nodes"]
            if selected.get(n["id"].partition("#")[0], {}).get("population") == cohort
        )
    return graph, dict(
        occurrences=totals,
        derivedByPopulation=contributions,
        counts=consumer.counts,
        classes=by_class,
        derivedEdges=len(consumer.derived),
    )


def save(path, value):
    """Write one immutable canonical artifact."""
    path.write_bytes(canonical(value) + b"\n")
    return file_hash(path)


def build(out):
    """Reconcile the sealed index before writing a fresh snapshot and manifest."""
    previous, spec, policy = authorities()
    with (AUTH / "requests.jsonl").open() as stream:
        selected, terminal = index(map(json.loads, stream))
    require(len(selected) == 11548 and [r["paperID"] for r in terminal] == ["20"], "COVERAGE_DRIFT")
    old = read(rel.OUTPUT / "snapshot.json")
    graph, summary = materialize(out, old, selected, previous, spec, policy)
    summary.update(
        version="order50-extended/1.0.0",
        trajectoryOrder=50,
        logicalRequests=len(selected) + 1,
        terminal=terminal,
        owners=228,
        nodes=len(graph["nodes"]),
        edges=len(graph["edges"]),
        originalNodes=len(old["nodes"]),
        originalEdges=len(old["edges"]),
        inputs={str(p): h for p, h in PINS.items()},
        ontologyRevision=ONTOLOGY,
        implementationSha256=file_hash(Path(__file__)),
        nativeProvenanceSha256=file_hash(out / NATIVE),
        derivationProvenanceSha256=file_hash(out / DERIVED),
        selectionSha256=file_hash(out / "selections.jsonl"),
    )
    stamp = save(out / "summary.json", summary)
    graph.update(
        snapshot_schema_version="1.0",
        snapshot_type="cumulative_pre_alignment",
        evaluationOnly=True,
        authorityManifestSha256=stamp,
        postAcceptanceDerivationVersion=rel.VERSION,
        provenanceSidecarSha256=summary["nativeProvenanceSha256"],
        derivationProvenanceSha256=summary["derivationProvenanceSha256"],
        components=[
            dict(
                label="historical_order50",
                path=str(rel.OUTPUT / "snapshot.json"),
                sha256=PINS[rel.OUTPUT / "snapshot.json"],
                nodes=len(old["nodes"]),
                edges=len(old["edges"]),
            ),
            dict(
                label="publications_extension",
                path="summary.json",
                sha256=stamp,
                nodes=len(graph["nodes"]) - len(old["nodes"]),
                edges=len(graph["edges"]) - len(old["edges"]),
            ),
        ],
    )
    save(out / "snapshot.json", graph)
    return save(out / "manifest.json", {p.name: file_hash(p) for p in sorted(out.iterdir())})


def main():
    """Atomically publish once or reproduce into a disposable directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "verify"])
    verify = parser.parse_args().action == "verify"
    require(DEST.exists() == verify, "EXPECTED_EXISTING_OUTPUT" if verify else "OUTPUT_ALREADY_EXISTS")
    DEST.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=DEST.parent) as tmp:
        out = Path(tmp) / "result"
        out.mkdir()
        stamp = build(out)
        if verify:
            check(DEST / "manifest.json", stamp)
            for name, h in read(out / "manifest.json").items():
                check(DEST / name, h)
        else:
            out.rename(DEST)
        print(DEST, stamp)


if __name__ == "__main__":
    main()
