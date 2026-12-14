"""Focused offline contracts for the Step 15 Neo4j projection and transaction boundaries."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from src.assembly import neo4j_import as loader
from src.assembly.neo4j_properties import properties

AUTHORITY = dict(file="source.jsonl", sha256="a" * 64, line=1)
CANONICAL = "step14-canonical:g"


def support(route, record, **fields):
    """Make an assembly support with a record location."""
    return dict(route=route, record=record, authority=AUTHORITY, **fields)


def local(family="publications", text="own evidence"):
    """Create a direct deterministic declaration."""
    return support(
        "deterministic",
        dict(
            evidence=dict(
                sourceArtifact=family + "-id",
                sourceLocation="item[1]",
                extractionMethod="deterministic",
                evidenceText=text,
            )
        ),
        family=family,
    )


class Package:
    """A miniature assembly with isolated, canonical, membership and reused records."""

    def __init__(self):
        self.data = {"nodes": {}, "edges": {}}
        self.support = {}
        for key, family in zip("abcd", sorted(loader.FAMILIES)):
            self.data["nodes"][key] = {
                "id": key,
                "class": "Tool",
                "inventoryId": "A-DOM02",
                "attributes": {
                    "label": key,
                    "flag": True,
                    "nested": [{"s": "δ", "v": None}],
                    "id": "attribute",
                },
            }
            self.support["nodes", key] = [local(family, "endpoint " + key)]
        self.data["nodes"][CANONICAL] = {"id": CANONICAL, "class": "Tool", "preferredLabel": "δ tool"}
        self.group = dict(group="g", authority="automatic_prediction", members=["a", "b"])
        self.support["nodes", CANONICAL] = [
            support("canonical", self.group, members={k: self.support["nodes", k] for k in "ab"})
        ]
        for key in "ab":
            self.data["edges"][key] = dict(
                id=key, inventoryId="D-16", source=key, relation="consolidatesTo", target=CANONICAL
            )
            self.support["edges", key] = [support("membership", self.group, member=key, canonical=CANONICAL)]
        for key, (left, right) in enumerate([("a", "c"), ("b", "c"), ("c", "a")]):
            eid = "edge" + str(key)
            self.data["edges"][eid] = dict(
                id=eid, source=left, target=right, relation="hasComponent", inventoryId="C-P34"
            )
            self.support["edges", eid] = [
                local(),
                support(
                    "typed",
                    dict(edge=eid),
                    frame=dict(
                        authority="automatic_prediction", support=[dict(citedEndpoints=[[left], [right]])]
                    ),
                    citations=[dict(original=left, evidence=dict(sourceUnitID="unit", evidenceText="cited"))],
                ),
            ]

    def lookup(self, kind, key):
        """Return only the requested record's supports."""
        return self.support[kind, key]


class Rows(list):
    """Subset of driver result methods used by the verifier."""

    def single(self, strict):
        """Require one result."""
        assert strict and len(self) == 1
        return self[0]

    def consume(self):
        """Consume a schema statement."""


