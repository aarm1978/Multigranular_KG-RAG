"""Researcher-only three-request compatibility check. No indexing or resume."""
from __future__ import annotations

import argparse
import asyncio
from contextlib import chdir
import hashlib
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path

import httpx
from . import Guard, PARAMETERS, STAGES, Stop, require, save

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "var/study2_step17"
SETTINGS = ROOT / "configs/study2_step17/settings.yaml"


def config():
    """Use native configuration and isolate smoke-specific paths from the frozen inputs."""
    from graphrag.config.load_config import load_config

    with chdir(SETTINGS.parent):
        cfg = load_config(SETTINGS)
    e, s = cfg.extract_graph, cfg.summarize_descriptions
    require(
        version("graphrag") == "3.3.0"
        and e.prompt is None
        and s.prompt is None
        and e.max_gleanings == 1
        and e.completion_model_id == s.completion_model_id,
        "config_drift",
    )
    m = cfg.get_completion_model_config(e.completion_model_id)
    require(
        m.model_provider == "openai"
        and m.model == PARAMETERS["model"]
        and m.api_base == "https://api.openai.com/v1"
        and m.retry is None
        and m.call_args
        == dict(
            reasoning_effort="medium",
            service_tier="flex",
            drop_params=False,
            allowed_openai_params=["reasoning_effort"],
            timeout=900,
            num_retries=0,
            max_retries=0,
        ),
        "config_drift",
    )
    return cfg


def select_unit(folder: Path, cfg, run: Path) -> tuple[str, str]:
    """Verify streams and take the first interior full publication window in frozen order."""
    from graphrag.index.workflows.create_base_text_units import (
        chunk_document,
        create_chunker,
        get_tokenizer,
    )
    from graphrag.index.utils.hashing import gen_sha512_hash

    summary = json.loads((folder / "summary.json").read_bytes())
    require(summary["status"] == "ready", "build")
    c = cfg.chunking
    require(
        (c.type, c.size, c.overlap, c.encoding_model, c.prepend_metadata)
        == ("tokens", 1200, 100, "o200k_base", None),
        "chunking",
    )
    tok = get_tokenizer(encoding_model=c.encoding_model)
    chunker = create_chunker(c, tok.encode, tok.decode)
    with (folder / "documents.jsonl").open("rb") as docs, (folder / "manifest.jsonl").open(
        "rb"
    ) as manifest:
        for stream in (docs, manifest):
            require(
                hashlib.file_digest(stream, "sha256").hexdigest()
                == summary["output_sha256"][Path(stream.name).name],
                "pin",
            )
            stream.seek(0)
        for line, mapping in zip(docs, manifest, strict=True):
            row = json.loads(mapping)
            if row["family"] != "publications" or row["kind"] != "primary":
                continue
            doc = json.loads(line)
            require(
                row["id"] == doc["id"]
                and row["text_sha256"] == hashlib.sha256(doc["text"].encode()).hexdigest(),
                "binding",
            )
            if len(tok.encode(doc["text"])) < 2300:
                continue
            unit = chunk_document(doc, chunker, None)[1]
            uid = gen_sha512_hash({"text": unit}, ["text"])
            save(
                run / "selection.json",
                dict(
                    document_id=doc["id"],
                    unit_id=uid,
                    index=1,
                    tokens=len(tok.encode(unit)),
                    input_pins=summary["output_sha256"],
                    settings_sha256=hashlib.sha256(SETTINGS.read_bytes()).hexdigest(),
                ),
            )
            return unit, uid
    raise Stop("no_unit")


