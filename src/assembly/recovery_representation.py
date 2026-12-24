"""R6.2. Offline representation checks and isolated researcher-terminal transition."""
import argparse
from collections import Counter
from contextlib import contextmanager
import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from src.assembly import Assembly, neo4j_properties as prop, neo4j_import as neo, neo4j_readback as rb
from src.assembly import rdf, rdf_terms, rdf_verify
from src.evaluation import recovery_structure as st

r, require = st.recovery, st.require
TARGET = prop.Projection(r.ORDER70, st.PINS[r.ORDER70], "source-navigation-extended/v1")
DATABASE = "multigranularkgrecovery"
RDF = r.BASE / "rdf-extended/v1"


def implementation(*files):
    """Record code dependencies relative to the repository."""
    return {str(Path(f).relative_to(Path.cwd())): st.sha(Path(f)) for f in files}


def rdf_inputs():
    """Keep both ontology pins and replace the historical navigation stamp."""
    pins = dict(rdf.PINS)
    require(pins.pop(str(prop.NAVIGATION.path / "manifest.json")) == prop.NAVIGATION.manifest, "RDF_PARENT")
    return (
        pins
        | st.parents()
        | implementation(__file__, rdf.__file__, rdf_terms.__file__, rdf_verify.__file__, prop.__file__)
    )


def exchange(verify):
    """Use the native streaming N-Quads writer and independent block parser."""
    pins = rdf_inputs()
    with r.parents(True), patch.multiple(rdf, NAVIGATION=TARGET, PINS=pins):
        require(r.check(TARGET.path) == TARGET.manifest, "ORDER70")
        return rdf.run(verify, RDF)


def difference(before, after):
    """List obsolete, additional and changed physical records by exact stable ID."""
    return dict(
        retired=sorted(before.keys() - after.keys()),
        added=sorted(after.keys() - before.keys()),
        changed=sorted(i for i in before.keys() & after.keys() if before[i] != after[i]),
    )


def sample(package, graph, delta, typed):
    """Exercise native RDF readback on a closed sample including every typed assertion."""
    selected = set(typed)
    seen = set()
    added = set(delta["edges"]["added"])
    for i, e in graph["edges"].items():
        token = (e["inventoryId"], e["relation"], i in added)
        if token not in seen or "87-corrigendum" in (e["source"], e["target"]):
            selected.add(i)
            seen.add(token)
    edges = [graph["edges"][i] for i in sorted(selected)]
    ids = {e[k] for e in edges for k in ("source", "target")}
    ids.update(i for i in delta["nodes"]["added"] if i.startswith("step14-canonical:"))
    sub = dict(nodes=[graph["nodes"][i] for i in sorted(ids)], edges=edges)
    proxy = SimpleNamespace(graph=lambda: sub, lookup=package.lookup)
    with TemporaryDirectory() as temp:
        path = Path(temp) / rdf.DATASET
        counts = rdf.process(proxy, path, False)
        require(rdf.process(proxy, path, True) == counts, "RDF_SAMPLE")
        return dict(**counts, sha256=st.sha(path))


def target_counts():
    """Read counts from the pinned navigation summary."""
    summary = st.load(r.ORDER70 / "summary.json")
    return {k: summary[k] for k in ("nodes", "edges")}


def plan(verify):
    """Audit the replacement boundary without connecting to any server."""
    pins = rdf_inputs() | implementation(neo.__file__, rb.__file__)
    old = prop.NAVIGATION
    pins[str(old.path / "manifest.json")] = old.manifest
    require(st.sha(old.path / "manifest.json") == old.manifest, "OLD_GRAPH")
    with Assembly(old.path) as historical:
        before = neo.records(historical, neo.TARGET_COUNTS)
    with r.reader() as package:
        graph = neo.records(package, target_counts())
        delta = {k: difference(before[k], graph[k]) for k in graph}
        del before
        rdf.Terms().check({k: list(v.values()) for k, v in graph.items()})
        require(r.check(r.align.OUTPUT) == st.PINS[r.align.OUTPUT], "ORDER60")
        rows = st.logical.dedup.rows
        swaps = {
            x["predecessor"]["canonical"]: x["canonical"]
            for x in rows(r.align.OUTPUT / "groups.jsonl")
            if x.get("predecessor")
        }
        typed = {x["edge"] for x in rows(r.align.OUTPUT / "relations.jsonl")}
        canon = {
            k: {i for i in ids if i.startswith("step14-canonical:")} for k, ids in delta["nodes"].items()
        }
        require(
            canon["retired"] == swaps.keys() and set(swaps.values()) <= canon["added"],
            "CANONICAL_REPLACEMENT",
        )
        require(typed <= graph["edges"].keys(), "TYPED")
        lineage = r.align.RELATIONS / "historical-lineage.jsonl"
        pins[str(lineage)] = st.sha(lineage)
        require(
            pins[str(lineage)] == st.load(r.align.OUTPUT / "manifest.json")["inputHashes"][str(lineage)],
            "LINEAGE",
        )
        decisions = Counter(x["decision"] for x in rows(lineage))
        smoke = sample(package, graph, delta, typed)
    path = st.PRIVATE / "transition.json"
    st.publish(path, dict(delta=delta, replacements=swaps, inputs=pins), verify)
    result = dict(
        inputs=pins,
        transitionSha256=st.sha(path),
        target=target_counts(),
        delta={k: {a: len(v) for a, v in d.items()} for k, d in delta.items()},
        canonical={k: len(v) for k, v in canon.items()},
        typedLineage=decisions,
        rdfSample=smoke,
    )
    st.publish(st.OUT / "representations.json", result, verify)
    return {k: v for k, v in result.items() if k != "inputs"}


