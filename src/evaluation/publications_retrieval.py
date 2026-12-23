"""Offline R4.2 combined receipt cache and full directed discovery."""
import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from src.evaluation import publications_embeddings as emb
from src.evaluation.build_step13_pre_alignment import read, require

views, old, rows, emit = emb.views, emb.old, emb.r3.rows, emb.r3.emit
DEST = views.ROOT.parent / "retrieval-extension/v1"
STAMP = "4c87c3d3d3db56003a2060163d9b973cccfd9ad11b4eefdce22ba6eed41de7a4"


def publish(dest: Path, build):
    """Stage on the same volume and publish once."""
    require(not dest.exists(), "FRESH_OUTPUT_REQUIRED")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        out = Path(tmp) / "data"
        out.mkdir()
        pins = {}

        def pin(path, expected=None):
            """Check and bind immutable inputs."""
            h = old.file_hash(path)
            require(expected is None or h == expected, "INPUT_DRIFT:" + str(path))
            pins[str(path)] = h
            return path

        summary = build(out, pin)
        views.write(out / "summary.json", summary)
        views.write(
            out / "manifest.json",
            dict(
                authority=str(dest),
                inputHashes=pins,
                outputHashes={p.name: old.file_hash(p) for p in sorted(out.iterdir())},
            ),
        )
        views.write(out / "manifest.sha256", old.file_hash(out / "manifest.json"))
        out.rename(dest)
        print(summary)


def verify(dest: Path, stamp=None):
    """Verify both sides of the authority."""
    path = dest / "manifest.json"
    old.check(path, read(dest / "manifest.sha256"))
    if stamp:
        old.check(path, stamp)
    manifest = read(path)
    require(manifest["authority"] == str(dest), "WRONG_AUTHORITY")
    for name, h in manifest["inputHashes"].items():
        old.check(Path(name), h)
    for name, h in manifest["outputHashes"].items():
        old.check(dest / name, h)
    print(old.file_hash(path))


def cache(out, pin):
    """Append incremental rows in receipt order after the byte-exact historical prefix."""
    stamp, batches = emb.prepared()
    pin(emb.DEST / "manifest.json", STAMP)
    prior = list(rows(emb.PRIOR / "inputs.jsonl"))
    history = emb.historical_vectors(pin, prior, out)
    old.check(
        out / "historical-vector-index.jsonl", old.file_hash(emb.DEST / "historical-vector-index.jsonl")
    )
    items = prior + [x for batch in batches for x in batch]
    index = {r["textSha256"]: j for j, r in enumerate(items)}
    require(
        len(index) == len(items) == 18899 and all(views.digest(x["text"]) == x["textSha256"] for x in items),
        "CACHE_KEYS",
    )
    emit(out / "inputs.jsonl", items)
    matrix = np.lib.format.open_memmap(
        out / "normalized.npy", mode="w+", dtype="float32", shape=(len(items), views.DIMENSIONS)
    )
    offset = len(prior)
    matrix[:offset] = np.load(emb.CACHE / "normalized.npy", mmap_mode="r")
    ids = {
        read(emb.PRIOR / "embeddings" / f"batch-{j:06d}" / "outcome.json")["providerRequestID"]
        for j in range(history["batches"])
    }
    folder = emb.DEST / "embeddings"
    incremental = emb.resume(folder, batches, stamp)
    require(
        (incremental["completed"], incremental["remaining"], incremental["promptTokens"]) == (16, 0, 56988),
        "INCREMENTAL_RECEIPTS",
    )
    extra = []
    for j, batch in enumerate(batches):
        path = folder / f"batch-{j:06d}"
        for name in ("intent", "outcome", "response"):
            pin(path / (name + ".json"))
        result, response = emb.receipt(path, batch, stamp)
        require(result["providerRequestID"] not in ids, "DUPLICATE_RECEIPT")
        ids.add(result["providerRequestID"])
        values = np.asarray(
            [r["embedding"] for r in sorted(response["data"], key=lambda r: r["index"])], dtype=np.float64
        )
        values /= np.linalg.norm(values, axis=1, keepdims=True)
        matrix[offset : offset + len(batch)] = values
        extra.extend(
            dict(
                textSha256=x["textSha256"],
                matrixRow=offset + i,
                batch=j,
                responseIndex=i,
                responseSha256=result["responseSha256"],
            )
            for i, x in enumerate(batch)
        )
        offset += len(batch)
    matrix.flush()
    require(offset == len(items) and np.allclose(np.linalg.norm(matrix, axis=1), 1), "NORMALIZATION")
    emit(out / "incremental-vector-index.jsonl", extra)
    return (
        matrix,
        index,
        dict(
            historical=history,
            incremental=incremental,
            inputs=len(items),
            model=views.MODEL,
            dimensions=views.DIMENSIONS,
        ),
    )


def build(out, pin):
    """Apply the frozen neighbor implementation over all eligible occurrences."""
    pin(Path(__file__).resolve().relative_to(emb.ROOT))
    pin(Path(views.__file__).resolve().relative_to(emb.ROOT))
    matrix, index, summary = cache(out, pin)
    config = read(emb.CACHE / "summary.json")
    settings = [config[k] for k in ("topKPerViewPerScope", "queryBlock", "targetBlock")]
    require(settings == [10, 32, 512] and np.__version__ == config["numpyVersion"], "SEARCH_CONFIG")
    records = [r for r in rows(pin(emb.DEST / "projections.jsonl")) if r["eligible"]]
    require(
        len({r["occurrenceID"] for r in records}) == len(records) == 14348
        and {h for r in records for h in r["textHashes"].values()} == set(index),
        "ELIGIBILITY",
    )
    counts = {s: Counter() for s in views.SCOPES}
    with (out / "candidates.jsonl").open("xb") as stream:
        for result in views.neighbors(records, matrix, index, *settings):
            stat = counts[result["scope"]]
            stat.update(
                queries=1,
                directedEligiblePairs=result["poolSize"],
                directedNominations=len(result["candidates"]),
            )
            for row in result["candidates"]:
                stream.write(views.identity.encoded(row) + b"\n")
    require(all(c["queries"] == len(records) for c in counts.values()), "QUERY_COVERAGE")
    return dict(summary, settings=settings, numpyVersion=np.__version__, scopes=counts)


def cli(dest, builder):
    """Separate offline construction and integrity checks."""
    parser = argparse.ArgumentParser(description=builder.__doc__)
    parser.add_argument("action", choices=["build", "verify"])
    if parser.parse_args().action == "build":
        publish(dest, builder)
    verify(dest)


if __name__ == "__main__":
    cli(DEST, build)
