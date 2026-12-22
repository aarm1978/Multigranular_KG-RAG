"""Study 2 Step 17.2. Read-only directed searches over the accepted navigation graph."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
import re
import tempfile

import yaml

from src.assembly import Assembly, sha256_file
from src.assembly.neo4j_properties import NAVIGATION, evidence_items, provenance_properties
from src.evaluation import step16_queries as cq

OUT = Path("results/metrics/fact_recoverability")
LOCAL = Path("var/study2_step17/fact_recoverability")
CQ = OUT.parent / "competency_questions"
ONTOLOGY = Path("src/ontology/ontology_spec.yaml")
PROTOCOL = Path("docs/study2_step17_2_fact_recoverability_v1.md")
READBACK = Path("var/study2_step16/competency-questions/review_e12_e18.txt")
SNAPSHOT = "f246e3a5ff8cf0652b8e70ac09210da9ba1bf58181f58b9513d1ffd0b934704b"
PINS = {
    PROTOCOL: "e8c11c34bd133b0d6bff7f517d39baade40d4f08de5d4de939d3a77b5bb9524e",
    ONTOLOGY: "6df101620e6931195b1fe5eb665ff15293f702004ca155c3cdba65d63c2dd2b5",
    NAVIGATION.path / "manifest.json": "51a8e054c7d8acc62c833fb7269772badacd00c0a9102731add7dd3b4630dbe3",
    CQ / "reviewed.json": "1e17762f3b1a2ef8a0d832348506cc8f6d775310bac2f2f856a08841abaa1dd3",
    CQ / "README.md": "c9db447693d2fb3054680e68f7e1ddb341fe22d6a02f695b14e4bdfc521ac8e9",
}
# Each triple is a minimal synthetic assertion. Repeated role names denote one node.
ROLES = {
    "p": "Paper",
    "m": "Method",
    "f": "Finding",
    "q": "ResearchProblem",
    "h": "Hypothesis",
    "t": "Method",
    "c": "Claim",
    "d": "DatasetResource",
    "b": "DatasetResource",
    "r": "Repository",
    "w": "DocumentationPage",
    "u": "Tool",
    "x": "DatasetMention",
    "e": "Experiment",
}
WITNESS = [
    "p reports m, p reports f, m produces f",
    "p reports m, p reports q, p reports f, m resolves q, m produces f",
    "p reports h, p reports t, p reports f, p reports c, h testedBy t, t produces f, f supports c",
    "p usesDataset d",
    "d generatedBy r",
    "d derivedFrom b",
    "w describesTool u, u implementedBy r",
    "p reports m, r implementsMethod m",
]
IDS = dict(
    reports="C-P05",
    resolves="C-P06",
    produces="C-P07",
    testedBy="C-P08",
    supports="C-P09",
    usesDataset="C-P20",
    generatedBy="D-17",
    derivedFrom="C-D14",
    describesTool="C-DC07",
    describes="D-24",
    documentedBy="D-25",
    implementedBy="D-22",
    implementsMethod="C-C16",
    consolidatesTo="D-16",
)
UNITS = ["p m f", "p q m f", "p h t f c", "p d", "d r", "d b", "w u r", "p m r"]
NOTES = [
    "E-01 requires only Method ownership. Here the same paper must also report the Finding.",
    "Both owned branches must share a Method. Combinations cannot establish which finding resolved a problem.",
    "E-13 permits independent branches and Claim supporters. Here one owned tester must produce the supporting Finding. Confirmation is undetermined.",
    "E-06 use only. DatasetMention remains unresolved. Citation cannot substitute for use.",
    "E-12 counts stored generation assertions. Only explicit generation metadata or an exact reviewed witness confirms generation. Execution remains unverified.",
    "Direct distinct datasets only. Qualifiers can overlap. D-27 isVersionOf applies to computational models. C-D14 has no separate versionedFrom predicate.",
    "E-05/E-10 require a documented Tool with implementation at a curated GitHub root. External links cannot establish curated implementation.",
    "E-03 requires the identical Method. Tool implementation cannot substitute for a repository implementing that Method.",
]
QUALIFIERS = {
    "dcterms:isVersionOf": "version",
    "prov:wasRevisionOf": "revision",
    "dcterms:isFormatOf": "format",
    "prov:wasDerivedFrom": "derivation",
}


def require(ok: bool, reason: str):
    """Abort on technical drift rather than emitting an empirical zero."""
    if not ok:
        raise ValueError(reason)


def schema() -> dict:
    """Validate all operational directions and alternative witnesses against the YAML."""
    relations = {r["id"]: r for r in yaml.safe_load(ONTOLOGY.read_bytes())["relations"]}
    checks = WITNESS + [
        "w describes u, u documentedBy w, p usesDataset x, p reports e, h testedBy e, e produces f"
    ]
    for text in checks:
        for triple in text.split(", "):
            a, r, b = triple.split()
            spec = relations[IDS[r]]
            require(spec["name"] == r, "predicate drift")
            for k, role in (("domain", a), ("range", b)):
                val = spec[k]
                require(ROLES[role] in (val if isinstance(val, list) else [val]), "signature drift")
    bridge = relations["D-16"]
    require(
        bridge["name"] == "consolidatesTo"
        and bridge["domain"] == "owl:Thing"
        and {"Paper", "Tool", "Repository", "DatasetResource"} <= set(bridge["range"]),
        "identity schema",
    )
    require(
        relations["D-27"]["domain"] == relations["D-27"]["range"] == "ComputationalModel", "model version"
    )
    return IDS


def located(s: dict, edge: dict) -> bool:
    """Require a bound source and locator, or an exact membership decision pointer."""
    if s["route"] == "membership":
        ref = s["authority"]
        return (
            s["member"] == edge["source"]
            and s["canonical"] == edge["target"]
            and s["member"] in s["record"]["members"]
            and bool(ref.get("file") and ref.get("sha256") and ref.get("line"))
        )
    for item in evidence_items(s):
        if (
            any(
                item.get(k)
                for k in (
                    "sourceArtifactID",
                    "sourceArtifact",
                    "canonicalPaperID",
                    "pageUrl",
                    "canonicalArtifactID",
                )
            )
            and any(
                item.get(k)
                for k in ("sourceUnitID", "phaseAField", "sourceLocation", "sourcePath", "lineStart")
            )
            and item.get("valid") is not False
        ):
            return True
    return False


def explicit(s: dict, edge: dict) -> bool:
    """Apply E-12's structured generation test independently of prose review."""
    if s["route"] != "deterministic":
        return False
    r = s["record"]
    ev = r["evidence"]
    return (
        all(r.get(k) == edge[k] for k in ("source", "target", "inventoryId", "relation"))
        and (r.get("internalLineage") or {}).get("phaseAField") in ("generatedBy", "prov:wasGeneratedBy")
        and bool(
            str(ev.get("evidenceText") or "").strip()
            and ev.get("sourceArtifact")
            and ev.get("sourceLocation")
        )
    )


