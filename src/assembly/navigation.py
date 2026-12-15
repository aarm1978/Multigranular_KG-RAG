"""Verify documentary paths and add only missing Step 15 evidence bridges."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import zlib

import yaml

from src.assembly import Assembly, INDEX, VERSION
from src.assembly.documentary import BASE, PARENT, Pins, Documents, check_span
from src.assembly.step15 import SPEC, Signatures, validate, provenance
from src.evaluation.step14_extraction_duplicates import digest
from src.evaluation.step14_identity_preview import encoded, require, sha
from src.evaluation.step14_semantic_candidates import token

OUTPUT = Path("var/study2_step15/source-navigation/v1")
POLICY = "study2-source-navigation/1"
DELTA = "provenance-delta.jsonl"
AUDIT = "bindings.jsonl"
# Only a directly attested owner edge can terminate a path. No free semantic traversal.
STRUCTURAL = {
    "hasStep",
    "hasParameter",
    "hasExample",
    "hasSection",
    "hasIdentifier",
    "hasComponent",
    "hasMeasurement",
    "hasModelVersion",
    "affiliatedWith",
    "hasFile",
    "hasSourceFile",
    "hasMember",
}


def rows(base: Assembly, kind: str):
    """Use stable row references within the SHA-pinned parent SQLite file."""
    for i, key, payload in base.db.execute(
        "SELECT rowid,id,payload FROM support WHERE kind=? ORDER BY rowid", (kind,)
    ):
        yield i, key, json.loads(zlib.decompress(payload))


def forest(edges: dict, roots: dict, attestations) -> dict:
    """Find deterministic shortest owner-specific paths, excluding cross-owner shortcuts."""
    adj = defaultdict(list)
    for owner, eid, ref, containment in attestations:
        e = edges[eid]
        a, b = e["source"], e["target"]
        if owner not in (a, b) and e["relation"] not in STRUCTURAL and not containment:
            continue
        # Search outward. Only the owner incidence can be reversed. Structural and
        # frozen discourse containment hops must lead from parent to child.
        if b == owner:
            a, b = b, a
        if a != b and (a == owner or a not in roots):
            adj[owner, a].append((eid, ref, b))
    paths = {}
    for owner in roots:
        paths[owner, owner] = []
        queue = deque([owner])
        while queue:
            x = queue.popleft()
            for eid, ref, y in sorted(adj.get((owner, x), ())):
                if (y, owner) not in paths:
                    paths[y, owner] = [[eid, ref], *paths[x, owner]]
                    if y not in roots:
                        queue.append(y)
    return paths


def attest(base: Assembly, docs: Documents):
    """A witness identifies the precise inherited assertion support for its owner."""
    for ref, eid, s in rows(base, "edges"):
        for owner in docs.edge_owners(s):
            yield owner, eid, ref, s["route"] == "derived" and s["record"]["rule"] == "D26-discourse"


def bridge(entity: str, owner: str, root: dict, span: list, e: dict) -> tuple:
    """Use one resource per exact documentary fragment, shared only at identical coordinates."""
    require(owner == root["retained"] and owner != entity, "BRIDGE_OWNER_DRIFT")
    check_span(root, span, e)
    doc, start, end, h = span
    sid = "step15:span:" + token(span)
    node = dict(
        id=sid,
        inventoryId="A-PROV01",
        attributes=dict(
            sourceArtifact=root["artifact"],
            sourceLocation=dict(document=doc, start=start, end=end, evidenceHash=h),
            evidenceText=e["evidenceText"],
            version=doc[2:],
            extractionMethod=e.get("extractionMethod", "LLM"),
        ),
    )
    node["class"] = "EvidenceSpan"
    links = [
        dict(
            id="step15:evidence:" + token([source, "hasEvidence", sid]),
            source=source,
            relation="hasEvidence",
            inventoryId="PROV-R1",
            target=sid,
        )
        for source in (entity, owner)
    ]
    return node, *links


def walk(entity: str, owner: str, path: list, edges: dict) -> None:
    """Check the actual incident endpoints in traversal order, including reverse hops."""
    current = entity
    for eid, _ in path:
        edge = edges[eid]
        require(current in (edge["source"], edge["target"]), "DISCONNECTED_WITNESS:" + eid)
        current = edge["target"] if current == edge["source"] else edge["source"]
    require(current == owner, "WRONG_WITNESS_OWNER:" + entity)


def canonical(base: Assembly, cid: str, entry: dict, links: dict, covered: set) -> dict:
    """Delegate to every member's own binding records over the exact inherited membership."""
    via = []
    for member in entry["record"]["members"]:
        eid = links[member, cid]
        require(
            member in covered
            and any(
                s["route"] == "membership" and s["canonical"] == cid and s["member"] == member
                for s in base._records("edges", eid)
            ),
            "UNBOUND_MEMBER:" + member,
        )
        via.append(dict(member=member, edge=eid))
    require(via, "EMPTY_CANONICAL")
    return dict(entity=cid, status="canonical", via=via)