class Session:
    """Model transaction results in memory. No driver or socket is opened."""

    def __init__(self, *, cypher25=False):
        self.stored = {"nodes": {}, "edges": {}}
        self.cypher25 = cypher25
        self.writes = []
        self.constraints = []

    def execute_read(self, fn, *args):
        """Run one managed read."""
        return fn(self, *args)

    def execute_write(self, fn, *args):
        """Roll back simulated records on validation failure."""
        saved = deepcopy(self.stored)
        try:
            return fn(self, *args)
        except Exception:
            self.stored = saved
            raise

    def run(self, query, rows=None):
        """Return physical labels and endpoints separately from properties."""
        if query.startswith("CREATE CONSTRAINT"):
            self.writes.append(query)
            entity = "NODE" if "-[" not in query else "RELATIONSHIP"
            constraint = "UNIQUENESS" if entity == "NODE" else "RELATIONSHIP_UNIQUENESS"
            self.constraints.append(
                dict(
                    type=f"{entity}_PROPERTY_UNIQUENESS" if self.cypher25 else constraint,
                    entityType=entity,
                    labelsOrTypes=[query.split("`")[1]],
                    properties=["id"],
                )
            )
            return Rows()
        if query.startswith("SHOW CONSTRAINTS"):
            return self.constraints
        for kind, prefix in loader.SCANS.items():
            if query == prefix + "RETURN count(*) AS n":
                return Rows([dict(n=len(self.stored[kind]))])
            if query == prefix + loader.RETURNS[kind]:
                return self.stored[kind].values()
        if query.startswith("UNWIND $rows"):
            self.writes.append(query)
            assert "ON CREATE SET" in query and "ON MATCH" not in query
            results = []
            for props in rows:
                if "MERGE (n:" in query:
                    kind = "nodes"
                    actual = dict(labels=[query.split("`")[1]], props=props)
                else:
                    kind = "edges"
                    if not {props["source"], props["target"]} <= self.stored["nodes"].keys():
                        continue
                    actual = dict(
                        source=props["source"],
                        predicate=query.split("`")[5],
                        target=props["target"],
                        props=props,
                    )
                results.append(self.stored[kind].setdefault(props["id"], actual))
            return results
        nodes = list(self.stored["nodes"].values())
        edges = list(self.stored["edges"].values())
        if "UNWIND n.sourceFamilies" in query:
            return [dict(family=f) for n in nodes for f in n["props"].get("sourceFamilies", [])]
        if "NOT (n)--()" in query:
            incident = {e[k] for e in edges for k in ("source", "target")}
            return [dict(id=k) for k in self.stored["nodes"] if k not in incident]
        if "MATCH (m)-[r:consolidatesTo]" in query:
            return [
                dict(member=e["source"], canonical=e["target"])
                for e in edges
                if e["predicate"] == "consolidatesTo"
            ]
        if "'typed' IN r.supportRoutes" in query:
            return Rows([dict(n=sum("typed" in e["props"]["supportRoutes"] for e in edges))])
        raise AssertionError(query)


