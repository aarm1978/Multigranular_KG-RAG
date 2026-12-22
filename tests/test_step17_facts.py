"""Offline synthetic witnesses and publication contract checks for Step 17.2."""
import copy
import json
import unittest

from src.evaluation import step17_facts as fr


def fixture(text, classes=None, missing=(), roots=("r",), reviewed=None):
    """Build directed assertions with stable labels deliberately shared by different IDs."""
    kinds = {
        **fr.ROLES,
        "p2": "Paper",
        "m2": "Method",
        "u2": "Tool",
        "u3": "Tool",
        "r2": "Repository",
        "d2": "DatasetResource",
        **(classes or {}),
    }
    nodes = {}
    edges = []
    records = {}
    for i, triple in enumerate(text.split(", ") if text else []):
        a, r, b = triple.split()
        for x in (a, b):
            nodes[x] = dict(id=x, preferredLabel="same", **{"class": kinds[x]})
        edge = dict(source=a, target=b, relation=r, inventoryId=fr.IDS.get(r, "other"), id=str(i))
        edges.append(edge)
        support = dict(
            route="deterministic", record=dict(edge, evidence=dict(sourceArtifact="A", sourceLocation="L"))
        )
        if r == "consolidatesTo":
            support = dict(
                route="membership",
                member=a,
                canonical=b,
                record=dict(members=[a]),
                authority=dict(file="x", sha256="hash", line=1),
            )
        records[str(i)] = [] if i in missing else [support, support]
    graph = dict(nodes=list(nodes.values()), edges=edges)
    return fr.Search(graph, lambda kind, i: records[i], set(roots) & nodes.keys(), reviewed), graph, records


class FactTests(unittest.TestCase):
    def test_witnesses(self):
        """Every supported path, including alternate testers and page directions, executes."""
        fr.schema()
        for n, text in list(enumerate(fr.WITNESS, 1)) + [
            (
                3,
                "p reports h, p reports e, p reports f, p reports c, h testedBy e, e produces f, f supports c",
            ),
            (7, "u documentedBy w, u implementedBy r"),
            (7, "w describes u, u implementedBy r"),
        ]:
            with self.subTest(text=text):
                search, graph, _ = fixture(text)
                before = copy.deepcopy(graph)
                result = search.run()
                row = result[f"FR-{n:02}"]
                self.assertEqual((row["tuples"], row["traceability"]["full"]), (1, 1))
                self.assertEqual(graph, before)
                self.assertEqual(result, search.run())

    def test_near_misses(self):
        """Reject mixed ownership, disconnected discourse, substitution and reversed edges."""
        for n, text in [
            (1, "p reports m, p2 reports f, m produces f"),
            (2, "p reports m, p reports m2, p reports q, p reports f, m resolves q, m2 produces f"),
            (
                3,
                "p reports h, p reports m, p reports f, p reports c, h testedBy m, m2 produces f, f supports c",
            ),
            (4, "p referencesDataset d, p usesDataset x"),
            (5, "r generatedBy d"),
            (6, "d isVersionOf b, d derivedFrom d"),
            (7, "w describes u, u2 implementedBy r"),
            (8, "p reports m, r implementsMethod m2, u implementedBy r, u implementsMethod m"),
        ]:
            with self.subTest(n=n):
                row = fixture(text)[0].run()[f"FR-{n:02}"]
                self.assertEqual(row["tuples"], 0)
                self.assertIsNone(row["traceability"]["fullFraction"])

    def test_empty(self):
        """No eligible population gives an undefined fraction, never a fabricated rate."""
        for n, row in fixture("")[0].run().items():
            self.assertEqual(row["anchors"]["eligible"], 0)
            if n in ("FR-05", "FR-06"):
                self.assertNotIn("fraction", row["anchors"])
            else:
                self.assertIsNone(row["anchors"]["fraction"])

    def test_parallel(self):
        """Repeated supports and parallel assertions collapse only after witness selection."""
        text = fr.WITNESS[0] + ", m produces f"
        for missing, status in [((2,), "full"), ((1,), "partial"), ((0, 1, 2, 3), "none")]:
            search, _, _ = fixture(text, missing=missing)
            row = search.run()["FR-01"]
            self.assertEqual(row["tuples"], 1)
            self.assertEqual(row["traceability"][status], 1)
            self.assertEqual(len(search.lookup("edges", "0")), int(0 not in missing))

    def test_membership(self):
        """Both Tool memberships and the curated repository bridge need locators."""
        text = "w describesTool u, u2 implementedBy r2, u consolidatesTo u3, u2 consolidatesTo u3, r2 consolidatesTo r"
        for missing in [(), (2,), (3,), (4,)]:
            row = fixture(text, missing=missing)[0].run()["FR-07"]
            self.assertEqual(row["branches"]["alignmentOnlyTuples"], 1)
            self.assertEqual(row["traceability"]["full"], int(not missing))
        row = fixture(text, roots=())[0].run()["FR-07"]
        self.assertEqual((row["tuples"], row["branches"]["externalOnlyTools"]), (0, 1))
        with self.assertRaises(ValueError):
            fixture("u consolidatesTo r")

    def test_incompatible_alternatives(self):
        """Do not splice a located use and a different located membership."""
        text = "p usesDataset d, p usesDataset b, d consolidatesTo d2, b consolidatesTo d2"
        row = fixture(text, missing=(0, 3))[0].run()["FR-04"]
        self.assertEqual((row["physicalTuples"], row["tuples"], row["traceability"]["partial"]), (2, 1, 1))

    def test_lineage(self):
        """Preserve multiple original predicates without inflating a directed pair."""
        search, _, records = fixture("d derivedFrom b, d derivedFrom b")
        for i, q in enumerate(("dcterms:isVersionOf", "prov:wasRevisionOf")):
            records[str(i)][0]["record"]["attributes"] = dict(predicateQName=q)
        row = search.run()["FR-06"]
        self.assertEqual(row["tuples"], 1)
        self.assertEqual(
            [row["branches"][k] for k in ("version", "revision", "multipleQualifiers")], [1, 1, 1]
        )

    def test_review(self):
        """A reviewed assertion cannot confirm a second edge."""
        row = fixture("d generatedBy r, b generatedBy r", reviewed="0")[0].run()["FR-05"]
        self.assertEqual(row["semantics"], dict(confirmed=1, unreviewed=1, inconclusive=0))

    def test_execution_error(self):
        """A broken lookup propagates instead of returning zero matches."""
        search, _, records = fixture(fr.WITNESS[0])
        records.clear()
        with self.assertRaises(KeyError):
            search.run()

    def test_publication(self):
        """Verify the aggregate rendering and Step 16 branch counts without private data."""
        data = json.loads((fr.OUT / "results.json").read_bytes())
        self.assertEqual(fr.markdown(data), (fr.OUT / "README.md").read_text())
        questions = json.loads((fr.CQ / "observations.json").read_bytes())["questions"]
        for label, counts in data["competency"].items():
            prior = next(q for q in questions if q["id"] == label)
            for key, value in counts.items():
                if key != "reviewedOutcome":
                    self.assertEqual(value, prior["counts"][key])
        for row in data["patterns"].values():
            a = row["anchors"]
            self.assertEqual(a["complete"] + a["incomplete"], a["eligible"])
            self.assertEqual(
                sum(row["traceability"][k] for k in ("full", "partial", "none", "unassessed")),
                row["tuples"],
            )
            self.assertEqual(sum(row["semantics"].values()), row["tuples"])
