"""Import, upgrade or independently verify one of the two accepted Step 15 projections."""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import ExitStack
from itertools import groupby
import json
import logging
import os
from pathlib import Path
import re

from neo4j import GraphDatabase, READ_ACCESS, WRITE_ACCESS

from src.assembly import Assembly
from src.assembly.neo4j_properties import (
    FORMAT,
    MANIFEST,
    PACKAGE,
    NAVIGATION,
    V2,
    Projection,
    properties,
    serialized,
)
from src.assembly.neo4j_readback import Readback, ReadbackFailure
from src.evaluation.compute_structural_metrics import sha256_file, validate_snapshot

DATABASE = "multigranularkg"
COUNTS = {"nodes": 203545, "edges": 331745}
TARGET_COUNTS = {"nodes": 203603, "edges": 332490}
FAMILIES = {"publications", "github", "hydroshare", "ciroh_hub"}
BATCH_ROWS = 250
BATCH_BYTES = 4 * 1024 * 1024
RETURNS = {
    "nodes": "RETURN labels(n) AS labels, properties(n) AS props",
    "edges": "RETURN a.id AS source, type(r) AS predicate, b.id AS target, properties(r) AS props",
}
SCANS = {"nodes": "MATCH (n) ", "edges": "MATCH (a)-[r]->(b) "}


class ImportFailure(ValueError):
    """A diagnostic safe to show without connection details or record contents."""


def check(ok: bool, message: str) -> None:
    """Abort a conflicting read or roll back an incomplete batch."""
    if not ok:
        raise ImportFailure(message)


def configuration(environ, path: Path = Path(".env")) -> dict:
    """Follow the repository's process-first, optional export and quoted .env convention."""
    names = ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD", "NEO4J_DB")
    config = {k: environ.get(k, "").strip() for k in names}
    if not all(config.values()) and path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, _, value = line.strip().removeprefix("export ").partition("=")
            key, value = key.strip(), value.strip()
            if key in config and not config[key]:
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                config[key] = value
    for key, value in config.items():
        check(bool(value), "Missing " + key)
    check(config["NEO4J_DB"] == DATABASE, "NEO4J_DB must select multigranularkg")
    return config


def identifier(name: str) -> str:
    """Allow only schema tokens from the pinned snapshot in Cypher text."""
    check(bool(re.fullmatch("[A-Za-z_][A-Za-z0-9_]*", name)), "Invalid schema token")
    return f"`{name}`"


def records(package: Assembly, counts: dict = COUNTS) -> dict:
    """Index the validated snapshot by collection and exact stable ID."""
    graph = package.graph()
    validate_snapshot(graph)
    check(package.manifest["ontologyVersion"] == "0.1.9", "Ontology mismatch")
    check(all(len(graph[k]) == n for k, n in counts.items()), "Unexpected package counts")
    return {k: {record["id"]: record for record in graph[k]} for k in COUNTS}


def schema(session, graph: dict, create: bool) -> None:
    """Require id uniqueness on every actual node label and relationship type."""
    expected = set()
    for entity, kind, field in (("NODE", "nodes", "class"), ("RELATIONSHIP", "edges", "relation")):
        for name in sorted({r[field] for r in graph[kind].values()}):
            token = identifier(name)
            expected.add((entity, name))
            if create:
                pattern = f"(v:{token})" if entity == "NODE" else f"()-[v:{token}]-()"
                session.run(f"CREATE CONSTRAINT IF NOT EXISTS FOR {pattern} REQUIRE v.id IS UNIQUE").consume()
    # SHOW CONSTRAINTS uses entity-specific PROPERTY_UNIQUENESS names in Cypher 25.
    uniqueness = {
        "NODE": {"UNIQUENESS", "NODE_UNIQUENESS", "NODE_PROPERTY_UNIQUENESS"},
        "RELATIONSHIP": {"RELATIONSHIP_UNIQUENESS", "RELATIONSHIP_PROPERTY_UNIQUENESS"},
    }
    found = set()
    for row in session.run("SHOW CONSTRAINTS YIELD type, entityType, labelsOrTypes, properties"):
        entity = row["entityType"]
        names = row["labelsOrTypes"] or []
        if row["type"] in uniqueness.get(entity, ()) and row["properties"] == ["id"] and len(names) == 1:
            found.add((entity, names[0]))
    check(expected <= found, "Missing stable-ID constraints")


