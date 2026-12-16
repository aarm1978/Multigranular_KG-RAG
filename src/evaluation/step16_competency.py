"""Read-only Step 16 competency checks. Run from the repository root."""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

from neo4j import GraphDatabase, READ_ACCESS

from src.assembly.neo4j_import import DATABASE, TARGET_COUNTS, configuration
from src.assembly.neo4j_properties import NAVIGATION, FORMAT
from src.assembly.neo4j_readback import recover, require
from src.evaluation import step16_queries as q
from src.extraction.deterministic.extract_ciroh_hub import parse_github_pull_request

DOC = Path("docs/study2_step16_competency_questions.md")
OUT = Path("var/study2_step16/competency-questions/v1")
MODELS = {"ProcessBasedModel", "ConceptualModel", "MLModel", "AgentBasedModel", "StatisticalModel"}
CONFIG = {"dependency_manifest", "environment_manifest", "dockerfile"}
CONTROL = "10.5281/zenodo.14538196"


def protocol() -> dict:
    """Keep approved wording and per-question requirements beside results."""
    rows = {}
    for section in DOC.read_text().split("\n### E-")[1:]:
        title, body = section.split("\n", 1)
        fields = dict(re.findall(r"^\*\*(.*?)\*\* — (.+)$", body, re.M))
        i = int(title[:2])
        rows[i] = dict(
            id="E-" + title[:2],
            capability=title[5:],
            question=re.search(r"^> (.+)", body, re.M)[1],
            operational=fields.get("Operational question"),
            basis=fields["Basis"],
            requirement=fields.get("Evidence", fields.get("E-20a", "") + " " + fields.get("E-20b", "")),
            limits=fields.get("Boundary", fields.get("Disposition")),
            applicability="applicable",
            representation="full for operational paths in the property graph",
        )
    require(set(rows) == set(range(1, 27)) and set(q.QUERIES) == set(rows) - {15}, "COVERAGE")
    rows[15].update(
        applicability="excluded by prior protocol",
        representation="CiTO supports intent. Local generic citation alone provides partial support.",
        execution="excluded",
    )
    for i, note in {
        8: "Ordered edge supports supply provenance beyond OWL.",
        10: "The original physical absence claim is unsupported.",
        20: "PR-to-page creation is unsupported.",
        21: "Direct dataset-to-place support is partial.",
    }.items():
        rows[i]["representation"] += ". " + note
    for i, qualifier in {
        9: "procedure scope",
        12: "generation",
        14: "dataset attribution",
        16: "generic NWM granularity",
        18: "prose context",
        24: "run-specific performance",
        25: "physical range",
        26: "software version",
    }.items():
        rows[i]["representation"] = "partial structured support, verify " + qualifier + " in assertion evidence"
    return rows


def preflight(tx) -> dict:
    """Check the selected DB and projection stamps without replaying Step 15."""
    require(tx.run("CALL db.info() YIELD name RETURN name").single(strict=True)["name"] == DATABASE, "DATABASE")
    for kind, pattern in (("nodes", "(x)"), ("edges", "()-[x]->()")):
        row = tx.run(
            f"""MATCH {pattern} RETURN count(*) AS total,
          count(CASE WHEN x.assemblyManifestSha256=$pin AND x.assemblyVersion=$v
          AND x.importFormat=$fmt THEN 1 END) AS pinned""",
            pin=NAVIGATION.manifest,
            v=NAVIGATION.version,
            fmt=FORMAT,
        ).single(strict=True)
        require(row["total"] == row["pinned"] == TARGET_COUNTS[kind], "PROJECTION")
    ids = {}
    for r in tx.run(q.IDENTITIES):
        require(r["member"] not in ids, "DUPLICATE_MAPPING")
        ids[r["member"]] = (r["canonical"], r["edge"])
    return ids


# Full-literal checks only. Never extract a number from surrounding prose or a metric name.
NUMBER = r"[+−-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+−-]?\d+)?"
AMOUNT = NUMBER + r"(?:\s*%)?"
REPORTED = re.compile(
    rf"(?:(?:<=|>=|[<>=≤≥≈~])\s*)?{AMOUNT}(?:\s*(?:±|\+/-|to|[-–—])\s*{AMOUNT})?"
    rf"|[\[(]\s*{AMOUNT}\s*,\s*{AMOUNT}\s*[\])]\s*%?"
)


def value_status(value) -> str:
    """Separate missing literals from unsupported expressions requiring interpretation."""
    if (
        value is None
        or value == []
        or str(value).strip().casefold() in {"", "n/a", "na", "not reported", "missing", "null"}
    ):
        return "missing"
    return "reported" if REPORTED.fullmatch(str(value).strip()) else "ambiguous"


