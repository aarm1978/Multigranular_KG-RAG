"""Decode Neo4j properties without external lookups, then compare physical paths to the audit."""
from __future__ import annotations

from collections import Counter
import hashlib
import json

from src.assembly.neo4j_properties import serialized

PAGE = "hub:page:70d3e8184b17cd5ab0f4"
PAPER = "ciroh_hub:local:e4e53b510ba6097e3f3aa713cb4992dc815859fbc24dd33f2e3e39710b725a90"


EXPECTED_BINDINGS = dict(
    inventory=563,
    canonical=1657,
    structured=1,
    vocabulary=6,
    root=563,
    inherited=204305,
    bridged=150,
    metadata=78,
    configuration=2,
)
EXPECTED_LINKS = {"added": 537, "reused": 818}


class ReadbackFailure(ValueError):
    """An invariant name safe to include in verifier diagnostics."""


def require(ok: bool, reason: str) -> None:
    """Report only invariant names, never source text."""
    if not ok:
        raise ReadbackFailure(reason)


def digest(text: str) -> str:
    """Hash literal UTF-8 text without normalization."""
    return hashlib.sha256(text.encode()).hexdigest()


def recover(props: dict):
    """Yield ordered (support, role, literal record) triples from a Neo4j property map alone."""
    entries = json.loads(props["supportJson"])
    require(
        len(entries) == props["supportCount"] and [s["route"] for s in entries] == props["supportRoutes"],
        "SUPPORT_ORDER",
    )
    for s in entries:
        route, row = s["route"], s["record"]
        if route == "navigation":
            yield s, s["role"], row["evidence"]
        elif route == "source_link":
            for item in row["support"]["evidence"]:
                yield s, "source_link", item
        elif route == "native":
            n = row["nativeRecord"]
            for item in n.get("evidenceOccurrences", n.get("boundEvidence", [])):
                yield s, route, item
        elif route == "deterministic":
            yield s, route, row["evidence"]
            for item in row.get("attributes", {}).get("sourceDeclarations", []):
                if isinstance(item, dict):
                    yield s, "declaration", item
        elif route == "derived":
            for item in row["evidence"]:
                if "discourseEvidence" in item:
                    yield s, "discourse", item["discourseEvidence"]
                    yield s, "entity", item["entityEvidence"]
                else:
                    yield s, route, item
        elif route in ("label", "typed"):
            citations = s["citations"]
            for c in citations.values() if route == "label" else citations:
                yield s, route, c["evidence"]
        else:
            require(route in ("canonical", "membership", "vocabulary"), "UNKNOWN_SUPPORT")


def literal(span: list, evidence: dict) -> None:
    """Validate an exact quote and its offsets against the embedded fragment digest."""
    document, start, end, h = span
    text = evidence["evidenceText"]
    require(
        document
        and start >= 0
        and end - start == len(text)
        and text.strip()
        and digest(text) == h == evidence["evidenceHash"],
        "LITERAL_DRIFT",
    )


