"""R5 Step 15 provenance joins for the extended source and alignment frames."""
from contextlib import closing
from types import SimpleNamespace
from pathlib import Path
import shutil
import sqlite3
from unittest.mock import patch

import yaml

from src.assembly import INDEX, VERSION, provenance, step15 as a
from src.assembly import recovery_alignment as align

d, prod, require = a.d, a.prod, a.require


def mappings(pin, source):
    """Check the R3 maps against actual R2.1 records, including precedence suppressions."""
    old = prod.load(pin(Path(pin.original["snapshot"])))
    routes, refs, lines = {}, {}, {}
    for kind, name, field in [("nodes", "node", "representative"), ("edges", "assertion", "retainedEdge")]:
        path = pin(align.GRAPH / "graph" / (name + "-mapping.jsonl"))
        refs[kind] = pin.ref(path)
        pending = {x["id"]: x for x in old.pop(kind)}
        retained = {x["id"]: x for x in source[kind]}
        routes[kind] = {}
        for line, x in enumerate(d.rows(path), 1):
            o, key = x["original"], x[field]
            raw = pending.pop(o)
            if kind == "nodes":
                require(
                    retained[key]["class"] == raw["class"] == x["ontologyClass"]
                    and (o != key or retained[key] == raw),
                    "NODE_MAP:" + o,
                )
                for n in x["nativeLines"]:
                    require(n not in lines, "NATIVE_COLLISION")
                    lines[n] = o
            else:
                left, right = (routes["nodes"][raw[k]][0] for k in ("source", "target"))
                require(x["projected"] == [left, raw["relation"], right], "PROJECTION:" + o)
                if x["disposition"] == "precedence_suppressed":
                    require(key is None and x["suppressedBy"], "SUPPRESSION:" + o)
                else:
                    edge = retained[key]
                    require(
                        x["projected"] == [edge["source"], edge["relation"], edge["target"]]
                        and x["disposition"] == ("retained" if key == o else "duplicate_triple")
                        and (key != o or edge == dict(raw, source=left, target=right)),
                        "EDGE_MAP:" + o,
                    )
            routes[kind][o] = (key, line, x.get("disposition"))
        require(
            not pending and {v[0] for v in routes[kind].values() if v[0]} == retained.keys(), "MAP_COVERAGE"
        )
    return routes, refs, lines


HistoricalAlignment = provenance.Alignment


class Alignment(HistoricalAlignment):
    """Use historical proof for unchanged objects and explicit recovery pointers elsewhere."""

    def __init__(self, pin, frames, reps, groups, ledgers):
        """Keep historical and extended occurrence coordinates separate even for identical IDs."""
        super().__init__(pin, frames, reps, groups, dict(ledgers, relations=[]))
        for path in (align.RELATIONS / "relations.jsonl", align.IDENTITY / "inventory.jsonl"):
            self.frames[str(path)] = list(d.rows(pin(path)))
        # A historical citation can be contextual only and outside every projected group.
        missing = {
            binding["occurrenceID"]
            for x in self.frames[str(align.RELATIONS / "relations.jsonl")]
            for s in x["support"]
            for item in s["evidence"]
            if (binding := item["binding"])["source"]["file"] == str(d.CANDIDATES / "occurrences.jsonl")
        } - self.occurrences.keys()
        if missing:
            old = pin(d.CANDIDATES / "occurrences.jsonl")
            for line, row in enumerate(d.rows(old), 1):
                if row["occurrenceID"] in missing:
                    ref = dict(file=str(old), line=line, recordSha256=provenance.token(row))
                    self.occurrences[row["occurrenceID"]] = (ref, row["evidenceReferences"])
        self.extended = {}
        path = pin(align.OCCURRENCES)
        for i, row in enumerate(d.rows(path), 1):
            oid = row["occurrenceID"]
            ref = pin.ref(path, line=i, recordSha256=provenance.token(row))
            self.extended[oid] = (ref, row["evidenceReferences"])
            self.members.setdefault(oid, ref)

    def citation(self, binding):
        """Validate a quotation against its own original inventory and line."""
        if binding["source"]["file"] != str(align.OCCURRENCES):
            return super().citation(binding)
        oid = binding["occurrenceID"]
        ref, evidence = self.extended[oid]
        location = {k: ref[k] for k in ("file", "line", "recordSha256")}
        view = SimpleNamespace(occurrences={oid: (location, evidence)}, reps=self.reps)
        return HistoricalAlignment.citation(view, binding)

    def group(self, row):
        """Require complete projected evidence for the exact accepted scope."""
        if "predecessor" not in row:
            return super().group(row)
        frame = self.frame(row)
        require(
            frame["members"] == row["members"]
            and frame["authority"] == row["authority"]
            and align.closure.r.token({k: frame[k] for k in ("reference", "members", "kind")})
            == row["group"],
            "GROUP_FRAME_DRIFT",
        )
        records = {}
        for oid in row["members"]:
            ref, evidence = self.extended[oid]
            require(self.reps[oid] == oid and evidence, "MEMBER_EVIDENCE:" + oid)
            records[oid] = dict(ref, evidenceHashes=[provenance.token(e) for e in evidence])
        return dict(record=row, frame=dict(frame, memberRecords=records))


