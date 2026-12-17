"""Deterministic local GraphRAG interchange, Study 2 Step 17 v0.1."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from src.assembly.documentary import INVENTORIES, identity
from src.extraction.llm.pilot_preflight import canonical
from .evidence import Evidence, InvalidInput, pinned, require, safe, sha
from .sources import Document, READERS

ROOT = Path(__file__).resolve().parents[3]
BASE = "var/study2_step17/inputs"
REFERENCE = "227690b8623a6933480b90e007f7f84447ff0004"
EXPECTED = {
    "publications": dict(primary=228),
    "github": dict(primary=51, inventory=11702, downloaded=499, inventory_only=11203),
    "hydroshare": dict(primary=42, inventory=757, readmes=24, readme_resources=23),
    "ciroh_hub": dict(primary=242, materialized_js=11),
}
CHILD = dict(github="github_file", hydroshare="hydroshare_readme")


def compact(value):
    """Omit blank optional values recursively without dropping false or zero."""
    if isinstance(value, dict):
        return {k: v for k, x in value.items() if (v := compact(x)) is not None} or None
    if isinstance(value, list):
        return [v for x in value if (v := compact(x)) is not None] or None
    if isinstance(value, str) and not value.strip():
        return None
    return value


def render(doc: Document, volume: Counter) -> tuple[str, list[str]]:
    """Count the literal components and all joining separators before JSON escaping."""
    fields = compact(doc.fields) or {}
    metadata = "\n".join(f"{k} = {canonical(v).decode()}" for k, v in fields.items())
    inventory = ""
    if doc.rows:
        require(all(len(row) == len(doc.columns) for row in doc.rows), "inventory_width")
        inventory = (
            "files = "
            + canonical(doc.columns).decode()
            + "".join("\n" + canonical(row).decode() for row in doc.rows)
        )
    header = "\n".join(x for x in (metadata, inventory) if x)
    text = header + ("\n\n" if header and doc.body else "") + doc.body
    require(text.strip() and text.endswith(doc.body), "invalid_text")
    for unit, measure in [("characters", len), ("utf8_bytes", lambda s: len(s.encode()))]:
        total = measure(text)
        parts = dict(metadata=measure(metadata), inventory=measure(inventory), body=measure(doc.body))
        parts["separators"] = int(bool(metadata and inventory)) + 2 * int(bool(header and doc.body))
        require(total == sum(parts.values()), "volume_mismatch")
        for key, size in parts.items():
            volume[f"{key}_{unit}"] += size
        volume[unit] += total
        volume["largest_" + unit] = max(volume["largest_" + unit], total)
    return text, list(fields)


def check_children(family: str, row: dict, docs: list[Document]) -> None:
    """Reconcile exact child paths to independent inventory and disposition views."""
    require(docs and docs[0].path is None, "missing_primary")
    paths = [d.path for d in docs[1:]]
    require(all(d.path and d.body.strip() for d in docs[1:]), "invalid_child")
    expected = []
    if family == "github":
        inventory = docs[0].lineage["inventory"]
        require(
            [(x["path"], x["downloaded"]) for x in inventory]
            == [(x["path"], x["downloaded"]) for x in row["files"]["inventory"]]
            and docs[0].rows == [[x["path"], x["size_bytes"]] for x in row["files"]["inventory"]],
            "inventory_coverage",
        )
        expected = [x["path"] for x in inventory if x["disposition"] == "included"]
    if family == "hydroshare":
        require(docs[0].rows == sorted([x["file_path"]] for x in row["files"]), "inventory_coverage")
        expected = sorted(x["source_file"] for x in row["documentation"]["readme_files"])
    require(paths == expected and len(paths) == len(set(paths)), "child_coverage")


def verify_streams(folder: Path, ids: set[str]) -> dict:
    """Verify the written JSONL pair against selected identities and pre-serialization body hashes."""
    digests = {name: hashlib.sha256() for name in ("documents.jsonl", "manifest.jsonl")}
    remaining = ids.copy()
    with (folder / "documents.jsonl").open("rb") as documents, (folder / "manifest.jsonl").open(
        "rb"
    ) as manifest:
        for line, mapping in zip(documents, manifest, strict=True):
            digests["documents.jsonl"].update(line)
            digests["manifest.jsonl"].update(mapping)
            doc, entry = json.loads(line), json.loads(mapping)
            require(
                set(doc) == {"id", "title", "text"}
                and all(isinstance(v, str) for v in doc.values())
                and doc["id"] == entry["id"]
                and doc["id"] in remaining,
                "stream_identity",
            )
            remaining.remove(doc["id"])
            text = doc["text"].encode()
            offset = len(text) - entry["body_bytes"]
            require(
                offset >= 0
                and sha(text) == entry["text_sha256"]
                and sha(text[offset:]) == entry["body_sha256"],
                "stream_content",
            )
    require(not remaining, "incomplete_stream")
    return {k: v.hexdigest() for k, v in digests.items()}


def export(root: Path, folder: Path, ev: Evidence) -> dict:
    """Write a deterministic pair of streams and validate coverage before acceptance."""
    summary = dict(
        adapter="step17_inputs/0.1",
        reference=REFERENCE,
        adapter_sha256={
            p: sha(Path(__file__).with_name(p).read_bytes())
            for p in ("__init__.py", "sources.py", "evidence.py", "__main__.py")
        },
        references=ev.references,
        families={},
        output_sha256={},
    )
    ids = set()
    artifacts = set()
    with (folder / "documents.jsonl").open("xb") as documents, (folder / "manifest.jsonl").open(
        "xb"
    ) as manifest:
        for family in sorted(EXPECTED):
            path, field, digest = INVENTORIES[family]
            corpus = json.loads(pinned(safe(root, str(path)), digest))
            rows = corpus[field] if field else corpus
            counts, volume = Counter(), Counter()
            summary["families"][family] = dict(
                counts=counts, volume=volume, inventory=str(path), inventory_sha256=digest
            )
            roster = [(identity(family, r, corpus), i, r) for i, r in enumerate(rows)]
            require(len({key[0] for key, _, _ in roster}) == len(rows), "duplicate_roster")
            for (owner, public, revision, _), index, row in sorted(roster, key=lambda t: t[0][1]):
                require(public and revision and (family, public) not in artifacts, "duplicate_artifact")
                artifacts.add((family, public))
                record = ev.record(family, owner, row)
                docs = READERS[family](row, ev, counts)
                check_children(family, row, docs)
                parent = None
                for doc in docs:
                    kind = CHILD[family] if doc.path else "primary"
                    uid = sha(canonical([family, public, revision, kind, doc.path]))
                    require(uid not in ids and (not doc.path or parent in ids), "duplicate_or_orphan")
                    require(isinstance(doc.title, str) and doc.title.strip(), "invalid_title")
                    ids.add(uid)
                    text, fields = render(doc, volume)
                    documents.write(canonical(dict(id=uid, title=doc.title, text=text)) + b"\n")
                    manifest.write(
                        canonical(
                            dict(
                                id=uid,
                                family=family,
                                identity=public,
                                revision=revision,
                                kind=kind,
                                child_path=doc.path,
                                parent_id=parent,
                                fields=fields,
                                roster=str(path),
                                roster_index=index,
                                inventory_sha256=digest,
                                **record,
                                lineage=doc.lineage,
                                body_bytes=len(doc.body.encode()),
                                body_sha256=sha(doc.body.encode()),
                                text_sha256=sha(text.encode()),
                            )
                        )
                        + b"\n"
                    )
                    counts[kind] += 1
                    counts["documents"] += 1
                    if not doc.path:
                        parent = uid
            require(all(counts[k] == n for k, n in EXPECTED[family].items()), "family_coverage")
    gh = summary["families"]["github"]["counts"]
    require(
        gh["downloaded"]
        == sum(
            gh[k]
            for k in ("included", "empty", "standalone_program", "notebook_without_markdown", "unclassified")
        )
        and gh["included"] == gh["github_file"],
        "dispositions",
    )
    require(len(ids) == len(artifacts) + EXPECTED["hydroshare"]["readmes"] + gh["included"], "document_total")
    totals = Counter()
    for report in summary["families"].values():
        for key, value in report["volume"].items():
            if key.startswith("largest_"):
                totals[key] = max(totals[key], value)
            else:
                totals[key] += value
    summary["volume"] = totals
    summary["output_sha256"] = verify_streams(folder, ids)
    summary.update(
        artifacts=len(artifacts),
        documents=len(ids),
        G=gh["included"],
        status="review_required" if gh["unclassified"] else "ready",
    )
    return summary


def build(run: str, root: Path = ROOT) -> dict:
    """Reserve a new ignored run. Only the final summary can mark a build ready."""
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", run), "invalid_run")
    folder = safe(root, BASE + "/" + run)
    folder.mkdir(parents=True, exist_ok=False)
    try:
        ev = Evidence(root)
        ev.load()
        summary = export(root, folder, ev)
    except Exception as exc:
        category = (
            str(exc)
            if isinstance(exc, InvalidInput)
            else ("missing_file" if isinstance(exc, FileNotFoundError) else "invalid_input_or_io")
        )
        summary = dict(status="failed", category=category)
    with (folder / "summary.json").open("xb") as stream:
        stream.write(canonical(summary) + b"\n")
    return summary