class Readback:
    """Accumulate physical endpoints and proof associations from the streaming database scan."""

    def __init__(self):
        """Keep proof fingerprints instead of retaining the corpus in memory."""
        self.edges = {}
        self.owners = {}
        self.proofs = {role: Counter() for role in ("fragment", "entity_occurrence", "document_owner")}
        self.links = Counter()
        self.bridges = set()
        self.authorities = {}
        self.texts = 0

    def observe(self, kind: str, actual) -> None:
        """Use only stored values. No assembly reference, file or lookup is followed."""
        p = actual["props"]
        key = p["id"]
        edge = kind == "edges"
        if edge:
            endpoints = (actual["source"], actual["predicate"], actual["target"])
            self.edges[key] = endpoints
            require(
                not (
                    endpoints[::2] == (PAGE, PAPER) and endpoints[1] in ("mentions", "referencePublication")
                ),
                "HELD_PAPER_ASSERTION",
            )
        if not edge and ("locatorJson" in p or "vocabularyAuthority" in p):
            for support in json.loads(p["supportJson"]):
                if "locator" in support:
                    require(json.loads(p["locatorJson"]) == support["locator"], "LOCATOR_DRIFT")
                    self.authorities[key] = support["locator"]
                if support["route"] == "vocabulary":
                    require(p["vocabularyAuthority"] == support["vocabulary"]["file"], "VOCABULARY_DRIFT")
                    self.authorities[key] = support["vocabulary"]
        texts = []
        associations = []
        for entry, role, item in recover(p):
            if isinstance(item, dict) and isinstance(item.get("evidenceText"), str):
                texts.append(item["evidenceText"])
            if entry["route"] == "navigation":
                proof = entry["record"]
                associations.append((role, proof["entity"], proof["owner"]))
                self.proof(p, role, proof, edge)
        if associations:
            require(
                associations
                == list(zip(p["evidenceRoles"], p["evidenceEntities"], p["evidenceOwners"], strict=True)),
                "PROOF_ASSOCIATIONS",
            )
        require(texts == p.get("evidenceTexts", []), "LITERAL_MULTIPLICITY")
        self.texts += len(texts)
        if not edge:
            return
        # Keep only exact owner identifiers for matching the reference path ledger.
        owners = set()
        for s in json.loads(p["supportJson"]):
            route, row = s["route"], s["record"]
            if route == "deterministic":
                owners.add(row["evidence"]["sourceArtifact"])
                for d in row.get("attributes", {}).get("sourceDeclarations", []):
                    if isinstance(d, dict):
                        owners.update(d[k] for k in ("sourceArtifact", "pageUrl") if d.get(k))
                if endpoints[1] == "hasSourceFile":
                    owners.add(endpoints[0])
            elif route in ("native", "derived"):
                for span in s["spans"]:
                    for part in span.values() if isinstance(span, dict) else [span]:
                        owners.add(part[0][1])
            elif route == "source_link":
                require(
                    (row["source"], row["relation"], row["target"]) == endpoints and row["edgeID"] == key,
                    "SOURCE_LINK_ENDPOINTS",
                )
                support = row["support"]
                require(
                    support["evidence"] and row["disposition"] in ("added", "reused"), "SOURCE_LINK_STATUS"
                )
                if row["family"] == "publications":
                    for e in support["evidence"]:
                        require(
                            e["sourceArtifact"]
                            and e["phaseAField"]
                            and support["identifier"].casefold() in e["evidenceText"].casefold(),
                            "DECLARATION_READBACK",
                        )
                else:
                    for span, e in zip(support["spans"], support["evidence"], strict=True):
                        require(span[0][:2] == [row["family"], support["originalOwner"]], "SOURCE_LINK_OWNER")
                        literal(span, e)
                owners.add(support["originalOwner"])
                self.links[row["disposition"]] += 1
            elif route == "navigation":
                owners.add(row["owner"])
        self.owners[key] = tuple(owners)

    def proof(self, p: dict, role: str, row: dict, edge: bool) -> None:
        """Join each full proof across its span and both directed links, preserving multiplicity."""
        span = row["span"]
        literal(span, row["evidence"])
        source = row["source"]
        entity, owner = row["entity"], row["owner"]
        doc = span[0]
        original = source["artifact"] if source["family"] == "publications" else source["original"]
        require(owner == source["retained"] and doc[:2] == [source["family"], original], "PROOF_OWNER")
        if source["family"] == "ciroh_hub":
            valid = doc[2:] == [source["artifact"], source["revision"], source["revision"]]
        else:
            valid = doc[2] == source["revision"]
            if source["family"] == "publications":
                valid = (
                    valid and doc[3] == source["rawFileSha256"] and doc[4] == source["canonicalTextSha256"]
                )
        require(valid, "PROOF_REVISION")
        sid = "step15:span:" + digest(serialized(span))
        if role == "fragment":
            require(
                not edge
                and p["id"] == sid
                and p["attr_evidenceText"] == row["evidence"]["evidenceText"]
                and p["attr_sourceArtifact"] == source["artifact"],
                "FRAGMENT_READBACK",
            )
            self.bridges.add((entity, owner, sid))
        else:
            endpoint = {"entity_occurrence": entity, "document_owner": owner}[role]
            require(edge and self.edges[p["id"]] == (endpoint, "hasEvidence", sid), "PROOF_ENDPOINTS")
        self.proofs[role][digest(serialized(row))] += 1

    def finish(self) -> dict:
        """Check all three proof roles and the held Hub Paper without external data."""
        require(
            self.proofs["fragment"] == self.proofs["entity_occurrence"] == self.proofs["document_owner"],
            "UNPAIRED_PROOF",
        )
        require(any((a, b) == (PAPER, PAGE) for a, b, _ in self.bridges), "HUB_PAPER_BRIDGE")
        require(
            len(self.bridges) == EXPECTED_BINDINGS["bridged"] and self.links == EXPECTED_LINKS,
            "SUPPORT_TOTALS",
        )
        return dict(
            bridges=len(self.bridges),
            sourceLinks=self.links["added"],
            reusedSourceSupports=self.links["reused"],
            literalOccurrences=self.texts,
            hubPaperBridge=True,
        )

    def paths(self, bindings) -> dict:
        """Compare accepted witnesses with the actual database incidences and documentary sources."""
        roots = {}
        counts = Counter()
        for row in bindings:
            key, status = row["entity"], row["status"]
            counts[status] += 1
            if status == "inventory":
                roots[key] = row["source"]
            elif status == "canonical":
                for via in row["via"]:
                    require(self.edges[via["edge"]] == (via["member"], "consolidatesTo", key), "MEMBER_PATH")
            elif status in ("structured", "vocabulary"):
                require(self.authorities.get(key) == row["authority"], "MISSING_AUTHORITY")
            elif status in ("root", "inherited", "bridged"):
                owner = row["owner"]
                root = roots[owner]
                aliases = {owner, root["original"], root["artifact"]}
                if root["family"] == "github":
                    aliases.add(root["artifact"] + "/tree/" + root["revision"])
                current = key
                for eid, _ in row["path"]:
                    left, _, right = self.edges[eid]
                    require(
                        current in (left, right) and not aliases.isdisjoint(self.owners[eid]),
                        "DOCUMENTARY_HOP",
                    )
                    current = right if current == left else left
                require(current == owner, "DOCUMENTARY_OWNER")
            else:
                require(status in ("metadata", "configuration"), "UNRESOLVED_WITNESS")
        require(counts == EXPECTED_BINDINGS, "BINDING_COUNTS")
        return dict(
            graphPaths=counts["inherited"] + counts["bridged"],
            authorityOnly=counts["configuration"] + counts["metadata"] + counts["vocabulary"],
        )