def signature(kind: str, record: dict, nodes: dict) -> tuple:
    """Group writes by the original class or directed, typed endpoint signature."""
    if kind == "nodes":
        return (record["class"],)
    return (nodes[record["source"]]["class"], record["relation"], nodes[record["target"]]["class"])


def batches(package: Assembly, graph: dict, kind: str, existing: set, context: Projection = V2):
    """Produce stable, bounded batches, leaving large individual records intact."""
    pending = sorted(
        (signature(kind, r, graph["nodes"]), key) for key, r in graph[kind].items() if key not in existing
    )
    for tokens, group in groupby(pending, key=lambda pair: pair[0]):
        batch, size = [], 0
        for _, key in group:
            props = properties(package, kind, graph[kind][key], context)
            length = len(serialized(props).encode())
            if batch and (len(batch) >= BATCH_ROWS or size + length > BATCH_BYTES):
                yield tokens, batch
                batch, size = [], 0
            batch.append(props)
            size += length
        if batch:
            yield tokens, batch


def compare(kind: str, actual, expected: dict) -> None:
    """Compare the physical graph and every stored property, including JSON and numeric types."""
    if kind == "nodes":
        check(actual["labels"] == [expected["class"]], "Unexpected node labels")
    else:
        check(
            (actual["source"], actual["predicate"], actual["target"])
            == (expected["source"], expected["relation"], expected["target"]),
            "Directed triple mismatch",
        )
    check(serialized(actual["props"]) == serialized(expected), "Property mismatch")


def write_batch(tx, kind: str, tokens: tuple, batch: list[dict]) -> None:
    """A retried transaction can create or re-read exact records, never update existing ones."""
    schema_tokens = tuple(map(identifier, tokens))
    if kind == "nodes":
        pattern = f"MERGE (n:{schema_tokens[0]} {{id: row.id}}) ON CREATE SET n += row "
    else:
        left, predicate, right = schema_tokens
        pattern = (
            f"MATCH (a:{left} {{id: row.source}}) MATCH (b:{right} {{id: row.target}}) "
            f"MERGE (a)-[r:{predicate} {{id: row.id}}]->(b) ON CREATE SET r += row "
        )
    pending = {props["id"]: props for props in batch}
    check(len(pending) == len(batch), "Duplicate batch ID")
    for actual in tx.run("UNWIND $rows AS row " + pattern + RETURNS[kind], rows=batch):
        key = actual["props"]["id"]
        check(key in pending, "Unexpected batch ID")
        compare(kind, actual, pending.pop(key))
    check(not pending, "Incomplete batch or missing endpoint")


def progress(phase: str, kind: str, done: int, total: int) -> None:
    """Report counts only."""
    print(f"{phase} {kind} {done}/{total}", flush=True)


