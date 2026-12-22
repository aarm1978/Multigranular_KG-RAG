"""Focused Step 17.1 policy and historical compatibility checks."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from src.evaluation import compute_structural_metrics as old
from src.evaluation import step17_trajectory as revised


class Trajectory(unittest.TestCase):
    """Exercise the approved decisions independently of private snapshot availability."""

    def setUp(self):
        """Use the byte-pinned researcher policy."""
        self.policy = revised.load_policy()

    def test_policy_and_union(self):
        """Exercise every pair once, including excluded keys and false values."""
        self.assertEqual((len(self.policy), sum(self.policy.values())), (370, 291))
        nodes = [
            {"id": str(i), "class": cls, "attributes": {key: False}}
            for i, (cls, key) in enumerate(self.policy)
        ]
        seen = set()
        row = revised.measure(dict(nodes=nodes, edges=[]), self.policy, seen)
        revised.check_inventory(seen, self.policy, complete=True)
        self.assertEqual((row["direct"], row["nodesWithoutAttributes"]), (291, 79))
        seen.remove(("Subject", "preferredLabel"))
        with self.assertRaisesRegex(ValueError, "Subject.*preferredLabel"):
            revised.check_inventory(seen, self.policy, complete=True)
        with tempfile.TemporaryDirectory() as directory:
            changed = Path(directory) / "changed.json"
            changed.write_bytes(revised.POLICY.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                revised.load_policy(changed)

    def test_unapproved_empty_pair(self):
        """The universal top-level rule grants no new direct pairs."""
        node = {
            "id": "a",
            "class": "Paper",
            "attributes": {"preferredLabel": None},
            "preferredLabel": "top",
        }
        with self.assertRaisesRegex(ValueError, "Paper.*preferredLabel"):
            revised.measure(dict(nodes=[node], edges=[]), self.policy, set())

    def test_label_precedence(self):
        """Both populated locations count once. An empty direct key cannot mask a label."""
        for direct in ("other", False, 0, ["x"], {"a": 1}, None, "  ", [], {}):
            node = {
                "id": "a",
                "class": "Subject",
                "attributes": {"preferredLabel": direct},
                "preferredLabel": "top",
            }
            with self.subTest(direct=direct):
                row = revised.measure(dict(nodes=[node], edges=[]), self.policy, set())
                self.assertEqual(row["totalInformativeAttributes"], 1)
                self.assertEqual(row["direct"], int(old.is_nonempty(direct)))
                self.assertEqual(
                    row["supplementalPreferredLabel"], int(not old.is_nonempty(direct))
                )

    def test_missing_and_empty(self):
        """Count zero and False, ignore other top-level fields, and retain uncovered nodes."""
        nodes = [
            {"id": "x", "class": "Paper", "title": "other"},
            {"id": "y", "class": "Paper", "preferredLabel": "  ", "attributes": {"title": None}},
            {
                "id": "z",
                "class": "Repository",
                "attributes": {"fork": False, "fileTotalCount": 0, "topics": []},
            },
            {"id": "w", "class": "Paper", "preferredLabel": "label", "attributes": {}},
        ]
        row = revised.measure(dict(nodes=nodes, edges=[]), self.policy, set())
        self.assertEqual((row["direct"], row["supplementalPreferredLabel"]), (2, 1))
        self.assertEqual((row["nodesWithAttributes"], row["nodesWithoutAttributes"]), (2, 2))
        self.assertEqual(row["informationDensity"], 0.75)

    def test_two_views_and_historical_rules(self):
        """Count each retained incidence and distinct type, including loops and reversed edges."""
        graph = dict(
            nodes=[
                {"id": "a", "class": "Paper", "attributes": {"doi": "x", "url": "y"}},
                {"id": "b", "class": "Subject", "preferredLabel": "top"},
                {
                    "id": "c",
                    "class": "File",
                    "inventoryId": "A-C02",
                    "attributes": {"fileName": "name"},
                    "preferredLabel": "file",
                },
            ],
            edges=[
                dict(id=str(i), source=a, target=b, relation=t)
                for i, (a, b, t) in enumerate(
                    [
                        ("a", "a", "loop"),
                        ("a", "b", "link"),
                        ("b", "a", "link"),
                        ("a", "c", "hasFile"),
                    ]
                )
            ],
        )
        original = deepcopy(graph)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.json"
            path.write_text(json.dumps(graph))
            record = old.build_results_record(
                graph, path, "fixture", "Fixture", 10, "mentionCount", "before"
            )
            result = revised.stage(record, self.policy, set())
            for name, counts in zip(revised.VIEWS, [(3, 4, 3, 2, 7), (2, 3, 2, 1, 5)]):
                row = result["views"][name]
                self.assertEqual(
                    tuple(
                        row[k]
                        for k in (
                            "nodes",
                            "edges",
                            "direct",
                            "supplementalPreferredLabel",
                            "totalIncidentEdgeOccurrences",
                        )
                    ),
                    counts,
                )
                baseline = record["variants"][name]["metrics"]
                self.assertEqual(baseline["informationDensity"]["totalInformativeAttributes"], 0)
                self.assertEqual(
                    row["relationalRichness"],
                    baseline["relationalRichness"]["averageDistinctRelationTypesPerNode"],
                )
                self.assertEqual(
                    row["historicalConsolidation"], baseline["consolidation"]["global"]
                )
            self.assertEqual(graph, original)
            path.write_text("{}")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                revised.stage(record, self.policy, set())

    def test_publication(self):
        """Reconcile all public rows with historical records and independent acceptance values."""
        report = json.loads((revised.OUTPUT / "trajectory.json").read_bytes())
        self.assertEqual(revised.markdown(report), (revised.OUTPUT / "trajectory.md").read_text())
        self.assertEqual(report["observedUnion"], dict(pairs=370, included=291, excluded=79))
        records = old.load_snapshot_records(old.DEFAULT_RESULTS_DIR / "snapshots")
        self.assertEqual([s["order"] for s in report["stages"]], revised.ORDERS)
        for stage, h in zip(report["stages"], records, strict=True):
            self.assertEqual(stage["order"], h["trajectoryOrder"])
            for name in revised.VIEWS:
                row = stage["views"][name]
                self.assertEqual(row["sourceSha256"], h["input"]["sha256"])
                self.assertEqual(row["policySha256"], old.sha256_file(revised.POLICY))
                self.assertEqual(
                    row["nodesWithAttributes"] + row["nodesWithoutAttributes"], row["nodes"]
                )
                self.assertEqual(
                    row["direct"] + row["supplementalPreferredLabel"],
                    row["totalInformativeAttributes"],
                )
                self.assertEqual(
                    row["relationalRichness"],
                    h["variants"][name]["metrics"]["relationalRichness"][
                        "averageDistinctRelationTypesPerNode"
                    ],
                )
        final = report["stages"][-1]["views"]["full"]
        expected = dict(
            nodes=203603,
            edges=332490,
            direct=316028,
            supplementalPreferredLabel=1666,
            totalInformativeAttributes=317694,
            totalIncidentEdgeOccurrences=664980,
            nodesWithoutAttributes=3,
            informationDensity=4.826422,
            relationalRichness=1.693369,
        )
        self.assertEqual({k: final[k] for k in expected}, expected)
