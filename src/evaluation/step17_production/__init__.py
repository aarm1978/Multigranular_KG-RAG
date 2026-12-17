"""Study 2 production through finalize_graph. Never prepare or change the population."""
from collections import defaultdict
from importlib.metadata import version
from pathlib import Path
import json
import platform

from src.evaluation.step17_pilot import PILOT, digest, read
from src.evaluation.step17_pilot.capacity import verify_v1
from src.evaluation.step17_pilot.hybrid import verify_v2, encoded
from src.evaluation.step17_pilot.journal import Journal
from src.evaluation.step17_smoke import PARAMETERS, require, validate
from src.evaluation.step17_smoke.__main__ import BASE, SETTINGS, ROOT

PRODUCTION = BASE / "production/v1"
POP = PILOT / "population"
COUNTS = (5977, 5965, 1065, 563)


def pilot():
    """Verify the two sealed ledgers without opening corpus tables or importing pooled results."""
    owners = {str(r["position"]): r["family"] for r in read(POP / "selection.json")}
    v1 = verify_v1(PILOT)
    pin = digest(POP / "population.json")
    archive, pins = verify_v2(PILOT.with_name("v2"), v1, pin, owners)
    root = PILOT.with_name("v3")
    ledger = root / "ledger"
    binding = read(ledger / "binding.json")
    require(
        binding["population"] == pin
        and binding["predecessor"] == v1
        and binding["v2"] == pins
        and read(POP / "population.json")["settings"] == digest(SETTINGS),
        "pilot_binding",
    )
    require(all(version(k) == v for k, v in binding["versions"].items()), "pilot_versions")
    end = read(root / "completed.json")
    result = root / "attempts" / end["attempt"] / "result.json"
    require(digest(result) == end["result"], "pilot_result")
    report = read(result)
    j = Journal(ledger, None, owners, hybrid=True, source=archive)
    usage = j.accounting()
    require(
        report["status"] == "ok"
        and report["completed_units"] == len(owners) == 40
        and report["v2_replayed"] == 3
        and not report["failures"]
        and all(p is not None for p in j.pending.values()),
        "pilot_incomplete",
    )
    for label, counts in usage.items():
        for k, v in counts.items():
            require(round(v, 3) == round(report["usage"][label][k], 3), "pilot_usage")
    require(
        usage["overall"]["dispatched"] == 175 and usage["overall"]["successful"] == 171,
        "pilot_inventory",
    )
    imports = {}
    for key in sorted(owners):
        for stage in ("initial", "gleaning"):
            prefix = j.pending[ledger / key / stage]
            receipt = read(prefix.with_suffix(".receipt.json"))
            request = prefix.with_suffix(".request.json").read_bytes()
            response = prefix.with_suffix(".response.bin").read_bytes()
            tier = receipt.get("requested_tier", "flex")
            body = json.loads(request)
            require(body["service_tier"] == tier, "pilot_tier")
            body["service_tier"] = "flex"
            native = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
            require(encoded(native, tier) == request, "pilot_payload")
            messages = body.pop("messages")
            require(body == PARAMETERS, "pilot_parameters")
            if stage == "initial":
                require(len(messages) == 1 and messages[0]["role"] == "user", "pilot_initial")
                first = messages[0]
            else:
                require(
                    len(messages) == 3
                    and messages[0] == first
                    and messages[1] == dict(role="assistant", content=answer)
                    and messages[2]["role"] == "user",
                    "pilot_history",
                )
            answer = validate(json.loads(response), {}, tier=tier)
            imports[key + "/" + stage] = (
                dict(
                    source=str(prefix.relative_to(PILOT.parent)),
                    receipt=receipt,
                    dispatch=read(prefix.with_suffix(".dispatch.json")),
                ),
                request,
                response,
            )
    require(len(imports) == 80, "pilot_count")
    history = dict(
        v1=read(next((PILOT / "attempts").glob("*/result.json")))["usage"],
        v2=archive.accounting(),
        v3=usage,
    )
    for groups in history.values():
        for counters in groups.values():
            for field in ("elapsed_ms", "capacity_elapsed_ms"):
                if field in counters:
                    counters[field] = round(counters[field], 3)
    return imports, dict(
        population=pin,
        versions=binding["versions"],
        historical=history,
        completed=digest(root / "completed.json"),
        binding=digest(ledger / "binding.json"),
        settings=digest(SETTINGS),
        receipts={k: v[0] for k, v in imports.items()},
    )


