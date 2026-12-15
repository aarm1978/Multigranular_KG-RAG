"""Independent RDF readback. Consume parsed terms, never exporter output templates."""
from __future__ import annotations

import json
from typing import TextIO

from rdflib import Literal, RDF, URIRef
from rdflib.plugins.parsers.nquads import NQuadsParser

from src.assembly.neo4j_properties import serialized
from src.assembly.neo4j_readback import recover
from src.assembly.rdf_terms import (
    DATA,
    META,
    M,
    FIELDS,
    EVIDENCE_FIELDS,
    Terms,
    bindings,
    child,
    identity,
    lexical,
    spans,
)
from src.evaluation.step14_identity_preview import require


class Sink:
    """Capture RDFLib named quads before a set store could hide duplicate writes."""

    def __init__(self):
        """Keep one record in memory."""
        self.block = set()

    def get_context(self, graph: URIRef):
        """Bind the RDFLib parser's next triple to its explicit graph."""
        require(isinstance(graph, URIRef), "INVALID_GRAPH")
        self.graph = graph
        return self

    def add(self, triple: tuple) -> None:
        """Reject duplicates even within the current record."""
        quad = (*triple, self.graph)
        require(quad not in self.block, "DUPLICATE_QUAD")
        self.block.add(quad)


def blocks(stream: TextIO):
    """Read framed N-Quads one physical line at a time, with safe diagnostics."""
    sink = Sink()
    parser = NQuadsParser(sink)
    for number, line in enumerate(stream, 1):
        if line == "# end\n":
            require(bool(sink.block), "EMPTY_RECORD")
            yield sink.block
            sink.block = set()
        else:
            parser.line = line.removesuffix("\n")
            try:
                parser.parseline()
            except Exception:
                raise ValueError(f"INVALID_QUAD_LINE:{number}") from None
    require(not sink.block, "UNTERMINATED_RECORD")


def expected_items(entry: dict):
    """Use the independent property readback contract for evidence roles and pairs."""
    if entry["route"] == "deterministic":
        row = entry["record"]
        yield "deterministic", row["evidence"]
        for value in row.get("attributes", {}).get("sourceDeclarations", []):
            yield "declaration", value
    else:
        for _, role, item in recover(
            dict(supportCount=1, supportRoutes=[entry["route"]], supportJson=json.dumps([entry]))
        ):
            yield role, item


def check_record(block: set, terms: Terms, kind: str, row: dict, supports: list[dict]) -> None:
    """Account for every parsed term, including graph names, direction, roles and literal datatypes."""
    obj = identity(kind, row["id"])

    def take(subject, predicate, value, graph=META):
        """Require exact RDF term equality, including literal vs IRI and datatype."""
        term = value if isinstance(value, (URIRef, Literal)) else Literal(value)
        quad = (subject, predicate, term, graph)
        require(quad in block, f"RDF_MISMATCH:{row['id']}:{predicate}")
        block.remove(quad)

    if kind == "edges":
        take(identity("nodes", row["source"]), terms.predicate(row), identity("nodes", row["target"]), obj)
    else:
        take(obj, RDF.type, terms.classes[row["class"]], DATA)
        for predicate, value in terms.attributes(row).items():
            take(obj, predicate, value, DATA)
    for field in FIELDS:
        if field in row:
            take(obj, M[field], lexical(row[field]))
    take(obj, M.recordJson, serialized(row))
    for i, key in enumerate(sorted(row.get("attributes", {}))):
        attr = child(obj, "a", i)
        take(obj, M.attribute, attr)
        take(attr, M.key, key)
        take(attr, M.valueJson, serialized(row["attributes"][key]))
    for i, entry in enumerate(supports):
        support = child(obj, "s", i)
        take(obj, M.support, support)
        take(support, M.ordinal, i)
        take(support, M.route, entry["route"])
        take(support, M.supportJson, serialized(entry))
        for key, value in bindings(entry).items():
            take(support, M[key], value)
        coords = spans(entry)
        items = list(expected_items(entry))
        require(not coords or len(coords) == len(items), "UNBOUND_COORDINATES")
        for j, (role, item) in enumerate(items):
            evidence = child(support, "e", j)
            take(support, M.evidence, evidence)
            take(evidence, M.ordinal, j)
            take(evidence, M.role, role)
            take(evidence, M.itemJson, serialized(item))
            if coords:
                take(evidence, M.spanJson, serialized(coords[j]))
                document, start, end, _ = coords[j]
                take(evidence, M.family, document[0])
                take(evidence, M.documentId, document[1])
                take(evidence, M.start, start)
                take(evidence, M.end, end)
            if "citations" in entry:
                cited = entry["citations"]
                citation = list(cited.values())[j] if entry["route"] == "label" else cited[j]
                take(evidence, M.start, citation["start"])
                take(evidence, M.end, citation["end"])
                take(evidence, M.citedOccurrence, citation["original"])
            if isinstance(item, dict):
                for field in EVIDENCE_FIELDS:
                    if item.get(field) is not None:
                        take(evidence, M[field], lexical(item[field]))
        ordinal = 0
        for index, decision in enumerate(entry.get("decisions", [])):
            for key, citation in decision["citations"].items():
                review = child(support, "r", ordinal)
                take(support, M.reviewEvidence, review)
                take(review, M.ordinal, ordinal)
                take(review, M.key, key)
                take(review, M.decisionIndex, index)
                take(review, M.citedOccurrence, citation["original"])
                take(review, M.itemJson, serialized(citation))
                take(review, M.evidenceText, citation["evidence"]["evidenceText"])
                ordinal += 1
    require(not block, "UNEXPECTED_QUAD:" + row["id"])
