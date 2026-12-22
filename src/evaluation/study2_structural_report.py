"""Render the accepted Study 2 structural results from tracked aggregate records only."""
from __future__ import annotations

import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
METRICS = ROOT / "results/metrics"
REVISED = METRICS / "step17_1/v1.1.0/trajectory.json"
ACCEPTED_SHA = "bc77b88e309ccb8eeb272ca5d86a23737ba6696f92263cb385f6db8bb5ebf55d"
REPORT = METRICS / "study2_structural_trajectory.md"
VIEWS = ("full", "fileInventoryExcluded")
ORDERS = (10, 20, 30, 40, 50, 55, 60, 70)
DISCOVERY = (
    "Tool",
    "Algorithm",
    "Workflow",
    "AgentBasedModel",
    "ConceptualModel",
    "MLModel",
    "ProcessBasedModel",
    "StatisticalModel",
)


def verified(path: Path, expected: str) -> dict:
    """Read a record only if it matches the accepted byte digest."""
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"Digest mismatch for {path.name}")
    return json.loads(raw)


def rates(row: dict) -> tuple[Fraction, ...]:
    """Recover exact ID, its two components, RR and CR in display order."""
    n = row["nodes"]
    attributes = Fraction(row["totalInformativeAttributes"], n)
    incidence = Fraction(row["totalIncidentEdgeOccurrences"], n)
    cr = row["historicalConsolidation"]
    return (
        attributes + incidence,
        attributes,
        incidence,
        Fraction(row["totalPerNodeDistinctRelationTypes"], n),
        Fraction(cr["uniqueCanonicalEntities"], cr["totalEntityMentions"]),
    )


def delta(full: Fraction, filtered: Fraction) -> str:
    """Subtract before rounding and express the change relative to full."""
    change = filtered - full
    percent = f"{float(change*100/full):+.3f}%" if full else "—"
    return f"{float(change):+.6f} ({percent})"


def check_view(row: dict, variant: dict) -> None:
    """Reconcile revised components with the frozen graph and historical metrics."""
    old = variant["metrics"]
    reported = tuple(
        row[k]
        for k in (
            "informationDensity",
            "averageInformativeAttributesPerNode",
            "averageIncidentEdgesPerNode",
            "relationalRichness",
        )
    )
    if (
        variant["counts"] != {k: row[k] for k in ("nodes", "edges")}
        or row["direct"] + row["supplementalPreferredLabel"] != row["totalInformativeAttributes"]
        or row["nodesWithAttributes"] + row["nodesWithoutAttributes"] != row["nodes"]
        or row["historicalConsolidation"] != old["consolidation"]["global"]
        or row["totalIncidentEdgeOccurrences"]
        != old["informationDensity"]["totalIncidentEdgeOccurrences"]
        or row["totalPerNodeDistinctRelationTypes"]
        != old["relationalRichness"]["totalPerNodeDistinctRelationTypes"]
        or row["relationalRichness"]
        != old["relationalRichness"]["averageDistinctRelationTypesPerNode"]
        or tuple(round(float(x), 6) for x in rates(row))
        != reported + (row["historicalConsolidation"]["ratio"],)
    ):
        raise ValueError("Inconsistent structural record")


def sources() -> tuple[dict, dict]:
    """Resolve only tracked aggregate files, never the graph paths recorded inside them."""
    revision = verified(REVISED, ACCEPTED_SHA)
    policy = verified(ROOT / revision["policy"], revision["policySha256"])
    stages = {s["order"]: s for s in revision["stages"]}
    if (
        tuple(stages) != ORDERS
        or len(revision["stages"]) != len(ORDERS)
        or policy["version"] != "1.1.0"
    ):
        raise ValueError("Unexpected trajectory or policy")
    history = {}
    for order, stage in stages.items():
        record = verified(
            METRICS / "snapshots" / (stage["label"] + ".json"), stage["historicalRecordSha256"]
        )
        if record["trajectoryOrder"] != order or record["label"] != stage["label"]:
            raise ValueError(f"Stage mismatch at {order}")
        for view in VIEWS:
            row = stage["views"][view]
            if (
                row["sourceSha256"] != record["input"]["sha256"]
                or row["policySha256"] != revision["policySha256"]
            ):
                raise ValueError(f"Provenance mismatch at {order}")
            check_view(row, record["variants"][view])
        history[order] = record
    return stages, history


