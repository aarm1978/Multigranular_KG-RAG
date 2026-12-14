"""Assemble the accepted Step 14 graph and independently indexed documentary support."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import zlib

import yaml

from src.assembly import INDEX, ROOT, VERSION, provenance
from src.evaluation import materialize_step13_relationships as step13
from src.evaluation import step14_deduplicated_alignment as d
from src.evaluation import step14_materialization as prod
from src.evaluation.step14_alignment_workflow import SPEC
from src.evaluation.step14_extraction_duplicates import Signatures, Sources
from src.evaluation.step14_identity_preview import encoded, require, sha

# Root of trust at the accepted Step 14 checkpoint, independent of local manifest edits.
CHECKPOINT = "ee99da268cb9fb0dcabdbcd1b76af24012bac4f15642fec45cf6b02c4f9fd422"
KINDS = ("nodes", "edges")


class Inputs:
    """Resolve consumed paths only through the accepted manifest chain."""

    def __init__(self):
        """Start from the production manifest and follow its frozen dependencies."""
        self.used = {}
        self.expected = {str(prod.ROOT / "manifest.json"): CHECKPOINT}
        self.package(prod.ROOT)
        self.original = self.package(d.ROOT)["originalProvenance"]
        self.frames = Path(self.original["frames"])
        self.package(self.frames)
        for name in ("identity-dispositions", "relation-dispositions", "historical-approvals"):
            self(d.ROOT / "alignment" / (name + ".jsonl"))

    def package(self, root: Path) -> dict:
        """Register input pins and package-relative output pins without replaying builders."""
        manifest = prod.load(self(root / "manifest.json"))
        for path, value in manifest["inputHashes"].items():
            require(self.expected.setdefault(path, value) == value, "CONFLICTING_PIN:" + path)
        for name, value in manifest["outputHashes"].items():
            path = str(root / name)
            require(self.expected.setdefault(path, value) == value, "CONFLICTING_PIN:" + path)
        return manifest

    def __call__(self, path: Path, expected: str | None = None) -> Path:
        """Hash once and reconcile independent pins for the same input."""
        name = str(path)
        pin = self.expected.get(name)
        require(pin and (expected is None or expected == pin), "INPUT_PIN_DRIFT:" + name)
        if name not in self.used:
            require(sha(path) == pin, "INPUT_HASH_DRIFT:" + name)
            self.used[name] = pin
        require(self.used[name] == pin, "CONFLICTING_PIN:" + name)
        return path

    def ref(self, path: Path, **location) -> dict:
        """Return a portable, hash-qualified record location."""
        return dict(file=str(path), sha256=self.used[str(path)], **location)


class Index:
    """Accumulate all support rows and report failures even when another route succeeds."""

    def __init__(self, db: sqlite3.Connection):
        """Create the support table in a fresh staging directory."""
        self.db = db
        db.execute("CREATE TABLE support(kind TEXT, id TEXT, payload BLOB)")
        self.counts = Counter()
        self.covered = {kind: set() for kind in KINDS}
        self.errors = []

    @contextmanager
    def resolving(self, kind: str, key: str, original: str):
        """Keep documentary failure diagnostics scoped to the affected record."""
        try:
            yield
        except (ValueError, LookupError, TypeError, OSError) as exc:
            self.errors.append(
                dict(kind=kind, id=key, original=original, cause=f"{type(exc).__name__}: {exc}")
            )

    def add(self, kind: str, key: str, route: str, authority: dict, **data) -> None:
        """Store lossless original records, independent of backend representation."""
        payload = encoded(dict(route=route, authority=authority, **data))
        self.db.execute("INSERT INTO support VALUES (?,?,?)", (kind, key, zlib.compress(payload, 1)))
        if kind == "suppressed":
            return  # Historical records never count as support for a retained assertion.
        self.counts[route] += 1
        if route != "label":
            self.covered[kind].add(key)

    def finish(self, graph: dict) -> dict:
        """Account for every graph ID, including those without incident edges."""
        self.db.execute("CREATE INDEX by_id ON support(kind,id)")
        failed = {(r["kind"], r["id"]) for r in self.errors}
        resolved = {}
        for kind in KINDS:
            ids = {r["id"] for r in graph[kind]}
            require(self.covered[kind] <= ids, "EXTRANEOUS_SUPPORT")
            resolved[kind] = len(
                self.covered[kind] - {key for collection, key in failed if collection == kind}
            )
            for key in sorted(ids - self.covered[kind]):
                if (kind, key) not in failed:
                    self.errors.append(dict(kind=kind, id=key, cause="NO_SUPPORT"))
        return dict(
            complete=not self.errors,
            nodes=len(graph["nodes"]),
            edges=len(graph["edges"]),
            resolved=resolved,
            supports=dict(self.counts),
            unresolved=len(self.errors),
        )


def validate(graph: dict, signatures: Signatures) -> dict:
    """Validate unique IDs, endpoint closure and every inherited ontology signature."""
    prod.metrics.validate_snapshot(graph)
    classes = {n["id"]: n["class"] for n in graph["nodes"]}
    for oid, cls in classes.items():
        require(cls in signatures.iris or cls == "File", "UNKNOWN_CLASS:" + oid)
    for e in graph["edges"]:
        require(
            signatures.valid(e["inventoryId"], e["relation"], classes[e["source"]], classes[e["target"]]),
            "SIGNATURE:" + e["id"],
        )
    return classes


def derived_aliases(edges: list[dict], authority: dict) -> dict[str, list[str]]:
    """Invert Consumer.emit's ID recipe on original directed triples before projection."""
    aliases = defaultdict(list)
    for inventory, signature in authority["applicableSignatures"].items():
        for edge in edges:
            # The producer checks triple equality, irrespective of the existing edge's inventory ID.
            if edge["relation"] == signature["name"]:
                values = [authority["version"], inventory, edge["source"], edge["target"]]
                alias = "step13:derived:" + step13.digest(step13.canonical(values))
                aliases[alias].append(edge["id"])
    return aliases