def declaration_span(s: dict, root: dict, docs: Documents):
    """Use only a literal uniquely localized by the declaring Paper's frozen line interval."""
    for d in s["record"].get("attributes", {}).get("sourceDeclarations", []):
        if d.get("sourceArtifact") != root["artifact"] or not d.get("lineStart") or not d.get("lineEnd"):
            continue
        name = root["revision"]
        revisions = {
            (u["rawFileSha256"], u["canonicalTextSha256"])
            for u in docs.sources.units.values()
            if u["canonicalArtifactID"] == root["artifact"] and u["sourceFile"] == name
        }
        if len(revisions) != 1:
            continue
        raw, canonical_hash = revisions.pop()
        text = docs.sources.document(name, raw, canonical_hash)
        lines = text.splitlines(keepends=True)
        lo, hi = d["lineStart"] - 1, d["lineEnd"]
        quote = d["evidenceText"]
        section = "".join(lines[lo:hi])
        if not (0 <= lo < hi <= len(lines) and quote and section.count(quote) == 1):
            continue
        start = len("".join(lines[:lo])) + section.index(quote)
        doc = ["publications", root["artifact"], name, raw, canonical_hash]
        return [doc, start, start + len(quote), digest(quote)], dict(
            d, sourceArtifactID=root["artifact"], evidenceHash=digest(quote), extractionMethod="deterministic"
        )
    return None


def derive(base: Assembly, graph: dict, docs: Documents, paths: dict, emit) -> tuple:
    """Audit every original binding and bridge a missing pair once, never by node degree."""
    edges = {e["id"]: e for e in graph["edges"]}
    links = {(e["source"], e["target"]): e["id"] for e in graph["edges"] if e["relation"] == "consolidatesTo"}
    coverage = set()
    groups = {}
    counts = Counter()
    additions = {}
    delta = []
    bindings = defaultdict(list)
    authorities = []
    for ref, key, s in rows(base, "nodes"):
        route = s["route"]
        if route == "canonical":
            groups[key] = s
            continue
        if route == "label":
            continue
        require(docs.reps[s["original"]] == key, "MAPPING_DRIFT:" + key)
        if route == "native":
            for owner in sorted({owner for owner, _, _ in docs.native(s)}):
                bindings[key, owner].append(ref)
        elif route == "deterministic":
            owners = docs.deterministic(s)
            if key in docs.roots:
                owners.add(key)
            for owner in sorted(owners):
                bindings[key, owner].append(ref)
            if not owners or "locator" in s:
                authorities.append(
                    dict(
                        entity=key,
                        parentRow=ref,
                        status="structured" if owners else "configuration",
                        authority=s.get("locator") or s["authority"],
                    )
                )
        else:
            require(route == "vocabulary", "UNKNOWN_NODE_ROUTE:" + route)
            provenance.native(s["record"], docs.sources, docs.pin)
            authorities.append(
                dict(entity=key, parentRow=ref, status="vocabulary", authority=s["vocabulary"])
            )

    for row in authorities:
        coverage.add(row["entity"])
        counts[row["status"]] += 1
        emit(row)
    missing = set()
    for (key, owner), refs in sorted(bindings.items()):
        root = docs.roots[owner]
        row = dict(entity=key, owner=owner, parentRows=refs)
        path = paths.get((key, owner))
        if path is None:
            fragment = None
            structured = True
            metadata = []
            for ref in refs:
                (payload,) = base.db.execute("SELECT payload FROM support WHERE rowid=?", (ref,)).fetchone()
                s = json.loads(zlib.decompress(payload))
                if s["route"] == "native":
                    structured = False
                    fragment = next(((span, e) for oid, span, e in docs.native(s) if oid == owner), None)
                elif s["route"] == "deterministic":
                    record = s["record"]
                    require(
                        record["evidence"]["extractionMethod"] == "deterministic"
                        and record["evidence"]["sourceLocation"]
                        and s["authority"]["jsonPointer"],
                        "UNBOUND_METADATA",
                    )
                    field = record.get("internalLineage", {}).get("phaseAField")
                    if root["family"] == "hydroshare":
                        prefix = root["original"] + ":"
                        location = record["evidence"]["sourceLocation"]
                        field = location[len(prefix) :] if location.startswith(prefix) else None
                    if not field:
                        structured = False
                    metadata.append(
                        dict(
                            authority=s["authority"],
                            field=field,
                            sourceLocation=record["evidence"]["sourceLocation"],
                        )
                    )
                    if root["family"] != "publications":
                        continue
                    fragment = declaration_span(s, root, docs)
                    if any(
                        d.get("sourceArtifact") == root["artifact"] and d.get("lineStart")
                        for d in s["record"]["attributes"].get("sourceDeclarations", [])
                    ):
                        structured = False
                if fragment:
                    break
            if fragment:
                span, e = fragment
                records = bridge(key, owner, root, span, e)
                proof = dict(entity=key, owner=owner, parentRow=ref, span=span, evidence=e, source=root)
                line = len(delta) + 1
                delta.append(dict(proof=proof, records=records))
                for record in records:
                    rid = record["id"]
                    require(additions.setdefault(rid, record) == record, "SPAN_COLLISION:" + rid)
                for edge in records[1:]:
                    edges[edge["id"]] = edge
                path = [[r["id"], None] for r in records[1:]]
                row.update(status="bridged", deltaLine=line)
            elif structured and metadata:
                row.update(status="metadata", fields=metadata)
            else:
                row.update(status="unresolved", cause="NO_VERIFIABLE_PASSAGE")
                missing.add(key)
        else:
            row["status"] = "inherited" if path else "root"
        if path is not None:
            walk(key, owner, path, edges)
            row["path"] = path
        if row["status"] != "unresolved":
            coverage.add(key)
        counts[row["status"]] += 1
        emit(row)
    valid_members = coverage - missing
    for cid, entry in sorted(groups.items()):
        if not set(entry["record"]["members"]) <= valid_members:
            counts["unresolved"] += 1
            emit(dict(entity=cid, status="unresolved", cause="UNRESOLVED_MEMBER"))
            continue
        emit(canonical(base, cid, entry, links, coverage))
        coverage.add(cid)
        counts["canonical"] += 1
    for key in sorted(
        {n["id"] for n in graph["nodes"]} - coverage - {k for k, _ in bindings} - groups.keys()
    ):
        emit(dict(entity=key, status="unresolved", cause="NO_OWNER_OR_AUTHORITY"))
        counts["unresolved"] += 1
    return additions, delta, counts


