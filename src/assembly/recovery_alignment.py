"""R5 Order 60 materialization against the accepted recovery authorities."""
from collections import Counter
from pathlib import Path

import yaml

from src.assembly import step15 as a
from src.evaluation import publications_relation_closure as closure

prod, d, require = a.prod, a.d, a.require
BASE = Path("var/study2_step14")
GRAPH = BASE / "order55-extended/v1"
OUTPUT = BASE / "order60-extended/v1"
IDENTITY = closure.f.identity.DEST
RELATIONS = closure.DEST
OCCURRENCES = closure.r.review.emb.DEST / "occurrences.jsonl"
PIN55 = "37718e0ef04a8ca6977eb5a8b50f18749fe8049323c77d742140e616112f7112"
PIN12 = "f442cc9f5f399cdb5ed9482358dd8d53f5bf7f2ce91aa963b1431667e3e77f64"


class Inputs(a.Inputs):
    """Keep the historical frames available while replacing graph and semantic authorities."""

    def __init__(self):
        """Follow explicit pins and require agreement between shared dependencies."""
        super().__init__()
        self.expected[str(GRAPH / "manifest.json")] = PIN55
        self.expected[str(RELATIONS / "manifest.json")] = PIN12
        self.order50 = Path(self.package(GRAPH)["source"])
        self.package(RELATIONS)
        self.package(IDENTITY)
        self.package(OCCURRENCES.parent)
        self(IDENTITY / "manifest.json", closure.f.PARENT)
        self.original.update(
            snapshot=str(self.order50 / "snapshot.json"),
            native=str(self.order50 / "native-provenance.jsonl"),
            derivations=str(self.order50 / "derivation-provenance.jsonl"),
        )

    def code(self, *files):
        """Record portable implementation paths for later replay."""
        for file in files:
            path = Path(file).resolve().relative_to(Path.cwd())
            self.expected.setdefault(str(path), a.sha(path))
            self(path)


def canonical(members):
    """Preserve the original sorted-membership ID recipe."""
    return "step14-canonical:" + prod.review.token(sorted(members))


def overlay(old, inventory, scopes):
    """Replace only complete automatic predecessors. Preserve holds and exact approvals."""
    remaining = {x["group"]: x for x in old}
    additions = []
    used = set()
    for line, x in enumerate(inventory, 1):
        ids = x["members"]
        gid = closure.r.token({k: x[k] for k in ("reference", "members", "kind")})
        require(
            x["kind"] in ("new", "extension")
            and len(x["original"]) == int(x["kind"] == "extension")
            and not x["humanEvaluationTransferred"],
            "OVERLAY_ROLE",
        )
        require(
            all(
                scopes[o]["scope"] == gid
                and scopes[o]["authority"] == x["authority"]
                and scopes[o]["reference"] == x["reference"]
                for o in ids
            ),
            "SCOPE_DRIFT",
        )
        used.update(ids)
        prior = None
        if x["original"]:
            prior = remaining.pop(x["original"][0])
            require(
                prior["authority"] == "automatic_prediction"
                and prior["disposition"] == "materialized"
                and set(prior["members"]) < set(ids),
                "PROTECTED_BOUNDARY",
            )
        additions.append(
            dict(
                group=gid,
                members=ids,
                canonical=canonical(ids),
                authority=x["authority"],
                source=dict(file=str(IDENTITY / "inventory.jsonl"), line=line),
                predecessor=prior,
                disposition="materialized",
            )
        )
    require(used == scopes.keys(), "SCOPE_COVERAGE")
    groups = list(remaining.values()) + additions
    count = Counter(o for x in groups for o in x["members"])
    require(
        len(old) == len({x["group"] for x in old})
        and len({x["group"] for x in groups}) == len(groups)
        and all(n == 1 for n in count.values()),
        "GROUP_OVERLAP",
    )
    return groups


def edge(graph, nodes, triples, sig, a, p, b, signature, pointer):
    """Validate before reusing a directed triple, even when its inventory ID differs."""
    key = a, p, b
    require(a != b and sig.valid(signature, p, nodes[a]["class"], nodes[b]["class"]), "SIGNATURE_OR_SELF")
    if key not in triples:
        item = dict(
            id="step14-edge:" + prod.review.token(list(key)),
            source=a,
            relation=p,
            target=b,
            inventoryId=signature,
            evidence=pointer,
        )
        triples[key] = item["id"]
        graph["edges"].append(item)
    return triples[key]


