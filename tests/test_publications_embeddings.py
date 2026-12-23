"""Offline R4.1 regression tests. All provider interactions use local fixtures."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from src.evaluation import publications_embeddings as stage


class Preparation(unittest.TestCase):
    def test_evidence_binding(self):
        """A historical reference must preserve its original line, record and quote."""
        index = {"n": (17, "original", {"/evidenceReferences/0": "span"})}
        source = dict(file=str(stage.prep.OUTPUT / "occurrences.jsonl"), line=17, recordSha256="original")
        stage.history.witness(index, "n", source, "/evidenceReferences/0", "span")
        for ref, h in (
            (dict(source, line=18), "span"),
            (source, "other"),
            (dict(source, recordSha256="new"), "span"),
        ):
            with self.assertRaisesRegex(ValueError, "EVIDENCE_DRIFT"):
                stage.history.witness(index, "n", ref, "/evidenceReferences/0", h)

    def test_exact_text(self):
        """Hashes reuse exact UTF-8 only, across views and origins."""
        pool = {}
        for text in ("Tool\nA", "Tool\nA", "Tool\na", "Tool\nA "):
            stage.add_text(pool, stage.views.digest(text), text)
        self.assertEqual(len(pool), 3)
        with self.assertRaisesRegex(ValueError, "TEXT_HASH_DRIFT"):
            stage.add_text(pool, stage.views.digest("Tool\nA"), "Tool\na")

    def test_eligibility_and_literal_views(self):
        """Original labels and literal evidence determine inputs. Missing labels stay held."""
        node = {"class": "Tool", "id": "n"}
        row = dict(
            occurrenceID="n",
            originalSnapshotRecord=node,
            snapshotRecordSha256=stage.prep.token(node),
            ontologyClass="Tool",
            inventoryId="test",
            labels=["Water"],
            preparationFlags=[],
            lane="semantic_comparison",
            sourceFamilies=["publications"],
            sourceArtifacts=["p"],
            evidenceReferences=[dict(evidenceText="Water is used.")],
            versions={},
            granularity="g",
        )
        spec = dict(classes=[dict(name="Tool", id="test"), dict(name="ComputationalModel", abstract=True)])
        result = stage.views.project(row, 1, spec)
        self.assertTrue(result["eligible"])
        self.assertEqual(result["texts"], dict(name="Tool\nWater", evidence="Tool\nWater\nWater is used."))
        self.assertIn("missing_labels", stage.views.project(dict(row, labels=[]), 1, spec)["holds"])


class Transport(unittest.TestCase):
    def setUp(self):
        """Isolate receipt files and prohibit sockets even for mocked dispatch."""
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("NETWORK")))
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.batches = [[dict(text=t, textSha256=stage.views.digest(t))] for t in ("a", "b")]
        self.create = Mock(side_effect=[self.response("first"), self.response("second")])

    def response(self, key):
        """Return a static validation fixture with no model execution."""
        obj = Mock()
        obj._request_id = key
        obj.model_dump.return_value = dict(
            model=stage.views.MODEL,
            usage=dict(prompt_tokens=1, total_tokens=1),
            data=[dict(index=0, embedding=[1.0] * stage.views.DIMENSIONS)],
        )
        return obj

    def test_resume(self):
        """A completed prefix resumes once and is then entirely offline."""
        self.assertEqual(stage.resume(self.root, self.batches, "m", self.create, 1)["remaining"], 1)
        self.assertEqual(stage.resume(self.root, self.batches, "m", self.create)["dispatched"], 1)
        self.assertEqual(stage.resume(self.root, self.batches, "m", self.create)["dispatched"], 0)
        self.assertEqual(self.create.call_count, 2)
        self.assertEqual(
            self.create.call_args.kwargs,
            dict(model="text-embedding-3-large", input=["b"], dimensions=3072, encoding_format="float"),
        )
        with self.assertRaisesRegex(ValueError, "INTENT_BINDING_DRIFT"):
            stage.resume(self.root, self.batches, "other", self.create)

    def test_timeout(self):
        """An ambiguous intent blocks all additional dispatches."""
        self.create.side_effect = TimeoutError("private error")
        with self.assertRaisesRegex(ValueError, "EMBEDDING_STOP"):
            stage.resume(self.root, self.batches, "m", self.create)
        with self.assertRaisesRegex(ValueError, "UNCERTAIN"):
            stage.resume(self.root, self.batches, "m", self.create)
        self.create.assert_called_once()
        self.assertNotIn("private error", (self.root / "batch-000000/outcome.json").read_text())

    def test_corruption(self):
        """Never continue past an altered authentic receipt."""
        stage.resume(self.root, self.batches, "m", self.create, 1)
        (self.root / "batch-000000/response.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "RESPONSE_HASH_DRIFT"):
            stage.resume(self.root, self.batches, "m", self.create)
        self.create.assert_called_once()

    def test_missing_key_and_personal_only(self):
        """Process credentials and other dotenv entries never authorize the extension."""
        with patch.object(stage, "DEST", self.root), patch.object(stage, "ROOT", self.root), patch.object(
            stage, "prepared", return_value=("m", self.batches)
        ), patch.dict(os.environ, {"OPENAI_API_KEY": "laboratory", "ANDRES_API_KEY": "environment"}), patch(
            "openai.OpenAI"
        ) as client:
            env = self.root / ".env"
            for content in ("OPENAI_API_KEY=laboratory", "ANDRES_API_KEY=a\nANDRES_API_KEY=b"):
                env.write_text(content)
                with self.assertRaisesRegex(ValueError, "ANDRES_API_KEY"):
                    stage.run("embed")
            client.assert_not_called()
            env.write_text("ANDRES_API_KEY=personal")
            client.return_value.__enter__.return_value.embeddings.create = self.create
            stage.run("embed")
            self.assertEqual(client.call_args.kwargs["api_key"], "personal")
            self.assertEqual(client.call_args.kwargs["max_retries"], 0)


@unittest.skipUnless((stage.DEST / "manifest.json").is_file(), "requires private R4.1 preparation")
class PublishedPreparation(unittest.TestCase):
    """Verify the serialized delta independently from the builder's in-memory counts."""

    def test_occurrence_postings(self):
        """Preserve every discovery alias and exclude held records and all previously embedded texts."""
        prior = {i["textSha256"] for i in stage.r3.rows(stage.PRIOR / "inputs.jsonl")}
        index = {r["textSha256"] for r in stage.r3.rows(stage.DEST / "historical-vector-index.jsonl")}
        self.assertEqual(index, prior)
        missing = {i["textSha256"]: i["text"] for i in stage.r3.rows(stage.DEST / "inputs.jsonl")}
        self.assertFalse(index.intersection(missing))
        crosswalk = {
            r["original"]: r["representative"]
            for r in stage.r3.rows(stage.r3.DEST / "graph/node-mapping.jsonl")
        }
        used = set()
        eligible = set()
        raw = stage.r3.rows(stage.DEST / "occurrences.jsonl")
        projected = stage.r3.rows(stage.DEST / "projections.jsonl")
        for line, (o, p) in enumerate(zip(raw, projected, strict=True), 1):
            oid = o["occurrenceID"]
            self.assertEqual(oid, p["occurrenceID"])
            self.assertEqual(p["representative"], crosswalk[oid])
            ref = p["originalReference"]
            self.assertEqual(
                (ref["line"], ref["file"], ref["recordSha256"]),
                (line, str(stage.DEST / "occurrences.jsonl"), stage.prep.token(o)),
            )
            if not p["eligible"]:
                self.assertTrue(p["holds"])
                continue
            self.assertEqual(p["lane"], "comparison")
            self.assertNotIn(oid, eligible)
            eligible.add(oid)
            for h in p["textHashes"].values():
                if h not in index:
                    self.assertEqual(stage.views.digest(missing[h]), h)
                    used.add(h)
        self.assertEqual(used, missing.keys())

    def test_sample_tamper(self):
        """A reviewer crosswalk cannot silently substitute a different frozen frame."""
        with self.assertRaisesRegex(ValueError, "SAMPLE_BINDING"):
            stage.history.samples(lambda p, h: p, stage.defaultdict(dict), {}, {})
