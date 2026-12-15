"""Build or replay the additive Step 15 source-link derivative of accepted assembly v2."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import zlib

import yaml

from src.assembly import Assembly, INDEX, VERSION
from src.assembly.neo4j_properties import MANIFEST, PACKAGE
from src.assembly.source_policy import POLICY, REVIEW, declarations, occurrence, plan
from src.assembly.step15 import Inputs, SPEC, validate
from src.evaluation.step14_extraction_duplicates import Signatures, Sources
from src.evaluation.step14_identity_preview import encoded, require, sha
from src.extraction.llm.publications.candidate_validation import _precedence_map

OUTPUT = Path("var/study2_step15/source-links/v1")
DELTA = "edge-delta.jsonl"
MAPPING = Path("var/study2_step14/deduplicated-alignment/v1/graph/node-mapping.jsonl")
CONSUMER = Path("docs/study2_step13_relationship_consumer_v0.1.json")
FAMILIES = Path("src/extraction/llm/nonpublication_semantic_v041.yaml")
PUBLICATIONS = Path("src/extraction/llm/publications/publication_target_inventory_v0.1.5.yaml")
N10 = Path("src/extraction/deterministic/publication_extraction_mapping.md")


class Pins(Inputs):
    """Use v2 as the trust root, adding only the prospective N10 mapping pin."""

    def __init__(self, base: Assembly):
        """Inherit the consumer's frozen profiles without importing its old ontology."""
        self.used = {str(base.root / "manifest.json"): MANIFEST}
        self.used.update(
            {str(base.root / name): digest for name, digest in base.manifest["outputHashes"].items()}
        )
        self.expected = dict(base.manifest["inputHashes"])
        historical = json.loads(self(CONSUMER).read_bytes())["inputHashes"]
        for path in (FAMILIES, PUBLICATIONS):
            self.expected[str(path)] = historical[str(path)]
        self.expected[str(N10)] = "e6f908cf94ff4257a6a2f296697ca2a60e103f95ce07c2b757f1047393304a54"
        self(N10)


def candidates(base: Assembly, pin: Pins, classes: dict) -> list[dict]:
    """Follow all original-to-retained mappings, including absorbed occurrences."""
    profiles = yaml.safe_load(pin(FAMILIES).read_bytes())["families"]
    reps = {}
    with pin(MAPPING).open() as stream:
        for line in stream:
            m = json.loads(line)
            require(
                m["original"] not in reps and classes[m["representative"]] == m["ontologyClass"],
                "NODE_MAP_DRIFT:" + m["original"],
            )
            reps[m["original"]] = m["representative"]
    sources = Sources(pin)
    result = []
    papers = {}
    tools = []
    reviewed = set()
    for target, payload in base.db.execute(
        "SELECT id,payload FROM support WHERE kind='nodes' ORDER BY rowid"
    ):
        if classes[target] not in {
            "Tool",
            "Paper",
            "DatasetResource",
            "DatasetMention",
            "Variable",
            "Concept",
            "Repository",
            "Procedure",
        }:
            continue
        entry = json.loads(zlib.decompress(payload))
        if entry["route"] == "native":
            c = occurrence(entry, sources, profiles, reps, target)
            if c:
                auth = entry["authority"]
                pin(Path(auth["file"]), auth["sha256"])
                result.append(c)
                digest = c["support"]["nativeRecordSha256"]
                if digest in REVIEW:
                    reviewed.add(digest)
        elif entry["route"] == "deterministic" and entry["family"] == "publications":
            n = entry["record"]
            if n["class"] == "Paper" and n.get("curationStatus") == "curated":
                key = n["evidence"]["sourceArtifact"]
                require(reps[n["id"]] == target and key not in papers, "PAPER_MAPPING:" + key)
                papers[key] = n["id"]
            elif n["class"] == "Tool" and n.get("identityRegime") == "software_doi":
                tools.append((entry, target))
    require(reviewed == REVIEW.keys(), "RESIDUAL_REVIEW_COVERAGE")
    require(tools, "MISSING_N10_STUBS")
    authority = tools[0][0]["authority"]
    path = pin(Path(authority["file"]), authority["sha256"])
    nodes = json.loads(path.read_bytes())["nodes"]
    for entry, target in tools:
        auth = entry["authority"]
        i = int(auth["jsonPointer"].split("/")[-1])
        require(
            auth == pin.ref(path, jsonPointer=f"/nodes/{i}") and nodes[i] == entry["record"],
            "N10_POINTER_DRIFT:" + target,
        )
        result.extend(declarations(entry, reps, target, papers))
    return result


def supports(delta: list, digest: str):
    """Only issued assertions gain direct evidence. Suppressions stay in the audit ledger."""
    for line, row in enumerate(delta, 1):
        if "edgeID" in row:
            yield row["edgeID"], dict(
                route="source_link",
                authority=dict(file=DELTA, sha256=digest, line=line),
                record=row,
                policy=POLICY,
            )


