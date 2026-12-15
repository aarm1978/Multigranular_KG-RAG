"""Build or independently verify the Step 15 named-graph RDF exchange package."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import tempfile

import rdflib
from rdflib import RDF, URIRef, Literal

from src.assembly import Assembly
from src.assembly.neo4j_properties import NAVIGATION, direct_support, evidence_items, serialized
from src.assembly.rdf_terms import (
    DATA,
    META,
    M,
    TBOX,
    PINS,
    FIELDS,
    EVIDENCE_FIELDS,
    Terms,
    bindings,
    child,
    identity,
    lexical,
    spans,
    reviews,
)
from src.evaluation.step14_identity_preview import require, sha

ROOT = Path("var/study2_step15/rdf/v1")
DATASET = "data.nq"


def role(entry: dict, index: int) -> str:
    """Distinguish shared proof roles, paired evidence and additional declarations."""
    route = entry["route"]
    if route == "navigation":
        return entry["role"]
    if route == "derived" and "discourseEvidence" in entry["record"]["evidence"][0]:
        return ("discourse", "entity")[index % 2]
    if route == "deterministic" and index:
        return "declaration"
    return route


def quads(terms: Terms, kind: str, row: dict, supports: list[dict]):
    """Emit one contiguous block including all independently identified proof occurrences."""
    obj = identity(kind, row["id"])
    if kind == "nodes":
        yield obj, RDF.type, terms.classes[row["class"]], DATA
        for prop, value in terms.attributes(row).items():
            yield obj, prop, value, DATA
    else:
        yield identity("nodes", row["source"]), terms.predicate(row), identity("nodes", row["target"]), obj

    yield obj, M.recordJson, serialized(row), META
    for key in FIELDS:
        if key in row:
            yield obj, M[key], lexical(row[key]), META
    for index, (name, value) in enumerate(sorted(row.get("attributes", {}).items())):
        attr = child(obj, "a", index)
        yield obj, M.attribute, attr, META
        yield attr, M.key, name, META
        yield attr, M.valueJson, serialized(value), META
    for i, entry in enumerate(supports):
        support = child(obj, "s", i)
        yield obj, M.support, support, META
        yield support, M.ordinal, Literal(i), META
        yield support, M.route, entry["route"], META
        yield support, M.supportJson, serialized(entry), META
        for key, value in bindings(entry).items():
            yield support, M[key], value, META
        coords = spans(entry)
        items = list(evidence_items(entry))
        require(not coords or len(coords) == len(items), "EVIDENCE_SPAN_COUNT:" + row["id"])
        for j, item in enumerate(items):
            evidence = child(support, "e", j)
            yield support, M.evidence, evidence, META
            yield evidence, M.ordinal, Literal(j), META
            yield evidence, M.role, role(entry, j), META
            yield evidence, M.itemJson, serialized(item), META
            if coords:
                doc, start, end, _ = coords[j]
                yield evidence, M.spanJson, serialized(coords[j]), META
                yield evidence, M.documentId, doc[1], META
                yield evidence, M.family, doc[0], META
                yield evidence, M.start, Literal(start), META
                yield evidence, M.end, Literal(end), META
            if entry["route"] in ("typed", "label"):
                citations = entry["citations"]
                citation = list(citations.values())[j] if isinstance(citations, dict) else citations[j]
                yield evidence, M.citedOccurrence, citation["original"], META
                yield evidence, M.start, Literal(citation["start"]), META
                yield evidence, M.end, Literal(citation["end"]), META
            if isinstance(item, dict):
                for field in EVIDENCE_FIELDS:
                    if item.get(field) is not None:
                        yield evidence, M[field], lexical(item[field]), META

        for j, (decision, key, citation) in enumerate(reviews(entry)):
            review = child(support, "r", j)
            yield support, M.reviewEvidence, review, META
            yield review, M.ordinal, Literal(j), META
            yield review, M.decisionIndex, Literal(decision), META
            yield review, M.key, key, META
            yield review, M.citedOccurrence, citation["original"], META
            yield review, M.itemJson, serialized(citation), META
            yield review, M.evidenceText, citation["evidence"]["evidenceText"], META


def line(s: URIRef, p: URIRef, o: object, g: URIRef) -> str:
    """Use single-line RDF string escapes even for embedded CR/LF or nested JSON."""
    if isinstance(o, URIRef):
        value = f"<{o}>"
    else:
        value = json.dumps(str(o), ensure_ascii=False)
        if isinstance(o, Literal) and o.datatype:
            value += f"^^<{o.datatype}>"
    return f"<{s}> <{p}> {value} <{g}> .\n"


def process(package: Assembly, path: Path, checking: bool) -> dict:
    """Stream in snapshot order, retaining only the snapshot and one record's proofs."""
    from src.assembly.rdf_verify import blocks, check_record

    terms = Terms()
    graph = package.graph()
    terms.check(graph)
    counts = Counter()
    with path.open("r" if checking else "x", encoding="utf-8", newline="") as stream:
        if checking:
            parsed = blocks(stream)
        for kind in ("nodes", "edges"):
            for n, row in enumerate(graph[kind], 1):
                supports = [direct_support(s) for s in package.lookup(kind, row["id"])]
                require(bool(supports), "NO_SUPPORT:" + row["id"])
                if checking:
                    block = next(parsed, None)
                    require(bool(block), "MISSING_RECORD:" + row["id"])
                    counts["quads"] += len(block)
                    check_record(block, terms, kind, row, supports)
                else:
                    for quad in quads(terms, kind, row, supports):
                        stream.write(line(*quad))
                        counts["quads"] += 1
                    stream.write("# end\n")
                counts[kind] += 1
                counts["attributes"] += len(row.get("attributes", {}))
                counts["supports"] += len(supports)
                counts["evidence"] += sum(1 for s in supports for _ in evidence_items(s))
                counts["reviewEvidence"] += sum(1 for s in supports for _ in reviews(s))
                if n % 20000 == 0:
                    print(f"{kind} {n}/{len(graph[kind])}", flush=True)
        if checking:
            require(next(parsed, None) is None, "EXTRA_RECORD")
    counts["auxiliaryResources"] = (
        counts["attributes"] + counts["supports"] + counts["evidence"] + counts["reviewEvidence"]
    )
    return dict(counts)