def mappings(pin: Inputs, source: dict, authority: dict) -> tuple:
    """Bind every original ID to a mapping line, excluding suppressed assertions from support."""
    old = prod.load(pin(Path(pin.original["snapshot"])))
    manifest = Path(pin.original["native"]).with_name("manifest.json")
    pin.expected.setdefault(str(manifest), old["authorityManifestSha256"])
    historical = prod.load(pin(manifest, old["authorityManifestSha256"]))["inputHashes"]
    for path, value in historical.items():
        if "/owners/" in path or path.endswith("/purpose_validation.py"):
            require(pin.expected.setdefault(path, value) == value, "AUTHORITY_CONFLICT:" + path)
    routes = {}
    references = {}
    native_lines = {}
    for kind, name, target in [("nodes", "node", "representative"), ("edges", "assertion", "retainedEdge")]:
        path = pin(d.ROOT / "graph" / (name + "-mapping.jsonl"))
        references[kind] = pin.ref(path)
        remaining = {r["id"]: r for r in old[kind]}
        retained = {r["id"]: r for r in source[kind]}
        routes[kind] = {}
        for line, row in enumerate(d.rows(path), 1):
            oid, key = row["original"], row[target]
            original = remaining.pop(oid)
            if kind == "nodes":
                require(
                    retained[key]["class"] == original["class"] == row["ontologyClass"]
                    and (oid != key or retained[key] == original),
                    "MAPPING_CLASS_OR_RECORD:" + oid,
                )
                for number in row["nativeLines"]:
                    require(number not in native_lines, "DUPLICATE_NATIVE_LINE")
                    native_lines[number] = oid
            else:
                a, b = (routes["nodes"][original[side]][0] for side in ("source", "target"))
                require(row["projected"] == [a, original["relation"], b], "PROJECTION_DRIFT:" + oid)
                if row["disposition"] == "precedence_suppressed":
                    require(key is None and row["suppressedBy"], "SUPPRESSION_DRIFT")
                else:
                    edge = retained[key]
                    require(
                        row["projected"] == [edge["source"], edge["relation"], edge["target"]]
                        and row["disposition"] == ("retained" if key == oid else "duplicate_triple")
                        and (key != oid or edge == dict(original, source=a, target=b)),
                        "ASSERTION_MAP:" + oid,
                    )
            routes[kind][oid] = (key, line, row.get("disposition"))
        require(
            not remaining and {k for k, _, _ in routes[kind].values() if k} == retained.keys(),
            "MAPPING_COVERAGE:" + kind,
        )
    return routes, references, native_lines, derived_aliases(old["edges"], authority)