def population(folder: Path, counts=COUNTS):
    """Check the frozen tables in position order, including duplicate native IDs."""
    import pyarrow.parquet as pq

    report = read(folder / "population.json")
    for name in ("occurrences.json", "selection.json", "documents.parquet", "text_units.parquet"):
        require(digest(folder / name) == report["hashes"][name], "population_drift")
    rows = read(folder / "occurrences.json")
    selection = read(folder / "selection.json")
    require(all(x == rows[x["position"]] for x in selection), "selection_drift")
    require(
        (
            len(rows),
            len({r["unit_id"] for r in rows}),
            len({r["document"] for r in rows}),
            len({r["parent"] for r in rows}),
        )
        == counts
        and len({r["occurrence"] for r in rows}) == len(rows),
        "coverage",
    )
    links = defaultdict(list)
    units = pq.ParquetFile(folder / "text_units.parquet")
    records = (u for batch in units.iter_batches(512) for u in batch.to_pylist())
    for i, (r, u) in enumerate(zip(rows, records, strict=True)):
        require(
            i == r["position"] and (r["document"], r["unit_id"]) == (u["document_id"], u["id"]),
            "unit_binding",
        )
        links[r["document"]].append(r["unit_id"])
        r["text"] = u["text"]
    for doc in pq.read_table(folder / "documents.parquet", columns=["id", "text_unit_ids"]).to_pylist():
        require(links.pop(doc["id"]) == doc["text_unit_ids"], "document_binding")
    require(not links, "missing_documents")
    return rows


def runtime(cfg):
    """Bind resolved prompts, settings and software without serializing credentials."""
    from graphrag.prompts.index.extract_graph import CONTINUE_PROMPT

    e, s = cfg.extract_graph, cfg.summarize_descriptions
    return dict(
        extraction=e.resolved_prompts().extraction_prompt,
        gleaning=CONTINUE_PROMPT,
        summary=s.resolved_prompts().summarize_prompt,
        entity_types=e.entity_types,
        gleanings=e.max_gleanings,
        max_length=s.max_length,
        max_input=s.max_input_tokens,
        configuration=SETTINGS.read_text(),
        python=platform.python_version(),
        versions={
            k: version(k)
            for k in (
                "pandas",
                "pyarrow",
                "graphrag-storage",
                "numpy",
                "graphrag",
                "graphrag-llm",
                "openai",
                "httpx",
                "litellm",
                "tiktoken",
            )
        },
        implementation={
            str(p.relative_to(ROOT)): digest(p)
            for p in sorted(Path(__file__).parent.parent.glob("step17_*/*.py"))
            if p.parent.name in ("step17_production", "step17_pilot", "step17_smoke")
        },
    )


def match_imports(imports, rows, settings):
    """Check every pilot prompt against the bound occurrence before any live work."""
    for key, (_, payload, _) in imports.items():
        position, stage = key.split("/")
        messages = json.loads(payload)["messages"]
        expected = settings["extraction"].format(
            input_text=rows[int(position)]["text"].strip(),
            entity_types=",".join(settings["entity_types"]),
        )
        require(messages[0] == dict(role="user", content=expected), "pilot_occurrence")
        if stage == "gleaning":
            require(messages[2] == dict(role="user", content=settings["gleaning"]), "pilot_gleaning")
