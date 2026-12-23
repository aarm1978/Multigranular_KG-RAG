"""Extended Order 55. Exact source-local extraction only, without alignment reprojection."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import yaml

from src.evaluation import publications_order50 as base
from src.evaluation import publications_scope_order50 as amended
from src.evaluation import step14_extraction_duplicates as dup
from src.evaluation import step14_semantic_candidates as prep
from src.evaluation.build_step13_pre_alignment import read, require
from src.extraction.llm.pilot_preflight import canonical

SOURCE = amended.DEST
HIST = prep.OUTPUT.parents[1] / "deduplicated-alignment/v1"
DEST = prep.OUTPUT.parents[1] / "order55-extended/v1"
PARENT = "b276aa0a2ae1e97ac2cf6b198cc3bbc71276f06d03bea79532051ffc6bc9231d"
FROZEN = "cda29232f06164b54939c4d5c51e3cf20bbd2c4c9beb3927ace5350aae77a533"
SPEC = Path("src/ontology/ontology_spec.yaml")


def rows(path: Path):
    """Stream immutable JSONL in original line order."""
    with path.open("rb") as f:
        yield from map(json.loads, f)


def emit(path: Path, records):
    """Publish deterministic ledgers in a fresh staging directory."""
    with path.open("xb") as stream:
        for record in records:
            stream.write(canonical(record) + b"\n")


class Inputs:
    """Bind source revisions, the two original ontology roles and graph-only parents."""

    def __init__(self):
        self.pins = {}
        self.expected = {}
        old = read(self.pin(HIST / "manifest.json", FROZEN))
        self.expected = old["inputHashes"]
        for name, h in old["outputHashes"].items():
            if name.startswith("graph/") or name == "summary.json":
                self.pin(HIST / name, h)
        m = read(self.pin(SOURCE / "manifest.json", PARENT))
        for name, h in m.items():
            self.pin(SOURCE / name, h)
        cm = read(self.pin(prep.OUTPUT / "manifest.json"))
        self.pin(prep.OUTPUT / "occurrences.jsonl", cm["outputHashes"]["occurrences.jsonl"])
        for path, h in cm["implementationHashes"].items():
            self.pin(Path(path), h)
        self.pin(Path("src/evaluation/step14_extraction_duplicates.py"))
        self.pin(Path("src/evaluation/step14_alignment_workflow.py"))
        self.pin(Path(__file__).resolve().relative_to(Path.cwd()))
        data = subprocess.check_output(["git", "show", base.ONTOLOGY + ":" + str(SPEC)])
        self.spec_hash = cm["inputHashes"][str(SPEC)]
        require(base.digest(data) == self.spec_hash, "DECLARATION_ONTOLOGY_DRIFT")
        self.preparation = yaml.safe_load(data)
        spec = yaml.safe_load(self.pin(SPEC).read_bytes())
        require(
            self.preparation["ontology"]["version"] == "0.1.7" and spec["ontology"]["version"] == "0.1.9",
            "ONTOLOGY_ROLE",
        )
        self.signatures = dup.Signatures(spec)
        authority = read(self.pin(base.rel.AUTHORITY))

        def policy(name):
            """Use the original exact precedence tables."""
            path = base.rel.PUB / name
            return yaml.safe_load(self.pin(path, authority["inputHashes"][str(path)]).read_bytes())

        self.profile = policy("publication_target_inventory_v0.1.5.yaml")
        self.generic = policy("generic_mentions_policy_v0.1.1.yaml")
        self.sources = dup.Sources(self.pin)
        self.origins = defaultdict(set)
        self.edge_refs = {}
        for c in read(self.pin(base.base.BASELINE))["input"]["cumulativeProvenance"]["components"]:
            part = dup.metrics.load_snapshot(self.pin(Path(c["path"]), c["sha256"]))
            for n in part["nodes"]:
                self.origins[n["id"]].add(c["label"])
            for e in part["edges"]:
                self.edge_refs[e["id"]] = dict(component=c["path"], original=e["id"])
        self.spans = Counter()
        self.owners = {}
        self.node_hashes = {}
        self.cohorts = {}
        self.selection = {r["requestID"]: r for r in rows(SOURCE / "selections.jsonl")}

    def pin(self, path: Path, expected=None):
        """Check historic hashes where present and newly bound input hashes independently."""
        key = str(path)
        if key not in self.pins:
            self.pins[key] = base.file_hash(path)
        for h in (expected, self.expected.get(key)):
            require(h is None or h == self.pins[key], "INPUT_DRIFT:" + key)
        return path

    def evidence(self, record: dict, pr: dict):
        """Verify all native spans, including assertions and the suppressed scope evidence."""
        family = pr.get("family", "controlled_vocabulary")
        evidence = record.get("boundEvidence", record.get("evidenceOccurrences", []))
        require(evidence or family == "controlled_vocabulary", "MISSING_NATIVE_EVIDENCE")
        for span in evidence:
            self.sources.span(span, pr)
        self.spans[family] += len(evidence)

    def native(self):
        """Check native bindings while supplying the historical declaration generator."""
        totals = defaultdict(Counter)
        for line, r in enumerate(rows(SOURCE / base.NATIVE), 1):
            pr, n, oid = r["provenance"], r["nativeRecord"], r["graphID"]
            require(prep.token(n) == r["nativeRecordSha256"], "NATIVE_DRIFT")
            self.evidence(n, pr)
            if pr.get("family") == "publications":
                selected = self.selection[pr["requestID"]]
                source = selected
                if source["population"] == "scope_normalized" and pr.get("population") != "scope_normalized":
                    source = source["predecessor"]
                require(
                    all(pr[k] == source[k] for k in ("recordSha256", "projectionSha256"))
                    and oid == n["nodeID" if r["kind"] == "nodes" else "edgeID"],
                    "PUBLICATION_LINK",
                )
                self.cohorts[oid] = source["population"]
                totals[pr["requestID"]][r["kind"]] += 1
                if r["kind"] == "nodes":
                    self.node_hashes[oid] = r["nativeRecordSha256"]
            if r["kind"] == "edges":
                require(oid not in self.edge_refs, "EDGE_SOURCE_COLLISION")
                self.edge_refs[oid] = dict(nativeLine=line)
            elif pr.get("path") and pr["path"] not in self.owners:
                path = self.pin(Path(pr["path"]), pr["sha256"])
                self.owners[str(path)] = read(path)["owner"]["endpointID"]
            yield r
        for item in read(SOURCE / "scope-delta.json")["suppressed"]:
            r = item["native"]
            pr = r["provenance"]
            require(
                prep.token(r["nativeRecord"]) == r["nativeRecordSha256"]
                and pr["projectionSha256"] == self.selection[pr["requestID"]]["projectionSha256"],
                "WEAK_PROVENANCE",
            )
            self.evidence(r["nativeRecord"], pr)
            totals[pr["requestID"]]["edges"] += 1
        for rid, r in self.selection.items():
            require(all(totals[rid][k] == r[k] for k in ("nodes", "edges")), "SELECTION_ACCOUNTING")

    def derivations(self, graph: dict):
        """Resolve derivation witnesses to their original publication nodes or owner units."""
        for line, r in enumerate(rows(SOURCE / base.DERIVED), 1):
            k = r["edgeID"]
            require(
                k not in self.edge_refs and r["disposition"] == "emitted" and r["evidence"],
                "DERIVATION_DRIFT",
            )
            self.edge_refs[k] = dict(derivationLine=line)
            pr = r["provenance"]
            if "constructionInputs" in pr:
                evidence = []
                for s in pr["constructionInputs"]:
                    a = s["assertion"]
                    path = base.rel.REVIEW / "owners" / (base.digest(a["sourceID"].encode()) + ".json")
                    ref = dict(
                        family=r["rule"][4:],
                        requestID=s["requestID"],
                        path=str(path),
                        sha256=pr["ownerReportSha256"],
                    )
                    for ev in a["boundEvidence"]:
                        self.sources.span(ev, ref)
                        evidence.append(ev)
                require(evidence == r["evidence"], "OWNER_SUPPORT_DRIFT")
            else:
                for side in ["discourse", "entity"] if "discourse" in pr else [None]:
                    ref = pr[side] if side else pr
                    oid = ref["requestID"] + "#node#" + ref["candidateID"]
                    require(self.node_hashes[oid] == ref["nativeRecordSha256"], "DERIVED_NATIVE_DRIFT")
                    for item in r["evidence"]:
                        self.sources.span(item[side + "Evidence"] if side else item, ref)
        require(self.edge_refs.keys() == {e["id"] for e in graph["edges"]}, "ASSERTION_PROVENANCE_GAP")


def declaration(r: dict):
    """Exactly the historical declaration fields, excluding identifier edge aliases."""
    return [
        r["labels"],
        r["versions"],
        r["granularity"],
        r["declaredExistingNodeIDs"],
        [{k: v for k, v in d.items() if k != "edgeID"} for d in r["identifierDeclarations"]],
    ]


def declarations(graph: dict, inputs: Inputs, out: Path):
    """Regenerate occurrence metadata only. Discard all lexical preparation blocks."""
    result = prep.prepare(graph, inputs.native(), inputs.preparation, owners=inputs.owners)
    records = result["records"]
    flagged = {
        r["occurrenceID"]: prep.token(r) for r in records if "missing_provenance" in r["preparationFlags"]
    }
    historical = {
        r["occurrenceID"]: prep.token(r)
        for r in rows(prep.OUTPUT / "occurrences.jsonl")
        if "missing_provenance" in r["preparationFlags"]
    }
    require(flagged == historical and all(inputs.origins[k] for k in flagged), "DECLARATION_PROVENANCE")
    inputs.flagged = len(flagged)
    values = {r["occurrenceID"]: declaration(r) for r in records}
    classes = {r["ontologyClass"] for r in records}
    require(
        set(read(prep.OUTPUT / "manifest.json")["coverage"]["preparedByClass"]) <= classes,
        "MISSING_DECLARATION_CLASS",
    )
    original = {r["occurrenceID"]: declaration(r) for r in rows(prep.OUTPUT / "occurrences.jsonl")}
    require(
        len(values) == len(records)
        and values.keys() == {n["id"] for n in graph["nodes"] if n["class"] in classes}
        and all(values.get(k) == v for k, v in original.items()),
        "DECLARATION_DRIFT",
    )
    emit(out / "declarations.jsonl", (dict(occurrenceID=k, declaration=v) for k, v in values.items()))
    return values


def lineage(previous: dict, current: dict):
    """Preserve every old representative including singletons, splits and changes of minimum."""
    prior = defaultdict(list)
    now = defaultdict(list)
    for k, v in previous.items():
        prior[v].append(k)
    for k, v in current.items():
        now[v].append(k)
    for k, members in sorted(prior.items()):
        targets = sorted({current[m] for m in members})
        linked = {m for t in targets for m in now[t]}
        added = sorted(linked - set(members))
        yield dict(
            oldRepresentative=k,
            newRepresentatives=targets,
            previousSize=len(members),
            representativeChanged=targets != [k],
            membershipChanged=bool(added or len(targets) > 1),
            addedMembers=added,
        )


def reconcile_nodes(
    out: Path, nodes: dict, origins: dict, reps: dict, blocks: dict, refs: dict, reasons: dict, cohorts: dict
):
    """Compare all original memberships, fingerprint keys, retention reasons and origins."""
    previous = {}
    changes = Counter()
    for r in rows(HIST / "graph/node-mapping.jsonl"):
        k = r["original"]
        require(
            k in nodes
            and k not in previous
            and r["ontologyClass"] == nodes[k]["class"]
            and r["sourceFamilies"] == sorted(origins[k]),
            "HISTORICAL_NODE_DRIFT",
        )
        previous[k] = r["representative"]
        if r["retentionReasons"] != sorted(reasons.get(k, ())):
            changes["retentionReasons"] += 1
    fresh = nodes.keys() - previous.keys()
    require(
        fresh == {k for k in nodes if cohorts.get(k) in ("recovery", "terminal_recovery")},
        "NEW_OCCURRENCE_DRIFT",
    )
    old_blocks = {r["fingerprint"]: r["originals"] for r in rows(HIST / "graph/duplicate-blocks.jsonl")}
    locations = Counter()
    classes = defaultdict(Counter)
    families = defaultdict(Counter)

    def buckets(k):
        """Keep family and class totals separately, including classes with zero duplicates."""
        return classes[nodes[k]["class"]], families["+".join(sorted(origins[k]))]

    for k, v in reps.items():
        require(origins[k] and v in nodes and reps[v] == v, "REPRESENTATIVE_DRIFT")
        for bucket in buckets(k):
            bucket.update(originalNodes=1, representatives=int(k == v), redundantCopies=int(k != v))
    inventory = []
    for fp, members in sorted(blocks.items()):
        require(
            members == sorted(set(members)) and all(reps[x] == members[0] for x in members), "BLOCK_DRIFT"
        )
        retained = [k for k in members if k in previous]
        location = "historical" if len(retained) == len(members) else "mixed" if retained else "new"
        locations[location] += 1
        if len(retained) > 1 and old_blocks.get(fp) != retained:
            changes["historicalFingerprintOrMembership"] += 1
        for bucket in buckets(members[0]):
            bucket["duplicateBlocks"] += 1
        inventory.append(
            dict(
                fingerprint=fp,
                representative=members[0],
                originals=members,
                location=location,
                historicalMembers=len(retained),
                newMembers=len(members) - len(retained),
            )
        )
    changes["missingHistoricalFingerprint"] = len(old_blocks.keys() - blocks.keys())
    require(
        sum(len(b) - 1 for b in blocks.values()) == sum(k != v for k, v in reps.items()), "BLOCK_ACCOUNTING"
    )
    emit(out / "duplicate-blocks.jsonl", inventory)

    def links():
        """Count changes without connecting any semantic decisions."""
        for r in lineage(previous, reps):
            changes["representativeIDs"] += r["representativeChanged"]
            changes["memberships"] += r["membershipChanged"]
            yield r

    emit(out / "historical-representatives.jsonl", links())
    emit(
        out / "node-mapping.jsonl",
        (
            dict(
                original=k,
                representative=reps[k],
                sourceFamilies=sorted(origins[k]),
                ontologyClass=nodes[k]["class"],
                nativeLines=refs.get(k, []),
                retentionReasons=sorted(reasons.get(k, ())),
                historicalRepresentative=previous.get(k),
                population=cohorts[k] if k in fresh else "historical",
            )
            for k in sorted(nodes)
        ),
    )
    return dict(
        byClass=classes,
        byFamily=families,
        blockLocation=locations,
        historicalChanges=changes,
        newNodes=Counter(cohorts[k] for k in fresh),
        newRepresentatives=Counter(cohorts[k] for k in fresh if reps[k] == k),
    )


def reconcile_edges(out: Path, assertions: list, refs: dict):
    """Identify every historical assertion change and the exact R2.1 disposition."""
    lookup = {r["original"]: r for r in assertions}
    require(len(lookup) == len(assertions) and lookup.keys() == refs.keys(), "ASSERTION_LEDGER_GAP")
    scope = read(SOURCE / "scope-delta.json")
    historical = set()
    delta = []
    for prior in rows(HIST / "graph/assertion-mapping.jsonl"):
        key = prior["original"]
        historical.add(key)
        if prior != lookup.get(key) and canonical(prior) != canonical(lookup.get(key)):
            delta.append(dict(original=key, before=prior, after=lookup.get(key)))
    require(historical - lookup.keys() == scope["replacedBy"].keys(), "MISSING_HISTORICAL_ASSERTION")
    emit(out / "historical-assertion-changes.jsonl", delta)
    emit(out / "assertion-mapping.jsonl", (dict(r, provenance=refs[r["original"]]) for r in assertions))
    dispositions = dict(
        replacements=scope["replacedBy"],
        active=[lookup[k] for k in scope["added"]],
        suppressedAtOrder50=[
            dict(
                original=r["assertion"]["id"],
                blockedBy=[lookup[k] for k in r["blockedBy"]],
                evidencePath=str(SOURCE / "scope-delta.json"),
            )
            for r in scope["suppressed"]
        ],
    )
    base.save(out / "scope-dispositions.json", dispositions)
    return dict(
        historicalChanged=len(delta),
        retired=len(historical - lookup.keys()),
        new=Counter(lookup[k]["disposition"] for k in lookup.keys() - historical),
        amended=Counter(r["disposition"] for r in dispositions["active"]),
        suppressedAtOrder50=len(dispositions["suppressedAtOrder50"]),
    )


def build(stage: Path):
    """Run the unchanged exact census and projection on the complete extended population."""
    inputs = Inputs()
    graph = read(SOURCE / "snapshot.json")
    dup.metrics.validate_snapshot(graph)
    require(
        (len(graph["nodes"]), len(graph["edges"]), sum(base.classes(graph["nodes"]).values()))
        == (226500, 356075, 14371),
        "ORDER50_INPUT_DRIFT",
    )
    out = stage / "graph"
    out.mkdir()
    decl = declarations(graph, inputs, out)
    inputs.derivations(graph)
    print("Verified source evidence and declarations", len(decl), flush=True)
    nodes = {n["id"]: n for n in graph["nodes"]}
    reps, blocks, refs, reasons = dup.census(
        graph, SOURCE / base.NATIVE, inputs.origins, inputs.sources, inputs.profile, decl
    )
    node_stats = reconcile_nodes(out, nodes, inputs.origins, reps, blocks, refs, reasons, inputs.cohorts)
    print("Completed source-local census", len(blocks), flush=True)
    edges, assertions, counts = dup.project_edges(
        graph["edges"], reps, nodes, inputs.signatures, inputs.generic, inputs.profile
    )
    edge_stats = reconcile_edges(out, assertions, inputs.edge_refs)
    result = dict(
        snapshot_type="source_local_extraction_deduplicated",
        evaluationOnly=True,
        nodes=[n for k, n in nodes.items() if reps[k] == k],
        edges=edges,
    )
    dup.metrics.validate_snapshot(result)
    base.save(out / "snapshot.json", result)
    prior = read(HIST / "summary.json")
    totals = dict(
        originalNodes=len(nodes),
        originalEdges=len(graph["edges"]),
        nodes=len(result["nodes"]),
        edges=len(edges),
        redundantCopies=len(nodes) - len(result["nodes"]),
        duplicateBlocks=len(blocks),
    )
    summary = dict(
        **totals,
        **node_stats,
        assertions=counts,
        assertionChanges=edge_stats,
        historical={k: prior[k] for k in totals},
        difference={k: v - prior[k] for k, v in totals.items()},
        comparisonClasses=base.classes(result["nodes"]),
        historicalClasses={k: prior["byClass"][k]["representatives"] for k in base.CLASSES},
        declarationCount=len(decl),
        historicalPreparationFlags=inputs.flagged,
        nativeEvidenceSpans=inputs.spans,
        retainedWithoutFingerprint=Counter(reason for rs in reasons.values() for reason in rs),
    )
    base.save(stage / "summary.json", summary)
    hashes = {str(p.relative_to(stage)): base.file_hash(p) for p in sorted(stage.rglob("*")) if p.is_file()}
    return base.save(
        stage / "manifest.json",
        dict(
            version="order55-extended/1.0.0",
            trajectoryOrder=55,
            inputHashes=inputs.pins,
            outputHashes=hashes,
            source=str(SOURCE),
            historicalGraph=str(HIST / "graph"),
            preparationOntology=dict(commit=base.ONTOLOGY, path=str(SPEC), sha256=inputs.spec_hash),
            providerCalls=0,
            alignmentReprojected=False,
        ),
    )


def main():
    """Build once or reproduce the package in temporary storage without touching its predecessors."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    verify = parser.parse_args().action == "verify"
    require(DEST.exists() == verify, "OUTPUT_STATE:" + str(DEST))
    DEST.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=DEST.parent) as tmp:
        stage = Path(tmp) / "package"
        stage.mkdir()
        stamp = build(stage)
        if verify:
            base.check(DEST / "manifest.json", stamp)
            for name, h in read(stage / "manifest.json")["outputHashes"].items():
                base.check(DEST / name, h)
        else:
            stage.rename(DEST)
        print(DEST, stamp)


if __name__ == "__main__":
    main()
