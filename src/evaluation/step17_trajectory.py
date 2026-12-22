"""Retrospective Step 17.1 structural trajectory, isolated from Step 16 publication."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from src.evaluation import compute_structural_metrics as historical

POLICY = historical.PROJECT_ROOT / "configs/study2_step17/step17_attribute_policy_v1_1.json"
POLICY_SHA256 = "50b99acab17fe8cfcf082b9a540b784e2a4c2d6e93323735782b46fa118cb4c3"
ORDERS = [10, 20, 30, 40, 50, 55, 60, 70]
VIEWS = ["full", "fileInventoryExcluded"]
OUTPUT = historical.DEFAULT_RESULTS_DIR / "step17_1/v1.1.0"
Pair = tuple[str, str]


def load_policy(path: Path = POLICY) -> dict[Pair, bool]:
    """Pin the complete policy, including the supplemental rule implemented below."""
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != POLICY_SHA256:
        raise ValueError("Step 17.1 policy SHA-256 mismatch")
    policy = json.loads(raw)
    if policy["orders"] != ORDERS or policy["views"] != VIEWS or policy["version"] != "1.1.0":
        raise ValueError("Unexpected policy scope")
    decisions = {}
    for cls, rules in policy["classes"].items():
        for action in ("include", "exclude"):
            for key in rules[action]:
                pair = cls, key
                if pair in decisions:
                    raise ValueError(f"Repeated policy pair {pair}")
                decisions[pair] = action == "include"
    if (len(decisions), sum(decisions.values())) != (370, 291):
        raise ValueError("Expected 291 included and 79 excluded pairs")
    return decisions


def check_inventory(observed: set[Pair], policy: dict[Pair, bool], *, complete: bool) -> None:
    """Reject unknown pairs even for empty fields. Require full coverage only across stages."""
    unexpected = observed - policy.keys()
    missing = policy.keys() - observed if complete else set()
    if unexpected or missing:
        raise ValueError(f"Unexpected pairs {sorted(unexpected)}. Missing pairs {sorted(missing)}")


def measure(graph: dict, policy: dict[Pair, bool], observed: set[Pair]) -> dict:
    """Count direct keys and eligible top-level labels independently for this view."""
    nodes, edges = graph["nodes"], graph["edges"]
    pairs = {(n["class"], key) for n in nodes for key in n.get("attributes", {})}
    check_inventory(pairs, policy, complete=False)
    observed.update(pairs)
    direct = labels = covered = 0
    present = historical.is_nonempty
    for node in nodes:
        attrs = node.get("attributes", {})
        counted = sum(policy[node["class"], key] and present(v) for key, v in attrs.items())
        supplemental = present(node.get("preferredLabel")) and not present(
            attrs.get("preferredLabel")
        )
        direct += counted
        labels += supplemental
        covered += int(counted > 0 or supplemental)

    n = len(nodes)
    incidence, types = historical.build_incident_indexes([node["id"] for node in nodes], edges)
    incidents = sum(incidence.values())
    variety = sum(map(len, types.values()))
    total = direct + labels
    average = historical.safe_average
    return dict(
        nodes=n,
        edges=len(edges),
        direct=direct,
        supplementalPreferredLabel=labels,
        totalInformativeAttributes=total,
        nodesWithAttributes=covered,
        nodesWithoutAttributes=n - covered,
        totalIncidentEdgeOccurrences=incidents,
        totalPerNodeDistinctRelationTypes=variety,
        averageInformativeAttributesPerNode=average(total, n),
        averageIncidentEdgesPerNode=average(incidents, n),
        informationDensity=average(total + incidents, n),
        relationalRichness=average(variety, n),
    )


def stage(record: dict, policy: dict[Pair, bool], observed: set[Pair]) -> dict:
    """Verify one historical graph and audit both views before releasing its memory."""
    order = record["trajectoryOrder"]
    source = record["input"]
    path = historical.PROJECT_ROOT / source["path"]
    if historical.sha256_file(path) != source["sha256"]:
        raise ValueError(f"Order {order} frozen source SHA-256 mismatch")
    graph = historical.load_snapshot(path)
    retained, audit = historical.partition_file_inventory(graph)
    if audit != record["evaluationPolicy"]["fileInventorySensitivity"]:
        raise ValueError(f"Order {order} file inventory audit drift")
    variants = {}
    for name, view in zip(VIEWS, (graph, retained)):
        result = measure(view, policy, observed)
        old = record["variants"][name]
        metrics = old["metrics"]
        rr = metrics["relationalRichness"]
        incidence = metrics["informationDensity"]
        if (
            old["counts"] != {k: result[k] for k in ("nodes", "edges")}
            or any(
                result[k] != incidence[k]
                for k in ("totalIncidentEdgeOccurrences", "averageIncidentEdgesPerNode")
            )
            or result["totalPerNodeDistinctRelationTypes"]
            != rr["totalPerNodeDistinctRelationTypes"]
            or result["relationalRichness"] != rr["averageDistinctRelationTypesPerNode"]
        ):
            raise ValueError(f"Order {order} {name} structural drift")
        variants[name] = dict(
            result,
            policySha256=POLICY_SHA256,
            sourceSha256=source["sha256"],
            historicalConsolidation=metrics["consolidation"]["global"],
        )
    return dict(order=order, label=record["label"], source=source["path"], views=variants)


def calculate() -> dict:
    """Read the tracked historical index only. Never assemble or mutate graphs."""
    policy = load_policy()
    folder = historical.DEFAULT_RESULTS_DIR / "snapshots"
    records = historical.load_snapshot_records(folder)
    if [r["trajectoryOrder"] for r in records] != ORDERS:
        raise ValueError("Historical trajectory orders differ")
    stages = []
    observed = set()
    for record in records:
        if (
            record["evaluatorVersion"] != historical.EVALUATOR_VERSION
            or record["recordSeries"] != "trajectory"
        ):
            raise ValueError("Historical evaluator or series mismatch")
        result = stage(record, policy, observed)
        original = folder / (record["label"] + ".json")
        result["historicalRecordSha256"] = historical.sha256_file(original)
        stages.append(result)
        print(f"Verified order {result['order']} in both views", flush=True)
    check_inventory(observed, policy, complete=True)
    return dict(
        schemaVersion="1.0",
        policyVersion="1.1.0",
        policy=historical.portable_path(POLICY),
        policySha256=POLICY_SHA256,
        historicalEvaluatorVersion=historical.EVALUATOR_VERSION,
        historicalEvaluatorSha256=historical.sha256_file(Path(historical.__file__)),
        observedUnion=dict(
            pairs=len(observed),
            included=sum(policy.values()),
            excluded=len(policy) - sum(policy.values()),
        ),
        stages=stages,
    )


def markdown(report: dict) -> str:
    """Render the independently measured rows without recomputing from rounded values."""
    lines = [
        "# Step 17.1 revised structural trajectory",
        "",
        "Retrospective Multigranular KG characterization under [policy 1.1.0](../../../../configs/study2_step17/step17_attribute_policy_v1_1.json). "
        "The [historical trajectory](../../trajectory.md) retains the original results and consolidation reporting.",
        "",
        f"Policy SHA-256 `{report['policySha256']}`. The observed union contains 370 direct pairs (291 included, 79 excluded). "
        "Labels are supplemental top-level preferredLabel occurrences. With and without refer to nodes with and without counted properties. "
        "ID counts property occurrences and incident edges per node. RR counts distinct incident relation types per node. "
        "Both use all nodes in the view. [Machine-readable results](trajectory.json) include both digests per row.",
    ]
    for view in VIEWS:
        lines.extend(
            [
                "",
                f"## {view}",
                "",
                "| Order | Nodes | Edges | Direct | Labels | Total | With | Without | Incidences | Attributes/node | Incidences/node | ID | RR |",
                "|---:" * 13 + "|",
            ]
        )
        for stage_record in report["stages"]:
            row = stage_record["views"][view]
            counts = [
                row[k]
                for k in (
                    "nodes",
                    "edges",
                    "direct",
                    "supplementalPreferredLabel",
                    "totalInformativeAttributes",
                    "nodesWithAttributes",
                    "nodesWithoutAttributes",
                    "totalIncidentEdgeOccurrences",
                )
            ]
            averages = [
                row[k]
                for k in (
                    "averageInformativeAttributesPerNode",
                    "averageIncidentEdgesPerNode",
                    "informationDensity",
                    "relationalRichness",
                )
            ]
            values = [
                str(stage_record["order"]),
                *(f"{x:,}" for x in counts),
                *(f"{x:.6f}" for x in averages),
            ]
            lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    """Verify published bytes by default. Write only to the dedicated version directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    report = calculate()
    files = {
        "trajectory.json": json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        "trajectory.md": markdown(report),
    }
    if args.publish:
        OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        path = OUTPUT / name
        if args.publish:
            path.write_bytes(content.encode())
        elif path.read_bytes() != content.encode():
            raise ValueError(f"Recalculated {name} differs from publication")


if __name__ == "__main__":
    main()