def support(row: dict, github: bool = False) -> list:
    """Preserve association by ordered support index and evidence role, never quote text."""
    entries = json.loads(row["supportJson"] or "[]")
    if not entries:
        return []
    result = []
    for index, s in enumerate(entries):
        item = dict(index=index, route=s["route"], authority=s.get("authority"), locations=[])
        result.append(item)
    # recover decodes its own objects. Preserve repeated and multi-role entries.
    require(
        len(entries) == row["supportCount"] and [s["route"] for s in entries] == row["supportRoutes"],
        "SUPPORT_ORDER",
    )
    for s, item in zip(entries, result):
        one = dict(supportJson=json.dumps([s]), supportCount=1, supportRoutes=[s["route"]])
        for _, role, e in recover(one):
            source = next(
                (e[k] for k in ("canonicalPaperID", "sourceArtifactID", "sourceArtifact", "pageUrl") if e.get(k)),
                None,
            )
            loc = next(
                (
                    e[k]
                    for k in ("sourceUnitID", "phaseAField", "sourceLocation", "sourcePath", "lineStart")
                    if e.get(k)
                ),
                None,
            )
            coordinates = {}
            if github:
                coordinates = {
                    key: e[key]
                    for key in (
                        "contentKind",
                        "codeOnly",
                        "path",
                        "cellIndex",
                        "frozenCommitSha",
                        "startLine",
                        "endLine",
                        "startOffsetInAuthority",
                        "endOffsetInAuthority",
                        "startOffsetInDocument",
                        "endOffsetInDocument",
                        "sourceType",
                        "contentType",
                        "evidenceType",
                    )
                    if e.get(key) is not None
                }
                source = source or e.get("canonicalArtifactID") or e.get("path")
                if (
                    loc is None
                    and e.get("path")
                    and any(
                        k in coordinates for k in ("startLine", "startOffsetInAuthority", "startOffsetInDocument")
                    )
                ):
                    loc = e["path"]
            if source and loc is not None and (e.get("evidenceText") or role == "declaration"):
                item["locations"].append(
                    dict(
                        role=role,
                        source=str(source)[:180],
                        locator=str(loc)[:180],
                        quote=bool(str(e.get("evidenceText") or "").strip()),
                        **coordinates,
                    )
                )
        if not item["locations"] and s.get("spans") and any(e.get("evidenceText") for _, _, e in recover(one)):
            item["locations"] = [dict(span=span, quote=True) for span in s["spans"] if span]
    return result


def index(paths, pos=0):
    """Group complete paths by one logical endpoint, keeping deterministic examples."""
    groups = defaultdict(list)
    for p in paths:
        groups[p[0][pos]].append(p)
    return groups


def join(left, right, a=0, b=0):
    """Intersect anchors without constructing products of unrelated answers."""
    x, y = index(left, a), index(right, b)
    return {k: [x[k][0], y[k][0]] for k in sorted(x.keys() & y.keys())}