def supports(delta: list, digest: str):
    """Keep both assertions' justifications distinct and bind them to the same verified fragment."""
    for line, row in enumerate(delta, 1):
        for role, record in zip(
            ("fragment", "entity_occurrence", "document_owner"), row["records"], strict=True
        ):
            entry = dict(
                route="navigation",
                role=role,
                record=row["proof"],
                authority=dict(file=DELTA, line=line, sha256=digest),
            )
            yield ("nodes" if role == "fragment" else "edges"), record["id"], entry


def check(root: Path, base: Assembly, graph: dict, delta: list, manifest: dict) -> None:
    """Check actual graph records, retained ordered supports, and every new lookup."""
    with Assembly(root) as child:
        require(child.manifest == manifest, "MANIFEST_DRIFT")
        actual = child.graph()
        for kind in ("nodes", "edges"):
            observed = actual.pop(kind)
            require(
                len(observed) == len(graph[kind])
                and all(encoded(a) == encoded(b) for a, b in zip(observed, graph[kind])),
                "RECORD_DRIFT:" + kind,
            )
        require(actual == {k: v for k, v in graph.items() if k not in ("nodes", "edges")}, "METADATA_DRIFT")
        query = "SELECT rowid,kind,id,payload FROM support ORDER BY rowid"
        cursor = iter(child.db.execute(query))
        for item in base.db.execute(query):
            require(next(cursor, None) == item, "SUPPORT_DRIFT:" + item[2])
        for kind, key, entry in supports(delta, manifest["outputHashes"][DELTA]):
            row = next(cursor, None)
            require(
                row
                and row[1:3] == (kind, key)
                and zlib.decompress(row[3]) == encoded(entry)
                and entry in child.lookup(kind, key),
                "PROOF_DRIFT:" + key,
            )
        require(next(cursor, None) is None, "UNEXPECTED_SUPPORT")


