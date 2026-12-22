"""Read-only Step 17.3 comparison of native GraphRAG and accepted Order 70 full."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from collections.abc import Iterable
import json
from pathlib import Path

from src.evaluation import compute_structural_metrics as metrics
from src.evaluation import step17_trajectory as trajectory
from src.evaluation import study2_structural_report as accepted
from src.evaluation.step17_workload import BASE, FAMILIES

CHECKPOINT = Path("var/study2_step17/production/v1/checkpoint")
MANIFEST_SHA = "3a28792c936e8c7831a8be0fad396852b7b062afc2a50a1131a6d5dff32b1404"
OUT = accepted.METRICS / "step17_3/v1"
RR_REASON = "no_discrete_native_relationship_types"
MEASURES = (
    "nodes",
    "edges",
    "totalInformativeAttributes",
    "averageInformativeAttributesPerNode",
    "totalIncidentEdgeOccurrences",
    "averageIncidentEdgesPerNode",
    "informationDensity",
    "relationalRichness",
)
COLUMNS = {
    "entities": "id human_readable_id title type description text_unit_ids frequency degree",
    "relationships": "id human_readable_id source target description weight combined_degree text_unit_ids",
}


def require(condition: bool, reason: str) -> None:
    """Stop on a broken binding without exposing graph records."""
    if not condition:
        raise ValueError(reason)


def measure(entities: Iterable[dict], relationships: Iterable[dict]) -> dict:
    """Measure exact-title incidence over native IDs without constructing predicate labels."""
    incident = Counter()
    titles = {}
    attributes = 0
    for node in entities:
        uid, title = node["id"], node["title"]
        require(
            isinstance(uid, str) and uid.strip() and uid not in incident, "invalid or duplicate entity ID"
        )
        require(isinstance(title, str) and title not in titles, "invalid or ambiguous entity title")
        titles[title] = uid
        incident[uid] = 0
        attributes += sum(metrics.is_nonempty(node.get(k)) for k in ("title", "description"))

    ids, pairs = set(), set()
    loops = 0
    for edge in relationships:
        uid = edge["id"]
        require(
            isinstance(uid, str) and uid.strip() and uid not in ids, "invalid or duplicate relationship ID"
        )
        ids.add(uid)
        a, b = edge["source"], edge["target"]
        require(
            all(isinstance(x, str) and x.strip() and x in titles for x in (a, b)), "unresolved endpoint"
        )
        source, target = titles[a], titles[b]
        pairs.add((source, target))
        # The historical combined index also requires a relation name. Use only its incidence rule.
        incident[source] += 1
        if target != source:
            incident[target] += 1
        else:
            loops += 1

    n, edges, total = len(incident), len(ids), sum(incident.values())
    require(total == 2 * edges - loops, "incidence mismatch")
    return dict(
        nodes=n,
        edges=edges,
        totalInformativeAttributes=attributes,
        averageInformativeAttributesPerNode=metrics.safe_average(attributes, n),
        totalIncidentEdgeOccurrences=total,
        averageIncidentEdgesPerNode=metrics.safe_average(total, n),
        informationDensity=metrics.safe_average(attributes + total, n),
        relationalRichness=None,
        relationalRichnessReason=RR_REASON,
        integrity=dict(
            isolatedNodes=sum(x == 0 for x in incident.values()),
            selfLoops=loops,
            reciprocalEndpointPairs=sum(a < b and (b, a) in pairs for a, b in pairs),
        ),
    )


def rows(root: Path, name: str, columns: list[str]) -> Iterable[dict]:
    """Read bounded Arrow batches, skipping unrelated text and administrative columns."""
    from pyarrow.parquet import ParquetFile

    with ParquetFile(root / "graph" / (name + ".parquet")) as table:
        if name in COLUMNS:
            require(table.schema_arrow.names == COLUMNS[name].split(), "unexpected native graph schema")
        for batch in table.iter_batches(batch_size=4096, columns=columns):
            yield from batch.to_pylist()


def read(path: Path) -> dict:
    """Load a local JSON record."""
    return json.loads(path.read_bytes())


def authenticate(root: Path) -> dict:
    """Check the sealed manifest, all checkpoint files, sibling state and original JSONL bytes."""
    manifest = accepted.verified(root / "manifest.json", MANIFEST_SHA)
    require(manifest["workflow"] == "finalize_graph", "workflow drift")
    files = manifest["files"]
    for name, digest in files.items():
        require(metrics.sha256_file(root / name) == digest, "checkpoint drift: " + name)
    require(
        metrics.sha256_file(root.parent / "state.sqlite") == manifest["state_sha256"], "state digest drift"
    )
    provenance = read(root / "provenance.json")
    require(provenance["runtime"]["versions"]["graphrag"] == "3.3.0", "producer version drift")
    population = read(root / "population.json")
    bindings = {
        Path(k).name: v
        for k, v in files.items()
        if k.startswith("graph/") or k in ("occurrences.json", "selection.json", "population.json")
    }
    require(provenance["pilot"]["population"] == files["population.json"], "pilot population drift")
    for source in (population["hashes"], provenance["tables"]):
        require(all(bindings[k] == v for k, v in source.items()), "population binding drift")
    require(set(population["inputs"]) == {"documents.jsonl", "manifest.jsonl"}, "input scope")
    for name, digest in population["inputs"].items():
        require(metrics.sha256_file(BASE / name) == digest, "frozen interchange drift")
    return manifest


def coverage(root: Path, result: dict) -> tuple[dict, set[str]]:
    """Reconcile parent and ordered document links without coalescing repeated text-unit IDs."""
    population = read(root / "population.json")
    occurrences = read(root / "occurrences.json")
    with (BASE / "manifest.jsonl").open("rb") as source:
        refs = [json.loads(line) for line in source]
    documents = {r["id"]: (r["parent_id"] or r["id"], r["family"]) for r in refs}
    require(len(documents) == len(refs) == population["documents"], "document count drift")
    links = defaultdict(list)
    families = defaultdict(set)
    units = set()
    native = rows(root, "text_units", ["id", "document_id", "n_tokens"])
    for position, (r, u) in enumerate(zip(occurrences, native, strict=True)):
        doc = r["document"]
        require(
            r["position"] == position
            and r["occurrence"] == f"{doc}:{len(links[doc])}"
            and (r["unit_id"], doc, r["tokens"]) == (u["id"], u["document_id"], u["n_tokens"]),
            "unit binding",
        )
        require(documents[doc] == documents[r["parent"]] == (r["parent"], r["family"]), "parent binding")
        links[doc].append(u["id"])
        units.add(u["id"])
        families[r["family"]].add(r["parent"])
    require(links.keys() == documents.keys() and set(families) == set(FAMILIES), "document coverage")
    for doc in rows(root, "documents", ["id", "text_unit_ids"]):
        require(
            links.pop(doc["id"], None) == doc["text_unit_ids"] and doc["text_unit_ids"], "document links"
        )
    require(not links, "missing documents")
    parents = {family: len(group) for family, group in families.items()}
    totals = dict(
        documents=len(documents),
        parents=sum(parents.values()),
        occurrences=len(occurrences),
        distinct_ids=len(units),
    )
    require(
        totals == result["coverage"]
        and result["completed_units"] == len(occurrences)
        and result["status"] == "ok"
        and result["unresolved"] == result["ambiguous_unresolved"] == 0,
        "incomplete production",
    )
    require(
        parents == {k: v["population"]["parents"] for k, v in population["families"].items()},
        "family coverage",
    )
    return dict(**totals, parentsByFamily=parents), units


def graph_rows(root: Path, name: str, columns: list[str], units: set[str]) -> Iterable[dict]:
    """Check native provenance links without treating them as nodes or attributes."""
    for row in rows(root, name, columns + ["text_unit_ids"]):
        require(row["text_unit_ids"] and units.issuperset(row["text_unit_ids"]), "unresolved text unit")
        yield row


def calculate() -> dict:
    """Derive both full-view rows from authenticated authorities only."""
    manifest = authenticate(CHECKPOINT)
    trajectory.load_policy()
    revision = accepted.verified(accepted.REVISED, accepted.ACCEPTED_SHA)
    evaluator_sha = metrics.sha256_file(Path(metrics.__file__))
    require(evaluator_sha == revision["historicalEvaluatorSha256"], "historical evaluator drift")
    stages, _ = accepted.sources()
    full = stages[70]["views"]["full"]
    require(full["policySha256"] == trajectory.POLICY_SHA256, "policy drift")
    result = read(CHECKPOINT / "result.json")
    scope, units = coverage(CHECKPOINT, result)
    native = measure(
        graph_rows(CHECKPOINT, "entities", ["id", "title", "description"], units),
        graph_rows(CHECKPOINT, "relationships", ["id", "source", "target"], units),
    )
    require(
        result["finalized"] == dict(entities=native["nodes"], relationships=native["edges"]),
        "finalized count drift",
    )
    orphan = read(CHECKPOINT / "orphan_diagnostic.json")
    require(
        all(
            orphan[k] == result["aggregation"][k]
            for k in ("merged_before", "merged_after", "removed", "merged_entities")
        )
        and orphan["merged_before"] - orphan["removed"] == orphan["merged_after"] == native["edges"],
        "orphan accounting drift",
    )
    native["integrity"].update(
        aggregatedEntityRows=orphan["merged_entities"],
        relationshipsBeforeFiltering=orphan["merged_before"],
        orphanRelationshipsRemoved=orphan["removed"],
    )
    return dict(
        version="17.3/1",
        scope="final full graphs",
        coverage=scope,
        graphRAG=native,
        order70Full={k: full[k] for k in MEASURES},
        rules=dict(
            graphRAGAttributes=["title", "description"],
            endpointKey="exact title",
            nodeKey="id",
            incidence="both endpoints, self-loop once",
            rounding="six decimals after division",
        ),
        provenance=dict(
            graphRAGVersion="3.3.0",
            workflow=manifest["workflow"],
            manifestSha256=MANIFEST_SHA,
            checkpointFiles=manifest["files"],
            stateSha256=manifest["state_sha256"],
            inputFiles=read(CHECKPOINT / "population.json")["inputs"],
            order70SnapshotSha256=full["sourceSha256"],
            trajectorySha256=accepted.ACCEPTED_SHA,
            policyVersion=revision["policyVersion"],
            policySha256=trajectory.POLICY_SHA256,
            evaluatorSha256=evaluator_sha,
            implementationSha256=metrics.sha256_file(Path(__file__)),
        ),
    )


def markdown(report: dict) -> str:
    """Render solely from the versioned aggregate, with native RR explicitly unavailable."""
    graph, kg = report["graphRAG"], report["order70Full"]
    checks, scope = graph["integrity"], report["coverage"]
    provenance = report["provenance"]
    require(
        graph["relationalRichness"] is None and graph["relationalRichnessReason"] == RR_REASON, "RR scope"
    )
    lines = [
        "# Study 2 · Final full-graph structural characterization",
        "",
        "Step 17.3 v1 · CLOSED and ACCEPTED after independent researcher review. Step 17 is CLOSED and ACCEPTED. Both graphs cover the four-family corpus. "
        "GraphRAG uses the native Microsoft GraphRAG 3.3.0 Standard checkpoint through `finalize_graph`. "
        "The Multigranular KG uses [Order 70 full](../../step17_1/v1.1.0/trajectory.json) under policy 1.1.0.",
        "",
        "| Measure | GraphRAG | Multigranular KG |",
        "|---|---:|---:|",
    ]
    labels = (
        "Nodes",
        "Directed relationship instances",
        "Informative attribute occurrences",
        "Mean attributes per node",
        "Incident edge occurrences",
        "Mean incidences per node",
        "Information Density",
        "Relational Richness",
    )
    for name, key in zip(labels, MEASURES, strict=True):
        fmt = (
            ","
            if key in ("nodes", "edges", "totalInformativeAttributes", "totalIncidentEdgeOccurrences")
            else ".6f"
        )
        native = (
            "N/A — no discrete native relationship types" if graph[key] is None else format(graph[key], fmt)
        )
        lines.append(f"| {name} | {native} | {format(kg[key],fmt)} |")
    lines.extend(
        [
            "",
            "Information Density divides the sum of informative property occurrences and incident edge occurrences by all nodes. "
            "Each reported mean is rounded independently after division to six decimals. The larger GraphRAG value reflects "
            "more incident edges per node and more counted properties per node, despite smaller absolute populations.",
            "",
            "## Mapping and interpretation",
            "",
            "Each GraphRAG entity ID identifies one node. Exact, unique titles resolve relationship endpoints. Each nonempty "
            "title and description counts once. Nulls, blank strings and empty containers contribute zero. Entity type is "
            "classification. IDs, provenance, statistics and relationship fields contribute no node attributes. Free-text "
            "relationship descriptions do not encode a discrete predicate field. No predicate was inferred. Order 70 RR "
            "independently averages distinct incident predicates per node.",
            "",
            f"Entity IDs, titles and relationship IDs were unique within their respective columns. All endpoints resolved. The denominator includes {checks['isolatedNodes']:,} isolated entities. "
            f"Both directions of {checks['reciprocalEndpointPairs']:,} reciprocal endpoint pairs remain. Each relationship "
            f"contributes once per distinct endpoint. The graph contains {checks['selfLoops']:,} self-loops.",
            "",
            f"Aggregation recorded {checks['aggregatedEntityRows']:,} title–type groups. Native finalization skips "
            "empty and repeated titles. Only finalized entity rows enter the denominator. Native orphan filtering removed "
            f"{checks['orphanRelationshipsRemoved']:,} of {checks['relationshipsBeforeFiltering']:,} merged relationships. "
            "The report preserves the remaining rows as stored.",
            "",
            "Order 70 retains source-local representatives, canonical groups, file inventories and evidence nodes. Its "
            "class-specific properties and supplemental labels differ from GraphRAG’s entity descriptions. Aggregation, "
            "classification, node granularity and relationship multiplicity affect the averages. No file-inventory filter "
            "was applied. The counts describe representation only and cannot establish semantic quality, extraction accuracy, "
            "retrieval performance or QA effectiveness.",
            "",
            "## Coverage and verification",
            "",
            f"The frozen interchange covers {scope['parents']:,} parent artifacts across {scope['documents']:,} documents. "
            f"All {scope['occurrences']:,} text-unit occurrences retain their document links across {scope['distinct_ids']:,} distinct IDs. "
            "Input coverage does not guarantee an entity or relationship for every unit. Native zero-yield units, "
            "initial/gleaning parsing discrepancies, terminal-marker weight changes and orphan filtering remain unchanged.",
            "",
            "From the repository root in `graphrag-baseline`, run `python -B -m src.evaluation.step17_graphrag_structure` "
            "with the frozen checkpoint, sibling state file and original interchange available. The default verifies both "
            "published files byte for byte. Add `--write` to regenerate only these two aggregate files.",
            "",
            "The [aggregate JSON](results.json) records the [implementation](../../../../src/evaluation/step17_graphrag_structure.py), "
            "evaluator, policy, interchange, state and individual checkpoint file hashes. See the "
            "[approved mapping](../../../../docs/evaluation_decisions.md#5-external-comparison-vs-microsoft-graphrag).",
            "",
            f"- Checkpoint manifest SHA-256 `{provenance['manifestSha256']}`",
            f"- Accepted trajectory SHA-256 `{provenance['trajectorySha256']}`",
            "",
        ]
    )
    return "\n".join(lines)


def encode(report: dict) -> bytes:
    """Use stable JSON with explicit null and no non-finite numbers."""
    return (json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def main() -> None:
    """Verify by default and limit explicit writes to the versioned reporting directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    report = calculate()
    outputs = {"results.json": encode(report), "README.md": markdown(report).encode()}
    if args.write:
        OUT.mkdir(parents=True, exist_ok=True)
    for name, data in outputs.items():
        if args.write:
            (OUT / name).write_bytes(data)
        else:
            require((OUT / name).read_bytes() == data, "publication drift: " + name)
    print("Step 17.3 aggregate files written." if args.write else "Step 17.3 aggregate files verified.")


if __name__ == "__main__":
    main()
