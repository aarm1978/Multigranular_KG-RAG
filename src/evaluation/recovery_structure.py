"""R6 structural evaluation with fixed Order 55 populations and frozen GraphRAG."""
import argparse
from collections import Counter
import json
from pathlib import Path

from src.assembly import recovery as recovery
from src.evaluation import step16_order70 as logical, step17_trajectory as trajectory
from src.evaluation import study2_structural_report as historical

metrics = trajectory.historical
sha, require, load = recovery.sha, recovery.require, recovery.load
OUT = Path("results/metrics/publications_recovery/v1")
PRIVATE = Path("var/study2_step17/publications-recovery/v1")
PINS = {
    recovery.align.OUTPUT: "3ff63511e40ac2ab3352fe420818231d82abca5a94b6b7688e55cf90acdd93b6",
    recovery.ASSEMBLY: "a7bccf969503406af968a59f35e3337ed3843f81b4fc16dd985bc8903c1d6b82",
    recovery.LINKS: "46894b7f3b31dc07a5b64ef9d0d58c0727aa3935728b7868eccf6d8950864a91",
    recovery.ORDER70: "09c4bb2517e80937930e38581e796bef771fc2e73a6ab34fee0919acf814d324",
}
FROZEN = Path("results/metrics/step17_3/v1/results.json")
GRAPH_SHA = "238517efad6aea0b805724700e35630ef2a41b38ff31b09c8b54e7347ac1336e"


def parents():
    """Check the accepted manifests, including the intermediate source links."""
    for root, digest in PINS.items():
        require(sha(root / "manifest.json") == digest, "R5_DRIFT:" + str(root))
    return {str(root / "manifest.json"): h for root, h in PINS.items()}


def publish(path, value, verify):
    """Write once or verify an exact deterministic replay."""
    data = (
        value
        if isinstance(value, str)
        else json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    ).encode()
    if verify or path.exists():
        require(path.read_bytes() == data, "REPLAY_DRIFT:" + str(path))
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)


def ratio(n, delta):
    """Round only after counting representatives and logical referents."""
    require(0 <= delta <= n, "CR_RANGE")
    return dict(
        baseline=n,
        logical=n - delta,
        reduction=delta,
        percent=round(100 * delta / n, 6) if n else None,
        cr=round((n - delta) / n, 6) if n else None,
    )


def reductions(base, saved):
    """Include every unmapped representative and pool integers before dividing."""
    require(not saved.keys() - base.keys(), "CLASS_DRIFT")
    pooled = ratio(sum(base[k] for k in logical.EIGHT), sum(saved[k] for k in logical.EIGHT))
    full = ratio(sum(base.values()), sum(saved.values()))
    return dict(
        globalCR=full,
        pooledCR=pooled,
        byClass={k: ratio(n, saved[k]) for k, n in sorted(base.items())},
        populationSharePercent=round(100 * pooled["baseline"] / full["baseline"], 6),
        reductionSharePercent=round(100 * pooled["reduction"] / full["reduction"], 6)
        if full["reduction"]
        else None,
    )


def calculate():
    """Recompute the changed stages with the original two-view attribute policy."""
    inputs = parents()
    policy = trajectory.load_policy()
    prior = historical.verified(historical.REVISED, historical.ACCEPTED_SHA)
    frozen = historical.verified(FROZEN, GRAPH_SHA)
    require(
        frozen["provenance"]["trajectorySha256"] == historical.ACCEPTED_SHA
        and frozen["graphRAG"]["relationalRichness"] is None,
        "GRAPH_RAG_DRIFT",
    )
    inputs.update(
        {
            str(FROZEN): GRAPH_SHA,
            historical.REVISED.relative_to(Path.cwd()).as_posix(): historical.ACCEPTED_SHA,
            trajectory.POLICY.relative_to(Path.cwd()).as_posix(): trajectory.POLICY_SHA256,
        }
    )
    for path in (__file__, trajectory.__file__, logical.__file__, metrics.__file__, historical.__file__):
        path = Path(path).relative_to(Path.cwd())
        inputs[str(path)] = sha(path)
    pin = recovery.align.Inputs()
    pin.expected.update(inputs)
    pin.package(recovery.align.OUTPUT)
    pin.package(recovery.ORDER70)
    groups = list(logical.dedup.rows(pin(recovery.align.OUTPUT / "groups.jsonl")))
    paths = {
        50: pin.order50 / "snapshot.json",
        55: recovery.align.GRAPH / "graph/snapshot.json",
        60: recovery.align.OUTPUT / "snapshot.json",
        70: recovery.ORDER70 / "snapshot.json",
    }
    stages = {}
    observed = set()
    for old in prior["stages"][:4]:
        stages[old["order"]] = {
            k: dict(v, cr=v["historicalConsolidation"]["ratio"]) for k, v in old["views"].items()
        }
    reports = {}
    for order, path in paths.items():
        graph = metrics.load_snapshot(pin(path))
        if order == 55:
            baseline = logical.classes(graph)
        savings = Counter()
        if order >= 60:
            spans = {
                n["id"] for n in graph["nodes"] if n["class"] == "EvidenceSpan" and n["id"] not in baseline
            }
            savings, identity = logical.verify_identities(graph, baseline, groups, spans)
        filtered, _ = metrics.partition_file_inventory(graph)
        if order >= 60:
            require(
                sum(e["relation"] == "consolidatesTo" for e in filtered["edges"])
                == identity["mappedRepresentatives"],
                "FILTERED_MEMBERSHIP",
            )
        stages[order] = {}
        for view, part in zip(trajectory.VIEWS, (graph, filtered)):
            result = trajectory.measure(part, policy, observed)
            counts = Counter(x["class"] for x in part["nodes"])
            if order <= 55:
                cr = ratio(result["nodes"], 0)
                if order == 55:
                    reports[view] = dict(baseline=counts)
            else:
                base = reports[view]["baseline"]
                require(
                    set(counts) - base.keys() <= {"EvidenceSpan"} and not savings.keys() - base.keys(),
                    "CLASS_SCOPE",
                )
                resultCR = reductions(base, savings)

                resultCR["identity"] = dict(
                    identity, unmappedRepresentatives=sum(base.values()) - identity["mappedRepresentatives"]
                )
                require(reports[view].setdefault("aligned", resultCR) == resultCR, "ORDER60_70_CR")
                cr = resultCR["globalCR"]
            stages[order][view] = dict(result, cr=cr["cr"], globalCR=cr, sourceSha256=pin.used[str(path)])
        del filtered, part, graph
    trajectory.check_inventory(observed, policy, complete=True)
    for record in reports.values():
        record["aligned"]["byClass"].setdefault("EvidenceSpan", ratio(0, 0))
    inputs.update(pin.used)
    return dict(
        inputs=inputs,
        policy="1.1.0",
        inheritedOrders=[10, 20, 30, 40],
        stages=stages,
        observedPairsAffected=len(observed),
        consolidation={k: v["aligned"] for k, v in reports.items()},
        discovery=list(logical.EIGHT),
        comparison=dict(
            frozenGraphRAG=frozen["graphRAG"],
            frozenCoverage=frozen["coverage"],
            order70Full={k: stages[70]["full"][k] for k in frozen["order70Full"]},
            rules=frozen["rules"],
        ),
    )


