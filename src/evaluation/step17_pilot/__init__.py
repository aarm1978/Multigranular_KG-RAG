"""Sealed population and parent-diverse occurrence sample for the Step 17 pilot."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from src.evaluation.step17_smoke import require, save
from src.evaluation.step17_smoke.__main__ import BASE, SETTINGS

PILOT = BASE / "pilot/v1"
FAMILIES = ("ciroh_hub", "github", "hydroshare", "publications")
SEED = 20261216


def read(path: Path):
    """Decode local evidence."""
    return json.loads(path.read_bytes())


def digest(path: Path) -> str:
    """Hash without loading large tables into memory."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def draw(rows: list, seed: int = SEED) -> list:
    """Rank parents and their occurrences independently, taking one per parent per round."""

    def rank(key):
        """Use version-independent SHA-256 ranks."""
        return hashlib.sha256(json.dumps([seed, key], separators=(",", ":")).encode()).digest()

    chosen = []
    for family in FAMILIES:
        groups = defaultdict(list)
        for row in rows:
            if row["family"] == family:
                groups[row["parent"]].append(row)
        order = []
        for parent, items in groups.items():
            for i, row in enumerate(sorted(items, key=lambda x: rank(x["occurrence"]))):
                order.append((i, rank(parent), row["occurrence"], row))
        require(len(order) >= 10, "short_stratum")
        chosen.extend(item[-1] for item in sorted(order)[:10])
    return chosen


def context(folder: Path):
    """Create isolated native Parquet storage with no provider connections."""
    from graphrag.callbacks.noop_workflow_callbacks import NoopWorkflowCallbacks
    from graphrag_storage.file_storage import FileStorage
    from graphrag_storage.tables.parquet_table_provider import ParquetTableProvider

    storage = FileStorage(str(folder))
    return SimpleNamespace(
        output_storage=storage,
        output_table_provider=ParquetTableProvider(storage),
        callbacks=NoopWorkflowCallbacks(),
        stats=SimpleNamespace(),
    )