def package(root: Path, base: Assembly, pin: Pins, graph: dict, signatures: Signatures, build: bool) -> dict:
    """Replay from the pinned parent on both build and verify, streaming the binding ledger."""
    docs = Documents(base, pin)
    edges = {e["id"]: e for e in graph["edges"]}
    paths = forest(edges, docs.roots, attest(base, docs))
    print("Indexed owner-attested paths. Checking original bindings.", flush=True)
    with (root / AUDIT).open("xb" if build else "rb") as stream:

        def emit(row: dict):
            """Compare every witness with independently replayed evidence and graph adjacency."""
            literal = encoded(row) + b"\n"
            if build:
                stream.write(literal)
            else:
                require(stream.readline() == literal, "BINDING_DRIFT:" + row["entity"])

        for owner, source in sorted(docs.roots.items()):
            emit(dict(entity=owner, status="inventory", source=source))
        additions, delta, counts = derive(base, graph, docs, paths, emit)
        require(build or not stream.read(1), "EXTRA_BINDINGS")
    del paths
    inherited = {k: len(graph[k]) for k in ("nodes", "edges")}
    require(
        not set(additions).intersection(edges)
        and not set(additions).intersection(n["id"] for n in graph["nodes"]),
        "INHERITED_ID_COLLISION",
    )
    for record in additions.values():
        graph["nodes" if "class" in record else "edges"].append(record)
    graph["snapshot_type"] = POLICY
    validate(graph, signatures)
    prior = json.loads((BASE / "summary.json").read_bytes())["unresolvedRecords"]
    bridged = {(d["proof"]["entity"], d["proof"]["owner"]) for d in delta}
    require(all((r["target"], r["source"]) in bridged for r in prior), "MISSING_HUB_PAPER_BRIDGE")
    summary = dict(
        complete=not counts["unresolved"],
        unresolved=counts["unresolved"],
        inherited=inherited,
        nodes=len(graph["nodes"]),
        edges=len(graph["edges"]),
        addedSpans=len(graph["nodes"]) - inherited["nodes"],
        addedLinks=len(graph["edges"]) - inherited["edges"],
        bindingCounts=counts,
        graphPaths=counts["inherited"] + counts["bridged"],
        inheritedSemanticHolds=prior,
        inventoryOwners=len(docs.roots),
        authorityOnly=counts["metadata"] + counts["vocabulary"] + counts["configuration"],
    )
    if build:
        with (root / "snapshot.json").open("x") as f:
            json.dump(graph, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        shutil.copyfile(BASE / "edge-delta.jsonl", root / "edge-delta.jsonl")
        shutil.copyfile(BASE / INDEX, root / INDEX)
    for name, content in (
        (DELTA, b"".join(encoded(row) + b"\n" for row in delta)),
        ("summary.json", encoded(summary)),
    ):
        if build:
            (root / name).write_bytes(content)
        else:
            require((root / name).read_bytes() == content, "REPLAY_DRIFT:" + name)
    if build:
        with closing(sqlite3.connect(root / INDEX)) as db, db:
            db.executemany(
                "INSERT INTO support VALUES (?,?,?)",
                (
                    (kind, key, zlib.compress(encoded(entry), 1))
                    for kind, key, entry in supports(delta, sha(root / DELTA))
                ),
            )
    hashes = {
        k: sha(root / k) for k in (INDEX, "snapshot.json", "summary.json", "edge-delta.jsonl", DELTA, AUDIT)
    }
    require(
        hashes["edge-delta.jsonl"] == base.manifest["outputHashes"]["edge-delta.jsonl"],
        "HISTORICAL_DELTA_DRIFT",
    )
    manifest = dict(
        version=VERSION,
        derivative=POLICY,
        ontologyVersion="0.1.9",
        complete=summary["complete"],
        inheritedGraphSha256=base.manifest["outputHashes"]["snapshot.json"],
        inputHashes=pin.used,
        outputHashes=hashes,
    )
    if build:
        (root / "manifest.json").write_bytes(encoded(manifest))
    if summary["complete"]:
        check(root, base, graph, delta, manifest)
    return summary


def run(action: str) -> dict:
    """Publish once. Keep incomplete diagnostics and refuse a success exit."""
    build = action == "build"
    require(action in ("build", "verify") and (not build or not OUTPUT.exists()), "FRESH_OUTPUT_REQUIRED")
    require(sha(BASE / "manifest.json") == PARENT, "SOURCE_LINKS_PIN_DRIFT")
    with Assembly(BASE) as base:
        pin = Pins(base)
        spec = yaml.safe_load(pin(SPEC).read_bytes())
        require(spec["ontology"]["version"] == "0.1.9", "ONTOLOGY_DRIFT")
        signatures = Signatures(spec)
        graph = base.graph()
        validate(graph, signatures)
        print("Validated source-links/v1. Resolving corpus owners.", flush=True)
        if build:
            OUTPUT.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=OUTPUT.parent) as tmp:
                stage = Path(tmp) / "package"
                stage.mkdir()
                summary = package(stage, base, pin, graph, signatures, True)
                stage.rename(OUTPUT)
        else:
            summary = package(OUTPUT, base, pin, graph, signatures, False)
        print(json.dumps(summary, indent=2, sort_keys=True))
        require(summary["complete"], "UNRESOLVED_NAVIGATION: inspect bindings.jsonl")
        return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    run(parser.parse_args().action)