class Check:
    """One question's projected paths, directed assertions and bounded readbacks."""

    def __init__(self, tx, i, ids):
        """Collect only the branches of this question, with no example limit."""
        self.tx, self.i, self.ids = tx, i, ids
        self.nodes, self.edges, self.paths, self.raw = {}, {}, {}, {}
        self.result = dict(
            counts={},
            examples={},
            review=[],
            unit="distinct source-local paths by branch, logical anchors for joins",
        )
        for name, pattern in q.QUERIES[i].items():
            paths = set()
            for row in tx.run(q.query(pattern)):
                ns, es = row["ns"], row["es"]
                for n in ns:
                    details = json.loads(n.pop("details", None) or "{}")
                    values = {k.removeprefix("attr_"): v for k, v in n.items() if v is not None}
                    for field in (
                        "label",
                        "value",
                        "range",
                        "calibrationStatus",
                        "relatedIdentifier",
                        "relatedIdentifiers",
                    ):
                        if field in details.get("attributes", {}):
                            values[field] = details["attributes"][field]
                    self.nodes[n["id"]] = values
                for e in es:
                    self.edges[e["id"]] = e
                local = tuple(n["id"] for n in ns)
                paths.add((tuple(self.key(x) for x in local), local, tuple(e["id"] for e in es)))
            self.paths[name] = sorted(paths)
            if i == 7:
                self.result["counts"][name + "Paths"] = len(paths)
            if i not in (7, 8, 16) and name != "identifier":
                self.count(name + "Paths", self.paths[name])

    def key(self, x):
        """Retain local identity when no accepted mapping exists."""
        return self.ids.get(x, (x, None))[0]

    def count(self, name, items):
        """Count distinct keys first and keep one reproducible example."""
        self.result["counts"][name] = len(items)
        if items:
            sample = items[min(items)] if isinstance(items, dict) else [items[0]]
            self.result["examples"][name] = sample[:1] if isinstance(items, defaultdict) else sample
        return len(items)

    def read(self, paths):
        """Read exact associations for requested assertion IDs in one batch."""
        ids = sorted({e for p in paths for e in p[2]} - self.raw.keys())
        if ids:
            for row in self.tx.run(q.SUPPORT, ids=ids):
                record = json.loads(row["record"])
                require(
                    all(record[k] == self.edges[row["id"]][k] for k in ("id", "source", "target", "relation")),
                    "EDGE",
                )
                self.raw[row["id"]] = dict(row)
            require(set(ids) <= self.raw.keys(), "READBACK")

    def finish(self, status):
        """Emit directed examples with pointers back to the exact relationship support."""
        examples = self.result["examples"]
        self.read(p for group in examples.values() for p in group)
        evidence = {}
        nodes = set()
        for name, paths in examples.items():
            examples[name] = [dict(nodes=p[1], edges=p[2]) for p in paths]
            for _, local, edges in paths:
                nodes.update(local)
                for eid in edges:
                    edge = self.edges[eid]
                    evidence[eid] = dict(
                        source=edge["source"],
                        target=edge["target"],
                        relation=edge["relation"],
                        supports=support(self.raw[eid], github=self.i == 18),
                    )
        self.result.update(
            execution="ok",
            outcome=status,
            assertions=evidence,
            identities={n: self.ids[n] for n in sorted(nodes & self.ids.keys())},
            attributes={
                n: {
                    k: v
                    for k, v in self.nodes[n].items()
                    if k
                    in (
                        "class",
                        "curationStatus",
                        "pageType",
                        "fileRole",
                        "path",
                        "resourceType",
                        "value",
                        "range",
                        "units",
                        "unit",
                        "calibrationStatus",
                        "type",
                        "version",
                    )
                    and self.nodes[n]["class"] not in ("Person", "Author", "Identifier")
                    or self.nodes[n]["class"] == "SpatialCoverage"
                    and k
                    in (
                        "east",
                        "north",
                        "eastlimit",
                        "northlimit",
                        "southlimit",
                        "westlimit",
                        "projection",
                        "geometry",
                    )
                    or self.i == 24
                    and self.nodes[n]["class"] == "EvaluationMetric"
                    and k in ("label", "preferredLabel", "name")
                }
                for n in sorted(nodes)
            },
        )
        return self.result

    def roots(self):
        """Require 51 curated GitHub roots before comparing repository referents."""
        self.urls = {r["id"]: r.get("url") for r in self.tx.run(q.ROOTS)}
        roots = set(self.urls)
        require(len(roots) == 51, "CURATED_INVENTORY")
        self.result["counts"]["curatedRoots"] = len(roots)
        return {self.key(r): r for r in sorted(roots)}

    def evaluate(self):
        """Apply question-specific realization rules to complete branch populations."""
        i, p, c, n = self.i, self.paths, self.count, self.nodes
        out = self.result
        if i in (1, 3):
            return outcome(
                c("completePapers" if i == 1 else "completeRepositories", index(p["chain"])),
                p["method" if i == 1 else "implementation"],
            )
        if i == 2:
            uses, mentions = index(p["use"], -1), index(p["mention"], -1)
            good = {}
            stats = {}
            for model in sorted(uses.keys() | mentions.keys()):
                u, m = index(uses[model]), index(mentions[model])
                stats[model] = [len(u), len(m), len(m.keys() - u.keys())]
                if len(u) >= 2:
                    good[model] = [u[k][0] for k in sorted(u)[:2]]
            out["usingMentioningMentionOnlyPapers"] = stats
            only = {(a[0][0], a[0][-1]): [a] for a in p["mention"]}
            for a in p["use"]:
                only.pop((a[0][0], a[0][-1]), None)
            c("mentionOnlyPaperModelPairs", only)
            return outcome(c("modelsWithTwoUsingPapers", good))
        if i == 4:
            both = join(p["watershed"], p["dataset"])
            watersheds = index(p["watershed"])
            out["resourcesPerWatershedPaper"] = [
                [w, k, len(index(ds, -1))]
                for k, ds in index(p["dataset"]).items()
                for w in sorted(index(watersheds.get(k, []), -1))
            ]
            return outcome(c("completePapers", both), p["watershed"])
        if i in (5, 10):
            roots = self.roots()
            h = index([reverse(a) for a in p["description"]] + p["inverse"])
            links = [a for a in p["implementation"] if a[0][-1] in roots]
            linked = join([v[0] for v in h.values()], links)
            missing = {k: h[k][:1] for k in sorted(h.keys() - linked.keys())}
            require(len(missing) + len(linked) == len(h), "PARTITION")
            c("H", h)
            c("L", linked)
            c("HminusL", missing)
            out.update(
                unmatchedTools=list(missing),
                percentUnmatched=100 * len(missing) / len(h) if h else None,
                curatedTargets={a[0][-1]: roots[a[0][-1]] for a in links},
            )
            return outcome(h if i == 10 else linked, i == 5 and h)
        if i == 6:
            self.read(p["citation"])
            refs = [a for a in p["citation"] if citation(self.raw[a[2][0]])]
            c("verifiedCitationPairs", pairs(refs))
            used = pairs(p["use"])
            c("paperDatasetUses", used)
            c("useAndCitationPairs", {k: v + used[k] for k, v in pairs(refs).items() if k in used})
            if len(refs) != len(p["citation"]):
                out["review"].append("Check reference provenance outside deterministic citation declarations.")
            return outcome(c("sharedDatasets", join(p["repository"], refs + p["use"], -1, -1)), any(p.values()))
        if i == 7:
            common = join(p["contributor"], p["author"], -1, -1)
            matches = self.identifier_join("orcid", "contributor", "author")
            c("sharedNodes", common)
            c("exactIdentifiers", matches)
            return outcome(common or matches)
        if i == 8:
            return self.provenance()
        if i in (9, 14):
            return self.products()
        if i == 11:
            comids = self.identifiers("comid")
            valid = {k: v for k, v in comids.items() if v[0].isdigit()}
            for a in p["reach"]:
                key = a[1][-1]
                match = re.fullmatch(r"COMID[ :=#]+(\d+)", label(n[key]), re.I)
                if match:
                    valid.setdefault(key, (match[1], []))
            reach = [a for a in p["reach"] if a[1][-1] in valid]
            joint = join(reach, p["variable"])
            out["COMIDs"] = {a[1][-1]: valid[a[1][-1]][0] for a in reach}
            for group in joint.values():
                group.extend(valid[group[0][1][-1]][1])
            return outcome(c("completePapers", joint), p["reach"])
        if i in (12, 18):
            self.read(a for branch in p.values() for a in branch)
            valid = {}
            for name, paths in p.items():
                located, valid[name], unresolved = [], [], []
                for a in paths:
                    row = self.raw[a[2][-1]]
                    items = support(row, github=i == 18)
                    if any(loc.get("quote") for item in items for loc in item["locations"]):
                        located.append(a)
                    if self.explicit(row, items, prose=i == 18):
                        valid[name].append(a)
                    else:
                        unresolved.append(a)
                c(name + "Located", located)
                c(name + "Supported", valid[name])
                if c(name + "Unconfirmed", unresolved):
                    qualifier = "prose" if i == 18 else "explicit dataset generation"
                    out["review"].append(f"Check {name}Unconfirmed against assertion evidence for {qualifier}.")
            if i == 12:
                c("repositoriesWithGenerationAssertions", index(p["generation"], -1))
                return outcome(c("repositories", index(valid["generation"], -1)), p["generation"])
            both = join(p["function"], p["algorithm"])
            c("repositoriesWithBothAssertions", both)
            confirmed = join(valid["function"], valid["algorithm"])
            c("repositoriesForProseReview", {k: v for k, v in both.items() if k not in confirmed})
            return outcome(c("completeRepositories", confirmed), any(p.values()))
        if i == 13:
            c("papersTestingHypotheses", index(p["test"]))
            c("papersSupportingClaims", index(p["support"]))
            return outcome(c("completePapers", join(p["test"], p["support"])), any(p.values()))
        if i == 16:
            return self.nwm()
        if i == 17:
            roots = self.roots()
            files = index(p["file"])
            deps = index(p["dependency"])
            configs = [
                a
                for a in p["file"]
                if a[0][0] in roots and n[a[1][-1]].get("fileRole") in CONFIG and n[a[1][-1]].get("path")
            ]
            out["repositories"] = {
                root: dict(
                    fileRoles=Counter(n[a[1][-1]].get("fileRole", "unknown") for a in files[k]),
                    dependencies=len(index(deps[k], -1)),
                )
                for k, root in roots.items()
            }
            for k, root in roots.items():
                for role, group in (("file", files[k]), ("dependency", deps[k])):
                    if group:
                        out["repositories"][root][role + "Example"] = dict(
                            edge=group[0][2][0], target=group[0][1][-1]
                        )
                if files[k]:
                    out["repositories"][root]["examplePath"] = n[files[k][0][1][-1]].get("path")
            c("configurationFiles", configs)
            return outcome(
                c("completeRepositories", join(configs, p["dependency"])),
                configs or roots.keys() & index(p["dependency"]).keys(),
            )
        if i == 19:
            memberships = pairs(p["member"] + [reverse(a) for a in p["collection"]])
            c("resourceCollectionPairs", memberships)
            out["launchURLs"] = {a[1][1]: safe_url(n[a[1][1]].get("launchURL")) for a in p["config"]}
            return outcome(memberships and p["launch"], any(p.values()))
        if i == 20:
            return self.announcements()
        if i == 21:
            # Each value is one compound witness, not a list of alternative paths.
            places = {}
            by_paper = index(p["place"])
            for a in p["use"]:
                if a[0][0] in by_paper:
                    places[a[0][-1]] = [a, by_paper[a[0][0]][0]]
            c("datasetsWithMediatedPlace", places)
            joint = join(p["feature"], p["geometry"])
            return outcome(
                c("completeDatasets", {k: v + places[k] for k, v in joint.items() if k in places}),
                places or p["feature"] or p["geometry"],
            )
        if i == 22:
            ror = self.identifiers("ror")
            complete = []
            for family in ("DatasetResource", "Paper"):
                rows = [a for a in p["agency"] if n[a[1][0]]["class"] == family]
                yes = {a[1]: [a] + ror[a[1][-1]][1] for a in rows if a[1][-1] in ror}
                c(family + "Funding", [a for a in p["funding"] if n[a[1][0]]["class"] == family])
                c(family + "WithoutROR", [a for a in rows if a[1] not in yes])
                complete.append(c(family + "WithROR", yes))
                out[family + "AgencyROR"] = {k[-1]: ror[k[-1]][0] for k in yes}
            return outcome(all(complete), p["funding"])
        if i == 23:
            return outcome(
                c("completeModels", index([a for a in p["algorithm"] if n[a[1][0]]["class"] in MODELS])),
                p["applied"],
            )
        if i == 24:
            producers = defaultdict(list)
            for a in p["experiment"] + p["finding"]:
                producers[a[1][-1]].append(a)
            bound = [a for a in p["metric"] if n[a[1][-1]]["class"] in MODELS]
            c("modelBound", bound)
            joint = {}
            cases = {"reported": {}, "missing": {}, "ambiguous": {}}
            for a in bound:
                metric = a[1][0]
                status = value_status(n[metric].get("value"))
                # Keep the same occurrence's producer even for unresolved values.
                witness = [a] + producers[metric][:1]
                cases[status][a[2]] = witness
                if status == "reported" and producers[metric]:
                    joint[a[0][-1]] = witness
            c("withValue", cases["reported"])
            c("missingValues", cases["missing"])
            if c("ambiguousValues", cases["ambiguous"]):
                out["review"].append("Verify the literal metric expression against the same occurrence's producer.")
            return outcome(c("completeModels", joint), bound)
        if i == 25:
            return self.parameters()
        if i == 26:
            return self.archives()
        raise ValueError("EXCLUDED")

    def identifiers(self, kind):
        """Read typed identifiers only on their actual subjects."""
        found = {}
        for k, n in self.nodes.items():
            value = n.get(kind, n.get(kind.upper()))
            if value:
                found[k] = (str(value), [])
        for a in self.paths["identifier"]:
            n = self.nodes[a[1][-1]]
            if str(n.get("idType") or n.get("identifierType")).lower() == kind:
                value = n.get("normalizedValue") or n.get("value") or n.get("identifierValue")
                if value:
                    found[a[1][0]] = (str(value), [a])
        return found

    def identifier_join(self, kind, left, right):
        """Compare person-bound ORCIDs without publishing identifier values."""
        ids = self.identifiers(kind)

        def roles(paths):
            """Require an ORCID with a valid ISO 7064 check character."""
            by_id = {}
            for a in paths:
                value, extra = ids.get(a[1][-1], ("", []))
                code = re.sub("^https?://orcid.org/", "", value.lower()).replace("-", "").upper()
                if re.fullmatch(r"\d{15}[\dX]", code):
                    total = 0
                    for digit in code[:-1]:
                        total = (total + int(digit)) * 2
                    if code[-1] == "0123456789X"[(12 - total % 11) % 11]:
                        by_id[code] = [a] + extra
            return by_id

        x, y = roles(self.paths[left]), roles(self.paths[right])
        return {k: x[k] + y[k] for k in x.keys() & y.keys()}

    @staticmethod
    def explicit(row, items, prose=False):
        """Check the qualifier on the same located support. D-17 alone is insufficient."""
        if prose:
            return any(
                loc.get("quote")
                and loc.get("codeOnly") is not True
                and (
                    loc.get("contentKind") == "prose"
                    or (
                        "contentKind" not in loc
                        and any(
                            str(loc.get(k, "")).casefold() == "prose"
                            for k in ("sourceType", "contentType", "evidenceType")
                        )
                    )
                )
                for item in items
                for loc in item["locations"]
            )
        # Only structured generation metadata can settle this mechanically.
        # A source-local decision or a located README passage still needs interpretation.
        assertion = json.loads(row["record"])
        for entry, role, evidence in recover(row):
            if role != "deterministic" or not str(evidence.get("evidenceText") or "").strip():
                continue
            record = entry["record"]
            if any(record.get(k) != assertion[k] for k in ("source", "target")):
                continue
            field = (record.get("internalLineage") or {}).get("phaseAField")
            if (
                record.get("inventoryId") == "D-17"
                and record.get("relation") == "generatedBy"
                and field in ("generatedBy", "prov:wasGeneratedBy")
                and evidence.get("sourceArtifact")
                and evidence.get("sourceLocation")
            ):
                return True
        return False

    def provenance(self):
        """Select within fixed strata by edge ID before any evidence inspection."""
        selected = {}
        for name, paths in self.paths.items():
            candidates = {a[2][0]: a for a in paths}
            self.result["counts"][name + "Assertions"] = len(candidates)
            if name == "implementsMethod":
                for cls in ("Repository", "Tool"):
                    subset = {k: a for k, a in candidates.items() if self.nodes[a[1][0]]["class"] == cls}
                    self.result["counts"][cls + "Implementations"] = len(subset)
                    if subset and name not in selected:
                        selected[name] = subset[min(subset)]
            elif candidates:
                selected[name] = candidates[min(candidates)]
        self.read(selected.values())
        gaps = []
        for name, a in selected.items():
            self.count(name + "Selected", [a])
            items = support(self.raw[a[2][0]])
            if not items or not all(any(l.get("quote") for l in x["locations"]) for x in items):
                gaps.append(name)
        self.result.update(
            gaps=gaps,
            original=outcome("implementsMethod" not in gaps, True)
            if self.result["counts"]["RepositoryImplementations"]
            else "empty",
        )
        return outcome(selected and not gaps, selected)

    def products(self):
        """Keep page attribution and the owning component in every mediated path."""
        p, c, n = self.paths, self.count, self.nodes
        docs = [
            a
            for a in p["description"] + [reverse(a) for a in p["inverse"]]
            if n[a[1][-1]]["class"] in MODELS | {"Tool"}
        ]
        pages = index(docs + p["catalog"])
        specific = {
            k for k, v in pages.items() if len(index(v, -1)) == 1 and n[v[0][1][0]].get("pageType") == "product-doc"
        }
        if self.i == 9:
            candidates = join(docs + p["catalog"], p["steps"])
            uncertain = {k: v for k, v in candidates.items() if k not in specific}
            if c("reviewPages", uncertain):
                self.result["review"].append(
                    "Verify explicit procedure scope outside single-product documentation pages."
                )
            good = {v[0][0][-1]: v for k, v in candidates.items() if k in specific}
            return outcome(c("completeProducts", good), join(docs + p["catalog"], p["procedure"]))
        catalogs = index(p["catalog"], -1)
        children = index(p["component"])
        by_role = dict(repository=index(p["repository"]), paper=index(p["paper"]), documentation=index(docs, -1))
        datasets = index(p["dataset"])
        joint = {}
        named = {}
        totals = Counter()
        for root, cat in catalogs.items():
            tree = {root: [cat[0]]}
            queue = [root]
            for owner in queue:
                for a in children[owner]:
                    child = a[0][-1]
                    if child not in tree:
                        tree[child] = tree[owner] + [a]
                        queue.append(child)
            roles = {}
            if len(tree) > 1:
                roles["component"] = tree[queue[1]]
            for owner, path in tree.items():
                for role, idx in by_role.items():
                    if idx[owner]:
                        roles.setdefault(role, path + [idx[owner][0]])
                for doc in by_role["documentation"][owner]:
                    page = doc[0][0]
                    if datasets[page] and page in specific:
                        roles["mediatedDataset"] = path + [doc, datasets[page][0]]
                    elif datasets[page]:
                        self.result["review"].append("Check dataset attribution on page " + page)
                        self.result["examples"].setdefault("datasetScopeReview", path + [doc, datasets[page][0]])
            totals.update(roles.keys())
            if len(roles) == 5:
                joint[root] = sorted(set(a for group in roles.values() for a in group))
            if any(re.search(r"\bNGIAB\b|NextGen In A Box", label(n[a[1][-1]]), re.I) for a in cat):
                named[root] = sorted(roles)
                for role, path in roles.items():
                    self.result["examples"]["NGIAB " + root + " " + role] = path
        self.result["review"] = sorted(set(self.result["review"]))
        self.result.update(
            NGIAB=named,
            NGIABStatus=outcome(any(len(v) == 5 for v in named.values()), named),
            productsByRole={
                k: totals[k] for k in ("component", "repository", "documentation", "paper", "mediatedDataset")
            },
        )
        return outcome(c("completeProducts", joint), totals)

    def nwm(self):
        """Use names for candidate selection only. Never union distinct NWM records."""
        p, n = self.paths, self.nodes
        buckets = defaultdict(set)
        for a in p["targets"]:
            target = n[a[1][0]]
            text = label(target)
            if not re.search(r"\b(NWM|National Water Model)\b", text, re.I):
                text = str(target.get("label", ""))
            if re.search(r"\b(NWM|National Water Model)\b", text, re.I):
                group = (
                    "generic"
                    if re.fullmatch(r"(?:NOAA(?:'s)? )?(?:National Water Model(?: \(NWM\))?)", text, re.I)
                    else "unresolved"
                )
                if n[a[1][0]].get("version") or re.search(r"\b(?:v(?:ersion)?\s*)?\d+\.\d+", text, re.I):
                    group = "release"
                if text.casefold() == "nwm" and group != "release":
                    group = "acronym"
                buckets[group].add(a[0][0])
        buckets["unresolved"].update(buckets["acronym"] - buckets["generic"] - buckets["release"])
        roles = [
            index(p["use"], -1),
            index(p["repository"]),
            index(p["description"] + [reverse(a) for a in p["inverse"]], -1),
        ]
        joint = {}
        stats = {}
        for group in ("generic", "release", "unresolved"):
            if group == "generic":
                buckets[group] -= buckets["release"] | buckets["unresolved"]
            stats[group] = {}
            for k in sorted(buckets[group]):
                counts = [len(index(role[k], pos)) for role, pos in zip(roles, (0, -1, 0))]
                stats[group][k] = dict(zip(("papers", "repositories", "pages"), counts))
                if group == "generic" and all(counts):
                    joint[k] = [role[k][0] for role in roles]
        for role, idx in zip(("usingPaper", "implementation", "describingPage"), roles):
            self.count(role + "GenericReferents", {k: idx[k][:1] for k in sorted(buckets["generic"]) if idx[k]})
        self.result["NWM"] = stats
        self.result[
            "target"
        ] = "National Water Model (ProcessBasedModel). Acronym-only records need source confirmation."
        self.count("releaseCandidates", [a for a in p["targets"] if a[0][0] in buckets["release"]])
        self.count("unresolvedCandidates", [a for a in p["targets"] if a[0][0] in buckets["unresolved"]])
        if stats["unresolved"]:
            self.result["review"].append("Check unresolved model granularity without merging held NWM members.")
        return outcome(
            self.count("completeReferents", joint), any(any(v.values()) for v in stats["generic"].values())
        )

    def announcements(self):
        """Expand every declaration before deduplicating note/repository/number."""
        paths = self.paths["announcement"]
        self.read(paths)
        prs, pages, issues = {}, {}, set()
        for a in paths:
            eid = a[2][0]
            edge = self.edges[eid]
            role = edge.get("attr_announcementTargetType")
            note, target = a[1]
            node = self.nodes[target]
            if role == "documentation_page" and node["class"] == "DocumentationPage":
                pages[note, target] = dict(note=note, page=target, status=node.get("curationStatus"), edge=eid)
            if (role == "pull_request") != (node["class"] == "Repository"):
                issues.add(eid)
            if role != "pull_request" or node["class"] != "Repository":
                continue
            primary = parse_pr(edge.get("attr_targetUrl"))
            seen = set()
            for s, kind, e in recover(self.raw[eid]):
                if kind != "declaration":
                    continue
                parsed = parse_pr(e.get("rawTarget"))
                if not parsed or parsed[0].casefold() != node.get("htmlUrl", "").rstrip("/").casefold():
                    issues.add(eid)
                    continue
                root, num = parsed
                seen.add((root.casefold(), num))
                key = note, a[0][-1], num
                entry = prs.setdefault(
                    key, dict(note=note, repository=key[1], number=num, url=f"{root}/pull/{num}", edges=[])
                )
                if eid not in entry["edges"]:
                    entry["edges"].append(eid)
            if (
                not primary
                or (primary[0].casefold(), primary[1]) not in seen
                or primary[1] != edge.get("attr_pullRequestNumber")
            ):
                issues.add(eid)
        notes = {k[0] for k in prs}
        pages = {k: v for k, v in pages.items() if k[0] in notes}
        both = notes & {k[0] for k in pages}
        self.result["counts"].update(
            noteRepositoryPRs=len(prs), notes=len(notes), notePagePairs=len(pages), completeNotes=len(both)
        )
        self.result.update(pullRequests=list(prs.values()), linkedPages=list(pages.values()))
        if issues:
            self.result["review"].append(dict(conflictingDeclarations=sorted(issues)))
        if notes:
            note = min(both or notes)
            eligible = {v["edge"] for v in pages.values()} | {e for v in prs.values() for e in v["edges"]}
            self.result["examples"]["note"] = [a for a in paths if a[1][0] == note and a[2][0] in eligible]
        return outcome(both, prs)

    def parameters(self):
        """Preserve model and parameter context for review of physical ranges."""
        p, n = self.paths, self.nodes
        reports = index(p["report"], -1)
        models = index(p["model"])
        repo = index(p["repository"], -1)
        papers = index([a for a in p["model"] if n[a[1][0]]["class"] == "Paper"], -1)
        for a in p["model"]:
            if a[0][0] in reports:
                papers[a[0][-1]].extend([reports[a[0][0]][0], a])
        grounded, shared, qualified = {}, {}, {}
        for a in p["parameter"]:
            owner, param = a[0]
            direct = n[a[1][0]]["class"] == "ProcessBasedModel"
            for model, path in [(owner, [])] if direct else [(m[0][-1], [m]) for m in models[owner]]:
                proof = papers[model] if direct else reports[owner][:1]
                if not proof:
                    continue
                key = model, param
                grounded[key] = [a] + path + proof[:2]
                for r in repo[param]:
                    for m in models[r[0][0]]:
                        if m[0][-1] == model:
                            shared[key] = grounded[key] + [r, m]
                            attrs = n[a[1][-1]]
                            if attrs.get("calibrationStatus") == "calibrated" and attrs.get("range"):
                                qualified[key] = shared[key]
        self.count("paperModelParameters", grounded)
        self.count("sharedModelParameterCandidates", shared)
        self.count("calibratedRangeCandidates", qualified)
        if shared:
            self.result["review"].append(
                "Confirm pair-specific calibration, units and physical range versus bounds or defaults in original supports."
            )
        # The frozen range field alone does not classify physical versus search bounds.
        return "partial" if grounded or p["repository"] else "empty"

    def archives(self):
        """Separate verified citation declarations, stored archives and identifier candidates."""
        roots = self.roots()
        p = self.paths
        self.read(p["software"])
        cited = defaultdict(list)
        for a in p["software"]:
            for s, role, e in recover(self.raw[a[2][0]]):
                if role != "source_link" or s["record"]["family"] != "publications":
                    continue
                doi = s["record"]["support"].get("identifier", "").lower()
                if (
                    s["record"].get("edgeID", a[2][0]) != a[2][0]
                    or s["record"].get("source", a[1][0]) != a[1][0]
                    or s["record"].get("target", a[1][-1]) != a[1][-1]
                ):
                    self.result["review"].append("Unbound declaration " + a[2][0])
                    continue
                if (
                    re.fullmatch(r"10\.5281/zenodo\.\d+", doi)
                    and doi in str(e.get("evidenceText", "")).lower()
                    and e.get("phaseAField", "").startswith("content.reference_dois[")
                ):
                    cited[doi].append(a)
        stored, identifiers, verified = {}, {}, {}
        for a in p["archive"] + p["identifier"]:
            node = self.nodes[a[1][-1]]
            doi = (
                str(node.get("normalizedValue") or node.get("value") or "").lower().removeprefix("https://doi.org/")
            )
            if doi not in cited or a[0][0] not in roots:
                continue
            key = doi, a[0][0]
            if doi == CONTROL and "deep_bucket_lab" in str(self.urls[roots[a[0][0]]]).lower():
                self.result["review"].append("Negative control collision " + a[2][0])
                continue
            target = stored if self.edges[a[2][0]]["relation"] == "archivedAs" else identifiers
            target[key] = [cited[doi][0], a]
        # D-20 requires an explicit related identifier on the typed software stub.
        urls = {str(url).rstrip("/").casefold(): k for k, url in self.urls.items() if url}
        for doi, paths in cited.items():
            for a in paths:
                tool = self.nodes[a[1][-1]]
                related = tool.get("relatedIdentifiers") or tool.get("relatedIdentifier") or []
                for ref in related if isinstance(related, list) else [related]:
                    if not isinstance(ref, dict) or ref.get("relationType") not in ("IsVersionOf", "IsDerivedFrom"):
                        continue
                    url = str(ref.get("relatedIdentifier", "")).rstrip("/").casefold()
                    if url in urls and not (doi == CONTROL and "deep_bucket_lab" in url):
                        verified[doi, urls[url]] = [a]
        self.result["verifiedCrossIdentifiers"] = [list(k) for k in sorted(verified)]
        self.count("verifiedIdentifierJoins", verified)
        self.result.update(
            negativeControl=CONTROL + " / deep_bucket_lab mismatch excluded", citationDOIs=sorted(cited)
        )
        self.count("citedSoftwareDOIs", cited)
        self.count("storedArchivePairs", stored)
        self.count("identifierCandidates", identifiers)
        if identifiers.keys() - stored.keys():
            self.result["review"].append(
                "Require D-20 cross-identifier authority before accepting repository DOI candidates."
            )
        return outcome(stored or verified, cited)


