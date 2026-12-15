"""Lossless Step 15 record projection and queryable summaries of direct provenance."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re

from src.assembly import Assembly

PACKAGE = Path("var/study2_step15/assembly/v2")
MANIFEST = "da1874c7a350996ca76a5438c1396800198d9346dc7a8eaac57ce92917e356e4"
FORMAT = "study2-neo4j/1"


@dataclass(frozen=True)
class Projection:
    """Bind every version field and lookup pointer to one accepted package."""

    path: Path
    manifest: str
    version: str


V2 = Projection(PACKAGE, MANIFEST, "v2")
NAVIGATION = Projection(
    Path("var/study2_step15/source-navigation/v1"),
    "51a8e054c7d8acc62c833fb7269772badacd00c0a9102731add7dd3b4630dbe3",
    "source-navigation/v1",
)


def serialized(value: object) -> str:
    """Preserve JSON types, nulls, array order, multiplicity and literal strings."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def direct_support(entry: dict) -> dict:
    """Keep group decisions but traverse member documents through consolidatesTo."""
    if entry["route"] == "canonical":
        return {k: v for k, v in entry.items() if k != "members"}
    return entry


def evidence_items(entry: dict):
    """Yield only explicitly bound evidence, including both roles of a containment proof."""
    route, row = entry["route"], entry["record"]
    if route == "deterministic":
        yield row["evidence"]
        yield from row.get("attributes", {}).get("sourceDeclarations", [])
    elif route == "native":
        native = row["nativeRecord"]
        yield from native.get("evidenceOccurrences", native.get("boundEvidence", []))
    elif route == "source_link":
        yield from row["support"]["evidence"]
    elif route == "navigation":
        yield row["evidence"]
    elif route == "derived":
        for item in row["evidence"]:
            if "discourseEvidence" in item:
                yield item["discourseEvidence"]
                yield item["entityEvidence"]
            else:
                yield item
    elif route in ("typed", "label"):
        citations = entry["citations"]
        for citation in citations.values() if route == "label" else citations:
            yield citation["evidence"]
    elif route not in ("canonical", "membership", "vocabulary"):
        raise ValueError("UNKNOWN_ASSEMBLY_ROUTE")


def provenance_properties(supports: list[dict]) -> dict:
    """Expose literal evidence and source keys alongside the authoritative support bundles."""
    if not supports:
        raise ValueError("MISSING_SUPPORT")
    props = dict(
        supportJson=serialized(supports),
        supportCount=len(supports),
        supportRoutes=[s["route"] for s in supports],
    )
    values = {
        key: []
        for key in ("sourceFamilies", "sourceIds", "sourceLocations", "extractionMethods", "evidenceTexts")
    }
    for entry in supports:
        route, row, ref = entry["route"], entry["record"], entry["authority"]
        values["sourceLocations"].append(ref["file"] + "#" + str(ref.get("line", ref.get("jsonPointer"))))
        method = route
        if route == "deterministic":
            values["sourceFamilies"].append(entry["family"])
            method = row["evidence"]["extractionMethod"]
            if "locator" in entry:
                props["locatorJson"] = serialized(entry["locator"])
        elif route == "vocabulary":
            seed = row["nativeRecord"]
            props.update(
                schemeId=seed["schemeID"],
                schemeVersion=seed["schemeVersion"],
                vocabularyAuthority=entry["vocabulary"]["file"],
            )
            values["sourceIds"].append(seed["schemeID"])
            values["sourceLocations"].append(entry["vocabulary"]["file"])
            method = seed["extractionMethod"]
        elif route in ("native", "derived"):
            method = row["rule"] if route == "derived" else "LLM"
            for span in entry["spans"]:
                for document, start, end, _ in span.values() if isinstance(span, dict) else [span]:
                    values["sourceFamilies"].append(document[0])
                    values["sourceIds"].append(document[1])
                    values["sourceLocations"].append(serialized([document, start, end]))
        elif route == "source_link":
            support = row["support"]
            values["sourceFamilies"].append(row["family"])
            values["sourceIds"].extend([row["source"], support["originalOwner"]])
            values["sourceLocations"].extend(serialized(span) for span in support.get("spans", []))
            method = row["rule"]
        elif route == "navigation":
            source = row["source"]
            values["sourceFamilies"].append(source["family"])
            values["sourceIds"].extend([row["owner"], source["original"], source["artifact"]])
            values["sourceLocations"].append(serialized(row["span"]))
            props.setdefault("evidenceRoles", []).append(entry["role"])
            props.setdefault("evidenceEntities", []).append(row["entity"])
            props.setdefault("evidenceOwners", []).append(row["owner"])
            method = row["evidence"].get("extractionMethod", "LLM")
        elif route in ("membership", "canonical"):
            method = row["authority"]
            values["sourceIds"].append(row["group"])
        elif route == "typed":
            method = entry["frame"]["authority"]
        elif route == "label":
            method = row["disposition"]
        values["extractionMethods"].append(method)
        for item in evidence_items(entry):
            if not isinstance(item, dict):
                continue  # Other declaration values are preserved verbatim in supportJson.
            if item.get("canonicalPaperID"):
                values["sourceFamilies"].append("publications")
            for key, field in (
                ("sourceArtifact", "sourceIds"),
                ("sourceArtifactID", "sourceIds"),
                ("canonicalPaperID", "sourceIds"),
                ("sourceLocation", "sourceLocations"),
                ("sourceUnitID", "sourceLocations"),
                ("artifactFamily", "sourceFamilies"),
                ("sourcePath", "sourceLocations"),
                ("phaseAField", "sourceLocations"),
                ("extractionMethod", "extractionMethods"),
                ("evidenceText", "evidenceTexts"),
            ):
                if isinstance(item.get(key), str):
                    values[field].append(item[key])
    for key, items in values.items():
        if items:
            props[key] = items if key == "evidenceTexts" else list(dict.fromkeys(items))
    return props


def properties(package: Assembly, kind: str, record: dict, context: Projection = V2) -> dict:
    """Encode one graph record with a versioned pointer to the complete assembly lookup."""
    key = record["id"]
    supports = [direct_support(s) for s in package.lookup(kind, key)]
    props = provenance_properties(supports)
    props.update(
        id=key,
        assemblyVersion=context.version,
        assemblyManifestSha256=context.manifest,
        importFormat=FORMAT,
        assemblyRef=serialized([str(context.path), kind, key]),
        recordJson=serialized(record),
    )
    for field in ("class", "relation", "source", "target", "inventoryId", "preferredLabel", "curationStatus"):
        if isinstance(record.get(field), str):
            props[field] = record[field]
    for name, value in record.get("attributes", {}).items():
        if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name) and (
            isinstance(value, (str, float)) or isinstance(value, int) and -(2**63) <= value < 2**63
        ):
            props["attr_" + name] = value
    return props
