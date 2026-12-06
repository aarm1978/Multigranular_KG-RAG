"""Publish the bounded, researcher-authorized Step 14 offline graph derivative."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import tempfile

import yaml
from src.evaluation import compute_structural_metrics as metrics
from src.evaluation import step14_deduplicated_alignment as d
from src.evaluation import step14_final_quality_review as review

ROOT = d.ROOT.parent.parent / "materialized-alignment/v1"
REMOVE = {"Q001/T10", "Q011/T1", "Q023/T1", "Q026/T1"}
NWM = "Q001/T15"
# These descriptions would change the denoted unit or lose its qualification.
LABEL_HOLDS = {
    "Q010/T1": "Release label omits the retrospective-run qualification.",
    "Q011/T1": "Library label omits the Random Forest classifier implementation.",
    "Q012/T1": "The excerpt names both GPT-4 and GPT-4 Vision; the extraction label also denotes the base model.",
    "Q015/T1": "DZTR modifies the coupled watershed model; relabeling the component as the whole would change granularity.",
    "Q015/T2": "Plural watershed models would label one referent as a collection.",
}
require = d.require


def load(path):
    """Read one immutable JSON record."""
    return json.loads(path.read_bytes())


def save(path, value):
    """Write stable compact JSON at the derivative destination."""
    with path.open("x") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, separators=(",", ":")))
        stream.write("\n")


def reviewed_findings():
    """Bind independent dispositions to original Batch bodies, receipts and case keys."""
    p = review.ROOT
    batch = p / "execution/output_file_id.jsonl"
    require(
        d.sha(batch)
        == "5daa743a906af750101f2f80d55fee6f5446ead150810a685a1e38ed7c1fd413",
        "BATCH_DRIFT",
    )
    raw = {r["custom_id"]: r["response"]["body"] for r in d.rows(batch)}
    requests = list(d.rows(p / "requests.jsonl"))
    require(
        len(requests) == len(raw) == 28
        and set(raw) == {r["custom_id"] for r in requests},
        "BATCH_COVERAGE",
    )
    for req in requests:
        uid = req["custom_id"]
        b = load(p / "bindings" / (uid + ".json"))
        receipt = load(p / "execution" / (uid + ".validation.json"))
        body = raw[uid]
        require(
            body == load(p / "execution" / (uid + ".response.json"))
            and body["status"] == "completed",
            "RAW_DRIFT",
        )
        findings = review.w.transport.decode(
            review.w.live.provider.extract_model_output(body)
        )["findings"]
        require({f["case"] for f in findings} == b["cases"].keys(), "TARGET_COVERAGE")
        for case, binding in b["cases"].items():
            key = uid + "/" + case
            items = [f for f in findings if f["case"] == case]
            error = None
            try:
                review.validate({"findings": items}, dict(b, cases={case: binding}))
            except ValueError as exc:
                error = str(exc)
                require(
                    key in {"Q014/T3", "Q020/T1"} and error == "MISSING_BOUND_SUPPORT",
                    "UNEXPECTED_FAILURE:" + key,
                )
            for f in items:
                action = f["disposition"]
                explanation = None
                if error and key == "Q020/T1":
                    # Independent bounded decision, with the original invalid finding intact.
                    v = json.loads(req["body"]["input"])
                    require(
                        "HYPE version 5.5.1 and H-HYPE are referred to as HYPE and H-HYPE"
                        in v["evidence"]["E27"]["text"]
                        and len({tuple(o["sources"]) for o in v["occurrences"]}) == 1
                        and "HYPE model" in v["evidence"]["E29"]["text"],
                        "HYPE_SOURCE_DRIFT",
                    )
                    explanation = "Same study defines release shorthand at E27, applied at E8/E9; E29 identifies the general model."
                elif error:
                    action = "hold_unresolved"
                elif key in LABEL_HOLDS and action == "refine_preferred_label":
                    action, explanation = "hold_label", LABEL_HOLDS[key]
                elif action == "correct_semantic_conflict":
                    require(key in REMOVE or key == NWM, "UNAUTHORIZED_CORRECTION")
                    action = "remove_relation" if key in REMOVE else "hold_group"
                yield dict(
                    case=key,
                    target=binding["key"],
                    disposition=action,
                    explanation=explanation,
                    receiptStatus=receipt["status"],
                    originalFailure=error,
                    finding=f,
                    affected=[b["referents"][a] for a in f["affectedReferents"]],
                    citations={a: b["evidence"][a] for a in f["evidence"]},
                )


def measure(graph, path, order):
    """Measure both established physical graph views with the historical evaluator."""
    label = "step14_exact_deduplicated" if order == 55 else "step14_materialized"
    return metrics.build_results_record(
        graph,
        path,
        label,
        label.replace("_", " "),
        order,
        "mentionCount",
        "pre_alignment" if order == 55 else "post_alignment",
    )


def logical_metrics(before, after, savings):
    """Count each consolidated referent once while preserving the original denominator."""
    for name, variant in after["variants"].items():
        consolidation = variant["metrics"]["consolidation"]
        base = before["variants"][name]["metrics"]["consolidation"]
        by_class = {
            cls: metrics.make_ratio_record(
                r["uniqueCanonicalEntities"] - savings[cls], r["totalEntityMentions"]
            )
            for cls, r in base["perEntityType"].items()
        }
        consolidation.update(
            interpretation="mapped_representatives_counted_once_per_canonical_group",
            perEntityType=by_class,
            **{
                "global": metrics.make_ratio_record(
                    sum(r["uniqueCanonicalEntities"] for r in by_class.values()),
                    base["global"]["totalEntityMentions"],
                )
            },
        )


def build(out=ROOT):
    """Verify frozen inputs, measure the baseline, then publish a complete derivative atomically."""
    require(not out.exists(), "OUTPUT_EXISTS")
    pins = {}
    for root, expected in [
        (d.ROOT, "cda29232f06164b54939c4d5c51e3cf20bbd2c4c9beb3927ace5350aae77a533"),
        (
            review.ROOT,
            "83e9019d378bc811191c13f7b13af4531f6af3bd5614e66074bb6dc6ec364322",
        ),
    ]:
        path = root / "manifest.json"
        require(d.sha(path) == expected, "AUTHORITY_DRIFT")
        pins[str(path)] = expected
        for name, h in load(path)["outputHashes"].items():
            require(d.sha(root / name) == h, "FROZEN_OUTPUT_DRIFT:" + name)
    pins[str(review.w.SPEC)] = load(review.ROOT / "manifest.json")["inputHashes"][
        str(review.w.SPEC)
    ]
    require(d.sha(review.w.SPEC) == pins[str(review.w.SPEC)], "ONTOLOGY_DRIFT")
    for path in sorted((review.ROOT / "execution").glob("*.json*")):
        pins[str(path)] = d.sha(path)
    sig = d.dup.Signatures(yaml.safe_load(review.w.SPEC.read_bytes()))
    src = d.ROOT / "graph/snapshot.json"
    graph = load(src)
    before = measure(graph, src, 55)
    nodes = {n["id"]: n for n in graph["nodes"]}
    triples = {(e["source"], e["relation"], e["target"]): e for e in graph["edges"]}
    findings = list(reviewed_findings())
    removed = {
        tuple(r["target"]) for r in findings if r["disposition"] == "remove_relation"
    }
    require(len(removed) == len(REMOVE), "REMOVAL_COVERAGE")
    held = {
        review.key(r["target"])
        for r in findings
        if r["disposition"] in ("abstain", "hold_unresolved", "hold_group")
    }
    held_groups = {k for k in held if isinstance(k, str)}
    require(len(held_groups) == 1, "GROUP_HOLD_SCOPE")
    labels = {}
    for r in findings:
        if r["disposition"] == "refine_preferred_label":
            (ref,) = r["affected"]
            label = r["finding"]["proposedPreferredLabel"]
            require(labels.setdefault(ref, label) == label, "INCONSISTENT_LABEL")
    alignment = d.ROOT / "alignment"
    groups = []
    canonical = {}
    owner = {}
    savings = Counter()

    def add_edge(a, p, b, signature, provenance):
        """Insert an ontology-compatible nonself triple or retain existing support."""
        require(
            a != b and sig.valid(signature, p, nodes[a]["class"], nodes[b]["class"]),
            "SIGNATURE_OR_SELF",
        )
        if (a, p, b) not in triples:
            edge = dict(
                id="step14-edge:" + review.token([a, p, b]),
                source=a,
                relation=p,
                target=b,
                inventoryId=signature,
                evidence=provenance,
            )
            graph["edges"].append(edge)
            triples[a, p, b] = edge
        return triples[a, p, b]["id"]

    source_labels = {
        r["occurrenceID"]: r["labels"]
        for r in d.rows(alignment / "occurrence-provenance.jsonl")
    }
    for name in (d.AUTO, "historical-projections.jsonl"):
        for line, g in enumerate(d.rows(alignment / name), 1):
            gid, members, cls = g["groupID"], g["occurrenceIDs"], g["ontologyClass"]
            pointer = dict(file=str(alignment / name), line=line)
            record = dict(
                group=gid, members=members, authority=g["authority"], source=pointer
            )
            groups.append(record)
            if gid in held_groups:
                require(len(members) == 39 and name == d.AUTO, "NWM_SCOPE")
                record["disposition"] = "held"
                continue
            cid = "step14-canonical:" + review.token(sorted(members))
            require(
                cid not in nodes
                and gid not in canonical
                and len(set(members)) == len(members) >= 2,
                "GROUP_COLLISION",
            )
            canonical[gid] = cid
            record.update(canonical=cid, disposition="materialized")
            node = dict(id=cid, **{"class": cls}, attributes={}, evidence=pointer)
            originals = Counter(
                label for member in members for label in source_labels[member] if label
            )
            if originals:
                node["preferredLabel"] = originals.most_common(1)[0][0]
            graph["nodes"].append(node)
            nodes[cid] = node
            for m in members:
                require(
                    m not in owner and nodes[m]["class"] == cls, "MEMBERSHIP_CONFLICT"
                )
                owner[m] = gid
                add_edge(m, "consolidatesTo", cid, "D-16", pointer)
            savings[cls] += len(members) - 1

    for ref, label in labels.items():
        require(ref not in held_groups, "HELD_LABEL")
        node = nodes[canonical.get(ref, ref)]
        require(
            ref in canonical or "preferredLabel" not in node, "EXISTING_SOURCE_LABEL"
        )
        node["preferredLabel"] = label
    relations = []
    for line, r in enumerate(d.rows(alignment / d.REL), 1):
        a, p, b = (r[k] for k in ("subject", "predicate", "object"))
        key = (a, p, b)
        row = dict(triple=key, source=dict(file=str(alignment / d.REL), line=line))
        relations.append(row)
        if key in removed or key in held or held_groups.intersection((a, b)):
            row["disposition"] = (
                "removed"
                if key in removed
                else "held_incident"
                if held_groups.intersection((a, b))
                else "held_review"
            )
            continue
        left, right = canonical.get(a, a), canonical.get(b, b)
        require(r["support"], "UNSUPPORTED_RELATION")
        for s in r["support"]:
            require(len(s["projectedCitedOccurrences"]) == 2, "MISSING_ENDPOINT")
            for end, members in zip((a, b), s["projectedCitedOccurrences"]):
                require(
                    members and {owner.get(m, m) for m in members} == {end},
                    "ENDPOINT_DRIFT",
                )
            require(
                sig.valid(
                    s["signature"], p, nodes[left]["class"], nodes[right]["class"]
                ),
                "TYPED_SIGNATURE",
            )
        row.update(
            disposition="materialized",
            edge=add_edge(left, p, right, r["support"][0]["signature"], row["source"]),
        )
    observed = {tuple(r["triple"]) for r in relations}
    require(
        removed | (held - held_groups) <= observed
        and held_groups == {r["group"] for r in groups if r["disposition"] == "held"},
        "UNBOUND_EXCLUSION",
    )
    require(len(triples) == len(graph["edges"]), "DUPLICATE_TRIPLE")
    graph.update(snapshot_type="step14_production_alignment", evaluationOnly=False)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        dst = Path(temp) / "package"
        dst.mkdir()
        save(dst / "snapshot.json", graph)
        after = measure(graph, dst / "snapshot.json", 60)
        after["input"]["path"] = str(out / "snapshot.json")
        logical_metrics(before, after, savings)
        for metric in (before, after):
            metrics.write_snapshot_record(metric, dst)
        for name, ledger in [
            ("groups", groups),
            ("relations", relations),
            ("quality-decisions", findings),
        ]:
            d.emit(dst / (name + ".jsonl"), ledger)
        summary = dict(
            groups=len(canonical),
            authorities=dict(
                Counter(r["authority"] for r in groups if "canonical" in r)
            ),
            mappedSources=len(owner),
            preferredLabels=len(labels),
            relations=dict(Counter(r["disposition"] for r in relations)),
            predicates=dict(Counter(r["triple"][1] for r in relations if "edge" in r)),
        )
        save(dst / "summary.json", summary)
        save(
            dst / "manifest.json",
            dict(
                inputHashes=pins,
                outputHashes={p.name: d.sha(p) for p in sorted(dst.iterdir())},
            ),
        )
        dst.rename(out)
    return summary


def check_derivative(source, graph, groups, relations, findings):
    """Check source preservation and reconstruct every authorized graph addition from its ledger."""
    metrics.validate_snapshot(graph)
    nodes = {n["id"]: n for n in graph["nodes"]}
    edges = {(e["source"], e["relation"], e["target"]): e["id"] for e in graph["edges"]}
    require(len(edges) == len(graph["edges"]), "DUPLICATE_TRIPLE")
    old = {(e["source"], e["relation"], e["target"]) for e in source["edges"]}
    require(graph["edges"][: len(old)] == source["edges"], "SOURCE_ASSERTION_DRIFT")
    canonical = {
        g["group"]: g["canonical"] for g in groups if g["disposition"] == "materialized"
    }
    held = {g["group"] for g in groups if g["disposition"] == "held"}
    labels = {
        f["affected"][0]: f["finding"]["proposedPreferredLabel"]
        for f in findings
        if f["disposition"] == "refine_preferred_label"
    }
    for original in source["nodes"]:
        oid = original["id"]
        expected = (
            dict(original, preferredLabel=labels[oid]) if oid in labels else original
        )
        require(nodes[oid] == expected, "SOURCE_NODE_DRIFT")
    require(len(nodes) == len(source["nodes"]) + len(canonical), "NODE_ACCOUNTING")
    mapped = set()
    for g in groups:
        if g["group"] in held:
            continue
        cid = canonical[g["group"]]
        require(
            cid in nodes and not mapped.intersection(g["members"]), "MAPPING_CONFLICT"
        )
        mapped.update(g["members"])
        old.update((o, "consolidatesTo", cid) for o in g["members"])
    for row in relations:
        a, p, b = row["triple"]
        if row["disposition"] == "materialized":
            require(not held.intersection((a, b)), "HELD_ENDPOINT")
            triple = (canonical.get(a, a), p, canonical.get(b, b))
            require(
                triple[0] != triple[2] and edges.get(triple) == row["edge"],
                "TYPED_EDGE_DRIFT",
            )
            old.add(triple)
    require(old == edges.keys(), "GRAPH_ACCOUNTING")


def verify():
    """Recheck authority/output hashes and compare the derivative with its frozen source."""
    manifest = load(ROOT / "manifest.json")
    for path, h in manifest["inputHashes"].items():
        require(d.sha(Path(path)) == h, "INPUT_DRIFT:" + path)
    for root in (d.ROOT, review.ROOT):
        for name, h in load(root / "manifest.json")["outputHashes"].items():
            require(d.sha(root / name) == h, "AUTHORITY_OUTPUT_DRIFT:" + name)
    for name, h in manifest["outputHashes"].items():
        require(d.sha(ROOT / name) == h, "OUTPUT_DRIFT:" + name)
    check_derivative(
        load(d.ROOT / "graph/snapshot.json"),
        load(ROOT / "snapshot.json"),
        list(d.rows(ROOT / "groups.jsonl")),
        list(d.rows(ROOT / "relations.jsonl")),
        list(d.rows(ROOT / "quality-decisions.jsonl")),
    )
    return load(ROOT / "summary.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["build", "verify"])
    print((build if parser.parse_args().mode == "build" else verify)())
