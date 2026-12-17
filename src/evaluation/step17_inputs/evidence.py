"""Read only explicit source locations and historical verification evidence."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PureWindowsPath

from src.annotation.alignment_review.prepare import PUBLICATION_UNITS
from src.assembly.documentary import INVENTORIES
from src.assembly.neo4j_properties import MANIFEST, PACKAGE
from src.evaluation.source_local_file_upload_recovery import QUEUE, QUEUE_SHA
from src.evaluation.source_local_semantic_pilot import RECOVERY, RECOVERY_SHA
from src.extraction.llm.pilot_preflight import canonical


class InvalidInput(ValueError):
    """Signal a safe, fixed failure category."""


def require(ok: object, category: str) -> None:
    """Enforce acceptance even under optimized Python."""
    if not ok:
        raise InvalidInput(category)


def sha(data: bytes) -> str:
    """Digest exact bytes."""
    return hashlib.sha256(data).hexdigest()


def relative(name: str) -> Path:
    """Reject aliases, rooted paths, traversal and nonportable separators."""
    require(
        isinstance(name, str)
        and name.strip()
        and "\\" not in name
        and not PureWindowsPath(name).drive
        and not Path(name).is_absolute()
        and all(p not in ("", ".", "..") for p in name.split("/"))
        and not any(ord(c) < 32 for c in name),
        "unsafe_path",
    )
    return Path(name)


def safe(root: Path, name: str) -> Path:
    """Keep every component below the trusted repository, without symlink aliases."""
    path = root
    for part in relative(name).parts:
        path = path / part
        require(not path.is_symlink(), "unsafe_path")
    return path


def pinned(path: Path, expected: str) -> bytes:
    """Read and verify a previously pinned file."""
    data = path.read_bytes()
    require(sha(data) == expected, "pin_conflict")
    return data


class Evidence:
    """Historical pins are corroboration only. Never read graph or evaluation outputs."""

    def __init__(self, root: Path):
        """Initialize separate maps for records, physical bytes and canonical text."""
        self.root = root
        self.references = {}
        self.records = {}
        self.raw = {}
        self.units = {}
        self.readmes = {}
        self.used = set()

    def reference(self, path: Path, digest: str) -> dict:
        """Verify one local manifest in its original chain."""
        self.references[str(path)] = digest
        return json.loads(pinned(safe(self.root, str(path)), digest))

    def load(self) -> None:
        """Use available historical chains without making their coverage a roster."""
        if safe(self.root, str(PACKAGE / "manifest.json")).exists():
            hashes = self.reference(PACKAGE / "manifest.json", MANIFEST)["inputHashes"]
            for path in PUBLICATION_UNITS:
                source = safe(self.root, str(path))
                if not source.exists():
                    continue
                self.references[str(path)] = hashes[str(path)]
                for line in pinned(source, hashes[str(path)]).splitlines():
                    unit = json.loads(line)
                    key = unit["canonicalArtifactID"], unit["sourceFile"]
                    pair = unit["rawFileSha256"], unit["canonicalTextSha256"]
                    require(all(pair) and self.units.setdefault(key, pair) == pair, "unit_conflict")
            self.raw.update({p: h for p, h in hashes.items() if p.startswith("data/raw/papers/")})
        if safe(self.root, str(QUEUE / "queue-manifest.json")).exists():
            queue = self.reference(QUEUE / "queue-manifest.json", QUEUE_SHA)
            selection = self.reference(
                QUEUE / "source-selection-manifest.json", queue["sourceSelectionSha256"]
            )
            require(selection["inputPins"] == queue["inputPins"], "selection_conflict")
            for family, (path, _, digest) in INVENTORIES.items():
                if family != "publications":
                    require(selection["inputPins"].get(str(path)) == digest, "inventory_conflict")
            for row in selection["owners"]:
                key = row["family"], row["ownerID"]
                require(key not in self.records, "duplicate_record")
                self.records[key] = row["sourceRecordSha256"]
            self.raw.update(
                {p: h for p, h in selection["inputPins"].items() if p.startswith("data/raw/coderepos/")}
            )
        if safe(self.root, str(RECOVERY / "queue-manifest.json")).exists():
            queue = self.reference(RECOVERY / "queue-manifest.json", RECOVERY_SHA)
            overlay = self.reference(RECOVERY / "binding-overlay.json", queue["bindingOverlaySha256"])
            require(overlay["sourceSha256"] == INVENTORIES["hydroshare"][2], "overlay_conflict")
            for item in overlay["bindings"]:
                comparison = item["physicalComparison"]
                self.readmes[item["ownerID"], item["source_path"]] = comparison
                self.raw[comparison["physicalPath"]] = comparison["physicalBytesSha256"]

    def record(self, family: str, owner: str, row: dict) -> dict:
        """Distinguish record-level fingerprints from the whole inventory hash."""
        digest = sha(canonical(row))
        historical = self.records.get((family, owner))
        require(historical is None or historical == digest, "record_conflict")
        return dict(record_sha256=digest, historical_record_sha256=historical)

    def physical(self, path: Path, data: bytes, expected: str | None = None) -> dict:
        """Bind a single physical source to all applicable byte pins."""
        return self.measured(path, sha(data), len(data), expected)

    def measured(self, path: Path, digest: str, size: int, expected: str | None = None) -> dict:
        """Register bytes already measured by a source-native reader."""
        name = path.relative_to(self.root).as_posix()
        require(name not in self.used, "duplicate_source")
        self.used.add(name)
        prior = self.raw.get(name)
        require(all(h is None or h == digest for h in (prior, expected)), "byte_conflict")
        return dict(path=name, bytes=size, sha256=digest, historical_sha256=expected or prior)