class Search:
    """Keep local directed edge alternatives apart until a complete witness is evaluated."""

    def __init__(self, graph: dict, lookup, roots: set, reviewed=None):
        """Index only protocol assertions and one-hop accepted memberships."""
        self.nodes = {n["id"]: n for n in graph["nodes"]}
        self.edges = {}
        self.out = defaultdict(lambda: defaultdict(list))
        self.members = {}
        self.support = lookup
        self.reviewed = reviewed
        self.trace = lru_cache(None)(self.trace)
        self.results = {}
        self.private = {}
        self.prefixes = {}
        self.checks = {}
        for edge in graph["edges"]:
            r = edge["relation"]
            if r not in IDS or edge.get("inventoryId") != IDS[r]:
                continue
            a, b, i = edge["source"], edge["target"], edge["id"]
            require(i not in self.edges and a in self.nodes and b in self.nodes, "invalid assertion")
            self.edges[i] = edge
            self.out[r][a].append((b, i))
            if r == "consolidatesTo" and self.kind(a) in ("Tool", "Repository", "DatasetResource", "Paper"):
                require(a not in self.members and self.kind(a) == self.kind(b), "identity drift")
                self.members[a] = (b, i)
        require(not any(b in self.members for b, _ in self.members.values()), "non-direct membership")
        self.roots = {self.key(x): x for x in sorted(roots)}
        require(len(self.roots) == len(roots), "curated root collision")

    def kind(self, x):
        """Return the physical node class."""
        return self.nodes[x]["class"]

    def key(self, x):
        """Resolve exactly one accepted membership."""
        return self.members.get(x, (x, None))[0]

    def links(self, r, a, b):
        """Enumerate directed paths including parallel assertions."""
        return [
            (x, y, i)
            for x, targets in self.out[r].items()
            if self.kind(x) == a
            for y, i in targets
            if self.kind(y) in b.split()
        ]

    def lookup(self, kind, i):
        """Collapse identical supports without merging different assertion roles."""
        unique = {}
        for row in self.support(kind, i):
            unique[json.dumps(row, sort_keys=True)] = row
        return list(unique.values())

    def trace(self, i):
        """Cache only locator availability. Lookup errors propagate."""
        return any(located(s, self.edges[i]) for s in self.lookup("edges", i))

    def compare(self, n, **counts):
        """Collect counts with the exact Step 16 branch units."""
        self.checks[f"E-{n:02}"] = counts

    def record(self, n, entries, paths, branches, population=None):
        """Select one coherent witness per tuple and partition entry anchors."""
        name = f"FR-{n:02}"
        anchor = 1 if n == 7 else 0
        local = set()
        best = {}
        mediated = set()
        exact = set()
        confirmed = set()
        for roles, ids in paths:
            local.add(roles)
            logical = tuple(map(self.key, roles))
            # Discourse ownership stays physical. Cross-artifact counts use referents.
            key = logical if n in (4, 5, 6, 7) else roles
            bridge = {self.members[x][1] for x in roles if x in self.members and n in (4, 5, 6, 7)}
            edges = tuple(sorted(set(ids) | bridge))
            if n == 7 or n == 8:
                left, right = map(self.edges.get, ids[:2])
                same = (left["source"] if left["relation"] == "documentedBy" else left["target"]) == (
                    right["source"] if n == 7 else right["target"]
                )
                (exact if same else mediated).add(key)
            found = sum(self.trace(i) for i in edges)
            rank = 2 if found == len(edges) else int(found > 0)
            verified = n == 5 and (
                ids[0] == self.reviewed
                or any(explicit(s, self.edges[ids[0]]) for s in self.lookup("edges", ids[0]))
            )
            if verified:
                confirmed.add(key)
            candidate = (rank, verified, edges, roles)
            if key not in best or candidate > best[key]:
                best[key] = candidate
        complete = {k[anchor] for k in best}
        require(complete <= entries, "anchor drift")
        counts = Counter(x[0] for x in best.values())
        coverage = dict(eligible=len(entries), complete=len(complete), incomplete=len(entries - complete))
        node_class = {"p": "Paper", "d": "DatasetResource", "u": "Tool"}[UNITS[n - 1].split()[anchor]]
        curated = {
            self.key(x) if n in (4, 5, 6, 7) else x
            for x, node in self.nodes.items()
            if node["class"] == node_class and node.get("curationStatus") == "curated"
        }
        coverage.update(
            curatedEntry=len(curated & entries),
            otherEntry=len(entries - curated),
            curatedComplete=len(curated & complete),
            otherComplete=len(complete - curated),
        )
        if population is not None:
            coverage.update(independentPopulation=len(population), missingEntry=len(population - entries))
        if n not in (5, 6):
            coverage["fraction"] = len(complete) / len(entries) if entries else None
            if not entries:
                coverage["reason"] = "no eligible anchors"
        if n in (7, 8):
            branches.update(exactJoinTuples=len(exact), alignmentOnlyTuples=len(mediated - exact))
        trace = dict(
            full=counts[2],
            partial=counts[1],
            none=counts[0],
            unassessed=0,
            fullFraction=counts[2] / len(best) if best else None,
        )
        if not best:
            trace["reason"] = "no qualifying tuples"
        self.results[name] = dict(
            status="executed",
            representation="full",
            witness=WITNESS[n - 1],
            roles=UNITS[n - 1],
            anchor=UNITS[n - 1].split()[anchor],
            anchors=coverage,
            physicalTuples=len(local),
            logicalTuples=len({tuple(map(self.key, t)) for t in local}),
            tuples=len(best),
            branches=branches,
            traceability=trace,
            semantics=dict(confirmed=len(confirmed), unreviewed=len(best) - len(confirmed), inconclusive=0),
            limits=NOTES[n - 1],
        )
        self.private[name] = [
            dict(
                key=k,
                roles=v[3],
                assertions=v[2],
                trace=["none", "partial", "full"][v[0]],
                confirmed=k in confirmed,
            )
            for k, v in sorted(best.items())
        ]

    def discourse(self):
        """Require direct ownership for each role and intersect branches on physical IDs."""
        owns = defaultdict(list)
        for p, targets in self.out["reports"].items():
            if self.kind(p) == "Paper":
                for x, i in targets:
                    owns[p, x].append(i)
        methods = self.links("reports", "Paper", "Method")
        entry = {p for p, _, _ in methods}
        if methods:
            p, m, i = min(methods)
            self.prefixes["FR-08"] = dict(roles=(p, m), assertions=(i,))
        papers = {x for x in self.nodes if self.kind(x) == "Paper"}
        findings = []
        problems = []
        chains = []
        for p, m, i in methods:
            for f, j in self.out["produces"].get(m, []):
                if self.kind(f) == "Finding":
                    chains.append((p, m, f))
                    for k in owns.get((p, f), []):
                        findings.append(((p, m, f), (i, j, k)))
            for q, j in self.out["resolves"].get(m, []):
                if self.kind(q) == "ResearchProblem":
                    for k in owns.get((p, q), []):
                        problems.append(((p, q, m), (i, j, k)))
        self.compare(
            1,
            methodPaths=len(methods),
            chainPaths=len(chains),
            completePapers=len({self.key(p) for p, _, _ in chains}),
        )
        self.record(
            1,
            entry,
            findings,
            dict(
                methodPaths=len(methods),
                producingPaths=len(chains),
                missingFindingOwnership=len({t for t in chains if t[:1] + t[2:] not in owns}),
            ),
            papers,
        )
        by_method = defaultdict(list)
        for (p, m, f), ids in findings:
            by_method[p, m].append((f, ids))
        shared = {(p, m) for (p, q, m), _ in problems if (p, m) in by_method}
        combinations = [
            ((p, q, m, f), ids + other)
            for (p, q, m), ids in problems
            for f, other in by_method.get((p, m), [])
        ]
        self.record(
            2,
            entry,
            combinations,
            dict(
                resolvingTuples=len({t for t, _ in problems}),
                producingTuples=len({t for t, _ in findings}),
                sharedMethods=len({m for _, m in shared}),
                papersWithBothBranches=len({t[0] for t, _ in problems} & {t[0] for t, _ in findings}),
            ),
            papers,
        )

        hypotheses = self.links("reports", "Paper", "Hypothesis")
        tests = []
        tested = set()
        produced = set()
        complete = []
        claim_links = set()
        for p, h, i in hypotheses:
            for t, j in self.out["testedBy"].get(h, []):
                if self.kind(t) not in ("Method", "Experiment"):
                    continue
                tests.append(self.key(p))
                for k in owns.get((p, t), []):
                    tested.add((p, h, t))
                    for f, l in self.out["produces"].get(t, []):
                        if self.kind(f) != "Finding":
                            continue
                        for u in owns.get((p, f), []):
                            produced.add((p, h, t, f))
                            self.prefixes.setdefault(
                                "FR-03", dict(roles=(p, h, t, f), assertions=(i, j, k, l, u))
                            )
                            for c, v in self.out["supports"].get(f, []):
                                if self.kind(c) == "Claim":
                                    claim_links.add((p, h, t, f, c))
                                    for w in owns.get((p, c), []):
                                        complete.append(((p, h, t, f, c), (i, j, k, l, u, v, w)))
        supporters = [
            self.key(p)
            for (p, x), es in owns.items()
            if self.kind(x) in ("Finding", "Claim")
            for c, _ in self.out["supports"].get(x, [])
            if c != x and self.kind(c) == "Claim"
            for _ in es
            for _ in owns.get((p, c), [])
        ]
        self.compare(
            13,
            testPaths=len(tests),
            supportPaths=len(supporters),
            papersTestingHypotheses=len(set(tests)),
            papersSupportingClaims=len(set(supporters)),
            completePapers=len(set(tests) & set(supporters)),
        )
        self.record(
            3,
            {p for p, _, _ in hypotheses},
            complete,
            dict(
                ownedHypotheses=len({(p, h) for p, h, _ in hypotheses}),
                ownedTesterPrefixes=len(tested),
                ownedFindingPrefixes=len(produced),
                claimExtensionsBeforeOwnership=len(claim_links),
                papersWithTester=len({t[0] for t in tested}),
                papersWithFinding=len({t[0] for t in produced}),
            ),
            papers,
        )

        implementations = self.links("implementsMethod", "Repository", "Method")
        repo = defaultdict(list)
        for r, m, i in implementations:
            repo[m].append((r, i))
        paths = [((p, m, r), (i, j)) for p, m, i in methods for r, j in repo.get(m, [])]
        self.compare(
            3,
            implementationPaths=len(implementations),
            chainPaths=len(paths),
            completeRepositories=len({self.key(t[2]) for t, _ in paths}),
        )
        self.record(
            8,
            entry,
            paths,
            dict(
                reportedMethods=len({m for _, m, _ in methods}),
                implementingRepositories=len({self.key(r) for r, _, _ in implementations}),
                implementedMethods=len(repo),
                sharedMethods=len(set(repo) & {m for _, m, _ in methods}),
                connectedRepositories=len({self.key(t[2]) for t, _ in paths}),
            ),
            papers,
        )

    def datasets(self):
        """Keep mentions, resource uses, generation and qualified lineage separate."""
        data = "DatasetResource"
        use = self.links("usesDataset", "Paper", data)
        mentions = self.links("usesDataset", "Paper", "DatasetMention")
        entry = {self.key(p) for p, _, _ in use + mentions}
        paths = [((p, d), (i,)) for p, d, i in use]
        self.compare(
            6, usePaths=len(use), paperDatasetUses=len({(self.key(p), self.key(d)) for p, d, _ in use})
        )
        resource_roots = {
            self.key(x)
            for x, v in self.nodes.items()
            if v["class"] == data and v.get("curationStatus") == "curated"
        }
        used = {self.key(d) for _, d, _ in use}
        self.record(
            4,
            entry,
            paths,
            dict(
                resourceReferents=len(used),
                resourceReferentsWithCuratedRoot=len(used & resource_roots),
                unresolvedMentionPairs=len({(p, m) for p, m, _ in mentions}),
                papersWithMentions=len({self.key(p) for p, _, _ in mentions}),
                curatedResourceTargets=len(
                    {d for _, d, _ in use if self.nodes[d].get("curationStatus") == "curated"}
                ),
            ),
            {self.key(x) for x in self.nodes if self.kind(x) == "Paper"},
        )
        datasets = {self.key(x) for x in self.nodes if self.kind(x) == data}
        generation = self.links("generatedBy", data, "Repository")
        repos = {self.key(r) for _, r, _ in generation}
        if self.reviewed:
            require(self.reviewed in {i for _, _, i in generation}, "review witness mismatch")
        self.compare(
            12,
            generationPaths=len(generation),
            repositoriesWithGenerationAssertions=len(repos),
            generationSupported=sum(
                any(explicit(s, self.edges[i]) for s in self.lookup("edges", i)) for _, _, i in generation
            ),
        )
        self.record(
            5,
            {self.key(d) for d, _, _ in generation},
            [((d, r), (i,)) for d, r, i in generation],
            dict(
                repositories=len(repos),
                curatedRepositoryReferents=len(repos & self.roots.keys()),
                outsideCuratedRoots=len(repos - self.roots.keys()),
            ),
            datasets,
        )
        lineage = self.links("derivedFrom", data, data)
        paths = []
        qualifiers = defaultdict(set)
        families = defaultdict(set)
        for d, b, i in lineage:
            pair = self.key(d), self.key(b)
            if pair[0] == pair[1]:
                continue
            paths.append(((d, b), (i,)))
            original = set()
            for s in self.lookup("edges", i):
                q = s["record"].get("attributes", {}).get("predicateQName")
                if q:
                    original.add(q)
                if s.get("family"):
                    families[pair].add(s["family"])
                for item in evidence_items(s):
                    if item.get("artifactFamily"):
                        families[pair].add(item["artifactFamily"])
            for q in original:
                qualifiers[pair].add(QUALIFIERS.get(q, "other"))
            if not original:
                qualifiers[pair].add("unspecified")
        counts = {
            q: sum(q in group for group in qualifiers.values())
            for q in (*QUALIFIERS.values(), "unspecified", "other")
        }
        counts.update(
            multipleQualifiers=sum(len(g) > 1 for g in qualifiers.values()),
            hydroshareOnly=sum(families[k] == {"hydroshare"} for k in qualifiers),
            crossFamilyEvidence=sum(len(families[k]) > 1 for k in qualifiers),
            unknownFamily=sum(not families[k] for k in qualifiers),
            sameReferentExcluded=len(lineage) - len(paths),
        )
        self.record(6, {self.key(t[0]) for t, _ in paths}, paths, counts, datasets)
        for row in self.private["FR-06"]:
            row["qualifiers"] = sorted(qualifiers[row["key"]])

    def tools(self):
        """Normalize stored direction while retaining both sides of each identity join."""
        doc = self.links("describesTool", "DocumentationPage", "Tool") + self.links(
            "describes", "DocumentationPage", "Tool"
        )
        inverse = self.links("documentedBy", "Tool", "DocumentationPage")
        implementations = self.links("implementedBy", "Tool", "Repository")
        by_tool = defaultdict(list)
        for t, r, j in implementations:
            by_tool[self.key(t)].append((t, r, j))
        paths = []
        entry = set()
        external = set()
        outside = set()
        external_paths = []
        physical = set()
        for w, u, i in doc + [(w, u, i) for u, w, i in inverse]:
            tool = self.key(u)
            entry.add(tool)
            for t, r, j in by_tool.get(tool, []):
                root = self.roots.get(self.key(r))
                if root is None:
                    external.add(tool)
                    external_paths.append(
                        ((w, u, r), (i, j) + ((self.members[t][1],) if t in self.members else ()))
                    )
                    outside.add((w, tool, self.key(r)))
                    continue
                bridges = tuple(self.members[x][1] for x in (t, root) if x in self.members)
                paths.append(((w, u, r), (i, j) + bridges))
                physical.add((w, u, t, r))
        linked = {self.key(t[1]) for t, _ in paths}
        for n in (5, 10):
            self.compare(
                n,
                descriptionPaths=len(doc),
                inversePaths=len(inverse),
                implementationPaths=len(implementations),
                curatedRoots=len(self.roots),
                H=len(entry),
                L=len(linked),
                HminusL=len(entry - linked),
            )
        self.record(7, external, external_paths, {})
        self.private["external"] = self.private.pop("FR-07")
        extra = self.results.pop("FR-07")
        self.record(
            7,
            entry,
            paths,
            dict(
                externalOnlyTools=len(external - linked),
                externalTuples=len(outside),
                toolsWithoutImplementation=len(entry - linked - external),
                physicalJoinCombinations=len(physical),
                curatedRoots=len(self.roots),
            ),
            {self.key(x) for x in self.nodes if self.kind(x) == "Tool"},
        )

        self.results["FR-07"]["outsideCuratedRoots"] = {
            k: extra[k] for k in ("tuples", "physicalTuples", "traceability", "semantics")
        }

    def run(self):
        """Execute all eight patterns without mutating the graph."""
        self.discourse()
        self.datasets()
        self.tools()
        return dict(sorted(self.results.items()))


