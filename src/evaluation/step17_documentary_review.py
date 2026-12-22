"""Reconcile the private Step 17.2 approvals and publish only aggregate counts."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from src.assembly import Assembly, sha256_file
from src.assembly.documentary import INVENTORIES
from src.assembly.neo4j_properties import NAVIGATION, evidence_items
from src.evaluation import step17_facts as facts
from src.evaluation.step17_facts import require

APPROVED = "55b7067129a95ee1f39ab97af3b97fb4f4f6456e6c212724821ef97ed339d0f5"
EXPORT = "f9ce34267858271f2495f797cc58719497f9eac5167548a5e9c45640f1345dd5"
RESULTS = "fcbd742c9cc87a2303e4cd733d7015cb223096b415ac53f005fa2f655b45ec86"
BASE = "4cf6abbd98b897d9af3f5e6b71d1b4bc4c326a38"
BUNDLE = facts.LOCAL / "documentary-review-b2g76v1j" / "review.json"
SUMMARY = facts.OUT / "documentary.json"
# Only these English renderings of the approved codes can enter the public summary.
CATEGORIES = {
    "FR-04": {
        "use": "Specific use",
        "ctx": "Contextual support",
        "av": "Availability",
        "out": "Product or mixed deposit",
        "sw": "Software or model",
    },
    "FR-05": {
        "prod": "Attributed product",
        "flow": "Generation workflow",
        "stage": "Documented stage",
        "collect": "Collection",
    },
    "FR-06": {"derive": "Documented derivation", "version": "Explicit version", "region": "Area selection"},
}
RELATIONS = {"FR-04": "usesDataset", "FR-05": "generatedBy", "FR-06": "derivedFrom"}


def read(path: Path, digest: str) -> dict:
    """Authenticate a private or tracked input before interpreting it."""
    require(sha256_file(path) == digest, "input digest mismatch")
    return json.loads(path.read_bytes())


def locator_exception(text: str, quote: str, loc: dict) -> bool:
    """Reproduce both the exporter's range test and its newline-based literal search."""
    start, end = loc["storedLines"]
    require(bool(quote) and text.count(quote) == 1, "non-unique literal")
    pos = text.index(quote)
    literal = [1 + text.count("\n", 0, i) for i in (pos, pos + len(quote))]
    matches = quote in "\n".join(text.splitlines()[start - 1 : end])
    require(
        matches == loc["storedRangeMatches"] and literal == loc["uniqueLiteralLines"],
        "export locator drift",
    )
    if not matches:
        require(
            literal == [start, end] and quote in "\n".join(text.split("\n")[start - 1 : end]),
            "unresolved line discrepancy",
        )
        require(any(c in text[:pos] for c in ("\f", "\x1c")), "line separator drift")
    return not matches


def verify_edges(bundle: dict, assembly: Assembly, search: facts.Search) -> set:
    """Match every ordered support, directed endpoint, D-16 bridge and evidence occurrence."""
    flags = set()
    used = set()
    for uid, entry in bundle["edges"].items():
        edge = entry["assertion"]
        supports = assembly.lookup("edges", uid)
        require(supports == entry["supports"] and uid == edge["id"], "support drift")
        if edge["relation"] == "consolidatesTo":
            continue
        endpoints = (edge["source"], edge["target"])
        bridges = [search.members[x][1] for x in endpoints if x in search.members]
        require(bridges == entry["identityAssertions"], "identity drift")
        used.update(bridges)
        for x in endpoints:
            require(bundle["nodes"][x]["logical"] == search.key(x), "endpoint drift")
        require(len(supports) == len(entry["readback"]), "missing alternative")
        for index, (support, block) in enumerate(zip(supports, entry["readback"])):
            items = block["items"]
            require(
                block["supportIndex"] == index
                and [e["evidenceText"] for e in evidence_items(support)] == [i["verbatim"] for i in items],
                "verbatim evidence drift",
            )
            require(
                block["predicateQName"] == support["record"].get("attributes", {}).get("predicateQName"),
                "predicate drift",
            )
            for item in items:
                loc = item["locator"]
                if isinstance(loc, dict) and "storedLines" in loc:
                    path = Path(loc["path"])
                    require(sha256_file(path) == loc["sha256"], "source drift")
                    if locator_exception(path.read_text(encoding="utf8"), item["verbatim"], loc):
                        flags.add(uid)
    require(
        len(used) == 8
        and used
        == {i for i, e in bundle["edges"].items() if e["assertion"]["relation"] == "consolidatesTo"},
        "membership scope",
    )
    return flags


