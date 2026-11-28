"""Describe the unsampled automatic frames using the evidence actually displayed."""
from collections import defaultdict
import json
from math import ceil
from pathlib import Path
from statistics import median
import tempfile


def measure(case, frame, frame_key):
    """Count literal excerpt and context displays once per artifact in this case."""
    excerpts, windows = set(), set()
    for m in case["occurrences"]:
        for e in m["evidence"]:
            for q in [e["quote"], *e.get("relationEvidence", [])]:
                if q:
                    excerpts.add((m["artifact"], q))
            if e.get("contextID"):
                windows.add((m["artifact"], e["contextID"]))
    words = sum(len(case["excerpts"][q].split()) for _, q in excerpts)
    context_words = 0
    for _, alias in windows:
        ctx = case["contexts"][alias]
        text = ctx["before"] + case["excerpts"][ctx["quote"]] + ctx["after"]
        context_words += len(text.split())
    return dict(
        frameKey=frame_key,
        phase=case["phase"],
        scope=case["scope"],
        groupSize=frame.get("size"),
        endpointSizes=frame.get("endpointSizes"),
        predicate=frame.get("predicate"),
        representatives=len(case["occurrences"]),
        artifacts=len(case["artifacts"]),
        evidenceDisplays=len(excerpts),
        evidenceWords=words,
        optionalWindows=len(windows),
        optionalWindowWords=context_words,
    )


def distribution(records):
    """Summarize each workload dimension over cases, with nearest-rank P90."""
    result = {}
    for field in (
        "artifacts",
        "representatives",
        "evidenceDisplays",
        "evidenceWords",
        "optionalWindows",
        "optionalWindowWords",
    ):
        values = sorted(r[field] for r in records)
        result[field] = dict(
            total=sum(values),
            median=median(values),
            p90=values[ceil(0.9 * len(values)) - 1],
            max=values[-1],
        )
    return dict(cases=len(records), **result)


def summarize(records):
    """Keep size bands descriptive and separate relation witnesses from identity sizes."""
    groups = defaultdict(list)
    for r in records:
        phase = r["phase"]
        scope = r["scope"]
        groups[phase].append(r)
        groups[f"{phase}/{scope}"].append(r)
        if r["groupSize"] is not None:
            size = r["groupSize"]
            band = next(
                label
                for limit, label in (
                    (2, "2"),
                    (5, "3-5"),
                    (10, "6-10"),
                    (50, "11-50"),
                    (float("inf"), "51+"),
                )
                if size <= limit
            )
            groups[f"{phase}/size {band}"].append(r)
            groups[f"{phase}/size {band}/{scope}"].append(r)
        else:
            groups[f"{phase}/{r['predicate']}"].append(r)
    return {k: distribution(v) for k, v in sorted(groups.items())}


def publish(output, records, manifest_hash):
    """Publish only private workload measurements, without sessions or reviewer judgments."""
    output.parent.mkdir(parents=True, exist_ok=True)
    summary = dict(
        frameManifestSha256=manifest_hash,
        cases=len(records),
        distributions=summarize(records),
    )
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "inventory"
        stage.mkdir()
        (stage / "cases.jsonl").write_text(
            "".join(json.dumps(r, sort_keys=True) + "\n" for r in records)
        )
        (stage / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        stage.rename(output)
    return summary