def local_support(
    index: Index, pin: Inputs, routes: dict, references: dict, native_lines: dict, aliases: dict, version: str
) -> None:
    """Join deterministic, native and derived authority records through the exact mappings."""
    pending = {kind: {o for o, (key, _, _) in routes[kind].items() if key} for kind in KINDS}

    def record(kind, oid, route, authority, raw, resolve):
        """One original may have several independent native or derivation records."""
        key, line, disposition = routes[kind][oid]
        mapping = dict(references[kind], line=line, disposition=disposition)
        details = dict(original=oid, mapping=mapping)
        if route == "derived" and raw["disposition"] == "duplicate":
            details["binding"] = dict(calculatedEdgeID=raw["edgeID"], originalEdgeID=oid, retainedEdgeID=key)
        else:
            # A duplicate is additional evidence and cannot replace a missing original.
            pending[kind].discard(oid)
        if key is None:
            index.add("suppressed", oid, route, authority, record=raw, **details)
            return
        with index.resolving(kind, key, oid):
            index.add(kind, key, route, authority, **details, **resolve())

    components = prod.load(pin(d.BASE))["input"]["cumulativeProvenance"]["components"]
    for component in components:
        path = pin(Path(component["path"]), component["sha256"])
        data = prod.metrics.load_snapshot(path)
        papers = {
            n["evidence"]["sourceArtifact"]: n["id"]
            for n in data["nodes"]
            if n["class"] == "Paper" and n.get("curationStatus") == "curated"
        }
        for kind in KINDS:
            for i, item in enumerate(data[kind]):
                record(
                    kind,
                    item["id"],
                    "deterministic",
                    pin.ref(path, jsonPointer=f"/{kind}/{i}"),
                    item,
                    lambda: provenance.deterministic(item, component["label"], papers, pin),
                )

    sources = Sources(pin)
    path = pin(Path(pin.original["native"]))
    for line, row in enumerate(d.rows(path), 1):
        kind, oid = row["kind"], row["graphID"]
        if kind == "nodes":
            require(native_lines.pop(line, None) == oid, "NATIVE_MAPPING_DRIFT:" + oid)
        route = "vocabulary" if row["provenance"].get("origin") == "controlled_vocabulary_seed" else "native"
        record(kind, oid, route, pin.ref(path, line=line), row, lambda: provenance.native(row, sources, pin))
    for number, oid in native_lines.items():
        index.errors.append(
            dict(
                kind="nodes", id=routes["nodes"][oid][0], original=oid, cause=f"MISSING_NATIVE_LINE:{number}"
            )
        )

    owners = {h: p for p, h in pin.expected.items() if "/owners/" in p}
    path = pin(Path(pin.original["derivations"]))
    for line, row in enumerate(d.rows(path), 1):
        calculated = row["edgeID"]
        with index.resolving("edges", calculated, calculated):
            oid = calculated
            require(row["derivationVersion"] == version, f"DERIVATION_VERSION_DRIFT:line={line}")
            if row["disposition"] == "duplicate":
                candidates = aliases.get(calculated, [])
                require(candidates, f"UNKNOWN_DUPLICATE_ALIAS:line={line}")
                require(len(candidates) == 1, f"AMBIGUOUS_DUPLICATE_ALIAS:line={line}:{sorted(candidates)}")
                (oid,) = candidates
            else:
                require(oid in routes["edges"], f"MISSING_EMITTED_EDGE:line={line}")
            record(
                "edges",
                oid,
                "derived",
                pin.ref(path, line=line),
                row,
                lambda: provenance.derived(row, sources, owners, version),
            )
    for kind in KINDS:
        for oid in sorted(pending[kind]):
            index.errors.append(
                dict(kind=kind, id=routes[kind][oid][0], original=oid, cause="MISSING_ORIGINAL_SUPPORT")
            )