def consolidation(history: dict, view: str) -> dict[str, tuple[int, int, int]]:
    """Sum class counts independently at each order and audit the saved global and pooled CR."""
    cr = [history[o]["variants"][view]["metrics"]["consolidation"] for o in (55, 60, 70)]
    base, aligned, final = [c["perEntityType"] for c in cr]
    if (
        set(base) != set(aligned)
        or set(final) != set(base) | {"EvidenceSpan"}
        or final["EvidenceSpan"]["ratio"] is not None
    ):
        raise ValueError("Unexpected consolidation scope")
    counts = {}
    for name in sorted(base):
        items = base[name], aligned[name], final[name]
        values = tuple(x["uniqueCanonicalEntities"] for x in items)
        if values[1] != values[2] or any(
            x["totalEntityMentions"] != values[0] or x["ratio"] != round(n / values[0], 6)
            for x, n in zip(items, values)
        ):
            raise ValueError(f"Consolidation drift for {name}")
        counts[name] = values

    def pool(names):
        """Pool integer counts before dividing, including unchanged representatives."""
        return tuple(sum(counts[k][i] for k in names) for i in range(3))

    whole = pool(base)
    eight = pool(DISCOVERY)
    for record, n in zip(cr, whole):
        if record["global"] != dict(
            totalEntityMentions=whole[0], uniqueCanonicalEntities=n, ratio=round(n / whole[0], 6)
        ):
            raise ValueError("Global CR mismatch")
    if cr[2]["eightClassesCombined"] != dict(
        classes=list(DISCOVERY),
        totalEntityMentions=eight[0],
        uniqueCanonicalEntities=eight[2],
        ratio=round(eight[2] / eight[0], 6),
    ):
        raise ValueError("Pooled CR mismatch")
    return {
        "Full KG" if view == "full" else "File inventory excluded": whole,
        "Eight discovery classes pooled": eight,
        **counts,
    }


def cr_row(name: str, values: tuple[int, int, int]) -> str:
    """Display the fixed baseline, both logical counts and reductions from that baseline."""
    n, a, b = values
    return (
        f"| {name} | {n:,} | {a:,} | {b:,} | {a/n:.6f} | {b/n:.6f} | {n-b:,} | {(n-b)*100/n:.2f}% |"
    )


