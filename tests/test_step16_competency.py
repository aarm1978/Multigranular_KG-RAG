"""Offline competency checks using synthetic projected records only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from src.evaluation import step16_competency as cq
from src.evaluation.step16_competency import q


class Response(list):
    """Minimal driver response."""

    def single(self, strict):
        """Require exactly one row."""
        (row,) = self
        return row


class Driver:
    """Match only versioned reads and retain readback requests."""

    def __init__(self):
        """Start with a pinned but empty synthetic answer population."""
        self.paths = {}
        self.supports = {}
        self.roots = 51

    def run(self, query, **params):
        """Supply records by query text."""
        if query.startswith("CALL"):
            return Response([dict(name=cq.DATABASE)])
        if " AS pinned" in query:
            n = cq.TARGET_COUNTS["edges" if "[x]" in query else "nodes"]
            return Response([dict(total=n, pinned=n)])
        if query == q.ROOTS:
            return [dict(id=str(k)) for k in range(self.roots)]
        if query == q.SUPPORT:
            return [self.supports[k] for k in params["ids"]]
        return self.paths.get(query, [])

    def add(self, i, name, eid, left, right, rel, **attrs):
        """Add a directed assertion with a deterministic locator."""
        edge = dict(id=eid, source=left["id"], target=right["id"], relation=rel, **attrs)
        self.paths.setdefault(q.query(q.QUERIES[i][name]), []).append(dict(ns=[left, right], es=[edge]))
        self.supports[eid] = dict(
            id=eid,
            record=json.dumps(edge),
            supportRoutes=["deterministic"],
            supportCount=1,
            supportJson=json.dumps(
                [
                    dict(
                        route="deterministic",
                        record=dict(
                            evidence=dict(sourceArtifact="doc", sourceLocation=eid, evidenceText="secret quote")
                        ),
                    )
                ]
            ),
        )


def node(key, cls, **attrs):
    """Create a synthetic projection."""
    return {"id": key, "class": cls, **attrs}


class Competency(TestCase):
    """Exercise actual selection, joins, readback and publication logic."""

    def setUp(self):
        """Isolate each scenario."""
        self.db = Driver()

    def check(self, i, ids=None):
        """Execute one synthetic question."""
        test = cq.Check(self.db, i, ids or {})
        return test.finish(test.evaluate())

    def test_empty(self):
        """Retain the exclusion without an empirical score or query."""
        with patch("builtins.print"):
            rows = cq.evaluate(self.db)
        self.assertEqual(len(rows), 26)
        self.assertEqual([r["id"] for r in rows if r.get("outcome") != "empty"], ["E-15"])
        self.assertFalse({"outcome", "counts", "queries"} & rows[14].keys())
        self.assertIsNone(rows[9]["percentUnmatched"])

    def test_tools(self):
        """A stub may reach a curated member only through an accepted identity."""
        self.db.add(
            10,
            "description",
            "a",
            node("page", "DocumentationPage"),
            node("x", "Tool", attr_name="same"),
            "describesTool",
        )
        self.db.add(
            10,
            "implementation",
            "b",
            node("y", "Tool", attr_name="same"),
            node("stub", "Repository"),
            "implementedBy",
        )
        self.assertEqual(self.check(10)["percentUnmatched"], 100)
        ids = {k: (v, k + "edge") for k, v in zip(["x", "y", "stub", "0"], "TTRR")}
        r = self.check(10, ids)
        self.assertEqual((r["outcome"], r["percentUnmatched"]), ("complete", 0))
        self.db.roots = 50
        with self.assertRaises(ValueError):
            self.check(10)

    def test_evidence(self):
        """Do not replace a first repository assertion with a later supported example."""
        for key, cls in [("a", "Tool"), ("c", "Repository"), ("b", "Repository")]:
            self.db.add(8, "implementsMethod", key, node(key, cls), node("m", "Method"), "implementsMethod")
        self.db.supports["b"].update(supportJson="[]", supportCount=0, supportRoutes=[])
        r = self.check(8)
        self.assertEqual((r["outcome"], r["original"]), ("partial", "partial"))
        self.assertEqual(set(r["assertions"]), {"b"})
        self.db.paths[q.query(q.QUERIES[8]["implementsMethod"])] = self.db.paths[
            q.query(q.QUERIES[8]["implementsMethod"])
        ][:1]
        r = self.check(8)
        self.assertEqual((r["outcome"], r["original"]), ("complete", "empty"))
        self.assertNotIn("secret quote", json.dumps(r))

    def test_release(self):
        """Count all supported PR declarations and require pages on the same note."""
        root = "https://github.com/org/repo"
        note = node("n", "DocumentationPage")
        self.db.add(
            20,
            "announcement",
            "a",
            note,
            node("r", "Repository", attr_htmlUrl=root),
            "announces",
            attr_announcementTargetType="pull_request",
            attr_targetUrl=root + "/pull/1",
            attr_pullRequestNumber=1,
        )
        row = self.db.supports["a"]
        s = json.loads(row["supportJson"])
        s[0]["record"]["attributes"] = dict(sourceDeclarations=[dict(rawTarget=root + "/pull/" + x) for x in "121"])
        row["supportJson"] = json.dumps(s)
        self.assertEqual(self.check(20)["outcome"], "partial")
        self.db.add(
            20,
            "announcement",
            "b",
            note,
            node("d", "DocumentationPage"),
            "announces",
            attr_announcementTargetType="documentation_page",
        )
        r = self.check(20)
        self.assertEqual((len(r["pullRequests"]), len(r["linkedPages"]), r["outcome"]), (2, 1, "complete"))

    def test_destination(self):
        """Refuse an existing destination before loading configuration."""
        with TemporaryDirectory() as tmp, patch.object(cq, "OUT", Path(tmp)), patch.object(
            cq, "configuration"
        ) as config:
            with self.assertRaises(ValueError):
                cq.run()
            config.assert_not_called()

    def test_nwm(self):
        """Different source-local NWM occurrences cannot fill one another's roles."""
        x, y = [node(k, "ProcessBasedModel", attr_label="National Water Model") for k in "xy"]
        self.db.paths[q.query(q.QUERIES[16]["targets"])] = [dict(ns=[v], es=[]) for v in (x, y)]
        self.db.add(16, "use", "u", node("p", "Paper"), x, "usesModel")
        self.db.add(16, "repository", "r", y, node("repo", "Repository"), "implementedBy")
        self.db.add(16, "description", "d", node("page", "DocumentationPage"), x, "describesModel")
        self.assertEqual(self.check(16)["outcome"], "partial")
        self.assertEqual(self.check(16, {"x": ("C", "a"), "y": ("C", "b")})["outcome"], "complete")

    def test_metric_occurrence(self):
        """Even accepted canonical identity cannot transfer a run's value."""
        x, y = [node(k, "EvaluationMetric", attr_value="0.9") for k in "xy"]
        self.db.add(24, "metric", "e", x, node("m", "MLModel"), "evaluates")
        self.db.add(24, "experiment", "r", node("exp", "Experiment"), y, "reportsMetric")
        ids = {"x": ("C", "a"), "y": ("C", "b")}
        self.assertEqual(self.check(24, ids)["outcome"], "partial")
        self.db.add(24, "experiment", "s", node("other", "Experiment"), x, "reportsMetric")
        self.assertEqual(self.check(24, ids)["outcome"], "complete")

    def test_control(self):
        """A citation declaration is necessary and a known mismatch stays excluded."""
        tool = node("t", "Tool", attr_doi=cq.CONTROL)
        self.db.add(26, "software", "sw", node("p", "Paper"), tool, "mentionsTool")
        self.assertEqual(self.check(26)["outcome"], "empty")
        row = self.db.supports["sw"]
        row.update(
            supportRoutes=["source_link"],
            supportJson=json.dumps(
                [
                    dict(
                        route="source_link",
                        record=dict(
                            family="publications",
                            support=dict(
                                identifier=cq.CONTROL,
                                evidence=[
                                    dict(
                                        phaseAField="content.reference_dois[0]",
                                        sourceArtifact="p",
                                        evidenceText=cq.CONTROL,
                                    )
                                ],
                            ),
                        ),
                    )
                ]
            ),
        )
        self.db.add(
            26,
            "archive",
            "a",
            node("0", "Repository"),
            node("doi", "Identifier", attr_value=cq.CONTROL),
            "archivedAs",
        )
        with patch.object(cq.Check, "roots", autospec=True) as roots:

            def inventory(check):
                """Supply the held repository as a curated target."""
                check.urls = {"0": "https://github.com/example/deep_bucket_lab"}
                return {"0": "0"}

            roots.side_effect = inventory
            r = self.check(26)
            self.assertEqual(r["counts"]["storedArchivePairs"], 0)
            self.assertTrue(r["review"])

    def test_error_isolation(self):
        """A mismatched inventory is technical and leaves independent questions evaluable."""
        self.db.roots = 50
        with patch("builtins.print"):
            rows = cq.evaluate(self.db)
        self.assertEqual(rows[9]["execution"], "technical error")
        self.assertNotIn("outcome", rows[9])
        self.assertEqual(rows[10]["outcome"], "empty")

    def test_report(self):
        """Exercise the CLI boundary with no network or local configuration."""
        config = dict(NEO4J_URI="offline", NEO4J_USER="test", NEO4J_PASSWORD="private-value", NEO4J_DB=cq.DATABASE)
        with TemporaryDirectory() as tmp, patch.object(cq, "OUT", Path(tmp) / "new"), patch.object(
            cq, "configuration", return_value=config
        ), patch.object(cq.GraphDatabase, "driver") as driver, patch("builtins.print"):
            session = driver.return_value.__enter__.return_value.session
            session.return_value.__enter__.return_value = self.db
            self.assertEqual(cq.run(), 0)
            self.assertEqual(session.call_args.kwargs["database"], "multigranularkg")
            self.assertEqual(session.call_args.kwargs["default_access_mode"], cq.READ_ACCESS)
            data = (cq.OUT / "evaluation.json").read_text()
            text = (cq.OUT / "report.md").read_text()
            self.assertNotIn("private-value", data + text)
            self.assertEqual(len(json.loads(data)["questions"]), 26)
            self.assertEqual(text.count("## E-"), 26)

    def test_pin(self):
        """Stop before any competency query on a mixed projection."""
        original = self.db.run

        def drift(query, **params):
            """Simulate one unstamped node."""
            result = original(query, **params)
            if " AS pinned" in query:
                result[0]["pinned"] -= 1
            return result

        with patch.object(self.db, "run", side_effect=drift), self.assertRaisesRegex(ValueError, "PROJECTION"):
            cq.evaluate(self.db)

    def test_model_threshold(self):
        """One paper with two use paths does not reach the publication threshold."""
        model = node("model", "MLModel")
        for key in "ab":
            self.db.add(2, "use", key, node("one", "Paper"), model, "usesModel")
        self.db.add(2, "mention", "m", node("two", "Paper"), model, "mentionsModel")
        self.assertEqual(self.check(2)["outcome"], "empty")
        self.db.add(2, "use", "c", node("two", "Paper"), model, "usesModel")
        result = self.check(2)
        self.assertEqual(result["outcome"], "complete")
        self.assertEqual(result["counts"]["mentionOnlyPaperModelPairs"], 0)

    def test_independent_roles(self):
        """Opposite membership directions collapse while a different resource launches the app."""
        x, y, z = [node(k, "DatasetResource") for k in "xyz"]
        self.db.add(19, "member", "a", x, y, "isMemberOf")
        self.db.add(19, "collection", "b", y, x, "hasMember")
        config = node("conf", "ToolConfiguration", attr_launchURL="https://example.org/app?token=private")
        self.db.add(19, "config", "c", z, config, "hasToolConfig")
        self.assertEqual(self.check(19)["outcome"], "partial")
        self.db.add(19, "launch", "d", config, node("t", "Tool"), "launchesApp")
        path = self.db.paths[q.query(q.QUERIES[19]["launch"])][0]
        path["ns"].insert(0, z)
        path["es"].insert(0, json.loads(self.db.supports["c"]["record"]))
        result = self.check(19)
        self.assertEqual(result["counts"]["resourceCollectionPairs"], 1)
        self.assertEqual(result["outcome"], "complete")
        self.assertNotIn("private", json.dumps(result))

    def test_generation_requires_qualifier(self):
        """A located software reference cannot confirm generation."""
        self.db.add(12, "generation", "g", node("d", "DatasetResource"), node("r", "Repository"), "generatedBy")
        with patch("builtins.print"):
            result = cq.evaluate(self.db)[11]
        self.assertEqual(result["outcome"], "pending review")
        self.assertEqual(result["counts"]["generationPaths"], 1)
        self.assertEqual(result["counts"]["generationLocated"], 1)
        self.assertEqual(result["counts"]["generationSupported"], 0)
        self.assertIn("g", result["assertions"])
        row = self.db.supports["g"]
        entries = json.loads(row["supportJson"])
        entries[0]["record"].update(
            source="d",
            target="r",
            inventoryId="D-17",
            relation="generatedBy",
            internalLineage={"phaseAField": "prov:wasGeneratedBy"},
        )
        row["supportJson"] = json.dumps(entries)
        self.assertEqual(self.check(12)["outcome"], "complete")
        entries[0]["record"]["target"] = "other"
        row["supportJson"] = json.dumps(entries)
        self.assertEqual(self.check(12)["counts"]["generationSupported"], 0)

    def test_mediated_place_partial(self):
        """An unrelated earlier paper cannot displace either side of the witness."""
        paper, dataset = node("z", "Paper"), node("d", "DatasetResource")
        self.db.add(21, "place", "wrong", node("a", "Paper"), node("elsewhere", "NamedPlace"), "studiesPlace")
        self.db.add(21, "place", "right", paper, node("here", "NamedPlace"), "studiesPlace")
        self.db.add(21, "use", "use", paper, dataset, "usesDataset")
        result = self.check(21)
        self.assertEqual(result["outcome"], "partial")
        paths = result["examples"]["datasetsWithMediatedPlace"]
        self.assertEqual([p["edges"] for p in paths], [("use",), ("right",)])
        self.assertEqual(result["assertions"]["right"]["source"], "z")

    def test_coverage_fields(self):
        """Read point and box coordinates, including zeros, directly from the projection."""
        for shape in [
            dict(type="point", east=0, north=12),
            dict(type="box", eastlimit=1, westlimit=0, northlimit=3, southlimit=-2),
        ]:
            self.db = Driver()
            shape.update(projection="WGS84", units="degrees")
            for key in shape:
                self.assertIn(".attr_" + key, q.PROJECTION)
            coverage = node("geo", "SpatialCoverage", **{"attr_" + k: v for k, v in shape.items()})
            self.db.add(21, "geometry", "box", node("d", "DatasetResource"), coverage, "hasSpatialCoverage")
            self.assertEqual(self.check(21)["attributes"]["geo"], {"class": "SpatialCoverage", **shape})

    def test_metric_literals(self):
        """Keep label, original expression and same-occurrence reporter for review."""
        cases = {
            "reported": [0, -1.5, ".82", "≥ 0.8", "<1e-3", "95%", "[0.7, 0.9]", "−2.5 to −1", "0.7–0.9", "85 ± 2%"],
            "missing": [None, "", "not reported"],
            "ambiguous": ["R2 not reported", "R2", "Table 3", "95% CI unavailable", ["0.5", "0.7"]],
        }
        for status, values in cases.items():
            for value in values:
                with self.subTest(value=value):
                    self.db = Driver()
                    metric = node("m", "EvaluationMetric", attr_value=value, attr_label="R2")
                    self.db.add(24, "metric", "eval", metric, node("x", "MLModel"), "evaluates")
                    self.db.add(24, "experiment", "producer", node("exp", "Experiment"), metric, "reportsMetric")
                    result = self.check(24)
                    self.assertEqual(result["outcome"] == "complete", status == "reported")
                    self.assertEqual(bool(result["review"]), status == "ambiguous")
                    self.assertEqual(result["attributes"]["m"]["label"], "R2")
                    self.assertEqual(result["attributes"]["m"].get("value"), value)
                    bucket = {"missing": "missingValues", "reported": "withValue", "ambiguous": "ambiguousValues"}[
                        status
                    ]
                    self.assertEqual([p["edges"] for p in result["examples"][bucket]], [("eval",), ("producer",)])

    def test_github_prose(self):
        """Use assertion-bound GitHub metadata and retain both same-repository paths."""
        repo = node("repo", "Repository")
        for branch, cls in [("function", "Function"), ("algorithm", "Algorithm")]:
            self.db.add(18, branch, branch, repo, node(cls, cls), "describes" + cls)
            e = dict(
                path="README.md",
                startLine=3,
                endLine=4,
                startOffsetInAuthority=0,
                endOffsetInAuthority=19,
                codeOnly=False,
                contentKind="prose",
                evidenceText="private prose",
            )
            self.db.supports[branch].update(
                supportRoutes=["native"],
                supportJson=json.dumps([dict(route="native", record=dict(nativeRecord=dict(boundEvidence=[e])))]),
            )
        self.assertEqual(self.check(18)["outcome"], "complete")
        row = self.db.supports["algorithm"]
        for kind, code in [("complete_documentary_authority", False), ("prose", True), (None, False)]:
            entries = json.loads(row["supportJson"])
            entries[0]["record"]["nativeRecord"]["boundEvidence"][0].update(contentKind=kind, codeOnly=code)
            row["supportJson"] = json.dumps(entries)
            result = self.check(18)
            self.assertTrue(result["review"])
            self.assertEqual(result["outcome"], "partial")
            self.assertEqual(len(result["examples"]["repositoriesForProseReview"]), 2)
            loc = result["assertions"]["algorithm"]["supports"][0]["locations"][0]
            self.assertEqual((loc["path"], loc["startLine"], loc["startOffsetInAuthority"]), ("README.md", 3, 0))
            self.assertEqual((loc.get("contentKind"), loc["codeOnly"]), (kind, code))
            self.assertNotIn("private prose", json.dumps(result))
