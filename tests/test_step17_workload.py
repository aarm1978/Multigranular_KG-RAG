"""Only synthetic interchange streams and token IDs."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from src.evaluation import step17_workload as work


class Workload(TestCase):
    """Verify document isolation, counts and integrity gates."""

    def setUp(self):
        """One Unicode character per synthetic token."""
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.codec = Mock(encode=Mock(side_effect=list), decode=Mock(side_effect="".join))

    def fixture(self, texts):
        """Pin a synthetic input with independently ordered attribution rows."""
        docs = [dict(id=str(i), text=t, title="excluded") for i,t in enumerate(texts)]
        rows = [dict(id=d["id"], family=work.FAMILIES[i % 4]) for i,d in enumerate(docs)]
        pins = {}
        for name, entries in (("documents.jsonl", docs), ("manifest.jsonl", reversed(rows))):
            data = b"".join(json.dumps(x).encode() + b"\n" for x in entries)
            pins[name] = sha256(data).hexdigest()
            (self.root/name).write_bytes(data)
        families = {k:dict(counts=dict(documents=sum(x["family"] == k for x in rows))) for k in work.FAMILIES}
        (self.root/"summary.json").write_text(json.dumps(dict(status="ready", output_sha256=pins,
                                                              documents=len(docs), families=families)))

    def test_boundaries(self):
        """Never emit an overlap-only trailing unit."""
        for n, expected in [(0,[]),(1200,[1200]),(1201,[1200,101]),(2300,[1200,1200])]:
            self.assertEqual(list(map(len,work.windows(list(range(n))))),expected)

    def test_duplicates(self):
        """One hash repeats both within and across documents and families."""
        self.fixture(["é"*2300,"é"*1200,"x"])
        result = work.profile(self.root,self.codec)
        totals = result["overall"]
        self.assertEqual(totals["text_units"],4)
        self.assertEqual(totals["original_tokens"],3501)
        self.assertEqual(totals["overlap_inclusive_tokens"],3601)
        self.assertEqual(totals["within_document_hashes"],1)
        self.assertEqual(totals["across_document_hashes"],1)
        self.assertEqual(totals["extra_occurrences"],2)
        self.assertEqual(result["ciroh_hub"]["across_document_hashes"],0)
        self.assertEqual(totals["largest_document_tokens"],2300)
        self.assertEqual(totals["largest_text_unit_tokens"],1200)

    def test_gate(self):
        """Reject either corrupt stream before encoding."""
        for name in ("documents.jsonl","manifest.jsonl"):
            self.fixture(["sample"])
            (self.root/name).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"digest"):
                work.profile(self.root,self.codec)
            self.codec.encode.assert_not_called()

    def test_coverage(self):
        """Invalid and empty values cannot count as covered."""
        self.fixture([" ",None,"ok"])
        result = work.profile(self.root,self.codec)
        self.assertEqual(result["status"],"incomplete")
        for key in ("empty_documents","invalid_documents","covered_documents"):
            self.assertEqual(result["overall"][key],1)