def evaluate():
    """Verify inputs, read the accepted graph once and reconcile historical branch units."""
    pins = dict(PINS)
    for path, digest in pins.items():
        require(sha256_file(path) == digest, "input drift: " + path.name)
    signatures = schema()
    review = json.loads((CQ / "reviewed.json").read_bytes())
    observations = CQ / "observations.json"
    require(sha256_file(observations) == review["observationsSha256"], "observations drift")
    original = json.loads(observations.read_bytes())
    pins.update(
        {
            observations: review["observationsSha256"],
            Path(original["protocol"]): original["protocolSha256"],
            READBACK: review["readbackSha256"],
        }
    )
    require(all(sha256_file(p) == v for p, v in pins.items()), "historical evidence drift")
    require(
        original["manifest"] == NAVIGATION.manifest and original["queries"]["roots"] == cq.ROOTS,
        "projection drift",
    )
    decisions = {q["id"]: q for q in review["questions"]}
    require(
        decisions["E-12"]["outcome"] == "complete" and decisions["E-12"]["readbackCase"] == "05",
        "review drift",
    )
    (reviewed,) = re.findall(r"^E-12 / 05\nAssertion (.+)$", READBACK.read_text(), re.M)
    with Assembly(NAVIGATION.path) as assembly:
        require(assembly.manifest["outputHashes"]["snapshot.json"] == SNAPSHOT, "Order 70 drift")
        graph = assembly.graph()
        require((len(graph["nodes"]), len(graph["edges"])) == (203603, 332490), "size drift")
        roots = {
            n["id"]
            for n in graph["nodes"]
            if n["class"] == "Repository"
            and n.get("curationStatus") == "curated"
            and n.get("attributes", {}).get("repoId") is not None
            and "github" in provenance_properties(assembly.lookup("nodes", n["id"]))["sourceFamilies"]
        }
        require(len(roots) == 51, "root drift")
        search = Search(graph, assembly.lookup, roots, reviewed)
        results = search.run()
        questions = {q["id"]: q for q in original["questions"]}
        for label, counts in search.checks.items():
            prior = questions[label]
            require(
                prior["queries"] == cq.QUERIES[int(label[-2:])] and prior["execution"] == "ok",
                label + " query drift",
            )
            for key, value in counts.items():
                require(prior["counts"][key] == value, f"{label} {key} mismatch: {value}")
            counts["reviewedOutcome"] = decisions[label]["outcome"]
        examples = {}
        for label, rows in search.private.items():
            examples[label] = sorted(rows, key=lambda x: (not x["confirmed"], x["trace"] != "full"))[:1]
        queue = [r for r in search.private["FR-05"] if not r["confirmed"]][:3] + [
            r for r in search.private["FR-06"] if set(r["qualifiers"]) & {"unspecified", "other"}
        ][:3]
        if search.private["FR-06"]:
            examples["FR-06"] = sorted(
                search.private["FR-06"], key=lambda x: "version" not in x["qualifiers"]
            )[:1]
        ids = {
            i
            for rows in [*examples.values(), queue, search.prefixes.values()]
            for row in rows
            for i in row["assertions"]
        }
        evidence = {i: dict(edge=search.edges[i], support=search.lookup("edges", i)) for i in sorted(ids)}
        directed = {
            i: {k: search.edges[i][k] for k in ("source", "relation", "target", "inventoryId")}
            for rows in search.private.values()
            for row in rows
            for i in row["assertions"]
        }
        private = dict(
            directed=directed,
            prefixes=search.prefixes,
            reviewedGeneration=reviewed,
            witnesses=search.private,
            examples=examples,
            review=queue,
            evidence=evidence,
        )
    return (
        dict(
            version="17.2/1",
            graph=dict(nodes=len(graph["nodes"]), edges=len(graph["edges"])),
            snapshot=SNAPSHOT,
            inputs={p.name: v for p, v in pins.items()},
            inventory=signatures,
            sourcePredicates=QUALIFIERS,
            roles=ROLES,
            patterns=results,
            competency=search.checks,
            qualifiers=dict(
                generation="partial", sourcePredicate="partial", physicalSoftwareAbsence="unsupported"
            ),
            sourceOccurrence="undetermined outside exact reviewed evidence",
        ),
        private,
    )