def check_cases(cases: list, pairs: dict, flags: set, reviewed: str) -> dict:
    """Require a bijection by case and ordered logical roles before counting once per pair."""
    index = {p["case"]: (k, p) for k, items in pairs.items() for p in items}
    require(len(cases) == len(index) == sum(map(len, pairs.values())), "case count")
    totals = {k: Counter() for k in CATEGORIES}
    seen = set()
    for case in cases:
        require(case["case"] in index, "unknown or duplicate case")
        k, p = index.pop(case["case"])
        key = (k, *p["logical"])
        require(
            key not in seen and all(case[f] == p[f] for f in ("logical", "assertions", "citations")),
            "pair or assertion mismatch",
        )
        seen.add(key)
        affected = flags.intersection(p["assertions"] + p["citations"])
        require(sorted(affected) == sorted(case["locator_flags"]), "locator flags")
        require(case["prior_E12"] is (reviewed in p["assertions"]), "E-12 scope")
        category = case["category"]
        require(category in CATEGORIES[k], "unknown category")
        if case["prior_E12"]:
            require(category == "prod", "E-12 attribution")
        if k == "FR-06":
            require(
                (category == "version") == ("version" in p["priorWitness"]["qualifiers"]), "version scope"
            )
        totals[k][category] += 1
    return {
        k: {label: totals[k][code] for code, label in labels.items()} for k, labels in CATEGORIES.items()
    }


def reconcile(bundle: dict, old: dict, published: dict) -> set:
    """Reconstruct the complete bounded assertion inventory, including parallel paths."""
    with Assembly(NAVIGATION.path) as assembly:
        require(assembly.manifest["outputHashes"]["snapshot.json"] == facts.SNAPSHOT, "snapshot drift")
        graph = assembly.graph()
        search = facts.Search(graph, assembly.lookup, set(), old["reviewedGeneration"])
        expected = defaultdict(set)
        keys = set()
        for k in RELATIONS:
            pairs = bundle["pairs"][k]
            require([p["priorWitness"] for p in pairs] == old["witnesses"][k], "witness drift")
            require(len(pairs) == published["patterns"][k]["tuples"], "published pair count")
            for p in pairs:
                require(p["logical"] == p["priorWitness"]["key"], "witness key")
                keys.add((k, *p["logical"]))
        labels = {v: k for k, v in RELATIONS.items()}
        for e in graph["edges"]:
            uid = e["id"]
            if uid in bundle["edges"]:
                require(e == bundle["edges"][uid]["assertion"], "graph assertion drift")
            rel = e["relation"]
            if rel not in labels and rel != "referencesDataset":
                continue
            x, y = e["source"], e["target"]
            k = labels.get(rel, "FR-04")
            if rel == "referencesDataset":
                if e.get("inventoryId") != "C-P29":
                    continue
            elif e.get("inventoryId") != facts.IDS[rel]:
                continue
            key = (k, search.key(x), search.key(y))
            if key in keys:
                expected[key, rel].add(uid)
        targets = set()
        for k, items in bundle["pairs"].items():
            for p in items:
                key = (k, *p["logical"])
                for field, rel in (("assertions", RELATIONS[k]), ("citations", "referencesDataset")):
                    require(sorted(p[field]) == sorted(expected[key, rel]), "physical alternatives")
                    targets.update(p[field])
            require(
                sum(len(p["assertions"]) for p in items) == published["patterns"][k]["physicalTuples"],
                "physical count",
            )
        require(
            targets
            == {i for i, e in bundle["edges"].items() if e["assertion"]["relation"] != "consolidatesTo"},
            "unexpected evidence",
        )
        return verify_edges(bundle, assembly, search)