def label(node):
    """Read a candidate label without using it as a join key."""
    return str(
        node.get("preferredLabel") or node.get("label") or node.get("name") or node.get("title") or ""
    ).strip()


def parse_pr(value):
    """Treat malformed URLs as review cases without dropping valid declarations."""
    try:
        return parse_github_pull_request(value)
    except (ValueError, TypeError):
        return None


def safe_url(value):
    """Strip query parameters, credentials and fragments from displayed launch URLs."""
    u = urlsplit(value or "")
    return f"{u.scheme}://{u.hostname}{u.path}" if u.hostname and u.scheme in ("https", "http") else None


def reverse(a):
    """Orient endpoint roles for grouping while retaining original assertion IDs."""
    return a[0][::-1], a[1][::-1], a[2][::-1]


def pairs(paths):
    """Deduplicate logical endpoint pairs."""
    return {a[0]: [a] for a in paths}


def citation(row):
    """Require citation lineage rather than a generic URL."""
    return any(
        str(e.get("phaseAField", "")).startswith("content.reference_dois[")
        for s, _, e in recover(row)
        for e in (e, s["record"].get("internalLineage", {}))
    )


def outcome(complete, partial=False):
    """Keep valid zeros separate from partial patterns."""
    return "complete" if complete else "partial" if partial else "empty"