def render(report):
    """Give full and pooled consolidation equal prominence in the aggregate record."""
    lines = [
        "# Recovered structural trajectory",
        "",
        "The researcher reviewed all 370 direct attribute pairs after seeing the historical results and approved the supplemental label rule after the full-graph diagnostic. This replay uses those fixed decisions. Direct and supplemental property occurrences can describe the same fact.",
        "",
        "Orders 60 and 70 agree in both views. The denominator is the complete Order 55 population. The counts include every unmapped representative and every active group once, across all acceptance routes. The eight classes defined the prospective comparison scope. The retrospective pool describes consolidation, without estimating identity accuracy or embedding effectiveness.",
    ]
    for view, caption in zip(trajectory.VIEWS, ("Full graph", "File inventory excluded")):
        data = report["consolidation"][view]
        lines.extend(
            [
                "",
                "## " + caption,
                "",
                "| Population | Baseline | Logical | Reduction | Reduction % | CR |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for name, x in [
            (caption, data["globalCR"]),
            ("Pooled eight classes", data["pooledCR"]),
            *((k, data["byClass"][k]) for k in logical.EIGHT),
        ]:
            lines.append(
                f"| {name} | {x['baseline']:,} | {x['logical']:,} | {x['reduction']:,} | {x['percent']:.3f} | {x['cr']:.6f} |"
            )
        lines.extend(
            [
                "",
                f"The eight classes contribute {data['reductionSharePercent']:.3f}% of consolidation from {data['populationSharePercent']:.3f}% of baseline representatives. Counts are pooled before division. EvidenceSpan has no baseline CR.",
                "",
                "| Order | Nodes | Edges | Direct | Supplemental labels | ID | RR | CR |",
                "|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for order, views in report["stages"].items():
            x = views[view]
            lines.append(
                f"| {order} | {x['nodes']:,} | {x['edges']:,} | {x['direct']:,} | {x['supplementalPreferredLabel']:,} | {x['informationDensity']:.6f} | {x['relationalRichness']:.6f} | {x['cr']:.6f} |"
            )
    lines.extend(
        [
            "",
            "## File inventory sensitivity",
            "",
            "Excluded minus full, relative to the full rate. All changes use integer counts before rounding.",
            "",
            "| Order | Δ ID | Δ attributes/node | Δ incidences/node | Δ RR | Δ CR |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for order, views in report["stages"].items():
        rates = []
        for name in trajectory.VIEWS:
            row = views[name]
            if "globalCR" in row:
                cr = row["globalCR"]
                row = dict(
                    row,
                    historicalConsolidation=dict(
                        uniqueCanonicalEntities=cr["logical"], totalEntityMentions=cr["baseline"]
                    ),
                )
            rates.append(historical.rates(row))
        lines.append(
            f"| {order} | " + " | ".join(historical.delta(a, b) for a, b in zip(*rates, strict=True)) + " |"
        )
    x = report["comparison"]
    lines.extend(
        [
            "",
            "## Step 17.3 full graphs",
            "",
            f"Frozen GraphRAG covers {x['frozenCoverage']['parents']} parents including {x['frozenCoverage']['parentsByFamily']['publications']} publications. Its entity granularity and property inventory differ from Order 70. The comparison describes representation only.",
            "",
            f"Frozen GraphRAG ID {x['frozenGraphRAG']['informationDensity']:.6f} and recovered Order 70 ID {x['order70Full']['informationDensity']:.6f}. GraphRAG has no discrete native relationship types, so RR remains unavailable. The systems use their respective accepted attribute rules. Orders 10–40 retain their accepted measurements. Orders 50–70 use attribute policy v1.1.0 on the recovered snapshots.",
            "",
        ]
    )
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "verify"])
    verify = parser.parse_args().action == "verify"
    report = calculate()
    publish(OUT / "structure.json", report, verify)
    publish(OUT / "structure.md", render(report), verify)
    print(sha(OUT / "structure.json"))
