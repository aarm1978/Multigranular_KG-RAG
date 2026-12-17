"""Read-only workload counts for the frozen Step 17 interchange."""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import file_digest, sha1, sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

BASE = Path("var/study2_step17/inputs/v1")
SIZE, OVERLAP = 1200, 100
FAMILIES = ("ciroh_hub", "github", "hydroshare", "publications")


def cached(url: str, expected_hash: str | None = None) -> bytes:
    """Read tiktoken's existing cache without invoking download or cache repair."""
    directory = os.getenv("TIKTOKEN_CACHE_DIR", os.getenv(
        "DATA_GYM_CACHE_DIR", str(Path(tempfile.gettempdir()) / "data-gym-cache")))
    if not directory or not expected_hash:
        raise ValueError("cache")
    raw = (Path(directory) / sha1(url.encode()).hexdigest()).read_bytes()
    if sha256(raw).hexdigest() != expected_hash:
        raise ValueError("cache")
    return raw


def tokenizer():
    """Require the exact encoding and forbid fallback network reads."""
    import tiktoken
    import tiktoken.load

    with patch.object(tiktoken.load, "read_file_cached", cached), patch.object(
        tiktoken.load, "read_file", side_effect=RuntimeError("offline")
    ):
        return tiktoken.get_encoding("o200k_base")


def windows(tokens: list[int]):
    """Start each document at zero and stop when a window reaches its end."""
    for start in range(0, len(tokens), SIZE - OVERLAP):
        yield tokens[start:start + SIZE]
        if start + SIZE >= len(tokens):
            break


class Stats:
    """Count occurrences before any downstream content deduplication."""

    def __init__(self):
        """Initialize explicit zero counts for empty families."""
        self.counts = dict.fromkeys(
            "documents covered_documents empty_documents invalid_documents original_tokens "
            "text_units overlap_inclusive_tokens largest_document_tokens largest_text_unit_tokens".split(), 0)
        self.hashes = defaultdict(Counter)

    def add(self, uid: str, length: int, units: list, issue: str | None):
        """Accumulate token-window lengths and decoded UTF-8 content identities."""
        c = self.counts
        c["documents"] += 1
        if issue:
            c[issue] += 1
            return
        c["covered_documents"] += 1
        c["original_tokens"] += length
        c["largest_document_tokens"] = max(c["largest_document_tokens"], length)
        for size, digest in units:
            c["text_units"] += 1
            c["overlap_inclusive_tokens"] += size
            c["largest_text_unit_tokens"] = max(c["largest_text_unit_tokens"], size)
            self.hashes[digest][uid] += 1

    def report(self) -> dict:
        """A hash may repeat both within one document and across several."""
        groups = self.hashes.values()
        return dict(self.counts, distinct_hashes=len(groups),
                    repeated_hashes=sum(g.total() > 1 for g in groups),
                    within_document_hashes=sum(max(g.values()) > 1 for g in groups),
                    across_document_hashes=sum(len(g) > 1 for g in groups),
                    extra_occurrences=self.counts["text_units"] - len(groups))


def profile(folder: Path, codec) -> dict:
    """Verify both streams first, then tokenize only the original document text."""
    summary = json.loads((folder / "summary.json").read_bytes())
    if summary["status"] != "ready":
        raise ValueError("build")
    stats = {key: Stats() for key in (*FAMILIES, "overall")}
    with (folder / "documents.jsonl").open("rb") as docs, (folder / "manifest.jsonl").open("rb") as manifest:
        for name, stream in (("documents.jsonl", docs), ("manifest.jsonl", manifest)):
            if file_digest(stream, "sha256").hexdigest() != summary["output_sha256"][name]:
                raise ValueError("digest")
            stream.seek(0)
        owners = {}
        for line in manifest:
            row = json.loads(line)
            uid, family = row["id"], row["family"]
            if not isinstance(uid, str) or not uid or uid in owners or family not in FAMILIES:
                raise ValueError("manifest")
            owners[uid] = family
        if len(owners) != summary["documents"]:
            raise ValueError("coverage")
        for line in docs:
            doc = json.loads(line)
            uid = doc["id"]
            family = owners.pop(uid)
            issue, tokens, units = None, [], []
            if set(doc) != {"id", "title", "text"} or not all(isinstance(x, str) for x in doc.values()):
                issue = "invalid_documents"
            elif not doc["text"].strip():
                issue = "empty_documents"
            else:
                tokens = codec.encode(doc["text"])
                if not tokens:
                    raise ValueError("encoding")
                units = [(len(w), sha256(codec.decode(w).encode()).digest()) for w in windows(tokens)]
            for key in (family, "overall"):
                stats[key].add(uid, len(tokens), units, issue)
    if owners or any(stats[k].counts["documents"] != summary["families"][k]["counts"]["documents"]
                     for k in FAMILIES):
        raise ValueError("coverage")
    return dict(status="ok" if stats["overall"].counts["covered_documents"] == summary["documents"]
                else "incomplete", encoding="o200k_base", chunk_size=SIZE, overlap=OVERLAP,
                documents_sha256=summary["output_sha256"]["documents.jsonl"],
                **{key: value.report() for key, value in stats.items()})


def main() -> int:
    """Print only aggregate counts or a bounded failure category."""
    try:
        codec = tokenizer()
    except (ImportError, OSError, ValueError, RuntimeError):
        print('{"status":"requires_tiktoken_and_cached_o200k_base"}')
        return 1
    try:
        result = profile(BASE, codec)
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        print('{"status":"invalid_input_or_integrity_failure"}')
        return 1
    result["tiktoken"] = version("tiktoken")
    print(json.dumps(result, indent=2, sort_keys=True))
    return int(result["status"] != "ok")


if __name__ == "__main__":
    raise SystemExit(main())