async def prepare(cfg, source: Path, folder: Path, expected: int = 1065) -> dict:
    """Run the three native input workflows, reconcile occurrence order and seal all rows."""
    from graphrag.index.workflows.factory import PipelineFactory
    from graphrag.index.utils.hashing import gen_sha512_hash
    from graphrag_storage.file_storage import FileStorage
    from graphrag.index.workflows.create_base_text_units import get_tokenizer

    folder.mkdir(parents=True, exist_ok=False)
    summary = read(source / "summary.json")
    require(summary["status"] == "ready" and summary["documents"] == expected, "input_summary")
    for name in ("documents.jsonl", "manifest.jsonl"):
        require(digest(source / name) == summary["output_sha256"][name], "input_pin")
    c = cfg.chunking
    require(
        (c.type, c.size, c.overlap, c.encoding_model, c.prepend_metadata)
        == ("tokens", 1200, 100, "o200k_base", None),
        "chunk_config",
    )
    require(
        cfg.workflows
        == [
            "load_input_documents",
            "create_base_text_units",
            "create_final_documents",
            "extract_graph",
            "finalize_graph",
        ],
        "workflow_drift",
    )
    ctx = context(folder)
    ctx.input_storage = FileStorage(str(source))
    for name in cfg.workflows[:3]:
        await PipelineFactory.workflows[name](cfg, ctx)
    docs = await ctx.output_table_provider.read_dataframe("documents")
    units = await ctx.output_table_provider.read_dataframe("text_units")
    require(len(docs) == expected and docs.id.is_unique, "document_count")
    tok = get_tokenizer(encoding_model=c.encoding_model)
    rows = []
    parents = {}
    native = iter(units.itertuples(index=False))
    with (source / "documents.jsonl").open("rb") as data, (source / "manifest.jsonl").open(
        "rb"
    ) as mapping:
        for line, ref, doc in zip(data, mapping, docs.itertuples(index=False), strict=True):
            original, entry = json.loads(line), json.loads(ref)
            require(
                original == dict(id=doc.id, title=doc.title, text=doc.text)
                and entry["id"] == doc.id
                and entry["family"] in FAMILIES,
                "document_drift",
            )
            parent = entry["parent_id"]
            if parent is None:
                require(entry["kind"] == "primary", "primary_binding")
                parents[doc.id] = entry["family"]
            else:
                require(parents.get(parent) == entry["family"], "parent_binding")
            tokens = tok.encode(doc.text)
            ids = []
            for i, start in enumerate(range(0, len(tokens), 1100)):
                u = next(native)
                require(
                    u.document_id == doc.id
                    and u.text == tok.decode(tokens[start : start + 1200])
                    and u.id == gen_sha512_hash({"text": u.text}, ["text"])
                    and u.n_tokens == len(tok.encode(u.text)),
                    "unit_drift",
                )
                ids.append(u.id)
                rows.append(
                    dict(
                        occurrence=f"{doc.id}:{i}",
                        position=len(rows),
                        document=doc.id,
                        parent=entry["parent_id"] or doc.id,
                        family=entry["family"],
                        unit_id=u.id,
                        tokens=u.n_tokens,
                    )
                )
                if start + 1200 >= len(tokens):
                    break
            require(ids and ids == list(doc.text_unit_ids), "document_links")
    require(len(rows) == len(units) and len(parents) == summary["artifacts"], "unaccounted_units")
    selected = draw(rows)
    save(folder / "occurrences.json", rows)
    save(folder / "selection.json", selected)

    def counts(items):
        """Report occurrences independently of repeated content identifiers."""
        return dict(
            occurrences=len(items),
            unique_ids=len({x["unit_id"] for x in items}),
            parents=len({x["parent"] for x in items}),
            tokens=sum(x["tokens"] for x in items),
        )

    files = ["documents.parquet", "text_units.parquet", "selection.json", "occurrences.json"]
    report = dict(
        seed=SEED,
        inputs=summary["output_sha256"],
        settings=digest(SETTINGS),
        documents=expected,
        population=counts(rows),
        sample=counts(selected),
        families={
            f: {
                key: counts([x for x in items if x["family"] == f])
                for key, items in [("population", rows), ("sample", selected)]
            }
            for f in FAMILIES
        },
        hashes={name: digest(folder / name) for name in files},
    )
    save(folder / "population.json", report)
    return report


def load_sample(folder: Path, *, sealed: bool = False) -> list:
    """Recheck sealed selection and read only the selected native rows."""
    import pyarrow.parquet as pq

    report = read(folder / "population.json")
    require(report["settings"] == digest(SETTINGS) and report["seed"] == SEED, "configuration_drift")
    for name in ("documents.parquet", "text_units.parquet", "selection.json", "occurrences.json"):
        require(digest(folder / name) == report["hashes"][name], "population_drift")
    sample = read(folder / "selection.json")
    rows = read(folder / "occurrences.json")
    if sealed:
        require(
            len(sample) == 40
            and all(sum(row["family"] == family for row in sample) == 10 for family in FAMILIES)
            and all(row == rows[row["position"]] for row in sample),
            "selection_drift",
        )
    else:
        require(sample == draw(rows), "selection_drift")
    selected = {x["position"]: x for x in sample}
    require(len(selected) == 40, "duplicate_occurrence")
    offset = 0
    for batch in pq.ParquetFile(folder / "text_units.parquet").iter_batches(batch_size=512):
        for pos, row in selected.items():
            if offset <= pos < offset + len(batch):
                item = batch.slice(pos - offset, 1).to_pylist()[0]
                require(
                    (item["document_id"], item["id"]) == (row["document"], row["unit_id"]), "binding"
                )
                row["text"] = item["text"]
        offset += len(batch)
    require(all("text" in x for x in sample), "missing_occurrence")
    return sample
