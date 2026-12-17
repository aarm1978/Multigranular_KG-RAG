"""Offline request-contract tests for the dedicated graphrag-baseline environment."""
import contextlib
import json
import importlib.util
import tempfile
import os
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ROOT / "configs/study2_step17"


@unittest.skipUnless(importlib.util.find_spec("graphrag"), "requires graphrag-baseline")
class StandardConfig(unittest.IsolatedAsyncioTestCase):
    """Run native prompt builders and capture serialized OpenAI requests."""

    def setUp(self):
        """Disable external connections before importing the indexing dependencies."""
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "LITELLM_LOCAL_MODEL_COST_MAP": "True",
                    "GRAPHRAG_API_KEY": "synthetic",
                    "GRAPHRAG_RUN_ID": "fixture",
                    "HF_HUB_OFFLINE": "1",
                    "TRANSFORMERS_OFFLINE": "1",
                },
            )
        )
        for name in ("socket.socket.connect", "socket.getaddrinfo"):
            self.enterContext(
                patch(name, side_effect=AssertionError("network disabled"))
            )
        import httpx
        import tiktoken.load

        self.enterContext(
            patch.object(
                tiktoken.load, "read_file", side_effect=AssertionError("cache required")
            )
        )
        from graphrag.config.load_config import load_config

        with contextlib.chdir(SETTINGS):
            self.config = load_config(SETTINGS)
        self.requests = []
        self.status = 200
        self.tier = "flex"
        self.finish = "stop"
        self.transport = httpx.MockTransport(self.handle)
        self.enterContext(
            patch.object(
                httpx.AsyncClient, "_transport_for_url", return_value=self.transport
            )
        )

    def handle(self, request):
        """Record only selected non-secret wire fields and return synthetic JSON."""
        import httpx

        body = json.loads(request.content)
        self.requests.append(
            (
                str(request.url),
                request.extensions["timeout"],
                len(body.pop("messages")),
                body,
            )
        )
        if self.status == "timeout":
            raise httpx.ReadTimeout("synthetic", request=request)
        if self.status != 200:
            return httpx.Response(
                self.status,
                json={
                    "error": {
                        "message": "synthetic",
                        "type": "rate_limit_error"
                        if self.status == 429
                        else "server_error",
                    }
                },
            )
        return httpx.Response(
            200,
            json=dict(
                id="chatcmpl-test",
                created=1,
                model=body["model"],
                object="chat.completion",
                service_tier=self.tier,
                choices=[
                    dict(
                        index=0,
                        message=dict(role="assistant", content="synthetic"),
                        finish_reason=self.finish,
                    )
                ],
                usage=dict(prompt_tokens=10, completion_tokens=2, total_tokens=12),
            ),
        )

    async def test_requests(self):
        """Exercise native extraction, gleaning and multi-description summarization."""
        from graphrag.index.operations.extract_graph.graph_extractor import (
            GraphExtractor,
        )
        from graphrag.index.operations.summarize_descriptions.description_summary_extractor import (
            SummarizeExtractor,
        )
        from graphrag_llm.completion import create_completion

        cfg = self.config
        e, s = cfg.extract_graph, cfg.summarize_descriptions
        model = create_completion(
            cfg.get_completion_model_config(e.completion_model_id)
        )
        extraction = GraphExtractor(
            model, e.resolved_prompts().extraction_prompt, e.max_gleanings
        )
        await extraction._process_document("Synthetic river", e.entity_types)
        summary = SummarizeExtractor(
            create_completion(cfg.get_completion_model_config(s.completion_model_id)),
            s.max_length,
            s.max_input_tokens,
            s.resolved_prompts().summarize_prompt,
        )
        await summary("RIVER", ["River A", "River B"])
        self.assertEqual([n for _, _, n, _ in self.requests], [1, 3, 1])
        for url, timeout, _, body in self.requests:
            self.assertEqual(url, "https://api.openai.com/v1/chat/completions")
            self.assertEqual(
                timeout, dict.fromkeys(("read", "write", "pool", "connect"), 900)
            )
            self.assertEqual(
                body,
                dict(
                    model="gpt-6.1-sol", reasoning_effort="medium", service_tier="flex"
                ),
            )

    async def test_retries(self):
        """Reject retries or pricing changes on simulated capacity and transport errors."""
        from graphrag_llm.completion import create_completion
        import litellm

        model = create_completion(
            self.config.get_completion_model_config("default_completion_model")
        )
        for status, error in [
            (429, litellm.RateLimitError),
            (503, litellm.ServiceUnavailableError),
            ("timeout", litellm.Timeout),
        ]:
            with self.subTest(status=status):
                self.requests.clear()
                self.status = status
                with self.assertRaises(error):
                    await model.completion_async(messages="Synthetic test")
                self.assertEqual(len(self.requests), 1)
                self.assertEqual(self.requests[0][-1]["service_tier"], "flex")

    async def test_response_limitations(self):
        """Characterize missing native response-tier and truncation enforcement."""
        from graphrag_llm.completion import create_completion
        from graphrag.index.operations.summarize_descriptions.description_summary_extractor import (
            SummarizeExtractor,
        )

        s = self.config.summarize_descriptions
        model = create_completion(
            self.config.get_completion_model_config(s.completion_model_id)
        )
        summary = SummarizeExtractor(
            model,
            s.max_length,
            s.max_input_tokens,
            s.resolved_prompts().summarize_prompt,
        )
        for self.tier, self.finish in [
            ("default", "stop"),
            (None, "stop"),
            ("flex", "length"),
        ]:
            result = await summary("RIVER", ["A", "B"])
            self.assertEqual(result.description, "synthetic")
        self.assertEqual(len(self.requests), 3)

    async def test_native_input(self):
        """Select only documents and verify native title, text, ID and chunk boundaries."""
        from graphrag_input import create_input_reader
        from graphrag_storage.file_storage import FileStorage
        from graphrag.index.workflows.factory import PipelineFactory
        from graphrag.index.workflows.create_base_text_units import (
            get_tokenizer,
            create_chunker,
        )
        from graphrag.config.enums import IndexingMethod
        from importlib.metadata import version

        cfg = self.config
        self.assertEqual(version("graphrag"), "3.3.0")
        self.assertEqual(
            cfg.workflows, PipelineFactory.pipelines[IndexingMethod.Standard][:5]
        )
        self.assertEqual(cfg.workflows[-1], "finalize_graph")
        self.assertEqual(cfg.extract_graph.max_gleanings, 1)
        self.assertEqual(
            (
                cfg.summarize_descriptions.max_length,
                cfg.summarize_descriptions.max_input_tokens,
            ),
            (500, 4000),
        )
        self.assertIsNone(cfg.extract_graph.prompt)
        self.assertIsNone(cfg.summarize_descriptions.prompt)
        self.assertEqual(
            Path(cfg.input_storage.base_dir), ROOT / "var/study2_step17/inputs/v1"
        )
        row = dict(id="opaque", title="Synthetic", text=" river" * 1201)
        with tempfile.TemporaryDirectory() as d:
            for name in ("documents", "manifest"):
                (Path(d) / (name + ".jsonl")).write_text(json.dumps(row) + "\n")
            docs = await create_input_reader(cfg.input, FileStorage(d)).read_files()
            self.assertEqual(
                [(x.id, x.title, x.text) for x in docs],
                [(row["id"], row["title"], row["text"])],
            )
        self.assertIsNone(cfg.chunking.prepend_metadata)
        self.assertEqual(cfg.chunking.encoding_model, "o200k_base")
        tokenizer = get_tokenizer(encoding_model=cfg.chunking.encoding_model)
        chunker = create_chunker(cfg.chunking, tokenizer.encode, tokenizer.decode)
        chunks = chunker.chunk(row["text"])
        self.assertEqual([len(tokenizer.encode(c.text)) for c in chunks], [1200, 101])

    async def test_extractor_error_boundary(self):
        """Native extraction can return empty frames after a failed provider request."""
        from graphrag.index.operations.extract_graph.graph_extractor import (
            GraphExtractor,
        )
        from graphrag_llm.completion import create_completion

        cfg = self.config
        e = cfg.extract_graph
        self.status = 429
        errors = []
        model = create_completion(
            cfg.get_completion_model_config(e.completion_model_id)
        )
        extractor = GraphExtractor(
            model,
            e.resolved_prompts().extraction_prompt,
            e.max_gleanings,
            on_error=lambda error, trace, data: errors.append(type(error).__name__),
        )
        with self.assertLogs(level="ERROR"):
            entities, relationships = await extractor(
                "Synthetic river", e.entity_types, "unit"
            )
        self.assertTrue(entities.empty and relationships.empty)
        self.assertEqual(errors, ["RateLimitError"])
        self.assertEqual(len(self.requests), 1)