def inspect_graph(
    tx,
    package: Assembly,
    graph: dict,
    complete: bool,
    context: Projection = V2,
    legacy=None,
    readback: Readback | None = None,
) -> dict:
    """Scan before writes. Upgrade requires every v2 ID, verification every target ID."""
    seen = {"nodes": set(), "edges": set()}
    pending = {"nodes": set(), "edges": set()}
    for kind in seen:
        for actual in tx.run(SCANS[kind] + RETURNS[kind]):
            props = actual["props"]
            key = props.get("id")
            check(key in graph[kind] and key not in seen[kind], "Unknown or duplicate stable ID")
            version = props.get("assemblyManifestSha256")
            if legacy and version == MANIFEST:
                old, required = legacy
                check(key in required[kind], "New ID with historical version")
                expected = properties(old, kind, graph[kind][key], V2)
                pending[kind].add(key)
            else:
                check(
                    version == context.manifest and props.get("importFormat") == FORMAT,
                    "Foreign data or conflicting package version",
                )
                expected = properties(package, kind, graph[kind][key], context)
            compare(kind, actual, expected)
            if kind == "edges":
                check(
                    actual["source"] in seen["nodes"] and actual["target"] in seen["nodes"],
                    "Missing endpoint",
                )
            if readback is not None:
                readback.observe(kind, actual)
            seen[kind].add(key)
            if len(seen[kind]) % 25000 == 0:
                progress("verify" if complete else "preflight", kind, len(seen[kind]), len(graph[kind]))
        if complete:
            check(len(seen[kind]) == len(graph[kind]), "Missing " + kind)
        if legacy:
            check(legacy[1][kind] <= seen[kind], "Missing inherited " + kind)
        progress("verify" if complete else "preflight", kind, len(seen[kind]), len(graph[kind]))
    return dict(seen=seen, pending=pending) if legacy else seen


def inherited_ids(old: Assembly, target: Assembly, graph: dict) -> dict:
    """Prove that target graph records and ordered historical support rows are additive."""
    previous = records(old)
    ids = {}
    for kind in COUNTS:
        ids[kind] = set(previous[kind])
        check(
            all(
                key in graph[kind] and serialized(row) == serialized(graph[kind][key])
                for key, row in previous[kind].items()
            ),
            "Changed inherited " + kind,
        )
    del previous
    nodes = graph["nodes"].keys() - ids["nodes"]
    edges = graph["edges"].keys() - ids["edges"]
    check(
        len(nodes) == 58 and all(graph["nodes"][k]["class"] == "EvidenceSpan" for k in nodes),
        "Unexpected span delta",
    )
    check(
        len(edges) == 745
        and sum(graph["edges"][k]["relation"] == "hasEvidence" for k in edges) == 208
        and sum(k.startswith("step15:source:") for k in edges) == 537,
        "Unexpected relationship delta",
    )
    query = "SELECT rowid,kind,id,payload FROM support ORDER BY rowid"
    current = iter(target.db.execute(query))
    for row in old.db.execute(query):
        check(next(current, None) == row, "Inherited support drift")
    return ids


def update_batch(tx, kind: str, tokens: tuple, batch: list[dict], old: Assembly, graph: dict) -> None:
    """Match inherited records in place. Recheck before patching and after writing in one transaction."""
    names = tuple(map(identifier, tokens))
    if kind == "nodes":
        match = f"MATCH (n:{names[0]} {{id: row.id}}) "
        variable = "n"
    else:
        left, predicate, right = names
        match = (
            f"MATCH (a:{left} {{id: row.source}})-[r:{predicate} {{id: row.id}}]->"
            f"(b:{right} {{id: row.target}}) "
        )
        variable = "r"
    query = "UNWIND $rows AS row " + match
    expected = {v["id"]: v for v in batch}
    pending = set(expected)
    check(len(pending) == len(batch), "Duplicate update ID")
    fields = ("id",) if kind == "nodes" else ("id", "source", "target")
    keys = [{field: v[field] for field in fields} for v in batch]
    changes = []
    for actual in tx.run(query + RETURNS[kind], rows=keys):
        props = actual["props"]
        key = props["id"]
        check(key in pending, "Unexpected update ID")
        pending.remove(key)
        target = expected[key]
        if props.get("assemblyManifestSha256") == NAVIGATION.manifest:
            compare(kind, actual, target)
            continue
        compare(kind, actual, properties(old, kind, graph[kind][key], V2))
        patch = {k: v for k, v in target.items() if k not in props or serialized(props[k]) != serialized(v)}
        changes.append(dict({field: target[field] for field in fields}, changes=patch))
    check(not pending, "Missing inherited batch record")
    if changes:
        pending = {v["id"] for v in changes}
        for actual in tx.run(query + f"SET {variable} += row.changes " + RETURNS[kind], rows=changes):
            key = actual["props"]["id"]
            check(key in pending, "Unexpected updated ID")
            pending.remove(key)
            compare(kind, actual, expected[key])
        check(not pending, "Incomplete update")


