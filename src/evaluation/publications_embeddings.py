"""R4.1 offline occurrence reconstruction and researcher-only incremental embedding transport."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import fcntl
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from src.evaluation import publications_alignment_compatibility as history
from src.evaluation import publications_order55 as r3
from src.evaluation import step14_two_view_retrieval as views
from src.evaluation.build_step13_pre_alignment import read, require
from src.extraction.llm.publications.publications_recovery import personal_key
from src.extraction.llm.publications.recovery_plan import ROOT

old = r3.base
prep = r3.prep
DEST = views.ROOT.parent / "alignment-extension/v1"
PRIOR = views.ROOT / "v2"
CACHE = views.ROOT / "retrieval-v2"
VERSION = "publications-alignment-preparation/1.0.0"
ORDER55 = "37718e0ef04a8ca6977eb5a8b50f18749fe8049323c77d742140e616112f7112"
PREPARED = "e9888c23c3345bfd72a0a1e799d2552e6a1e4e903fe78f50902b8091b3c3c3da"
RECEIPTS = "7f3b76aedff8bfaeed9e6f8f8dd64d6af3f8e9c6569ebde66a61334aba85a24c"


def authorities(inputs):
    """Use frozen 0.1.7 bytes for retrieval and independently pin the R3 crosswalk."""
    pin = inputs.pin
    for module in (__file__, history.__file__):
        pin(Path(module).resolve().relative_to(ROOT))
    for directory, h in ((r3.DEST, ORDER55), (PRIOR, PREPARED)):
        m = read(pin(directory / "manifest.json", h))
        for name, digest in m["outputHashes"].items():
            pin(directory / name, digest)
    require(
        (m["version"], m["model"], m["dimensions"], m["previewOnly"])
        == (views.VERSION, views.MODEL, views.DIMENSIONS, False),
        "MODEL_DRIFT",
    )
    for name, h in m["inputHashes"].items():
        if name.startswith("src/ontology/"):
            require(
                old.digest(subprocess.check_output(["git", "show", old.ONTOLOGY + ":" + name])) == h,
                "RETRIEVAL_ONTOLOGY",
            )
        else:
            pin(Path(name), h)
    return m


def offline(**kwargs):
    """Never dispatch during verification."""
    raise AssertionError("OFFLINE_ONLY")


def receipt(folder: Path, batch: list, stamp: str):
    """Only enter the completion path of the native durable transport."""
    require((folder / "intent.json").is_file(), "MISSING_INTENT")
    result = views.execute_batch(folder, batch, stamp, offline)
    response = read(folder / "response.json")
    require(
        result["usage"] == response["usage"]
        and result.get("providerRequestID")
        and response["usage"]["prompt_tokens"] > 0,
        "RECEIPT_USAGE",
    )
    return result, response


def historical_vectors(pin, items: list, out: Path):
    """Check indexed authentic response vectors against the frozen float32 normalized cache."""
    import numpy as np

    saved = read(pin(CACHE / "summary.json", RECEIPTS))
    require(saved["preparationSha256"] == PREPARED, "RECEIPT_PARENT")
    matrix = np.load(
        pin(CACHE / "normalized.npy", saved["outputHashes"]["normalized.npy"]),
        mmap_mode="r",
        allow_pickle=False,
    )
    require(matrix.shape == (len(items), views.DIMENSIONS) and matrix.dtype == np.float32, "MATRIX_SHAPE")
    usage = offset = 0
    requests = set()
    with (out / "historical-vector-index.jsonl").open("xb") as stream:
        for i, (batch, proof) in enumerate(zip(views.batches(items), saved["receipts"], strict=True)):
            folder = PRIOR / "embeddings" / f"batch-{i:06d}"
            require(proof["batch"] == i, "BATCH_ORDER")
            for name in ("response", "outcome"):
                pin(folder / (name + ".json"), proof[name + "Sha256"])
            pin(folder / "intent.json")
            result, response = receipt(folder, batch, PREPARED)
            require(result["providerRequestID"] not in requests, "DUPLICATE_RECEIPT")
            requests.add(result["providerRequestID"])
            usage += result["usage"]["prompt_tokens"]
            data = np.asarray(
                [x["embedding"] for x in sorted(response["data"], key=lambda r: r["index"])], dtype=np.float64
            )
            data /= np.linalg.norm(data, axis=1, keepdims=True)
            require(
                np.array_equal(data.astype(np.float32), matrix[offset : offset + len(batch)]), "VECTOR_DRIFT"
            )
            for j, item in enumerate(batch):
                stream.write(
                    old.canonical(
                        dict(
                            textSha256=item["textSha256"],
                            batch=i,
                            responseIndex=j,
                            matrixRow=offset + j,
                            responseSha256=proof["responseSha256"],
                        )
                    )
                    + b"\n"
                )
            offset += len(batch)
    return dict(inputs=offset, batches=len(requests), tokens=usage)


def add_text(pool: dict, h: str, text: str):
    """Preserve exact UTF-8 inputs and reject hash/content conflicts."""
    require(views.digest(text) == h and pool.setdefault(h, text) == text, "TEXT_HASH_DRIFT")


def reproduce(records: dict, spec: dict):
    """Prove historical occurrence, eligibility, view and input equality before computing a delta."""
    historical = {}
    pool = {}
    archived = r3.rows(PRIOR / "occurrences.jsonl")
    for line, (original, saved) in enumerate(
        zip(r3.rows(prep.OUTPUT / "occurrences.jsonl"), archived, strict=True), 1
    ):
        oid = original["occurrenceID"]
        require(oid not in historical and records[oid] == original, "HISTORICAL_OCCURRENCE_DRIFT")
        item = views.project(records[oid], line, spec)
        texts = item.pop("texts")
        require(saved == item, "HISTORICAL_PROJECTION_DRIFT")
        historical[oid] = item["eligible"]
        if item["eligible"]:
            for view, text in texts.items():
                add_text(pool, item["textHashes"][view], text)
    inputs = list(r3.rows(PRIOR / "inputs.jsonl"))
    require(inputs == [dict(textSha256=h, text=t) for h, t in sorted(pool.items())], "HISTORICAL_INPUT_DRIFT")
    return historical, inputs


def project(out, inputs, records, mapping, historical, cache):
    """Preserve discovery at original occurrence granularity and map separately to Order 55."""
    prior = {i["textSha256"]: i["text"] for i in cache}
    pool = dict(prior)
    stats = defaultdict(Counter)
    families = defaultdict(Counter)
    strata = defaultdict(Counter)
    eligible = defaultdict(set)
    representatives = defaultdict(set)
    additional = defaultdict(list)
    holds = Counter()
    with (out / "occurrences.jsonl").open("xb") as raw, (out / "projections.jsonl").open("xb") as projected:
        for line, (oid, r) in enumerate(records.items(), 1):
            raw.write(old.canonical(r) + b"\n")
            item = views.project(r, line, inputs.preparation)
            item["originalReference"]["file"] = str(DEST / "occurrences.jsonl")
            texts = item.pop("texts")
            rep, origin = mapping[oid]
            require((oid in historical) == (origin == "historical") and rep in records, "OCCURRENCE_MAPPING")
            cls = r["ontologyClass"]
            lane = (
                "comparison"
                if cls in old.CLASSES
                else "identifier"
                if cls in prep.IDENTITY_CLASSES
                else "geographic"
            )
            require(
                (lane == "comparison") == (r["lane"] == "semantic_comparison")
                and (lane == "comparison" or not item["eligible"]),
                "LANE_DRIFT",
            )
            key = lane + "/" + origin
            families[key][cls] += 1
            representatives[key].add(rep)
            if lane == "comparison":
                for counter in [stats[origin], strata[origin + "/" + cls]]:
                    counter["eligible" if item["eligible"] else "held"] += 1
                if not item["eligible"]:
                    holds.update(origin + "/" + h for h in item["holds"])
            else:
                stats[key]["withDeclarations"] += bool(r["identifierDeclarations"])
                stats[key]["declaredLinks"] += bool(r["declaredExistingNodeIDs"])
                stats[key]["withFlags"] += bool(r["preparationFlags"])
            if item["eligible"]:
                eligible[key].add(rep)
                for view, text in texts.items():
                    h = item["textHashes"][view]
                    add_text(pool, h, text)
                    if oid not in historical:
                        additional[view].append(h)
            item.update(representative=rep, origin=origin, lane=lane)
            projected.write(old.canonical(item) + b"\n")
    require(
        len(representatives["comparison/historical"]) == 12101
        and sum(sum(c.values()) for k, c in families.items() if k.startswith("comparison/")) == 14371,
        "COMPARISON_DRIFT",
    )
    missing = [dict(textSha256=k, text=pool[k]) for k in sorted(pool.keys() - prior.keys())]
    r3.emit(out / "inputs.jsonl", missing)
    view_stats = {}
    for v in views.VIEWS:
        unique = set(additional[v])
        view_stats[v] = dict(
            additionalOccurrences=len(additional[v]),
            unique=len(unique),
            historicalReuse=len(unique & prior.keys()),
            reusedOccurrences=sum(k in prior for k in additional[v]),
            missing=len(unique - prior.keys()),
        )
    return missing, dict(
        byOrigin=stats,
        byClass=strata,
        inventory=families,
        holds=holds,
        views=view_stats,
        representatives={k: len(v) for k, v in representatives.items()},
        eligibleRepresentatives={k: len(v) for k, v in eligible.items()},
        totalUnique=len(pool),
    )


def representatives(records, mapping):
    """Check exact original members and retained node records, including ungrouped occurrences."""
    old_reps = {}
    for row in r3.rows(r3.HIST / "graph/node-mapping.jsonl"):
        if row["ontologyClass"] in old.CLASSES:
            oid = row["original"]
            require(mapping[oid] == (row["representative"], "historical"), "ORIGINAL_MAPPING_DRIFT")
            if row["representative"] == oid:
                old_reps[oid] = records[oid]["snapshotRecordSha256"]
    require(len(old_reps) == 12101, "ORIGINAL_REPRESENTATIVE_COUNT")
    for directory in (r3.HIST, r3.DEST):
        graph = read(directory / "graph/snapshot.json")
        present = {n["id"]: prep.token(n) for n in graph["nodes"] if n["id"] in old_reps}
        require(present == old_reps, "REPRESENTATIVE_RECORD_DRIFT")
        if directory == r3.DEST:
            require(
                {n["id"] for n in graph["nodes"] if n["class"] in old.CLASSES}
                == {mapping[k][0] for k, r in records.items() if r["ontologyClass"] in old.CLASSES},
                "EXTENDED_REPRESENTATIVE_COVERAGE",
            )
        del graph


def build(out: Path):
    """Reconstruct from pinned native records without producing any nominations."""
    inputs = r3.Inputs()
    authorities(inputs)
    mapping = {
        r["original"]: (r["representative"], r["population"])
        for r in r3.rows(r3.DEST / "graph/node-mapping.jsonl")
    }
    changed = {
        r["oldRepresentative"]
        for r in r3.rows(r3.DEST / "graph/historical-representatives.jsonl")
        if r["membershipChanged"]
    }
    compat = history.verify(inputs.pin, {k: v for k, (v, _) in mapping.items()})
    print("Verified frozen memberships, samples and production bindings", flush=True)
    graph = read(r3.SOURCE / "snapshot.json")
    generated = prep.prepare(graph, inputs.native(), inputs.preparation, owners=inputs.owners)
    records = {r["occurrenceID"]: r for r in generated["records"]}
    require(
        len(records) == len(generated["records"]) and not changed.intersection(records),
        "HISTORICAL_MEMBERSHIP_DRIFT",
    )
    for r, d in zip(records.values(), r3.rows(r3.DEST / "graph/declarations.jsonl"), strict=True):
        require(
            d == dict(occurrenceID=r["occurrenceID"], declaration=r3.declaration(r)), "R3_DECLARATION_DRIFT"
        )
    del graph, generated
    representatives(records, mapping)
    historical, cache = reproduce(records, inputs.preparation)
    print("Reproduced historical projections", len(historical), flush=True)
    verified = historical_vectors(inputs.pin, cache, out)
    missing, summary = project(out, inputs, records, mapping, historical, cache)
    size = sum(len(i["text"].encode()) for i in missing)
    estimate = round(verified["tokens"] * size / sum(len(i["text"].encode()) for i in cache))
    summary.update(
        historical=verified,
        compatibility=compat,
        missing=len(missing),
        batches=len(list(views.batches(missing))),
        byteUpperBound=size,
        estimatedTokens=estimate,
        assumedUSDPerMillion=0.13,
        estimatedUSD=round(estimate * 0.13 / 1e6, 6),
    )
    views.write(out / "summary.json", summary)
    outputs = {p.name: old.file_hash(p) for p in sorted(out.iterdir())}
    views.write(
        out / "manifest.json",
        dict(
            version=VERSION,
            model=views.MODEL,
            dimensions=views.DIMENSIONS,
            originalPreparation=PREPARED,
            ontologyRevision=old.ONTOLOGY,
            inputHashes=inputs.pins,
            outputHashes=outputs,
        ),
    )
    return summary


def prepare(verify: bool):
    """Publish once or rebuild in isolation and compare all bytes."""
    require(DEST.exists() == verify, "PREPARATION_STATE")
    DEST.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=DEST.parent) as tmp:
        out = Path(tmp) / "prepared"
        out.mkdir()
        summary = build(out)
        stamp = old.file_hash(out / "manifest.json")
        views.write(out / "manifest.sha256", stamp)
        if verify:
            for path in out.iterdir():
                old.check(DEST / path.name, old.file_hash(path))
        else:
            out.rename(DEST)
        print(stamp, json.dumps(summary, sort_keys=True))


def prepared():
    """Fail closed on changed preparation, upstream authorities or input overlap."""
    stamp = read(DEST / "manifest.sha256")
    old.check(DEST / "manifest.json", stamp)
    m = read(DEST / "manifest.json")
    require(
        (m["version"], m["model"], m["dimensions"], m["originalPreparation"])
        == (VERSION, views.MODEL, views.DIMENSIONS, PREPARED),
        "CONFIG_DRIFT",
    )
    for name, h in m["inputHashes"].items():
        old.check(Path(name), h)
    for name, h in m["outputHashes"].items():
        old.check(DEST / name, h)
    prior = {r["textSha256"] for r in r3.rows(PRIOR / "inputs.jsonl")}
    items = list(r3.rows(DEST / "inputs.jsonl"))
    hashes = [i["textSha256"] for i in items]
    require(
        hashes == sorted(set(hashes) - prior)
        and all(views.digest(i["text"]) == i["textSha256"] for i in items),
        "INPUT_DRIFT",
    )
    return stamp, list(views.batches(items))


def resume(directory: Path, batches: list, stamp: str, create=None, limit=None):
    """Validate every prior receipt before dispatching any new request. Reject gaps or orphan files."""
    completed = tokens = dispatched = 0
    ids = set()
    folders = [directory / f"batch-{i:06d}" for i in range(len(batches))]
    require(set(directory.glob("batch-*")) <= set(folders), "EXTRA_BATCH")
    for folder, batch in zip(folders, batches):
        if folder.exists():
            require(not folder.is_symlink() and folders[completed] == folder, "NONCONTIGUOUS_BATCHES")
            result, _ = receipt(folder, batch, stamp)
            require(result["providerRequestID"] not in ids, "DUPLICATE_RECEIPT")
            ids.add(result["providerRequestID"])
            completed += 1
            tokens += result["usage"]["prompt_tokens"]
    if create:
        for folder, batch in zip(folders[completed:], batches[completed:]):
            if limit is not None and dispatched >= limit:
                break
            views.execute_batch(folder, batch, stamp, create)
            result, _ = receipt(folder, batch, stamp)
            require(result["providerRequestID"] not in ids, "DUPLICATE_RECEIPT")
            ids.add(result["providerRequestID"])
            tokens += result["usage"]["prompt_tokens"]
            completed += 1
            dispatched += 1
            print(f"Verified {completed}/{len(batches)} requests", flush=True)
    return dict(
        completed=completed, remaining=len(batches) - completed, dispatched=dispatched, promptTokens=tokens
    )


def run(action: str, limit=None):
    """The explicit embed command alone may open the personal provider client."""
    stamp, batches = prepared()
    directory = DEST / "embeddings"
    require(not directory.is_symlink(), "EMBEDDING_DIRECTORY_LINK")
    if action == "embed":
        from openai import OpenAI

        key = personal_key(ROOT / ".env")
        directory.mkdir(exist_ok=True)
        with (directory / "execution.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with OpenAI(
                api_key=key, base_url="https://api.openai.com/v1", timeout=600, max_retries=0
            ) as client:
                status = resume(directory, batches, stamp, client.embeddings.create, limit)
    else:
        status = resume(directory, batches, stamp)
    print(json.dumps(status))
    if action == "verify-embeddings":
        require(status["remaining"] == 0, "INCOMPLETE_EMBEDDINGS")


def main():
    """Require explicit opt-in for the only network-capable mode."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "verify", "status", "embed", "verify-embeddings"))
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--max-new-batches", type=int)
    args = parser.parse_args()
    if args.execute != (args.action == "embed") or (
        args.max_new_batches is not None and (not args.execute or args.max_new_batches < 1)
    ):
        parser.error("Only embed requires --execute and accepts a positive --max-new-batches")
    if args.action in ("prepare", "verify"):
        prepare(args.action == "verify")
    else:
        run(args.action, args.max_new_batches)


if __name__ == "__main__":
    main()