def manifest(root: Path) -> dict:
    """Bind the exact immutable inputs and all package outputs."""
    return dict(
        version="study2-rdf/1",
        ontology="0.1.9",
        rdflib=rdflib.__version__,
        inputHashes=PINS,
        outputHashes={name: sha(root / name) for name in (DATASET, TBOX.name, "summary.json")},
    )


def run(checking: bool, root: Path = ROOT) -> dict:
    """Publish only fresh complete writes. Verification never modifies the package."""
    if not checking and root.exists():
        raise FileExistsError(root)
    pin = NAVIGATION.path / "manifest.json"
    require(sha(pin) == NAVIGATION.manifest, "NAVIGATION_DRIFT")
    with Assembly(NAVIGATION.path) as package:
        if checking:
            require(sha(root / TBOX.name) == PINS[str(TBOX)], "TBOX_COPY_DRIFT")
            require(
                (root / "manifest.json").read_text() == serialized(manifest(root)) + "\n", "MANIFEST_DRIFT"
            )
            counts = process(package, root / DATASET, True)
            require((root / "summary.json").read_text() == serialized(counts) + "\n", "SUMMARY_DRIFT")
        else:
            root.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
                stage = Path(tmp)
                counts = process(package, stage / DATASET, False)
                shutil.copyfile(TBOX, stage / TBOX.name)
                require(sha(stage / TBOX.name) == PINS[str(TBOX)], "TBOX_COPY_DRIFT")
                (stage / "summary.json").write_text(serialized(counts) + "\n")
                (stage / "manifest.json").write_text(serialized(manifest(stage)) + "\n")
                stage.rename(root)
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    action = parser.parse_args().action
    print(serialized(dict(action=action, status="ok", **run(action == "verify"))))