def documentary_lines(summary: dict) -> list[str]:
    """Render researcher-approved aggregate categories separately from original observations."""
    lines = [
        "## Retrospective documentary review",
        "",
        "The researcher classified all 43 logical pairs in FR-04–06 after the structural searches. Each pair contributes once, including the FR-04 pair with two physical paths. These complementary interpretations leave the eight searches, locator assessments and original E-12 disposition unchanged.",
        "",
        "| Pattern | Approved interpretation | Logical pairs |",
        "|---|---|---:|",
    ]
    for pattern, counts in sorted(summary["counts"].items()):
        for label, count in sorted(counts.items()):
            lines.append(f"| {pattern} | {label} | {count} |")
    lines.extend([
        "",
        "**FR-04.** Specific use requires an explicit role for the particular dataset or an identified component in the study. Contextual support is separate. Availability, a product or mixed deposit, and a software or model reference do not by themselves establish study use. Neither a list nor a citation suffices.",
        "",
        "**FR-05.** The review separates attribution of the product from managing a generation workflow, documenting a stage and collecting data. It does not verify an execution. The single earlier E-12 decision remains limited to its exact assertion.",
        "",
        "**FR-06.** Documented derivation links an input to a transformation or identifiable product. Area selection and explicit versioning remain separate. The review supplies no missing RDF predicates.",
        "",
        "**Locator exceptions.** Seven flags across five FR-04 pairs concern five availability assertions and two companion citations. The exporter’s range check used Python `splitlines()`, which also breaks on form feed or U+001C in these documents. Every quotation occurred exactly once. Counting newline characters gave the same start and end lines as recorded in all seven cases. The original flags and locators remain intact.",
        "",
        "See the [documentary aggregate](documentary.json) and [methodology](../../../docs/evaluation_decisions.md#step-172-documentary-review). The categories describe evidence boundaries and carry no performance score.",
        "",
    ])
    return lines