def evaluate(tx):
    """Isolate technical failures and keep all questions in their original order."""
    ids = preflight(tx)
    rows = protocol()
    for i, row in rows.items():
        if i == 15:
            print("E-15 excluded by prior protocol", flush=True)
            continue
        row["queries"] = q.QUERIES[i]
        print(row["id"], row["capability"], "reading eligible paths", flush=True)
        try:
            check = Check(tx, i, ids)
            row.update(check.finish(check.evaluate()))
            if i == 20 and row["review"]:
                row["observedComponents"] = row["outcome"]
                row["outcome"] = "pending review"
            if row["review"]:
                row["pendingReview"] = True
                if row["outcome"] not in ("complete", "pending review"):
                    row["observedComponents"] = row.pop("outcome")
                    row["outcome"] = "pending review"
        except Exception as exc:
            row.update(
                execution="technical error",
                errorType=type(exc).__name__,
                invariant=str(exc)
                if re.fullmatch("[A-Z_]{3,40}", str(exc)) and type(exc).__name__ == "ReadbackFailure"
                else None,
            )
        print(row["id"], row.get("outcome", row["execution"]), row.get("errorType", ""), flush=True)
    return list(rows.values())


def markdown(report):
    """Summarize component counts and show a traceable example for each capability."""
    lines = [
        "# Study 2 competency questions",
        "",
        f"Database `{DATABASE}` · implementation `{report['commit']}`",
        f"Navigation manifest `{NAVIGATION.manifest}`",
        "",
        report["limits"],
        "",
        "The 25 applicable checks retain technical errors and pending reviews. See evaluation.json for all Cypher, IDs and ordered support locators.",
        "",
        "| ID | Capability | Representation | Observed result |",
        "|---|---|---|---|",
    ]
    for r in report["questions"]:
        lines.append(
            f"| {r['id']} | {r['capability']} | {r['representation']} | {r.get('outcome',r['applicability'] if r['execution']=='excluded' else r['execution'])} |"
        )
    for r in report["questions"]:
        lines.extend(
            [
                "",
                f"## {r['id']} · {r['capability']}",
                "",
                r["question"],
                "",
                r["operational"] or r["requirement"],
                "",
                r["limits"],
            ]
        )
        if r["execution"] != "ok":
            lines.append(r.get("errorType", r["applicability"]))
            continue
        lines.extend(["", r["unit"], "", ", ".join(f"{k} = {v}" for k, v in r["counts"].items())])
        for key in (
            "original",
            "gaps",
            "percentUnmatched",
            "productsByRole",
            "NGIAB",
            "NGIABStatus",
            "target",
            "negativeControl",
            "review",
        ):
            if key in r:
                lines.append(f"\n{key} = `{json.dumps(r[key])}`")
        for name, paths in r["examples"].items():
            lines.append(
                "\n- " + name + " · " + " / ".join(" · ".join(f"`{x}`" for x in a["nodes"]) for a in paths)
            )
        for node, attrs in r["attributes"].items():
            if len(attrs.keys() - {"class", "curationStatus"}):
                lines.append(f"- `{node}` · `{json.dumps(attrs)}`")
        for eid, edge in r["assertions"].items():
            loc = next((l for s in edge["supports"] for l in s["locations"]), None)
            lines.append(
                f"- `{eid}` · `{edge['source']}` → {edge['relation']} → `{edge['target']}` · `{json.dumps(loc)}`"
            )
    return "\n".join(lines) + "\n"


