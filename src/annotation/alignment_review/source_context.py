"""Read surrounding text from existing, hash-pinned Step 13 source records."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path

BASE = Path("var/study2_step13")
QUEUES = (
    "source-local-specialized-production/v6",
    "github-full-document-paired-pilot/v1",
    "hydroshare-readme-recovery/v2",
)


def pinned(path, expected):
    """Read the same bytes that were checked against the saved digest."""
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("Source context hash drift: " + str(path))
    return raw


def unique_span(text, literal):
    """Locate an exact literal only when its position in the bound field is unique."""
    start = text.find(literal)
    if not literal or start < 0 or text.find(literal, start + 1) >= 0:
        return None
    return start, start + len(literal)


def bound_window(e, text, start, end, provenance):
    """Return original characters and the private coordinates used to extract them."""
    if not (0 <= start < end <= len(text) and text[start:end] == e["evidenceText"]):
        raise ValueError("Source context offset drift")
    before, after = text[max(0, start - 240) : start], text[end : end + 240]
    if before or after:
        return [before, after], dict(provenance, start=start, end=end)
    return None


def original_windows(originals):
    """Resolve GitHub/HydroShare unit bindings and uniquely located pinned GitHub blob literals."""
    wanted, blobs = defaultdict(list), defaultdict(list)
    owners = set()
    for oid, o in originals.items():
        for i, e in enumerate(o["evidenceReferences"]):
            if not e.get("evidenceText"):
                continue
            if e.get("artifactFamily") in ("github", "hydroshare") and e.get(
                "sourceUnitID"
            ):
                wanted[e["sourceUnitID"]].append(((oid, i), e))
                owners.add(e["canonicalArtifactID"])
            elif "github" in o["sourceFamilies"] and "/blob/" in e.get(
                "sourceLocation", ""
            ):
                blobs[e["sourceLocation"]].append(((oid, i), e))
    windows = {}
    for name in QUEUES:
        if not wanted and not blobs:
            break
        directory = BASE / name
        manifest = json.loads((directory / "queue-manifest.json").read_bytes())
        for entry in manifest["requests"]:
            if entry["ownerID"] not in owners or entry["family"] not in (
                "github",
                "hydroshare",
            ):
                continue
            path = directory / "queue" / entry["bundleFile"]
            bundle = json.loads(pinned(path, entry["bundleSha256"]))
            for u in bundle["semanticRequest"]["request"]["sourceUnits"]:
                uid = u["sourceUnitID"]
                refs = wanted.pop(uid, [])
                if not refs:
                    continue
                text = u["text"]
                sha = hashlib.sha256(text.encode()).hexdigest()
                for key, e in refs:
                    if (
                        sha != e["authorityTextSha256"]
                        or sha != u["authorityTextSha256"]
                        or any(
                            u.get(k) != e.get(k)
                            for k in (
                                "canonicalArtifactID",
                                "sourceLocation",
                                "snapshotID",
                                "frozenCommitSha",
                                "cellIndex",
                                "sourceVersion",
                            )
                        )
                    ):
                        raise ValueError("Source unit authority drift")
                    start = e["startOffsetInAuthority"] - u["startOffsetInAuthority"]
                    end = e["endOffsetInAuthority"] - u["startOffsetInAuthority"]
                    window = bound_window(
                        e,
                        text,
                        start,
                        end,
                        dict(file=str(path), sha256=entry["bundleSha256"], unit=uid),
                    )
                    if window:
                        windows[key] = window
        if name == QUEUES[0] and blobs:
            github_blob_windows(blobs, manifest["inputPins"], windows)
    return windows


def github_blob_windows(blobs, pins, windows):
    """Bind deterministic citations to the exact commit, path and a unique literal in pinned text."""
    corpus = Path("data/interim/coderepos/ciroh_github_corpus.json")
    for repo in json.loads(pinned(corpus, pins[str(corpus)]))["repos"]:
        artifact = repo["provenance"]["source_artifact"]
        prefix = artifact.replace("/tree/", "/blob/") + "/"
        for loc in [k for k in blobs if k.startswith(prefix)]:
            file = loc[len(prefix) :]
            path = Path("data/raw/coderepos") / repo["name"] / "contents" / file
            if file == repo["readme"].get("source_path") and repo["readme"].get("text"):
                text = repo["readme"]["text"]
                path = corpus
            elif str(path) in pins and path.is_file():
                try:
                    text = pinned(path, pins[str(path)]).decode("utf-8")
                except UnicodeDecodeError:
                    continue
            else:
                continue
            for key, e in blobs[loc]:
                if (
                    e["sourceArtifact"] != artifact
                    or e.get("version") != repo["archive"]["frozen_commit_sha"]
                ):
                    continue
                span = unique_span(text, e["evidenceText"])
                if span:
                    window = bound_window(
                        e,
                        text,
                        *span,
                        dict(file=str(path), sha256=pins[str(path)], sourceLocation=loc)
                    )
                    if window:
                        windows[key] = window