def upgrade(session, old: Assembly, target: Assembly, graph: dict, ids: dict) -> dict:
    """Permit only the exact v2 to navigation transition, including partial target batches."""
    state = session.execute_read(inspect_graph, target, graph, False, NAVIGATION, (old, ids))
    added = {k: len(graph[k]) - len(state["seen"][k]) for k in COUNTS}
    updated = {k: len(state["pending"][k]) for k in COUNTS}
    dirty = any(added.values()) or any(updated.values())
    schema(session, graph, dirty)
    if dirty:
        for kind in COUNTS:
            done = len(state["seen"][kind]) - updated[kind]
            for create, skip in (
                (True, state["seen"][kind]),
                (False, graph[kind].keys() - state["pending"][kind]),
            ):
                for tokens, batch in batches(target, graph, kind, skip, NAVIGATION):
                    if create:
                        session.execute_write(write_batch, kind, tokens, batch)
                    else:
                        session.execute_write(update_batch, kind, tokens, batch, old, graph)
                    done += len(batch)
                    if done // 25000 != (done - len(batch)) // 25000:
                        progress("upgrade", kind, done, len(graph[kind]))
            progress("upgrade", kind, done, len(graph[kind]))
    if dirty:
        for kind, pattern in SCANS.items():
            count = session.run(pattern + "RETURN count(*) AS n").single(strict=True)["n"]
            check(count == len(graph[kind]), "Unexpected final count for " + kind)
    return dict(added=added, updated=updated)


def verify_navigation(tx, package: Assembly, graph: dict) -> dict:
    """Check direct source access, actual isolates and all canonical paths after exact comparison."""
    families = {
        r["family"]
        for r in tx.run(
            "MATCH (n) WHERE size(n.sourceIds)>0 AND size(n.sourceLocations)>0 "
            "UNWIND n.sourceFamilies AS family RETURN DISTINCT family"
        )
    }
    check(FAMILIES <= families, "Missing family navigation")
    isolated = set(graph["nodes"])
    for edge in graph["edges"].values():
        isolated.discard(edge["source"])
        isolated.discard(edge["target"])
    actual = {
        r["id"]
        for r in tx.run(
            "MATCH (n) WHERE NOT (n)--() AND n.supportCount > 0 AND size(n.sourceLocations)>0 RETURN n.id AS id"
        )
    }
    check(actual == isolated, "Isolate navigation mismatch")
    members = defaultdict(set)
    for row in tx.run(
        "MATCH (m)-[r:consolidatesTo]->(c) WHERE 'canonical' IN c.supportRoutes "
        "AND 'membership' IN r.supportRoutes AND size(m.sourceLocations)>0 "
        "RETURN c.id AS canonical, m.id AS member"
    ):
        members[row["canonical"]].add(row["member"])
    canonical_ids = {key for key in graph["nodes"] if key.startswith("step14-canonical:")}
    check(members.keys() == canonical_ids, "Missing canonical navigation")
    for key in sorted(canonical_ids):
        (decision,) = (s for s in package.lookup("nodes", key) if s["route"] == "canonical")
        check(members[key] == set(decision["members"]), "Canonical membership mismatch")
    reused = tx.run(
        "MATCH ()-[r]->() WHERE 'typed' IN r.supportRoutes AND "
        "any(route IN r.supportRoutes WHERE route IN ['native','derived','deterministic']) "
        "RETURN count(r) AS n"
    ).single(strict=True)["n"]
    check(reused == 3, "Reused assertion support mismatch")
    return dict(families=sorted(families), isolated=len(isolated), canonicals=len(members), reused=reused)