def alignment_support(
    index: Index, pin: Inputs, graph: dict, ledgers: dict, reps: dict, signatures: Signatures, classes: dict
) -> None:
    """Attach only materialized actions, retaining quality decisions and reused edges."""
    groups = ledgers["groups"]
    canonical = {g["group"]: g["canonical"] for g in groups if g["disposition"] == "materialized"}
    members = {g["group"]: set(g["members"]) for g in groups if g["group"] in canonical}
    alignment = provenance.Alignment(pin, pin.frames, reps, members, ledgers)
    links = {(e["source"], e["target"]): e["id"] for e in graph["edges"] if e["relation"] == "consolidatesTo"}
    decisions = defaultdict(list)
    for line, finding in enumerate(ledgers["quality-decisions"], 1):
        target = finding["target"]
        decisions[tuple(target) if isinstance(target, list) else target].append(finding)
        if finding["disposition"] == "refine_preferred_label":
            (ref,) = finding["affected"]
            key = canonical.get(ref, ref)
            with index.resolving("nodes", key, ref):
                index.add(
                    "nodes",
                    key,
                    "label",
                    pin.ref(prod.ROOT / "quality-decisions.jsonl", line=line),
                    **alignment.review([finding])[0],
                )

    missing = {e["id"] for e in index.errors if e["kind"] == "nodes"}
    for line, row in enumerate(groups, 1):
        if row["disposition"] != "materialized":
            continue
        cid = row["canonical"]
        authority = pin.ref(prod.ROOT / "groups.jsonl", line=line)
        with index.resolving("nodes", cid, row["group"]):
            for member in row["members"]:
                require(
                    member in index.covered["nodes"]
                    and member not in missing
                    and classes[member] == classes[cid],
                    "UNRESOLVED_MEMBER:" + member,
                )
            evidence = alignment.group(row)
            index.add(
                "nodes",
                cid,
                "canonical",
                authority,
                decisions=alignment.review(decisions[row["group"]]),
                **evidence,
            )
            # Reference the joint decision once, even for large identity groups.
            for member in row["members"]:
                index.add("edges", links[member, cid], "membership", authority, member=member, canonical=cid)

    for line, row in enumerate(ledgers["relations"], 1):
        if row["disposition"] != "materialized":
            continue
        with index.resolving("edges", row["edge"], str(row["triple"])):
            data = alignment.relation(row, canonical, signatures, classes)
            index.add(
                "edges",
                row["edge"],
                "typed",
                pin.ref(prod.ROOT / "relations.jsonl", line=line),
                decisions=alignment.review(decisions[tuple(row["triple"])]),
                **data,
            )


def assemble(index: Index, pin: Inputs, snapshot: Path) -> dict:
    """Check inherited graph preservation, then resolve each support channel independently."""
    spec = yaml.safe_load(pin(SPEC).read_bytes())
    require(spec["ontology"]["version"] == "0.1.9", "ONTOLOGY_DRIFT")
    signatures = Signatures(spec)
    ledgers = {
        name: list(d.rows(pin(prod.ROOT / (name + ".jsonl"))))
        for name in ("groups", "relations", "quality-decisions")
    }
    source = prod.metrics.load_snapshot(pin(d.ROOT / "graph/snapshot.json"))
    authority = prod.load(pin(step13.AUTHORITY))
    routes, refs, lines, aliases = mappings(pin, source, authority)
    graph = prod.metrics.load_snapshot(snapshot)
    prod.check_derivative(
        source, graph, ledgers["groups"], ledgers["relations"], ledgers["quality-decisions"]
    )
    classes = validate(graph, signatures)
    del source
    local_support(index, pin, routes, refs, lines, aliases, authority["version"])
    reps = {o: key for o, (key, _, _) in routes["nodes"].items()}
    del routes, aliases
    alignment_support(index, pin, graph, ledgers, reps, signatures, classes)
    return index.finish(graph)


def build(output: Path = ROOT) -> dict:
    """Stage a fresh package and reject incomplete results at the reader boundary."""
    require(output.resolve().is_relative_to(Path("var").resolve()), "OUTPUT_OUTSIDE_VAR")
    require(not output.exists(), "FRESH_OUTPUT_REQUIRED")
    pin = Inputs()
    snapshot = pin(prod.ROOT / "snapshot.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "package"
        stage.mkdir()
        inherited = pin.used[str(snapshot)]
        shutil.copyfile(snapshot, stage / "snapshot.json")
        require(sha(stage / "snapshot.json") == inherited, "GRAPH_COPY_DRIFT")
        with closing(sqlite3.connect(stage / INDEX)) as db, db:
            index = Index(db)
            summary = assemble(index, pin, stage / "snapshot.json")
            if index.errors:
                d.emit(stage / "unresolved.jsonl", index.errors)
        prod.save(stage / "summary.json", summary)
        outputs = {p.name: sha(p) for p in sorted(stage.iterdir())}
        require(outputs["snapshot.json"] == inherited, "GRAPH_DRIFT")
        prod.save(
            stage / "manifest.json",
            dict(
                version=VERSION,
                complete=summary["complete"],
                ontologyVersion="0.1.9",
                inheritedGraphSha256=inherited,
                inputHashes=dict(sorted(pin.used.items())),
                outputHashes=outputs,
            ),
        )
        stage.rename(output)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build"])
    parser.add_argument("--output", type=Path, default=ROOT)
    args = parser.parse_args()
    result = build(args.output)
    print(json.dumps(result, indent=2))
    if not result["complete"]:
        raise SystemExit(f"Unresolved provenance reported in {args.output / 'unresolved.jsonl'}")