def run():
    """Use read-mode auto-commit queries without retries or credential-bearing diagnostics."""
    require(not OUT.exists() and not OUT.is_symlink(), "OUTPUT_EXISTS")
    config = configuration(os.environ)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    with GraphDatabase.driver(config["NEO4J_URI"], auth=(config["NEO4J_USER"], config["NEO4J_PASSWORD"])) as driver:
        with driver.session(database=DATABASE, default_access_mode=READ_ACCESS, fetch_size=100) as session:
            rows = evaluate(session)
    totals = Counter(r.get("outcome", r["execution"]) for r in rows)
    report = dict(
        commit=commit,
        database=DATABASE,
        manifest=NAVIGATION.manifest,
        projection=NAVIGATION.version,
        protocol=str(DOC),
        protocolSha256=hashlib.sha256(DOC.read_bytes()).hexdigest(),
        queries=dict(
            template="MATCH path = {pattern}\n" + q.PROJECTION,
            identity=q.IDENTITIES,
            roots=q.ROOTS,
            support=q.SUPPORT,
        ),
        parameters="All eligible anchors. Readback ids are the selected directed assertion IDs. Identity entries give canonical ID and D-16 edge ID.",
        limits="Existence checks only. No recall, completeness, identity accuracy, QA performance or ABox consistency claim. Preserve 86 authority-only bindings, NO_PUBLICATION_LINK_DOI_OR_CITATION and the 39-member NWM hold. No inferred assertions.",
        questions=rows,
        summary=totals,
    )
    content = markdown(report)
    OUT.mkdir(parents=True, exist_ok=False)
    (OUT / "evaluation.json").write_text(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    (OUT / "report.md").write_text(content)
    print("26 original IDs, 25 applicable", dict(totals), OUT, flush=True)
    return int(bool(totals["technical error"]))


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        raise SystemExit(run())
    except Exception as error:
        raise SystemExit("Evaluation stopped during setup or publication (" + type(error).__name__ + ")") from None