async def smoke(cfg, text: str, uid: str, run: Path, transport: httpx.AsyncBaseTransport) -> dict:
    """Run native extraction with its own glean, then a two-description synthetic summary."""
    from .diagnostic import observe
    import litellm
    from litellm.caching.llm_caching_handler import LLMClientCache
    from graphrag.cache.cache_key_creator import cache_key_creator
    from graphrag_cache.json_cache import JsonCache
    from graphrag_storage.file_storage import FileStorage
    from graphrag_llm.completion import create_completion
    from graphrag.index.operations.extract_graph.graph_extractor import (
        GraphExtractor,
        COMPLETION_DELIMITER,
    )
    from graphrag.index.operations.summarize_descriptions.description_summary_extractor import (
        SummarizeExtractor,
    )

    e, s = cfg.extract_graph, cfg.summarize_descriptions
    guard = Guard(run, transport)
    errors = []
    result = {"status": "failed"}
    cache_dir = run / "cache"
    cache_dir.mkdir()
    cache = JsonCache(storage=FileStorage(str(cache_dir)))

    def model(section):
        """Keep native completion middleware with isolated cache partitions."""
        return create_completion(
            cfg.get_completion_model_config(section.completion_model_id),
            cache=cache.child(section.model_instance_name),
            cache_key_creator=cache_key_creator,
        )

    old = litellm.aclient_session, litellm.in_memory_llm_clients_cache
    async with httpx.AsyncClient(transport=guard, timeout=900, follow_redirects=False) as client:
        litellm.aclient_session, litellm.in_memory_llm_clients_cache = client, LLMClientCache()
        try:
            extractor = GraphExtractor(
                model(e),
                e.resolved_prompts().extraction_prompt,
                e.max_gleanings,
                on_error=lambda err, trace, context: errors.append(type(err).__name__),
            )
            guard.parser = extractor._process_result
            summarizer = SummarizeExtractor(
                model(s), s.max_length, s.max_input_tokens, s.resolved_prompts().summarize_prompt
            )
            entities, edges = await extractor(text, e.entity_types, uid)
            require(not errors and not guard.failure and len(guard.contents) == 2, "extraction_failed")
            native = dict(entities=entities.to_dict("records"), relationships=edges.to_dict("records"))
            save(run / "native_parse.json", native)
            diagnostic = observe(guard.parser, guard.contents, uid, native)
            save(run / "parsing_diagnostic.json", diagnostic)
            empty = entities.empty and edges.empty
            zero = all(x.strip() == COMPLETION_DELIMITER for x in guard.contents)
            # A validated nonempty separate parse can disappear at the native boundary.
            lost = diagnostic["native_concat_reproduced"] and any(
                diagnostic[k]["missing"] and diagnostic[k]["delimiter_restores_separate"]
                for k in ("entities", "relationships")
            )
            require(empty == zero or (empty and lost), "ambiguous_yield")
            result.update(
                entities=len(entities),
                relationships=len(edges),
                zero_yield=zero,
                parsing_warnings=diagnostic["warnings"],
            )
            guard.extracted = True
            summary = await summarizer(
                "BASIN OBSERVATORY",
                [
                    "Basin Observatory monitors river levels.",
                    "Basin Observatory publishes hourly gauge readings.",
                ],
            )
            require(
                len(guard.contents) == 3
                and not guard.failure
                and summary.description == guard.contents[2],
                "summary_failed",
            )
            result["status"] = "ok"
        except Exception as exc:
            result["failure"] = guard.failure or (
                str(exc) if isinstance(exc, Stop) else type(exc).__name__
            )
        finally:
            litellm.aclient_session, litellm.in_memory_llm_clients_cache = old
    result.update(
        native_errors=errors,
        validated=len(guard.contents),
        dispatched=sum((run / f"{stage}.dispatch.json").exists() for stage in STAGES),
    )
    save(run / "result.json", result)
    return result


def main() -> int:
    """Require explicit live opt-in and a fresh directory. Never retry a prior run."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    logging.disable(logging.CRITICAL)
    run = BASE / "compatibility-smoke/v1"
    try:
        require(os.environ.get("GRAPHRAG_API_KEY", "").strip(), "missing_key")
        os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
        os.environ["GRAPHRAG_RUN_ID"] = "compatibility-smoke"
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        cfg = config()
        run.mkdir(mode=0o700, parents=True, exist_ok=False)
        text, uid = select_unit(BASE / "inputs/v1", cfg, run)
        result = asyncio.run(smoke(cfg, text, uid, run, httpx.AsyncHTTPTransport(retries=0)))
    except Exception as exc:
        result = dict(status="failed", failure=str(exc) if isinstance(exc, Stop) else type(exc).__name__)
    print(json.dumps(result))
    return int(result["status"] != "ok")


if __name__ == "__main__":
    raise SystemExit(main())