def summarize(approved: Path) -> dict:
    """Reconcile the frozen run, private export and approved dispositions without new adjudication."""
    approval = read(approved, APPROVED)
    bundle = read(BUNDLE, EXPORT)
    published = read(facts.OUT / "results.json", RESULTS)
    pr = bundle["provenance"]
    require(
        approval["inputs"] == pr
        and approval["export_sha256"] == EXPORT
        and bundle["revision"] == approval["revision"] == BASE,
        "approval binding",
    )
    require(
        pr["assemblyManifest"] == NAVIGATION.manifest
        and pr["snapshot"] == published["snapshot"] == facts.SNAPSHOT
        and pr["resultsSha256"] == RESULTS,
        "graph binding",
    )
    for path, digest in facts.PINS.items():
        require(sha256_file(path) == digest, "frozen input drift")
    for family, digest in pr["inventories"].items():
        path, _, pin = INVENTORIES[family]
        require(sha256_file(path) == pin == digest, "inventory binding")
    prior = Path(pr["priorDirectory"])
    old = read(prior / "private.json", pr["priorPrivateSha256"])
    require(
        read(prior / "results.json", RESULTS) == published and bundle["originalReview"] == old["review"],
        "prior run binding",
    )
    review = json.loads((facts.CQ / "reviewed.json").read_bytes())
    reviewed = bundle["reviewedGeneration"]
    require(
        sha256_file(facts.READBACK) == pr["readbackSha256"] == review["readbackSha256"]
        and reviewed["readback"] in facts.READBACK.read_text()
        and reviewed["id"] == old["reviewedGeneration"]
        and reviewed["readback"].startswith("E-12 / 05\nAssertion " + reviewed["id"] + "\n")
        and reviewed["reviewRecord"] == next(q for q in review["questions"] if q["id"] == "E-12"),
        "E-12 binding",
    )
    flags = reconcile(bundle, old, published)
    categories = check_cases(approval["cases"], bundle["pairs"], flags, reviewed["id"])
    exceptions = Counter(bundle["edges"][i]["assertion"]["relation"] for i in flags)
    require(exceptions == {"usesDataset": 5, "referencesDataset": 2}, "exception scope")
    edges = bundle["edges"].values()
    pairs = bundle["pairs"]
    reconciliation = dict(
        logical={k: len(rows) for k, rows in pairs.items()},
        physical={k: sum(len(p["assertions"]) for p in rows) for k, rows in pairs.items()},
        relatedCitations=sum(len(p["citations"]) for p in pairs["FR-04"]),
        distinctMemberships=sum(e["assertion"]["relation"] == "consolidatesTo" for e in edges),
        rawSupportCount=sum(len(e["supports"]) for e in edges),
        storedRangeExceptions=len(flags),
    )
    require(reconciliation == bundle["summary"], "export accounting")
    return dict(
        version="17.2/documentary/1",
        status="researcher approved",
        unit="distinct logical pair",
        scope="Retrospective complementary interpretation of FR-04, FR-05 and FR-06",
        counts=categories,
        bindings=dict(
            approval=APPROVED,
            export=EXPORT,
            structuralResults=RESULTS,
            assembly=NAVIGATION.manifest,
            snapshot=facts.SNAPSHOT,
            priorWitnesses=pr["priorPrivateSha256"],
            readback=pr["readbackSha256"],
        ),
        reconciliation=reconciliation,
        locatorExceptions=dict(
            byRelation=dict(exceptions),
            matchingLineRanges=len(flags),
            affectedPairs=sum(bool(c["locator_flags"]) for c in approval["cases"]),
        ),
    )


def main():
    """Check both publication files by default. Write only the new aggregate and current report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("approval", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    summary = summarize(args.approval)
    report = json.loads((facts.OUT / "results.json").read_bytes())
    files = {SUMMARY: facts.encode(summary), facts.OUT / "README.md": facts.markdown(report, summary)}
    for path, text in files.items():
        if args.write:
            path.write_bytes(text.encode())
        else:
            require(path.read_bytes() == text.encode(), "publication drift")
    print("Verified 43 approved pairs and documentary report.")


if __name__ == "__main__":
    main()