def render() -> str:
    """Generate the current report in a stable order with the two CR scopes side by side."""
    stages, history = sources()
    full, filtered = [consolidation(history, v) for v in VIEWS]
    pool = "Eight discovery classes pooled"
    if full[pool] != filtered[pool]:
        raise ValueError("Discovery class populations differ across views")
    n, _, logical = full["Full KG"]
    subset, _, retained = full[pool]
    cr_header = [
        "| Scope | Order 55 | Order 60 | Order 70 | CR 60 | CR 70 | Reduction | Reduction % |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    lines = [
        "# Study 2 structural trajectory",
        "",
        "The [intrinsic evaluation](study2_intrinsic_evaluation.md) puts these structural results in context. "
        "This report combines the accepted Step 17.1 property counts with verified relational richness and Step 16 consolidation.",
        "",
        "## Consolidation at assembly",
        "",
        f"**Full KG CR {logical/n:.6f}** and **pooled eight-class CR {retained/subset:.6f}** describe different populations. "
        f"The discovery classes held **{100*subset/n:.2f}%** of the Order 55 baseline and accounted for "
        f"**{100*(subset-retained)/(n-logical):.2f}%** of the reduction in logical referents.",
        "",
        *cr_header,
        cr_row("Full KG", full["Full KG"]),
        cr_row(pool, full[pool]),
        cr_row("File inventory excluded", filtered["File inventory excluded"]),
        "",
        "The consolidation ratio (CR) divides the logical count by the Order 55 population in each view. At Orders 60 and 70, each unmapped representative and each materialized canonical group contributes one logical referent. "
        "Every baseline class retained its Order 60 logical count at assembly, so the absolute and percentage reductions from Order 55 apply to both orders.",
        "",
        "## Discovery classes",
        "",
        "The [eight-class scope](../../docs/study2_step14_embedding_preflight.md) was defined prospectively before embedding execution. "
        "Pooling is a retrospective descriptive analysis. It divides summed logical counts by summed baseline counts, giving each representative equal weight. "
        "The full-graph rows include unconsolidated representatives and every discovery and acceptance route. Neither CR estimates identity accuracy or isolates the effect of embeddings. Each baseline CR was 1.000000.",
        "",
        *cr_header,
        *(cr_row(k, full[k]) for k in DISCOVERY),
        "",
        "Outside the eight classes, reductions occurred in "
        + ", ".join(
            f"{k} ({a-b:,})"
            for k, (a, _, b) in full.items()
            if k not in (*DISCOVERY, pool, "Full KG") and a != b
        )
        + ".",
        "",
        "## Construction orders",
        "",
        "Orders 10–40 accumulate deterministic HydroShare, GitHub, CIROH Hub and Publications records, in that order. "
        "The [Order 50 evaluation snapshot](../../docs/study2_order50_frozen_scope_checkpoint.md) adds accepted occurrence-level semantics and approved derivations before alignment, including post-acceptance relationships. It retains 472 isolated nodes.",
        "",
        "Order 55 applies exact source-local deduplication. Order 60 retains the physical representatives and adds canonical nodes and alignment edges. Order 70 adds documentary access. "
        "Through Order 55 the historical CR is 1 at the mention level. Later CR values describe logical consolidation even as the physical graph grows.",
        "",
        "## Counting policy",
        "",
        "The researcher accepted [policy 1.1.0](../../configs/study2_step17/step17_attribute_policy_v1_1.json) retrospectively after reviewing historical results and the full-graph diagnostic. "
        "Of 370 direct class–attribute pairs, 291 count and 79 are excluded. Each included nonempty key contributes one. Nulls, blank strings and empty containers contribute zero. False and numeric zero count. "
        "An externally actionable identifier and locator such as a paper DOI and URL can both count. These are property occurrences and may express the same fact.",
        "",
        "Labels count a populated top-level `preferredLabel` once when its direct counterpart is missing or empty. No other top-level property contributes. "
        "Total attributes equal direct occurrences plus supplements. Information density (ID) divides total attributes plus incident edge instances by all physical nodes, including those without attributes. "
        "Relational richness (RR) averages the number of distinct incident predicate names. Both directions count and each self-loop contributes once at its node.",
    ]
    for view, title, note in zip(
        VIEWS,
        ("Full KG", "File inventory excluded"),
        (
            "The primary view includes every physical node and edge.",
            "This sensitivity view excludes DatasetFile (A-D03), File and RepoFile (A-C02) and every edge touching those classes. Degree and predicate names never select records. The graph itself is unchanged.",
        ),
    ):
        lines.extend(
            [
                "",
                "## " + title,
                "",
                note,
                "",
                "| Order | Nodes | Edges | Direct | Labels | Total attributes | Attributes/node | Incidences/node | ID | RR | CR |",
                "|---:" * 11 + "|",
            ]
        )
        for order, stage in stages.items():
            row = stage["views"][view]
            counts = [
                row[k]
                for k in (
                    "nodes",
                    "edges",
                    "direct",
                    "supplementalPreferredLabel",
                    "totalInformativeAttributes",
                )
            ]
            density, attrs, inc, rr, cr = rates(row)
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(order),
                        *(f"{v:,}" for v in counts),
                        *(f"{float(v):.6f}" for v in (attrs, inc, density, rr, cr)),
                    ]
                )
                + " |"
            )
    lines.extend(
        [
            "",
            "## Sensitivity effects",
            "",
            "Each signed change is file inventory excluded minus full. Percentages in parentheses use the full value as denominator. A dash indicates an undefined percentage. "
            "All changes use integer counts and exact fractions before rounding.",
            "",
            "| Order | Excluded nodes | Excluded edges | Nodes excluded % | Δ ID | Δ attributes/node | Δ incidences/node | Δ RR | Δ CR |",
            "|---:" * 9 + "|",
        ]
    )
    sensitivity = {}
    for order, stage in stages.items():
        a, b = [stage["views"][v] for v in VIEWS]
        removed = a["nodes"] - b["nodes"]
        sensitivity[order] = [delta(x, y) for x, y in zip(rates(a), rates(b))]
        lines.append(
            f"| {order} | {removed:,} | {a['edges']-b['edges']:,} | {100*removed/a['nodes']:.6f}% | "
            + " | ".join(sensitivity[order])
            + " |"
        )
    changes = sensitivity[70]
    lines.extend(
        [
            "",
            f"**The revised Order 70 ID sensitivity is negative, {changes[0]}.** "
            f"Attributes per node changed by {changes[1]}, outweighing the increase of {changes[2]} in incident edges per node. "
            "The historical policy yielded a positive ID difference. The sign changed with the treatment of properties on the same graphs.",
            "",
            "## Assembly and provenance",
            "",
            "The [accepted assembly](../../docs/study2_step15_assembly.md) added 58 EvidenceSpan nodes and 745 edges in each view, comprising 537 source links and 208 `hasEvidence` edges. "
            "The spans and evidence edges support documentary navigation. EvidenceSpan has no Order 55 population and its comparable CR is null. The 86 authority-only bindings remain separate. "
            "The Hub Paper retains `NO_PUBLICATION_LINK_DOI_OR_CITATION` despite its documentary bridge.",
            "",
            "The [historical provenance table](trajectory.md#order-70-assembly-contribution-and-provenance) preserves the source-navigation manifest, the 2026-12-15 execution revision, runtime and preview hashes. "
            "The [accepted Step 17.1 record](step17_1/v1.1.0/trajectory.json) anchors each source graph and historical record by SHA-256. "
            "The rows below link the records used for counts, RR and consolidation.",
            "",
            "| Order | Snapshot SHA-256 | Historical metric record SHA-256 |",
            "|---:|---|---|",
        ]
    )
    for order, s in stages.items():
        lines.append(
            f"| [{order}](snapshots/{s['label']}.json) | `{s['views']['full']['sourceSha256']}` | `{s['historicalRecordSha256']}` |"
        )
    lines.extend(
        [
            "",
            f"Accepted aggregate SHA-256 `{ACCEPTED_SHA}`. Policy SHA-256 `{stages[70]['views']['full']['policySha256']}`. "
            "See the [evaluation decisions](../../docs/evaluation_decisions.md#step-171-revised-attribute-policy). "
            "Run `python -B -m src.evaluation.study2_structural_report` to verify this report from tracked files. Add `--write` to regenerate it.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    """Check bytes by default and write only the dedicated report on explicit request."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    content = render().encode()
    if parser.parse_args().write:
        REPORT.write_bytes(content)
    elif REPORT.read_bytes() != content:
        raise SystemExit("Current structural report differs from accepted sources")


if __name__ == "__main__":
    main()