def write(stage: Path, base: Assembly, graph: dict, delta: list, summary: dict, inputs: dict) -> None:
    """Stage a complete graph and extend a private copy of the immutable parent index."""
    with (stage / "snapshot.json").open("x") as f:
        json.dump(graph, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    with (stage / DELTA).open("xb") as f:
        for row in delta:
            f.write(encoded(row) + b"\n")
    digest = sha(stage / DELTA)
    shutil.copyfile(base.root / INDEX, stage / INDEX)
    with closing(sqlite3.connect(stage / INDEX)) as db, db:
        db.executemany(
            "INSERT INTO support VALUES ('edges',?,?)",
            ((eid, zlib.compress(encoded(entry), 1)) for eid, entry in supports(delta, digest)),
        )
    (stage / "summary.json").write_bytes(encoded(summary))
    hashes = {name: sha(stage / name) for name in ("snapshot.json", INDEX, DELTA, "summary.json")}
    manifest = dict(
        version=VERSION,
        derivative=POLICY,
        complete=True,
        ontologyVersion="0.1.9",
        inheritedGraphSha256=base.manifest["inheritedGraphSha256"],
        inputHashes=inputs,
        outputHashes=hashes,
    )
    (stage / "manifest.json").write_bytes(encoded(manifest))


def check(root: Path, base: Assembly, graph: dict, delta: list, summary: dict, inputs: dict) -> None:
    """Compare a fresh replay with the entire graph, audit and ordered support payloads."""
    with Assembly(root) as child:
        m = child.manifest
        require(
            m.get("derivative") == POLICY
            and m["inputHashes"] == inputs
            and m["ontologyVersion"] == "0.1.9"
            and m["inheritedGraphSha256"] == base.manifest["inheritedGraphSha256"],
            "DERIVATIVE_DRIFT",
        )
        require((root / "summary.json").read_bytes() == encoded(summary), "SUMMARY_DRIFT")
        with (root / DELTA).open("rb") as stream:
            for row in delta:
                require(stream.readline() == encoded(row) + b"\n", "DELTA_DRIFT")
            require(not stream.read(1), "EXTRA_DELTA")
        observed = child.graph()
        for kind in ("nodes", "edges"):
            actual = observed.pop(kind)
            require(
                len(actual) == len(graph[kind])
                and all(encoded(a) == encoded(b) for a, b in zip(actual, graph[kind])),
                "GRAPH_PRESERVATION",
            )
        require(
            observed == {k: v for k, v in graph.items() if k not in ("nodes", "edges")},
            "GRAPH_METADATA_DRIFT",
        )
        del actual, observed
        query = "SELECT kind,id,payload FROM support ORDER BY rowid"
        rows = iter(child.db.execute(query))
        for item in base.db.execute(query):
            require(next(rows, None) == item, "INHERITED_SUPPORT_DRIFT:" + item[1])
        for row in delta:
            support = row["support"]
            originals = child.lookup("nodes", row["target"])
            require(
                any(
                    e.get("original") == support["original"] and e["authority"] == support["authority"]
                    for e in originals
                ),
                "MISSING_OCCURRENCE:" + row["target"],
            )
            require(
                any(
                    e.get("original") == support["originalOwner"]
                    for e in child.lookup("nodes", row["source"])
                ),
                "MISSING_OWNER:" + row["source"],
            )
            for blocker in row.get("blockedBy", []):
                require(child.lookup("edges", blocker), "MISSING_PRECEDENCE_SUPPORT:" + blocker)
        for eid, entry in supports(delta, m["outputHashes"][DELTA]):
            item = next(rows, None)
            require(
                item
                and item[:2] == ("edges", eid)
                and zlib.decompress(item[2]) == encoded(entry)
                and entry in child.lookup("edges", eid),
                "SOURCE_LOOKUP_DRIFT:" + eid,
            )
        require(next(rows, None) is None, "EXTRA_SUPPORT")


def run(action: str) -> dict:
    """Recompute from the accepted package only, never from a previous derivative."""
    require(action in ("build", "verify"), "UNKNOWN_ACTION")
    require(action != "build" or not OUTPUT.exists(), "FRESH_OUTPUT_REQUIRED")
    require(sha(PACKAGE / "manifest.json") == MANIFEST, "V2_PIN_DRIFT")
    with Assembly(PACKAGE) as base:
        pin = Pins(base)
        spec = yaml.safe_load(pin(SPEC).read_bytes())
        require(spec["ontology"]["version"] == "0.1.9", "ONTOLOGY_DRIFT")
        signatures = Signatures(spec)
        weaker = _precedence_map(yaml.safe_load(pin(PUBLICATIONS).read_bytes()))
        graph = base.graph()
        classes = validate(graph, signatures)
        print("Validated v2. Resolving source evidence.", flush=True)
        records = candidates(base, pin, classes)
        added, delta, stats = plan(graph, records, signatures, weaker)
        require(stats["isolatesBefore"] == 378, "BASE_ISOLATION_DRIFT")
        graph["edges"].extend(added)
        graph["snapshot_type"] = POLICY
        validate(graph, signatures)
        # Assembly completeness covers issued records only. Withheld proposals stay explicit.
        summary = dict(
            stats,
            complete=True,
            unresolved=0,
            nodes=len(classes),
            edges=len(graph["edges"]),
            added=len(added),
            reused=sum(r["disposition"] == "reused" for r in delta),
        )
        print(f"Resolved {len(records)} records. Checking derivative.", flush=True)
        if action == "build":
            OUTPUT.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=OUTPUT.parent) as tmp:
                stage = Path(tmp) / "package"
                stage.mkdir()
                write(stage, base, graph, delta, summary, pin.used)
                check(stage, base, graph, delta, summary, pin.used)
                stage.rename(OUTPUT)
        else:
            check(OUTPUT, base, graph, delta, summary, pin.used)
        return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    result = run(parser.parse_args().action)
    print(
        json.dumps(
            {
                k: v
                for k, v in result.items()
                if k not in ("remainingIsolates", "withoutDirectPolicySupport", "unresolvedRecords")
            },
            sort_keys=True,
            indent=2,
        )
    )