class Neo4jContracts(TestCase):
    """Exercise projection, resume, rollback and verification with synthetic data."""

    def setUp(self):
        """Use an isolated driver substitute for each contract."""
        self.package = Package()
        self.graph = self.package.data
        self.session = Session()
        self.enterContext(redirect_stdout(StringIO()))

    def project(self, kind, key):
        """Read the projected property map."""
        return properties(self.package, kind, self.graph[kind][key])

    def run_action(self, action="import"):
        """Call the import/verification code without connecting."""
        return loader.run(self.session, self.package, self.graph, action)

    def test_lossless_properties_and_separate_sources(self):
        """Do not flatten nested values or copy endpoint evidence to relationships."""
        node = self.project("nodes", "a")
        self.assertEqual(node["id"], "a")
        self.assertEqual(node["attr_id"], "attribute")
        self.assertIs(node["attr_flag"], True)
        self.assertEqual(json.loads(node["recordJson"]), self.graph["nodes"]["a"])
        edge = self.project("edges", "edge0")
        self.assertEqual(edge["evidenceTexts"], ["own evidence", "cited"])
        self.assertEqual(json.loads(edge["supportJson"]), self.package.lookup("edges", "edge0"))
        self.assertNotIn("endpoint a", edge["supportJson"])
        self.assertEqual(json.loads(edge["assemblyRef"]), [str(loader.PACKAGE), "edges", "edge0"])
        self.assertEqual(self.project("nodes", CANONICAL)["preferredLabel"], "δ tool")
        self.assertNotIn("evidenceTexts", self.project("edges", "a"))
        self.assertNotIn("members", json.loads(self.project("nodes", CANONICAL)["supportJson"])[0])

    def test_native_and_label_evidence(self):
        """Keep all evidence bindings on a relabeled, source-local occurrence."""
        span = [["github", "repo", "revision", "README.md", None, "hash"], 1, 7, "hash"]
        native = support(
            "native",
            dict(nativeRecord=dict(boundEvidence=[dict(evidenceText="source", sourceUnitID="unit")])),
            spans=[span],
        )
        label = support(
            "label",
            dict(disposition="refine_preferred_label"),
            citations={"E1": dict(evidence=dict(evidenceText="label"))},
        )
        self.package.support["nodes", "a"] = [native, label]
        props = self.project("nodes", "a")
        self.assertEqual(props["sourceFamilies"], ["github"])
        self.assertEqual(props["sourceIds"], ["repo"])
        self.assertEqual(props["evidenceTexts"], ["source", "label"])
        self.assertEqual(props["extractionMethods"], ["LLM", "refine_preferred_label"])
        self.assertEqual(json.loads(props["supportJson"]), [native, label])

    def test_vocabulary_null_and_derived_bindings(self):
        """Keep empty evidence, structured metadata, explicit vocabulary and paired evidence."""
        declaration = local("hydroshare", "")
        declaration["locator"] = dict(source=dict(state="null", value=None))
        self.package.support["nodes", "a"] = [declaration]
        props = self.project("nodes", "a")
        self.assertEqual(props["evidenceTexts"], [""])
        self.assertEqual(json.loads(props["locatorJson"]), declaration["locator"])
        seed = dict(schemeID="purpose", schemeVersion="1.0", extractionMethod="controlled_vocabulary_seed")
        self.package.support["nodes", "b"] = [
            support("vocabulary", dict(nativeRecord=seed), vocabulary=AUTHORITY)
        ]
        props = self.project("nodes", "b")
        self.assertEqual(props["vocabularyAuthority"], AUTHORITY["file"])
        self.assertNotIn("evidenceTexts", props)
        span = [["publications", "doc"], 0, 2, "digest"]
        pair = dict(discourseEvidence=dict(evidenceText="aa"), entityEvidence=dict(evidenceText="a"))
        derived = support(
            "derived",
            dict(rule="D26-discourse", evidence=[pair]),
            spans=[dict(discourse=span, entity=span)],
            binding=dict(originalEdgeID="original"),
        )
        self.package.support["edges", "edge0"] = [derived]
        props = self.project("edges", "edge0")
        self.assertEqual(props["sourceIds"], ["doc"])
        self.assertEqual(props["evidenceTexts"], ["aa", "a"])
        self.assertEqual(json.loads(props["supportJson"])[0]["binding"], derived["binding"])

    def test_batches_restart_and_read_only_verification(self):
        """A partial same-package load resumes and a second complete load adds nothing."""
        with patch.object(loader, "BATCH_ROWS", 2):
            batches = list(loader.batches(self.package, self.graph, "nodes", set()))
        self.assertEqual([len(b) for _, b in batches], [2, 2, 1])
        self.session.execute_write(loader.write_batch, "nodes", *batches[0])
        self.assertEqual(self.run_action()["added"], dict(nodes=3, edges=5))
        self.assertEqual(self.run_action()["added"], dict(nodes=0, edges=0))
        before = list(self.session.writes)
        result = self.run_action("verify")
        self.assertEqual(result, dict(families=sorted(loader.FAMILIES), isolated=1, canonicals=1, reused=3))
        self.assertEqual(self.session.writes, before)

    def test_conflicting_data_rejected_before_any_write(self):
        """Compare real labels, properties, directions and versions independently of ID."""
        self.run_action()
        saved = deepcopy(self.session.stored)
        before = list(self.session.writes)
        for field, value in [("source", "b"), ("target", "a"), ("predicate", "other"), ("props", {})]:
            self.session.stored = deepcopy(saved)
            self.session.stored["edges"]["edge0"][field] = value
            with self.assertRaises(loader.ImportFailure):
                self.run_action()
        for field, value in [("assemblyManifestSha256", "different"), ("id", "unknown"), ("attr_flag", 1)]:
            self.session.stored = deepcopy(saved)
            self.session.stored["nodes"]["a"]["props"][field] = value
            with self.assertRaises(loader.ImportFailure):
                self.run_action()
        self.session.stored = deepcopy(saved)
        self.session.stored["nodes"]["a"]["labels"].append("Foreign")
        with self.assertRaises(loader.ImportFailure):
            self.run_action()
        self.assertEqual(before, self.session.writes)

    def test_missing_endpoint_and_missing_record(self):
        """A partial write rolls back and an incomplete graph cannot pass verification."""
        self.run_action()
        del self.session.stored["edges"]["edge0"]
        with self.assertRaisesRegex(loader.ImportFailure, "Missing edges"):
            self.run_action("verify")
        del self.session.stored["edges"]["edge1"]
        del self.session.stored["nodes"]["b"]
        with self.assertRaisesRegex(loader.ImportFailure, "Incomplete batch"):
            self.session.execute_write(
                loader.write_batch,
                "edges",
                ("Tool", "hasComponent", "Tool"),
                [self.project("edges", k) for k in ("edge0", "edge1")],
            )
        self.assertNotIn("edge0", self.session.stored["edges"])

    def test_configuration_and_pin_fail_closed(self):
        """Use synthetic settings only and fail before driver creation on manifest drift."""
        with tempfile.TemporaryDirectory() as folder:
            env = Path(folder) / ".env"
            env.write_text(
                'NEO4J_URI=local\nNEO4J_USER=test\nexport NEO4J_PASSWORD="fixture"\nNEO4J_DB=multigranularkg\n'
            )
            self.assertEqual(loader.configuration({"NEO4J_USER": "process"}, env)["NEO4J_USER"], "process")
            with self.assertRaises(loader.ImportFailure):
                loader.configuration({"NEO4J_DB": "other"}, env)
        self.assertEqual(loader.PACKAGE.name, "v2")
        with patch.object(loader, "sha256_file", return_value="bad"), patch(
            "sys.argv", ["test", "import"]
        ), patch.object(loader.GraphDatabase, "driver") as driver, self.assertRaises(SystemExit):
            loader.main()
        driver.assert_not_called()

    def test_explicit_database_and_credential_redaction(self):
        """Even a failing driver must not leak connection details through CLI messages."""
        config = dict(
            NEO4J_URI="fake", NEO4J_USER="user", NEO4J_PASSWORD="test-only", NEO4J_DB=loader.DATABASE
        )
        with (
            patch.object(loader, "sha256_file", return_value=loader.MANIFEST),
            patch.object(loader, "Assembly") as reader,
            patch.object(loader, "records", return_value=self.graph),
            patch.object(loader, "configuration", return_value=config),
            patch.object(loader.GraphDatabase, "driver") as factory,
            patch("sys.argv", ["test", "verify"]),
        ):
            session = factory.return_value.__enter__.return_value.session
            session.side_effect = RuntimeError(config["NEO4J_PASSWORD"])
            with self.assertRaises(SystemExit) as failure:
                loader.main()
            reader.assert_called_once_with(Path("var/study2_step15/assembly/v2"))
            self.assertEqual(session.call_args.kwargs["database"], "multigranularkg")
            self.assertEqual(session.call_args.kwargs["default_access_mode"], loader.READ_ACCESS)
            self.assertNotIn(config["NEO4J_PASSWORD"], str(failure.exception))

    def test_constraint_formats_on_import_and_verify(self):
        """Both Cypher 5 and 25 report usable node and relationship uniqueness."""
        for version in (5, 25):
            with self.subTest(cypher=version):
                self.session = Session(cypher25=version == 25)
                self.run_action()
                self.run_action("verify")

    def test_nonqualifying_constraints(self):
        """One invalid row cannot cover an expected stable-ID constraint."""
        loader.schema(self.session, self.graph, True)
        original = self.session.constraints
        for change in (
            dict(type="NODE_PROPERTY_EXISTENCE"),
            dict(type="RELATIONSHIP_PROPERTY_UNIQUENESS"),
            dict(entityType="RELATIONSHIP"),
            dict(labelsOrTypes=["Other"]),
            dict(labelsOrTypes=["Tool", "Other"]),
            dict(properties=["other"]),
            dict(properties=["id", "other"]),
        ):
            with self.subTest(change=change):
                self.session.constraints = [dict(original[0], **change), *original[1:]]
                with self.assertRaisesRegex(loader.ImportFailure, "Missing stable-ID constraints"):
                    loader.schema(self.session, self.graph, False)

    def test_missing_constraints_or_member_traversal_fail(self):
        """Verification must inspect constraints and the canonical member path."""
        self.run_action()
        constraints = self.session.constraints
        self.session.constraints = []
        with self.assertRaisesRegex(loader.ImportFailure, "constraints"):
            self.run_action("verify")
        self.session.constraints = constraints
        del self.package.support["nodes", CANONICAL][0]["members"]["a"]
        with self.assertRaisesRegex(loader.ImportFailure, "membership mismatch"):
            self.run_action("verify")

    def test_byte_bound_and_order(self):
        """Input order cannot change batches and individual records are never split."""
        graph = dict(self.graph, nodes=dict(reversed(list(self.graph["nodes"].items()))))
        with patch.object(loader, "BATCH_BYTES", 1):
            batches = list(loader.batches(self.package, graph, "nodes", {"b"}))
        self.assertEqual([batch[0]["id"] for _, batch in batches], sorted(set(graph["nodes"]) - {"b"}))
        self.assertTrue(all(len(batch) == 1 for _, batch in batches))