def verify_target(tx, package: Assembly, graph: dict) -> dict:
    """Independently compare every property, then check physical paths and stored evidence."""
    readback = Readback()
    inspect_graph(tx, package, graph, True, NAVIGATION, None, readback)
    result = verify_navigation(tx, package, graph)
    result.update(readback.finish())
    with (package.root / "bindings.jsonl").open() as f:
        result.update(readback.paths(json.loads(line) for line in f))
    return result


def run(session, package: Assembly, graph: dict, action: str) -> dict:
    """Verify without writes or resume an exact same-version load."""
    if action == "verify-navigation":
        schema(session, graph, False)
        return session.execute_read(verify_target, package, graph)
    if action == "verify":
        schema(session, graph, False)
        session.execute_read(inspect_graph, package, graph, True)
        return session.execute_read(verify_navigation, package, graph)
    check(action == "import", "Unknown action")
    existing = session.execute_read(inspect_graph, package, graph, False)
    schema(session, graph, True)
    added = {}
    for kind in ("nodes", "edges"):
        done = len(existing[kind])
        for tokens, batch in batches(package, graph, kind, existing[kind]):
            session.execute_write(write_batch, kind, tokens, batch)
            done += len(batch)
            if done // 25000 != (done - len(batch)) // 25000:
                progress("import", kind, done, len(graph[kind]))
        progress("import", kind, done, len(graph[kind]))
        added[kind] = done - len(existing[kind])
    for kind, pattern in SCANS.items():
        count = session.run(pattern + "RETURN count(*) AS n").single(strict=True)["n"]
        check(count == len(graph[kind]), "Unexpected final count for " + kind)
    return dict(added=added)


def main() -> None:
    """Connect only on explicit CLI execution and never print connection or server error details."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["import", "verify", "upgrade", "verify-navigation"])
    action = parser.parse_args().action
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        target = action in ("upgrade", "verify-navigation")
        context = NAVIGATION if target else V2
        counts = TARGET_COUNTS if target else COUNTS
        print("Checking accepted " + context.version, flush=True)
        check(sha256_file(context.path / "manifest.json") == context.manifest, "Accepted manifest mismatch")
        with ExitStack() as stack:
            package = stack.enter_context(Assembly(context.path))
            graph = records(package, counts)
            if target:
                check(
                    package.manifest["derivative"] == "study2-source-navigation/1"
                    and package.manifest["inputHashes"].get(str(PACKAGE / "manifest.json")) == MANIFEST,
                    "Unexpected navigation lineage",
                )
            if action == "upgrade":
                check(sha256_file(PACKAGE / "manifest.json") == MANIFEST, "Accepted v2 manifest mismatch")
                old = stack.enter_context(Assembly(PACKAGE))
                ids = inherited_ids(old, package, graph)
            config = configuration(os.environ)
            mode = READ_ACCESS if action.startswith("verify") else WRITE_ACCESS
            with GraphDatabase.driver(
                config["NEO4J_URI"], auth=(config["NEO4J_USER"], config["NEO4J_PASSWORD"])
            ) as driver:
                with driver.session(database=DATABASE, default_access_mode=mode, fetch_size=100) as session:
                    if action == "upgrade":
                        summary = upgrade(session, old, package, graph, ids)
                    else:
                        summary = run(session, package, graph, action)
            print(
                json.dumps(
                    dict(
                        status="ok",
                        action=action,
                        database=DATABASE,
                        package=context.version,
                        **counts,
                        **summary,
                    )
                )
            )
    except (ImportFailure, ReadbackFailure) as exc:
        raise SystemExit(str(exc)) from None
    except Exception as exc:
        raise SystemExit(
            f"{action} failed ({type(exc).__name__}). Check package, configuration and database access."
        ) from None
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    main()
