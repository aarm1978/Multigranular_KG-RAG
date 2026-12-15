"""Read the versioned offline assembly without starting a database service."""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import zlib

from src.evaluation.compute_structural_metrics import load_snapshot, sha256_file

ROOT = Path("var/study2_step15/assembly/v1")
VERSION = "study2-offline-assembly/1"
INDEX = "provenance.sqlite3"


class Assembly:
    """Open a complete, output-hash-verified package once per consumer."""

    def __init__(self, root: Path = ROOT):
        self.root = root
        self.manifest = json.loads((root / "manifest.json").read_bytes())
        if self.manifest["version"] != VERSION or self.manifest["complete"] is not True:
            raise ValueError("INCOMPLETE_OR_UNKNOWN_ASSEMBLY")
        for name in ("snapshot.json", INDEX, "summary.json"):
            if sha256_file(root / name) != self.manifest["outputHashes"][name]:
                raise ValueError("OUTPUT_DRIFT:" + name)
        if self.manifest.get("derivative") == "study2-source-navigation/1":
            from src.assembly.documentary import BASE, PARENT

            if self.manifest["inputHashes"].get(str(BASE / "manifest.json")) != PARENT:
                raise ValueError("NAVIGATION_PARENT_DRIFT")
            for name in ("bindings.jsonl", "provenance-delta.jsonl", "edge-delta.jsonl"):
                if sha256_file(root / name) != self.manifest["outputHashes"][name]:
                    raise ValueError("NAVIGATION_DRIFT:" + name)
        elif "derivative" in self.manifest:
            from src.assembly.neo4j_properties import MANIFEST, PACKAGE
            from src.assembly.source_policy import POLICY

            if (
                self.manifest["derivative"] != POLICY
                or self.manifest["inputHashes"].get(str(PACKAGE / "manifest.json")) != MANIFEST
                or sha256_file(root / "edge-delta.jsonl") != self.manifest["outputHashes"]["edge-delta.jsonl"]
            ):
                raise ValueError("SOURCE_LINK_DRIFT")
        elif self.manifest["outputHashes"]["snapshot.json"] != self.manifest["inheritedGraphSha256"]:
            raise ValueError("GRAPH_DRIFT")
        summary = json.loads((root / "summary.json").read_bytes())
        if summary["complete"] is not True or summary["unresolved"] != 0:
            raise ValueError("UNRESOLVED_SUPPORT")
        self.db = sqlite3.connect((root / INDEX).resolve().as_uri() + "?mode=ro", uri=True)

    def __enter__(self) -> Assembly:
        """Share the read-only index across lookups."""
        return self

    def __exit__(self, *args) -> None:
        """Release the index."""
        self.db.close()

    def graph(self) -> dict:
        """Return the inherited Step 14 snapshot with all fields intact."""
        return load_snapshot(self.root / "snapshot.json")

    def _records(self, kind: str, identifier: str) -> list[dict]:
        """Read direct support without expanding any members."""
        rows = self.db.execute(
            "SELECT payload FROM support WHERE kind=? AND id=? ORDER BY rowid", (kind, identifier)
        )
        result = [json.loads(zlib.decompress(payload)) for (payload,) in rows]
        if not result:
            raise KeyError((kind, identifier))
        return result

    def lookup(self, kind: str, identifier: str) -> list[dict]:
        """Get independent supports for 'nodes' or 'edges'. Expand canonical members only."""
        result = self._records(kind, identifier)
        for entry in result:
            if entry["route"] == "membership":
                (decision,) = (
                    r for r in self._records("nodes", entry["canonical"]) if r["route"] == "canonical"
                )
                entry.update({k: decision[k] for k in ("record", "frame", "decisions")})
            if entry["route"] == "canonical":
                entry["members"] = {oid: self.lookup("nodes", oid) for oid in entry["record"]["members"]}
        return result