@contextmanager
def expectations():
    """Apply the recovered navigation denominators to native physical-path checks."""
    summary = st.load(r.ORDER70 / "summary.json")
    links = st.load(r.LINKS / "summary.json")
    bindings = dict(summary["bindingCounts"], inventory=summary["inventoryOwners"])
    with patch.object(neo, "NAVIGATION", TARGET), patch.multiple(
        rb, EXPECTED_BINDINGS=bindings, EXPECTED_LINKS={k: links[k] for k in ("added", "reused")}
    ):
        yield


def offline_projection():
    """Exercise every projected property and proof path locally, without a database."""
    st.parents()
    with r.reader() as package, expectations():
        graph = neo.records(package, target_counts())
        read = rb.Readback()
        for kind in graph:
            for _, batch in neo.batches(package, graph, kind, set(), TARGET):
                for p in batch:
                    read.observe(
                        kind,
                        dict(
                            props=p,
                            source=p.get("source"),
                            predicate=p.get("relation"),
                            target=p.get("target"),
                        ),
                    )
        with (r.ORDER70 / "bindings.jsonl").open() as stream:
            return read.finish() | read.paths(json.loads(line) for line in stream)


def guard(session):
    """Reject aliases pointing elsewhere, even if configuration names the staging DB."""
    actual = session.run("CALL db.info() YIELD name RETURN name").single(strict=True)["name"]
    require(actual == DATABASE and actual != neo.DATABASE, "UNSAFE_DATABASE")


def transition(session, package, graph, write):
    """Allow only empty or exact same-stamp partial imports and verify every record."""
    guard(session)
    if write:
        seen = session.execute_read(neo.inspect_graph, package, graph, False, TARGET)
        neo.schema(session, graph, True)
        for kind in ("nodes", "edges"):
            for tokens, batch in neo.batches(package, graph, kind, seen[kind], TARGET):
                session.execute_write(neo.write_batch, kind, tokens, batch)
    neo.schema(session, graph, False)
    with expectations():
        return session.execute_read(neo.verify_target, package, graph)


def terminal(execute, write=False, after=None):
    """Require explicit opt-in and a separate, fixed database for any live operation."""
    require(execute and os.environ.get("NEO4J_DB") == DATABASE and DATABASE != neo.DATABASE, "STAGING_OPT_IN")
    st.parents()
    with patch.object(neo, "DATABASE", DATABASE):
        config = neo.configuration(os.environ)
    logging.disable(logging.CRITICAL)
    with r.reader() as package:
        graph = neo.records(package, target_counts())
        with neo.GraphDatabase.driver(
            config["NEO4J_URI"], auth=(config["NEO4J_USER"], config["NEO4J_PASSWORD"])
        ) as driver:
            with driver.session(
                database=DATABASE,
                default_access_mode=neo.WRITE_ACCESS if write else neo.READ_ACCESS,
                fetch_size=100,
            ) as session:
                result = transition(session, package, graph, write)
                st.publish(
                    st.PRIVATE / "readback.json",
                    dict(
                        database=DATABASE,
                        manifest=TARGET.manifest,
                        counts=target_counts(),
                        verification=result,
                    ),
                    False,
                )
                return after(session) if after else result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=["plan", "verify-plan", "rdf-build", "rdf-verify", "projection", "stage", "readback"],
    )
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if args.action in ("stage", "readback"):
        result = terminal(args.execute, args.action == "stage")
    elif args.action == "projection":
        result = offline_projection()
    elif args.action.startswith("rdf-"):
        result = exchange(args.action == "rdf-verify")
    else:
        result = plan(args.action == "verify-plan")
    print(json.dumps(result, sort_keys=True))
