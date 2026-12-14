"""Import or independently verify the accepted Step 15 v2 assembly in multigranularkg."""
from __future__ import annotations

import argparse
from collections import defaultdict
from itertools import groupby
import json
import logging
import os
from pathlib import Path
import re

from neo4j import GraphDatabase, READ_ACCESS, WRITE_ACCESS

from src.assembly import Assembly
from src.assembly.neo4j_properties import FORMAT, MANIFEST, PACKAGE, properties, serialized
from src.evaluation.compute_structural_metrics import sha256_file, validate_snapshot

DATABASE = "multigranularkg"
COUNTS = {"nodes": 203545, "edges": 331745}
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


def records(package: Assembly) -> dict:
    """Index the validated snapshot by collection and exact stable ID."""
    graph = package.graph()
    validate_snapshot(graph)
    check(package.manifest["ontologyVersion"] == "0.1.9", "Ontology mismatch")
    check(all(len(graph[k]) == n for k, n in COUNTS.items()), "Unexpected v2 counts")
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


def batches(package: Assembly, graph: dict, kind: str, existing: set):
    """Produce stable, bounded batches, leaving large individual records intact."""
    pending = sorted(
        (signature(kind, r, graph["nodes"]), key) for key, r in graph[kind].items() if key not in existing
    )
    for tokens, group in groupby(pending, key=lambda pair: pair[0]):
        batch, size = [], 0
        for _, key in group:
            props = properties(package, kind, graph[kind][key])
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


def inspect_graph(tx, package: Assembly, graph: dict, complete: bool) -> dict:
    """Stream the whole destination. Permit only an exact subset on restart."""
    seen = {"nodes": set(), "edges": set()}
    for kind in seen:
        for actual in tx.run(SCANS[kind] + RETURNS[kind]):
            props = actual["props"]
            check(
                props.get("assemblyManifestSha256") == MANIFEST and props.get("importFormat") == FORMAT,
                "Foreign data or conflicting package version",
            )
            key = props.get("id")
            check(key in graph[kind] and key not in seen[kind], "Unknown or duplicate stable ID")
            expected = properties(package, kind, graph[kind][key])
            compare(kind, actual, expected)
            seen[kind].add(key)
            if len(seen[kind]) % 25000 == 0:
                progress("verify" if complete else "preflight", kind, len(seen[kind]), len(graph[kind]))
        if complete:
            check(len(seen[kind]) == len(graph[kind]), "Missing " + kind)
        progress("verify" if complete else "preflight", kind, len(seen[kind]), len(graph[kind]))
    return seen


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


def run(session, package: Assembly, graph: dict, action: str) -> dict:
    """Verify without writes or resume an exact same-version load."""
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
    parser.add_argument("action", choices=["import", "verify"])
    action = parser.parse_args().action
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        print("Checking accepted assembly v2", flush=True)
        check(sha256_file(PACKAGE / "manifest.json") == MANIFEST, "Accepted v2 manifest mismatch")
        with Assembly(PACKAGE) as package:
            graph = records(package)
            config = configuration(os.environ)
            mode = READ_ACCESS if action == "verify" else WRITE_ACCESS
            with GraphDatabase.driver(
                config["NEO4J_URI"], auth=(config["NEO4J_USER"], config["NEO4J_PASSWORD"])
            ) as driver:
                with driver.session(database=DATABASE, default_access_mode=mode, fetch_size=100) as session:
                    summary = run(session, package, graph, action)
            print(
                json.dumps(
                    dict(status="ok", action=action, database=DATABASE, package="v2", **COUNTS, **summary)
                )
            )
    except ImportFailure as exc:
        raise SystemExit(str(exc)) from None
    except Exception as exc:
        raise SystemExit(
            f"{action} failed ({type(exc).__name__}). Check v2, configuration and database access."
        ) from None
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    main()
