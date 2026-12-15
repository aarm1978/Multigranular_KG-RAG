"""Measure only the accepted Step 15 navigation graph and preview Order 70 offline."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
import json
import os
from pathlib import Path
import subprocess

from src.assembly import Assembly
from src.assembly.neo4j_properties import NAVIGATION, V2
from src.assembly.step15 import CHECKPOINT, Inputs
from src.evaluation import compute_structural_metrics as metrics
from src.evaluation import step14_deduplicated_alignment as dedup
from src.evaluation import step14_materialization as prod
from src.evaluation.step14_identity_preview import require, sha

OUTPUT = Path("var/study2_step16/order70/v1")
RESULTS = Path("results/metrics")
LABEL = "step16_final_assembled"
EIGHT = (
    "Tool",
    "Algorithm",
    "Workflow",
    "AgentBasedModel",
    "ConceptualModel",
    "MLModel",
    "ProcessBasedModel",
    "StatisticalModel",
)
# docs/study2_order50_frozen_scope_checkpoint.md
EARLY = {
    10: "f170423aef593bfb7d5832b7139c181512f216c0d73fe2aa77ac0da92e41c3fd",
    20: "504dfd9e5c6f97fdf4de83b7d4f33f917b98e34769a83d5c1cd6afd4dace8f73",
    30: "dd26b5913e678373ebda899fca0a41d4fb3d5e2eb3b847c3bad891b468fb6569",
    40: "3e5529be4338455098da92b0edbf2db9f6ef9c79f802496a2fec34ab4d6a9ba3",
    50: "d98c065cc0f0bc78aa40e7552bdb809de2a44a11d02bf19abe2a0c77e137a43e",
}
ADDITIONS = (58, 537, 208)


class Pins(Inputs):
    """Follow only the manifest branches needed for graph and identity comparisons."""

    def __init__(self):
        """Bind navigation to the accepted v2 and Step 14 authorities."""
        self.used = {}
        self.expected = {str(NAVIGATION.path / "manifest.json"): NAVIGATION.manifest}
        self.package(NAVIGATION.path)
        self(V2.path / "manifest.json", V2.manifest)
        self.package(V2.path)
        self(prod.ROOT / "manifest.json", CHECKPOINT)
        self.production = self.package(prod.ROOT)["outputHashes"]
        self.package(dedup.ROOT)

    def history(self) -> list[dict]:
        """Authenticate the tracked copies and bind both Step 14 graph inputs."""
        folder = RESULTS / "snapshots"
        records = metrics.load_snapshot_records(folder)
        require([r["trajectoryOrder"] for r in records] == [*EARLY, 55, 60], "TRAJECTORY_DRIFT")
        for record in records:
            path = folder / (record["label"] + ".json")
            digest = EARLY.get(record["trajectoryOrder"]) or self.production[path.name]
            self.expected.setdefault(str(path), digest)
            self(path, digest)
        for record, path in zip(
            records[-2:], (dedup.ROOT / "graph/snapshot.json", prod.ROOT / "snapshot.json")
        ):
            require(record["input"]["path"] == str(path), "METRIC_INPUT_DRIFT")
            self(path, record["input"]["sha256"])
        return records


def classes(graph: dict) -> dict[str, str]:
    """Index physical nodes without collapsing duplicate IDs."""
    result = {n["id"]: n["class"] for n in graph["nodes"]}
    require(len(result) == len(graph["nodes"]), "DUPLICATE_NODE")
    return result


def baseline_classes(before: dict) -> dict[str, str]:
    """Reconcile pinned representative classes with each saved Order 55 population."""
    baseline = classes(metrics.load_snapshot(dedup.ROOT / "graph/snapshot.json"))
    full = Counter(baseline.values())
    for name, variant in before["variants"].items():
        counts = dict(full)
        if name == "fileInventoryExcluded":
            for cls in metrics.FILE_INVENTORY_CLASSES:
                counts.pop(cls, None)
        saved = variant["metrics"]["consolidation"]
        require(
            counts == {c: r["uniqueCanonicalEntities"] for c, r in saved["perEntityType"].items()},
            "BASELINE_CLASS_DRIFT",
        )
        require(sum(counts.values()) == saved["global"]["uniqueCanonicalEntities"], "BASELINE_COUNT_DRIFT")
    return baseline


def verify_identities(
    graph: dict, baseline: dict[str, str], groups: Iterable[dict], spans: set[str]
) -> tuple[Counter, dict]:
    """Require exact D-16 membership and derive savings from final graph edges."""
    canonical = {}
    expected = {}
    held = set()
    for row in groups:
        members = row["members"]
        if row["disposition"] == "held":
            held.update(members)
            continue
        require(
            row["disposition"] == "materialized"
            and len(members) >= 2
            and all(m in baseline for m in members),
            "GROUP_DRIFT",
        )
        cid = row["canonical"]
        require(cid not in canonical and cid not in baseline, "CANONICAL_COLLISION")
        canonical[cid] = baseline[members[0]]
        for member in members:
            require(member not in expected and baseline[member] == canonical[cid], "MEMBER_DRIFT")
            expected[member] = cid
    require(held.isdisjoint(expected), "HELD_MEMBERSHIP")
    require(spans.isdisjoint(baseline) and spans.isdisjoint(canonical), "SPAN_COLLISION")
    require(classes(graph) == baseline | canonical | dict.fromkeys(spans, "EvidenceSpan"), "NODE_DRIFT")

    observed = {}
    for edge in graph["edges"]:
        if edge["relation"] == "consolidatesTo":
            member = edge["source"]
            require(member not in observed, "DUPLICATE_MAPPING")
            observed[member] = edge["target"]
    require(observed == expected, "MEMBERSHIP_DRIFT")
    savings = Counter(baseline[m] for m in observed)
    savings.subtract(canonical[c] for c in set(observed.values()))
    return savings, dict(
        mappedRepresentatives=len(observed),
        canonicalGroups=len(canonical),
        unmappedRepresentatives=len(baseline) - len(observed),
    )


def additions(graph: dict, inherited: set[str], root: Path) -> tuple[set[str], dict]:
    """Reconcile unique graph additions, including shared fragments and owner links."""
    links = {}
    for row in dedup.rows(root / "edge-delta.jsonl"):
        if row["disposition"] == "added":
            links[row["edgeID"]] = (row["source"], row["relation"], row["target"])
    spans = set()
    evidence = {}
    for row in dedup.rows(root / "provenance-delta.jsonl"):
        span, entity, owner = row["records"]
        require(span["class"] == "EvidenceSpan", "SPAN_CLASS")
        spans.add(span["id"])
        for edge in (entity, owner):
            require(edge["relation"] == "hasEvidence" and edge["target"] == span["id"], "BRIDGE_DRIFT")
            evidence[edge["id"]] = (edge["source"], edge["relation"], edge["target"])
    require((len(spans), len(links), len(evidence)) == ADDITIONS, "ADDITION_COUNTS")
    require(links.keys().isdisjoint(evidence) and inherited.isdisjoint(links | evidence), "EDGE_COLLISION")
    new = {
        e["id"]: (e["source"], e["relation"], e["target"]) for e in graph["edges"] if e["id"] not in inherited
    }
    # build_results_record checks uniqueness of every final edge ID.
    require(new == links | evidence and len(graph["edges"]) == len(inherited) + len(new), "EDGE_DRIFT")
    summary = prod.load(root / "summary.json")
    return spans, dict(
        nodes=len(spans),
        edges=len(new),
        sourceLinkEdges=len(links),
        provenanceOnly=dict(EvidenceSpan=len(spans), hasEvidence=len(evidence)),
        authorityOnlyBindings=summary["authorityOnly"],
        inheritedSemanticHolds=summary["inheritedSemanticHolds"],
    )


def consolidate(before: dict, result: dict, savings: Counter) -> None:
    """Replace temporary physical ratios with the fixed-population logical interpretation."""
    prod.logical_metrics(before, result, savings)
    result["methodology"]["consolidationRatioDefinition"] = (
        "Each unmapped Order 55 representative plus one referent per materialized canonical "
        "group, divided by that view's fixed Order 55 mention count. Provenance-only "
        "additions count physically. Classes without a baseline have null CR. The eight-class "
        "ratio pools logical counts and mentions, including unconsolidated representatives. "
        "CR describes the extent of consolidation and cannot establish identity accuracy."
    )
    for variant in result["variants"].values():
        data = variant["metrics"]
        cr = data["consolidation"]
        by_class = cr["perEntityType"]
        pooled = [by_class[c] for c in EIGHT if c in by_class]
        cr["eightClassesCombined"] = dict(
            classes=list(EIGHT),
            **metrics.make_ratio_record(
                sum(r["uniqueCanonicalEntities"] for r in pooled),
                sum(r["totalEntityMentions"] for r in pooled),
            ),
        )
        for cls in data["byEntityType"].keys() - by_class.keys():
            by_class[cls] = dict(
                uniqueCanonicalEntities=0,
                totalEntityMentions=0,
                ratio=None,
                notApplicableReason="No Order 55 population in this view",
            )


def preview(history: list[dict], result: dict, original: str, out: Path) -> str:
    """Keep the historical interpretation and table after the three regenerated tables."""
    prefix = metrics.render_trajectory_markdown(history).rstrip()
    require(original.startswith(prefix), "HISTORICAL_TABLE_DRIFT")
    notes = original[len(prefix) :]
    for heading in (
        "## Order-50 frozen-scope interpretation",
        "## Orders 55 and 60",
        "## Consolidation within the embedding-discovery classes",
        "| Eight classes combined |",
    ):
        require(heading in notes, "MISSING_HISTORY:" + heading)
    for target in ("../../docs/", "snapshots/"):
        relative = os.path.relpath(RESULTS / target, out)
        notes = notes.replace("](" + target, "](" + relative + "/")
    return (
        metrics.render_trajectory_markdown([*history, result]).rstrip()
        + notes
        + (
            "\n## Order 70 after assembly\n\n"
            + result["methodology"]["consolidationRatioDefinition"]
            + " See the [consolidation and additions report](summary.json).\n"
        )
    )


def run() -> None:
    """Publish a fresh local preview only after all input and graph checks pass."""
    require(not OUTPUT.exists() and not OUTPUT.is_symlink(), "OUTPUT_EXISTS")
    pin = Pins()
    history = pin.history()
    before, aligned = history[-2:]
    trajectory = RESULTS / "trajectory.md"
    pin.used[str(trajectory)] = sha(trajectory)
    baseline = baseline_classes(before)
    inherited = {e["id"] for e in metrics.load_snapshot(prod.ROOT / "snapshot.json")["edges"]}
    require(len(inherited) == aligned["variants"]["full"]["counts"]["edges"], "ORDER60_EDGE_DRIFT")
    with Assembly(NAVIGATION.path) as package:
        pin.used.update({str(package.root / k): h for k, h in package.manifest["outputHashes"].items()})
        graph = package.graph()
        spans, delta = additions(graph, inherited, package.root)
        savings, identity = verify_identities(
            graph, baseline, dedup.rows(pin(prod.ROOT / "groups.jsonl")), spans
        )
        result = metrics.build_results_record(
            graph,
            package.root / "snapshot.json",
            LABEL,
            "Final assembled KG",
            70,
            "mentionCount",
            "after_assembly",
        )
    consolidate(before, result, savings)
    report = {}
    for name, variant in result["variants"].items():
        prior = aligned["variants"][name]["counts"]
        cr = variant["metrics"]["consolidation"]
        report[name] = dict(
            physicalCounts=variant["counts"],
            additions={k: n - prior[k] for k, n in variant["counts"].items()},
            globalCR=cr["global"],
            eightClassesCombined=cr["eightClassesCombined"],
        )
    require(report["full"]["additions"] == {k: delta[k] for k in ("nodes", "edges")}, "ORDER60_DELTA")
    markdown = preview(history, result, trajectory.read_text(), OUTPUT)
    summary = dict(
        label=LABEL,
        trajectoryOrder=70,
        baselineOrder=55,
        physicalComparisonOrder=60,
        identity=identity,
        assemblyAdditions=delta,
        views=report,
        inputHashes=pin.used,
        implementation=dict(
            commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            hashes={
                metrics.portable_path(Path(p)): sha(Path(p))
                for p in (__file__, metrics.__file__, prod.__file__)
            },
        ),
    )
    OUTPUT.mkdir(parents=True, exist_ok=False)
    metrics.write_snapshot_record(result, OUTPUT)
    (OUTPUT / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    (OUTPUT / "trajectory.md").write_text(markdown)


if __name__ == "__main__":
    run()