def local(index, pin, source):
    """Rebind every source occurrence and separately archive the R2.1 weaker evidence."""
    routes, refs, lines = mappings(pin, source)
    authority = prod.load(pin(a.step13.AUTHORITY))
    # The R3 derivation ledger contains emitted records only. Reject any unbound duplicate.
    a.local_support(index, pin, routes, refs, lines, {}, authority["version"])
    scope = pin(pin.order50 / "scope-delta.json")
    sources = a.Sources(pin)
    for i, item in enumerate(prod.load(scope)["suppressed"]):
        row = item["native"]
        oid = row["graphID"]
        require(
            oid == item["assertion"]["id"]
            and oid not in routes["edges"]
            and item["blockedBy"]
            and all(routes["edges"][k][0] for k in item["blockedBy"]),
            "SCOPE_SUPPRESSION",
        )
        index.add(
            "suppressed",
            oid,
            "native",
            pin.ref(scope, jsonPointer=f"/suppressed/{i}/native"),
            original=oid,
            blockedBy=item["blockedBy"],
            **provenance.native(row, sources, pin),
        )
    return {o: x[0] for o, x in routes["nodes"].items()}


def assemble(index, pin, snapshot):
    """Join the original four-family support to the R5 ledgers and verify full coverage."""
    sig = a.Signatures(yaml.safe_load(pin(a.SPEC).read_bytes()))
    ledgers = {
        k: list(d.rows(pin(align.OUTPUT / (k + ".jsonl"))))
        for k in ("groups", "relations", "quality-decisions")
    }
    source = prod.load(pin(align.GRAPH / "graph/snapshot.json"))
    reps = local(index, pin, source)
    graph = prod.load(snapshot)
    prod.check_derivative(
        source, graph, ledgers["groups"], ledgers["relations"], ledgers["quality-decisions"]
    )
    del source
    classes = a.validate(graph, sig)
    with patch.object(prod, "ROOT", align.OUTPUT), patch.object(provenance, "Alignment", Alignment):
        a.alignment_support(index, pin, graph, ledgers, reps, sig, classes)
    summary = index.finish(graph)
    require(summary["complete"], "UNRESOLVED:" + str(index.errors[:3]))
    return summary


def build(stage, pin):
    """Create a fresh SQLite database and byte-preserving Order 60 snapshot copy."""
    pin.code(__file__, provenance.__file__, a.__file__)
    path = pin(align.OUTPUT / "snapshot.json")
    pin(pin.order50 / "selections.jsonl")
    pin(align.RELATIONS / "historical-lineage.jsonl")
    shutil.copyfile(path, stage / "snapshot.json")
    require(a.sha(stage / "snapshot.json") == pin.used[str(path)], "GRAPH_COPY")
    with closing(sqlite3.connect(stage / INDEX)) as db, db:
        summary = assemble(a.Index(db), pin, stage / "snapshot.json")
    return summary