def markdown(report: dict, documentary: dict | None = None) -> str:
    """Render only aggregate results. No witness identifiers enter the publication."""
    if documentary is None:
        documentary = json.loads((OUT / "documentary.json").read_bytes())
    rows = report["patterns"]
    prior = report["competency"]
    lineage = rows["FR-06"]["branches"]
    lines = [
        "# Study 2 · Fact recoverability",
        "",
        "Step 17.2 · CLOSED and ACCEPTED. Step 17 is CLOSED and ACCEPTED. The researcher selected these patterns after competency assessment and exploratory queries. The full Order 70 graph contains 203,603 nodes and 332,490 directed edges.",
        "",
        "## Directed searches and documentary support",
        "",
        "All eight directed patterns have full structural support in ontology v0.1.9. The first column of counts gives physical role tuples before logical grouping. Paper discourse stays local in FR-01–03 and FR-08. FR-04–07 use shared IDs or direct D-16 memberships at the same granularity. Each eligible anchor counts once if any tuple qualifies.",
        "",
        "| Pattern | Roles | Physical | Counted | Anchor | Complete / eligible | Incomplete | Conditional | Full / partial / no trace | Full trace rate | Original confirmed / unreviewed |",
        "|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, row in rows.items():
        a, t, s = row["anchors"], row["traceability"], row["semantics"]
        rate = f"{a['fraction']:.2%}" if a.get("fraction") is not None else "—"
        evidence = (
            f"{t['full']} / {t['partial']} / {t['none']} | {t['fullFraction']:.2%} | {s['confirmed']} / {s['unreviewed']}"
            if row["tuples"]
            else "n/a | n/a | n/a"
        )
        lines.append(
            f"| {name} | {row['roles']} | {row['physicalTuples']:,} | {row['tuples']:,} | {row['anchor']} | {a['complete']} / {a['eligible']} | {a['incomplete']} | {rate} | {evidence} |"
        )
    lines.extend(
        [
            "",
            "Roles in tuple order use "
            + ", ".join(f"{k} = {v}" for k, v in ROLES.items())
            + ". The tester t can also be an Experiment. Entry requires a reported Method (01, 02, 08), a reported Hypothesis (03), a dataset use including mentions (04), generation (05), lineage (06) or documented Tool (07). d and b must be distinct referents.",
            "",
            "FR-05 and FR-06 have counts only for graph coverage because entry implies a complete edge. Empty tuple sets have no evidence denominator. Traceability requires one coherent set of located assertions including ownership and any membership decision. A pointer does not confirm meaning. The final column preserves the semantic review status at the original offline evaluation, before the complementary review below.",
            "",
            *documentary_lines(documentary),
            "## Branches and limits",
            "",
        ]
    )
    for name, row in rows.items():
        b = row["branches"]
        a = row["anchors"]
        lines.extend([f"**{name}** · Synthetic witness `{row['witness']}`. {row['limits']}", ""])
        labels = []
        for k, v in sorted(b.items()):
            words = re.sub(r"([A-Z])", r" \1", k).lower()
            labels.append(f"{words} {v:,}")
        lines.extend([", ".join(labels).capitalize() + ".", ""])
    lines.extend(
        [
            f"FR-03 reaches {rows['FR-03']['branches']['ownedFindingPrefixes']} owned Finding prefixes and {rows['FR-03']['branches']['claimExtensionsBeforeOwnership']} extensions to Claim before checking Claim ownership. E-13 permits separate test and support paths in the same paper. FR-08 has {prior['E-03']['implementationPaths']} Repository → implementsMethod → Method paths. A zero establishes only that this directed search returned no tuple. Source occurrence remains undetermined outside exact reviewed evidence. No recall, accuracy, extraction failure or ontology failure follows.",
            "",
            f"FR-05 has partial structured support for the generation qualifier. At Step 16, only [E-12 case 05](../competency_questions/README.md) confirmed a generation assertion. The later classifications describe all ten pairs. FR-06 has partial qualifier support through assertion attributes. Only an explicit dcterms:isVersionOf identifies a version here. HydroShare-only pairs number {lineage['hydroshareOnly']}. Pairs supported across families number {lineage['crossFamilyEvidence']}.",
            "",
            "FR-07 also allows `w describes u` or `u documentedBy w` in place of `w describesTool u`. Alignment-only combinations require D-16 to join Tool occurrences. External results are separate. Physical absence of software is unsupported.",
            "",
            "## Reconciliation and provenance",
            "",
            f"The [aggregate JSON](results.json) records each entry population, missing entries across all graph nodes of the anchor class at the stated granularity (including external and unclassified nodes), curated status, alternate repository scope and exact [Step 16](../competency_questions/observations.json) comparisons. These populations do not measure curated corpus coverage. All compared path and logical counts agree. E-01 has {prior['E-01']['chainPaths']:,} paths before the ownership check. E-06 has {prior['E-06']['usePaths']} use paths for {prior['E-06']['paperDatasetUses']} logical pairs. E-13 has {prior['E-13']['completePapers']} papers with independent branches.",
            "",
            "Inventory IDs · " + ", ".join(f"{v} {k}" for k, v in IDS.items()) + ".",
            "",
            "From the repository root in `multigranular-kg`, run `python -B -m src.evaluation.step17_facts` with the frozen assembly and original private readback available. This verifies the original measurements and current rendering and creates a fresh ignored witness directory. Its `--preview` option writes only local outputs.",
            "",
            "To verify the classification aggregate and rendered report, run `python -B -m src.evaluation.step17_documentary_review APPROVAL_JSON`, replacing the argument with the original private file path. Add `--write` to regenerate only documentary.json and this report. See the [approved protocol](../../../docs/study2_step17_2_fact_recoverability_v1.md).",
            "",
            "Input SHA-256 digests",
            "",
        ]
    )
    for k, v in sorted(dict(report["inputs"], snapshot=report["snapshot"]).items()):
        lines.append(f"- {k} `{v}`")
    return "\n".join(lines) + "\n"


def encode(data: dict) -> str:
    """Serialize stable UTF-8 JSON."""
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def main():
    """Keep private evidence isolated and verify published aggregates by default."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    report, private = evaluate()
    LOCAL.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(dir=LOCAL, prefix="v1-"))
    (run / "private.json").write_text(encode(private), encoding="utf8")
    for name, value in (("results.json", encode(report)), ("README.md", markdown(report))):
        (run / name).write_bytes(value.encode())
        if not args.preview:
            require((OUT / name).read_bytes() == value.encode(), "aggregate drift: " + name)
    print(run.relative_to(Path.cwd()) if run.is_absolute() else run)


if __name__ == "__main__":
    main()
