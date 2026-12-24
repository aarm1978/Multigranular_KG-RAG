"""Focused R5 membership, derivative and recovery-boundary checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import Mock

from src.assembly import recovery as run

align = run.align


class RecoveryTests(TestCase):
    """Exercise the changed boundaries without a corpus or network."""

    def test_protected_memberships(self):
        """Only a full automatic predecessor may be extended."""
        old = dict(
            group="a", members=["x", "y"], authority="automatic_prediction", disposition="materialized"
        )
        scope = dict(kind="extension", reference="review", members=["z", "x", "y"])
        x = dict(scope, original=["a"], authority=old["authority"], humanEvaluationTransferred=False)
        mapping = {
            k: dict(scope=align.closure.r.token(scope), reference="review", authority=x["authority"])
            for k in scope["members"]
        }
        (new,) = align.overlay([old], [x], mapping)
        self.assertEqual(new["predecessor"], old)
        self.assertEqual(new["canonical"], align.canonical(["x", "y", "z"]))
        self.assertNotEqual(new["canonical"], align.canonical(old["members"]))
        for prior in [
            dict(old, disposition="held"),
            dict(old, authority="researcher_approved_exact"),
            dict(old, members=["x", "w"]),
        ]:
            with self.assertRaisesRegex(ValueError, "PROTECTED_BOUNDARY"):
                align.overlay([prior], [x], mapping)
        with self.assertRaisesRegex(ValueError, "GROUP_OVERLAP"):
            align.overlay([old, dict(old, group="b", members=["z", "w"])], [x], mapping)

    def test_triple_reuse(self):
        """Keep a preexisting triple ID while checking the proposed signature."""
        node = {"class": "Tool"}
        graph = dict(edges=[])
        sig = Mock()
        sig.valid.return_value = True
        args = (
            graph,
            dict(a=node, b=node),
            {("a", "hasComponent", "b"): "original"},
            sig,
            "a",
            "hasComponent",
            "b",
            "C-P34",
            {},
        )
        self.assertEqual(align.edge(*args), "original")
        self.assertFalse(graph["edges"])
        sig.valid.return_value = False
        with self.assertRaisesRegex(ValueError, "SIGNATURE"):
            align.edge(*args)

    def test_drift(self):
        """Reject altered inputs and outputs before opening an assembly."""
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "package"
            root.mkdir()
            path = Path(tmp) / "source"
            path.write_bytes(b"one")
            run.write_manifest(root, {}, {str(path): run.sha(path)})
            align.prod.save(root / "manifest.sha256", run.sha(root / "manifest.json"))
            run.check(root)
            path.write_bytes(b"two")
            with self.assertRaisesRegex(ValueError, "INPUT_DRIFT"):
                run.check(root)
            (root / "summary.json").write_text("changed")
            with self.assertRaisesRegex(ValueError, "OUTPUT_DRIFT"):
                run.check(root)


@skipUnless(align.OUTPUT.exists(), "requires private Order 60")
class PrivateRecovery(TestCase):
    """Check the published recovery inventory against the two independent final ledgers."""

    def test_inventory(self):
        """Compare exact totals and membership hashes and exclude held relationships."""
        groups = list(align.d.rows(align.OUTPUT / "groups.jsonl"))
        active = [x for x in groups if x["disposition"] == "materialized"]
        members = [m for g in active for m in g["members"]]
        self.assertEqual((len(active), len(members), len(set(members))), (1736, 8434, 8434))
        self.assertEqual(sum(g["authority"] == "researcher_approved_exact" for g in active), 29)
        self.assertEqual(sum(bool(g.get("predecessor")) for g in active), 80)
        self.assertEqual(sum("predecessor" in g and not g["predecessor"] for g in active), 79)
        self.assertTrue(all(g["canonical"] == align.canonical(g["members"]) for g in active))
        actual = list(align.d.rows(align.OUTPUT / "relations.jsonl"))
        expected = list(align.d.rows(align.RELATIONS / "relations.jsonl"))
        self.assertEqual(
            [x["triple"] for x in actual],
            [[y[k] for k in ("subject", "predicate", "object")] for y in expected],
        )
        self.assertEqual(len({x["edge"] for x in actual}), 216)
        self.assertFalse({103, 118} & {x["historicalLine"] for x in expected})
        self.assertEqual(run.load(align.OUTPUT / "summary.json")["reused"], 3)

    @skipUnless(run.ORDER70.exists(), "requires private navigation")
    def test_documentary_coverage(self):
        """Check inventory paths, canonical coverage and the independent corrigendum."""
        with run.reader() as package:
            summary = run.load(package.root / "summary.json")
            self.assertEqual(summary["unresolved"], 0)
            self.assertEqual(summary["bindingCounts"]["canonical"], 1736)
            selected = {
                x["paperID"]: x["ownerGraphID"]
                for x in align.d.rows(align.Inputs().order50 / "selections.jsonl")
            }
            self.assertEqual(len(selected), 228)
            self.assertNotEqual(selected["87"], selected["87-corrigendum"])
            for owner in selected.values():
                self.assertTrue(package.lookup("nodes", owner))
            for kind in ("nodes", "edges"):
                count = package.db.execute(
                    "SELECT count(DISTINCT id) FROM support WHERE kind=?", (kind,)
                ).fetchone()[0]
                self.assertEqual(count, summary[kind])
            (weak,) = run.load(align.Inputs().order50 / "scope-delta.json")["suppressed"]
            oid = weak["assertion"]["id"]
            self.assertEqual(package._records("suppressed", oid)[0]["record"], weak["native"])
            with self.assertRaises(KeyError):
                package.lookup("edges", oid)
            for link in align.d.rows(align.OUTPUT / "relations.jsonl"):
                (support,) = [
                    entry for entry in package.lookup("edges", link["edge"]) if entry["route"] == "typed"
                ]
                self.assertEqual(support["record"], link)
                self.assertTrue(support["citations"])
