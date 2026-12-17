"""Observation-only comparisons for GraphRAG 3.3.0 extraction boundaries."""

from collections import Counter
from math import isfinite

from graphrag.index.operations.extract_graph.graph_extractor import (
    COMPLETION_DELIMITER,
    RECORD_DELIMITER,
    TUPLE_DELIMITER,
)


def compare_rows(separate: list[dict], native: list[dict], keys: tuple[str, ...]) -> dict:
    """Cancel exact occurrences first. Compare remaining fields only within the same native key."""

    def counts(rows, extra=()):
        """Preserve duplicate records, including repeated endpoints."""
        return Counter(tuple(row[k] for k in keys + extra) for row in rows)

    expected, actual = counts(separate), counts(native)
    shared = (expected & actual).total()
    differences = dict(
        separate=len(separate),
        native=len(native),
        missing=(expected - actual).total(),
        added=(actual - expected).total(),
    )
    for field in ("description", "weight"):
        if field == "weight" and keys != ("source", "target"):
            continue
        same = counts(separate, (field,)) & counts(native, (field,))
        differences["changed_" + field] = shared - same.total()
    fields = ("description", "weight") if "source" in keys else ("description",)
    differences["exact_matches"] = (counts(separate, fields) & counts(native, fields)).total()
    return differences


def observe(parser, contents: list[str], uid: str, native: dict) -> dict:
    """Compare separate parses to actual returned rows. Never feed probes back to extraction."""

    def parse(text):
        """Apply the installed parser to an immutable diagnostic string."""
        entities, edges = parser(text, uid, TUPLE_DELIMITER, RECORD_DELIMITER)
        return dict(entities=entities.to_dict("records"), relationships=edges.to_dict("records"))

    parts = [parse(text) for text in contents]
    combined = parse("".join(contents))
    delimited = parse(RECORD_DELIMITER.join(contents))
    warnings = []
    report = dict(diagnostic_only=True, warnings=warnings, marker_effects=[])
    report["native_concat_reproduced"] = combined == native
    if not report["native_concat_reproduced"]:
        warnings.append("native_concat_mismatch")
    for kind, keys in (("entities", ("title", "type")), ("relationships", ("source", "target"))):
        rows = parts[0][kind] + parts[1][kind]
        delta = compare_rows(rows, native[kind], keys)
        delta["delimiter_restores_separate"] = delimited[kind] == rows
        report[kind] = delta
        if delta["exact_matches"] != len(rows) or len(rows) != len(native[kind]):
            warnings.append("boundary_" + kind)

    # Removing just the terminal marker isolates its effect from concatenation.
    for stage, text, part in zip(("initial", "gleaning"), contents, parts, strict=True):
        trimmed = text.rstrip()
        if not trimmed.endswith(COMPLETION_DELIMITER):
            continue
        probe = parse(trimmed.removesuffix(COMPLETION_DELIMITER))
        for kind in ("entities", "relationships"):
            original, alternate = part[kind], probe[kind]
            if not original or len(original) != len(alternate):
                continue
            before, after = original[-1], alternate[-1]
            if before == after:
                continue
            effect = dict(stage=stage, table=kind, row=len(original) - 1)
            if before["description"] != after["description"]:
                effect["changed_description"] = True
            if kind == "relationships" and before["weight"] != after["weight"]:
                if all(isfinite(row["weight"]) for row in (before, after)):
                    effect.update(native_weight=before["weight"], diagnostic_weight=after["weight"])
                    warnings.append(stage + "_marker_weight")
            report["marker_effects"].append(effect)
            warnings.append(stage + "_completion_marker")
    return report
