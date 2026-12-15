"""Pinned OWL term resolution and RDF 1.1 serialization vocabulary."""
from __future__ import annotations

from urllib.parse import quote

import yaml
from rdflib import Graph, Literal, Namespace, OWL, RDF, RDFS, URIRef, XSD

from src.assembly.neo4j_properties import NAVIGATION, serialized
from src.assembly.step15 import SPEC, Signatures, validate
from src.evaluation.step14_identity_preview import require, sha

TBOX = SPEC.with_name("ciroh_ontology.owl")
PINS = {
    str(NAVIGATION.path / "manifest.json"): NAVIGATION.manifest,
    str(SPEC): "6df101620e6931195b1fe5eb665ff15293f702004ca155c3cdba65d63c2dd2b5",
    str(TBOX): "cf318846d977f894dad1caa07d390e2ac2253bd2a6f8ecd1e1e43058891dc89a",
}
BASE = "urn:ciroh:kg:"
DATA = URIRef(BASE + "nodes")
META = URIRef(BASE + "metadata")
M = Namespace(BASE + "meta:")
FIELDS = ("id", "inventoryId", "class", "relation", "source", "target", "preferredLabel", "curationStatus")
EVIDENCE_FIELDS = (
    "evidenceText",
    "evidenceHash",
    "sourceArtifact",
    "sourceArtifactID",
    "sourceLocation",
    "sourceUnitID",
    "sourcePath",
    "canonicalPaperID",
    "phaseAField",
    "artifactFamily",
    "extractionMethod",
)


def identity(kind: str, key: str) -> URIRef:
    """Keep identifier spaces disjoint and independent of release paths."""
    return URIRef(BASE + kind + ":" + quote(key, safe=""))


def child(parent: URIRef, kind: str, index: int) -> URIRef:
    """Use a delimiter escaped in every original identifier."""
    return URIRef(f"{parent}/{kind}/{index}")


def lexical(value: object) -> str:
    """Keep string literals exact and render other values as lossless JSON."""
    return value if isinstance(value, str) else serialized(value)


class Terms:
    """Resolve inventory annotations in the frozen RDF/XML without following imports."""

    def __init__(self):
        """Bind aliases through the formal class name and Phase B signature table."""
        for path in (SPEC, TBOX):
            require(sha(path) == PINS[str(path)], "ONTOLOGY_DRIFT:" + str(path))
        spec = yaml.safe_load(SPEC.read_bytes())
        self.signatures = Signatures(spec)
        g = Graph().parse(TBOX, format="xml")
        ns = Namespace(spec["ontology"]["iri"])
        ids = {}
        for term, inventory in g.subject_objects(ns.inventoryId):
            require(str(inventory) not in ids, "AMBIGUOUS_INVENTORY:" + str(inventory))
            ids[str(inventory)] = term
        self.classes = {}
        self.predicates = {}
        for group, kind, dest in (
            ("classes", OWL.Class, self.classes),
            ("relations", OWL.ObjectProperty, self.predicates),
        ):
            for row in spec[group]:
                term = ids[row["id"]]
                require((term, RDF.type, kind) in g, "UNDECLARED_TERM:" + row["id"])
                dest[row["name"] if group == "classes" else row["id"]] = term
        self.classes["File"] = self.classes["RepoFile"]
        self.properties = {}
        for prop in g.subjects(RDF.type, OWL.DatatypeProperty):
            domain = g.value(prop, RDFS.domain, any=False)
            union = g.value(domain, OWL.unionOf)
            allowed = set(g.items(union)) if union else {domain}
            dtype = g.value(prop, RDFS.range, any=False)
            require(dtype in (XSD.string, XSD.boolean) and prop.startswith(ns), "UNKNOWN_DATATYPE")
            for cls in set(self.classes.values()):
                ancestors = set(g.transitive_objects(cls, RDFS.subClassOf))
                if allowed & (ancestors | {OWL.Thing}):
                    self.properties[cls, str(prop)[len(ns) :]] = prop, dtype

    def check(self, graph: dict) -> None:
        """Enforce the same closure and inventory signatures as the source assembly."""
        validate(graph, self.signatures)

    def predicate(self, record: dict) -> URIRef:
        """Resolve historical composite inventory IDs before reading OWL annotations."""
        sig = record["inventoryId"]
        return self.predicates[self.signatures.aliases.get((sig, record["relation"]), sig)]

    def attributes(self, record: dict) -> dict:
        """Project only domain-compatible literals, retaining every other value in metadata."""
        cls = self.classes[record["class"]]
        attrs = dict(record.get("attributes", {}))
        if "curationStatus" in record:
            attrs["curationStatus"] = record["curationStatus"]
        result = {}
        for name, value in sorted(attrs.items()):
            binding = self.properties.get((cls, name))
            if binding and value is not None:
                prop, dtype = binding
                text = lexical(value)
                if dtype == XSD.boolean and text not in ("true", "false", "0", "1"):
                    continue
                result[prop] = Literal(text, datatype=dtype)
        return result


def bindings(entry: dict) -> dict:
    """Expose source references at the support level, never borrowing endpoint evidence."""
    route, row = entry["route"], entry["record"]
    result = {"authority": serialized(entry["authority"])}
    if route == "navigation":
        result.update(
            owner=identity("nodes", row["owner"]),
            entity=identity("nodes", row["entity"]),
            document=serialized(row["source"]),
        )
    if route == "source_link":
        result.update(
            owner=identity("nodes", row["source"]),
            entity=identity("nodes", row["target"]),
            originalOwner=row["support"]["originalOwner"],
        )
    for field in ("original", "locator", "vocabulary", "family"):
        if field in entry:
            result[field] = lexical(entry[field])
    return result


def spans(entry: dict) -> list:
    """Pair the frozen document coordinates with evidence in route order."""
    route, row = entry["route"], entry["record"]
    if route == "navigation":
        return [row["span"]]
    if route == "source_link":
        return row["support"].get("spans", [])
    if route in ("native", "derived"):
        return [
            v for s in entry["spans"] for v in ([s["discourse"], s["entity"]] if isinstance(s, dict) else [s])
        ]
    return []


def reviews(entry: dict):
    """Address each quality-review citation separately from the direct evidence sequence."""
    for index, decision in enumerate(entry.get("decisions", [])):
        for key, citation in decision["citations"].items():
            yield index, key, citation