def materialize(pin, graph):
    """Apply memberships, labels and only R4.12 typed predictions in historical order."""
    sig = a.Signatures(yaml.safe_load(pin(a.SPEC).read_bytes()))
    groups = overlay(
        list(d.rows(pin(prod.ROOT / "groups.jsonl"))),
        d.rows(pin(IDENTITY / "inventory.jsonl")),
        closure.r.indexed(pin(IDENTITY / "representatives.jsonl"), "representative"),
    )
    findings = list(d.rows(pin(prod.ROOT / "quality-decisions.jsonl")))
    labels = {x["occurrenceID"]: x["labels"] for x in d.rows(pin(OCCURRENCES))}
    for x in d.rows(pin(d.ROOT / "alignment/occurrence-provenance.jsonl")):
        labels[x["occurrenceID"]] = x["labels"]
    nodes = {x["id"]: x for x in graph["nodes"]}
    triples = {(x["source"], x["relation"], x["target"]): x["id"] for x in graph["edges"]}
    ids = {}
    owner = {}
    held = set()
    for g in groups:
        gid, members = g["group"], g["members"]
        if g["disposition"] == "held":
            held.update([gid, *members])
            continue
        cid = g["canonical"]
        require(
            g["disposition"] == "materialized"
            and len(members) >= 2
            and canonical(members) == cid
            and cid not in nodes,
            "CANONICAL",
        )
        cls = nodes[members[0]]["class"]
        ids[gid] = cid
        node = dict(id=cid, attributes={}, evidence=g["source"])
        node["class"] = cls
        votes = Counter(label for o in members for label in labels[o] if label)
        if votes:
            node["preferredLabel"] = votes.most_common(1)[0][0]
        graph["nodes"].append(node)
        nodes[cid] = node
        for o in members:
            require(nodes[o]["class"] == cls, "MEMBER_CLASS")
            owner[o] = gid
            edge(graph, nodes, triples, sig, o, "consolidatesTo", cid, "D-16", g["source"])
    for x in findings:
        if x["disposition"] == "refine_preferred_label":
            (ref,) = x["affected"]
            require(ref not in held, "HELD_LABEL")
            nodes[ids.get(ref, ref)]["preferredLabel"] = x["finding"]["proposedPreferredLabel"]
    # Compare unaffected canonical records, including tie-breaking and preferred labels.
    prior = prod.load(pin(prod.ROOT / "snapshot.json"))
    unchanged = {g["canonical"] for g in groups if "canonical" in g and "predecessor" not in g}
    for n in prior["nodes"]:
        if n["id"] in unchanged:
            require(nodes[n["id"]] == n, "CANONICAL_DRIFT")
            unchanged.remove(n["id"])
    require(not unchanged, "LOST_CANONICAL")
    del prior
    relations = []
    before = len(triples)
    path = pin(RELATIONS / "relations.jsonl")
    lineage = closure.r.indexed(pin(RELATIONS / "historical-lineage.jsonl"), "line")
    pending = {k: x["final"] for k, x in lineage.items() if x["final"]}
    for line, x in enumerate(d.rows(path), 1):
        left, p, right = key = [x[k] for k in ("subject", "predicate", "object")]
        require(
            x["authority"] == "automatic_prediction"
            and not x["humanVerified"]
            and x["support"]
            and not held.intersection((left, right)),
            "TYPED_ROLE",
        )
        if x["historicalLine"] is not None:
            require(pending.pop(x["historicalLine"]) == key, "RELATION_LINEAGE")
        pointer = dict(file=str(path), line=line)
        for support in x["support"]:
            for end, witnesses in zip((left, right), support["projectedCitedOccurrences"], strict=True):
                require({owner.get(o, o) for o in witnesses} == {end}, "WITNESS_DRIFT")
            eid = edge(
                graph,
                nodes,
                triples,
                sig,
                ids.get(left, left),
                p,
                ids.get(right, right),
                support["signature"],
                pointer,
            )
        relations.append(dict(triple=key, source=pointer, edge=eid, disposition="materialized"))
    require(not pending and len({x["edge"] for x in relations}) == len(relations), "RELATION_COVERAGE")
    graph.update(snapshot_type="step14_production_alignment", evaluationOnly=False)
    a.validate(graph, sig)
    summary = dict(
        groups=len(ids),
        mappedSources=len(owner),
        logicalReduction=len(owner) - len(ids),
        typed=len(relations),
        reused=len(relations) - (len(triples) - before),
        nodes=len(nodes),
        edges=len(triples),
        authorities=Counter(g["authority"] for g in groups if "canonical" in g),
        heldGroups=sum(g["disposition"] == "held" for g in groups),
    )
    return dict(groups=groups, relations=relations, **{"quality-decisions": findings}), summary


def build(stage):
    """Recheck inherited records and publish the materialization ledgers."""
    pin = Inputs()
    pin.code(__file__, a.__file__, prod.__file__)
    path = pin(GRAPH / "graph/snapshot.json")
    graph = prod.load(path)
    ledgers, summary = materialize(pin, graph)
    prod.check_derivative(
        prod.load(path), graph, ledgers["groups"], ledgers["relations"], ledgers["quality-decisions"]
    )
    for key, data in ledgers.items():
        d.emit(stage / (key + ".jsonl"), data)
    prod.save(stage / "snapshot.json", graph)
    return pin.used, summary
