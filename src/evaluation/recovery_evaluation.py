"""Recovered Step 17.2 witnesses and a separate read-only Step 16 replay."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
from unittest.mock import patch

from src.assembly import Assembly, recovery_representation as rep
from src.evaluation import recovery_structure as st, step16_competency as cq
from src.evaluation import step17_documentary_review as doc, step17_facts as facts

require = st.require
SUMMARY = "33a4f1a5b69476469e9c7173d52ca687afcbf77cd5da21b98a45b01c81cfb178"


def historical():
    """Verify the original protocols, observations, approved population and private witnesses."""
    pins = st.parents()
    for path, h in facts.PINS.items():
        require(st.sha(path) == h, "PROTOCOL_DRIFT")
        pins[str(path)] = h
    review = st.load(facts.CQ / "reviewed.json")
    bundle = doc.read(doc.BUNDLE, doc.EXPORT)
    proof = bundle["provenance"]
    old = doc.read(Path(proof["priorDirectory"]) / "private.json", proof["priorPrivateSha256"])
    inputs = {
        cq.OUT / "evaluation.json": review["evaluationSha256"],
        facts.CQ / "observations.json": review["observationsSha256"],
        facts.READBACK: review["readbackSha256"],
        doc.SUMMARY: SUMMARY,
        facts.OUT / "results.json": doc.RESULTS,
    }
    for path, h in inputs.items():
        require(st.sha(path) == h, "BASELINE_DRIFT")
        pins[str(path)] = h
    approved = st.load(doc.SUMMARY)["bindings"]
    require(
        approved
        == dict(
            approval=doc.APPROVED,
            assembly=facts.NAVIGATION.manifest,
            export=doc.EXPORT,
            priorWitnesses=proof["priorPrivateSha256"],
            readback=review["readbackSha256"],
            snapshot=facts.SNAPSHOT,
            structuralResults=doc.RESULTS,
        ),
        "REVIEW_BINDINGS",
    )
    prior = st.load(cq.OUT / "evaluation.json")
    require(
        prior["manifest"] == facts.NAVIGATION.manifest == proof["assemblyManifest"]
        and st.sha(cq.DOC) == prior["protocolSha256"]
        and prior["queries"]
        == dict(
            template="MATCH path = {pattern}\n" + cq.q.PROJECTION,
            identity=cq.q.IDENTITIES,
            roots=cq.q.ROOTS,
            support=cq.q.SUPPORT,
        )
        and {int(x["id"][2:]): x["queries"] for x in prior["questions"] if "queries" in x} == cq.q.QUERIES,
        "QUERY_DRIFT",
    )
    pins[str(cq.DOC)] = prior["protocolSha256"]
    pins.update(documentaryBundle=doc.EXPORT, priorWitnesses=proof["priorPrivateSha256"])
    pins.update(
        rep.implementation(__file__, cq.__file__, cq.q.__file__, doc.__file__, facts.__file__, rep.__file__)
    )
    return pins, prior, bundle, old


def proof(s):
    """Compare ordered source facts independently of package paths and row numbers."""
    return (
        s["route"],
        s.get("original"),
        s.get("family"),
        s.get("spans"),
        list(doc.evidence_items(s)),
        s.get("citations"),
        s.get("member"),
        s.get("canonical"),
        s["record"].get("members"),
        s["record"].get("attributes", {}).get("predicateQName"),
    )


def status(a, b, original, recovered):
    """Separate physical changes from evidence changes and pointer relocation."""
    if a != b:
        return "removed" if b is None else "record"
    if original == recovered:
        return "identical"
    return "bindings" if list(map(proof, original)) == list(map(proof, recovered)) else "evidence"


def witnesses(before, after, affected):
    """Partition witness changes by the historical pattern's exact counting key."""
    left = {tuple(w["key"]): w for w in before}
    right = {tuple(w["key"]): w for w in after}
    require(len(left) == len(before) and len(right) == len(after), "DUPLICATE_WITNESS")
    return dict(
        added=sorted(right.keys() - left.keys()),
        removed=sorted(left.keys() - right.keys()),
        changed=sorted(
            k
            for k in left.keys() & right.keys()
            if left[k] != right[k] or affected.intersection(left[k]["assertions"])
        ),
    )


def documentary(bundle, search, graph, affected):
    """Compare complete parallel use, citation, generation, lineage and D-16 bindings."""
    labels = {v: k for k, v in doc.RELATIONS.items()}
    old = {(k, *p["logical"]): p for k, rows in bundle["pairs"].items() for p in rows}
    current = {
        (k, *w["key"]): dict(assertions=[], citations=[]) for k in doc.RELATIONS for w in search.private[k]
    }
    details = {}
    for e in graph["edges"]:
        rel = e["relation"]
        citation = rel == "referencesDataset"
        if not citation and rel not in labels:
            continue
        if e.get("inventoryId") != ("C-P29" if citation else facts.IDS[rel]):
            continue
        ends = (e["source"], e["target"])
        key = (labels.get(rel, "FR-04"), *map(search.key, ends))
        if key in current:
            i = e["id"]
            current[key]["citations" if citation else "assertions"].append(i)
            ids = [search.members[x][1] for x in ends if x in search.members]
            details[i] = dict(assertion=e, identityAssertions=ids, supports=search.support("edges", i))
    results = []
    for key in sorted(old.keys() | current.keys()):
        a, b = old.get(key), current.get(key)
        if b:
            require(b["assertions"], "MISSING_PAIR")
        if not a or not b:
            reason = "added" if b else "removed"
        elif any(sorted(a[k]) != sorted(b[k]) for k in ("assertions", "citations")):
            reason = "alternatives"
        elif any(
            i in affected
            or details[i]["identityAssertions"] != bundle["edges"][i]["identityAssertions"]
            or affected.intersection(details[i]["identityAssertions"])
            for i in b["assertions"] + b["citations"]
        ):
            reason = "evidenceOrIdentity"
        else:
            reason = "unchanged"
        results.append(dict(key=key, priorCase=a and a["case"], current=b, disposition=reason))
    for i in {m for row in details.values() for m in row["identityAssertions"]}:
        details[i] = dict(assertion=search.edges[i], supports=search.support("edges", i))
    return dict(pairs=results, edges=details)


def audit(prior, old, bundle, graph, package, baseline):
    """Screen historical examples, reviewed evidence and every selected fact assertion."""
    refs = {
        q["id"]: set(q.get("assertions", {})) | {x[1] for x in q.get("identities", {}).values()}
        for q in prior["questions"]
    }
    cases = {}
    for label, block in re.findall(
        r"^(E-\d+) / (\d+[^\n]*\n[\s\S]*?)(?=^E-\d+ |\Z)", facts.READBACK.read_text(), re.M
    ):
        cases[label, block[:2]] = re.findall(r"^Assertion (.+)$", block, re.M)
        refs[label].update(cases[label, block[:2]])
    ids = set(bundle["edges"]).union(*refs.values())
    ids.update(i for rows in old["witnesses"].values() for row in rows for i in row["assertions"])

    def subset(g):
        """Read all example endpoints and their direct memberships, including new ones."""
        edges = {x["id"]: x for x in g["edges"] if x["id"] in ids}
        mappings = {
            x["source"]: (x["target"], x["id"]) for x in g["edges"] if x["relation"] == "consolidatesTo"
        }
        return edges, mappings

    before, m0 = subset(baseline.graph())
    after, m1 = subset(graph)
    require(before.keys() == ids, "HISTORICAL_WITNESS")
    states = {
        i: status(
            e, after.get(i), baseline.lookup("edges", i), package.lookup("edges", i) if i in after else []
        )
        for i, e in before.items()
    }
    affected = {i for i, s in states.items() if s not in ("identical", "bindings")}
    affected.update(
        i for i, e in before.items() if any(m0.get(e[k]) != m1.get(e[k]) for k in ("source", "target"))
    )
    changed = {k: sorted(v & affected) for k, v in refs.items() if v & affected}
    changes = {}
    for label, items in changed.items():
        changes[label] = dict(
            readbackCases=[
                case for (q, case), edges in cases.items() if q == label and affected.intersection(edges)
            ],
            assertions={
                i: dict(
                    before=before[i],
                    after=after.get(i),
                    comparison=states[i],
                    memberships={
                        k: [m0.get(k), m1.get(k)]
                        for k in (before[i]["source"], before[i]["target"])
                        if m0.get(k) != m1.get(k)
                    },
                )
                for i in items
            },
        )
    return states, affected, changes


def compute():
    """Evaluate the original eight directed patterns without inheriting review labels."""
    inputs, prior, bundle, old = historical()
    published = st.load(facts.OUT / "results.json")["patterns"]
    signatures = facts.schema()
    with Assembly(facts.NAVIGATION.path) as baseline, st.recovery.reader() as package:
        graph = package.graph()
        states, affected, changed = audit(prior, old, bundle, graph, package, baseline)
        roots = {
            n["id"]
            for n in graph["nodes"]
            if n["class"] == "Repository"
            and n.get("curationStatus") == "curated"
            and n.get("attributes", {}).get("repoId") is not None
            and "github" in facts.provenance_properties(package.lookup("nodes", n["id"]))["sourceFamilies"]
        }
        require(len(roots) == 51, "ROOT_DRIFT")
        reviewed = old["reviewedGeneration"]
        require(reviewed == bundle["reviewedGeneration"]["id"] and reviewed in bundle["edges"], "E12_BINDING")
        search = facts.Search(graph, package.lookup, roots, reviewed if reviewed not in affected else None)
        results = search.run()
        rows = json.loads(json.dumps(search.private))
        changes = {k: witnesses(old["witnesses"][k], v, affected) for k, v in rows.items()}
        pairs = documentary(bundle, search, graph, affected)
        for k in doc.RELATIONS:
            require(
                sum(
                    len(p["current"]["assertions"])
                    for p in pairs["pairs"]
                    if p["key"][0] == k and p["current"]
                )
                == results[k]["physicalTuples"],
                "PAIR_TOTAL",
            )
        examples = {
            k: sorted(items, key=lambda x: (not x["confirmed"], x["trace"] != "full"))[:1]
            for k, items in rows.items()
        }
        examples["FR-06"] = sorted(rows["FR-06"], key=lambda x: "version" not in x["qualifiers"])[:1]
        queue = [x for x in rows["FR-05"] if not x["confirmed"]][:3] + [
            x for x in rows["FR-06"] if set(x["qualifiers"]) & {"unspecified", "other"}
        ][:3]
        example_ids = {
            i
            for batch in [*examples.values(), queue, search.prefixes.values()]
            for x in batch
            for i in x["assertions"]
        }
        review = dict(
            examples=examples,
            qualifierExamples=queue,
            evidence={
                i: dict(edge=search.edges[i], supports=package.lookup("edges", i))
                for i in sorted(example_ids)
            },
            witnesses=rows,
            delta=changes,
            prefixes=search.prefixes,
            documentary=pairs,
            edgeComparison=states,
            changedExamples=changed,
            affected=sorted(affected),
            reviewedGeneration=search.reviewed,
            manifest=rep.TARGET.manifest,
        )
        questions = {q["id"]: q for q in prior["questions"]}
        diff = {
            k: {
                p: [questions[k]["counts"][p], v] for p, v in counts.items() if questions[k]["counts"][p] != v
            }
            for k, counts in search.checks.items()
        }
        public = dict(
            inputs=inputs,
            inventory=signatures,
            patterns=results,
            priorTuples={k: v["tuples"] for k, v in published.items()},
            delta={k: {s: len(data) for s, data in x.items()} for k, x in changes.items()},
            documentary={
                k: Counter(p["disposition"] for p in pairs["pairs"] if p["key"][0] == k)
                for k in doc.RELATIONS
            },
            originalEdgeComparison=Counter(states.values()),
            changedExamples={k: len(v["assertions"]) for k, v in changed.items()},
            changedReadbackCases={k: v["readbackCases"] for k, v in changed.items() if v["readbackCases"]},
            competencyChecks=search.checks,
            competencyChanges={k: v for k, v in diff.items() if v},
            exactE12Witness=bool(search.reviewed),
            competencyStatus="partial offline cross-checks only",
        )
    return public, review


def report(data):
    """Summarize count changes and limit interpretation to the evaluated paths."""
    lines = [
        "# Recovered directed fact searches",
        "",
        "| Pattern | Prior | Physical | Counted | Logical | Complete / eligible | Full trace | Confirmed / unreviewed | Added | Lost | Changed |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k, v in data["patterns"].items():
        a, d = v["anchors"], data["delta"][k]
        lines.append(
            f"| {k} | {data['priorTuples'][k]} | {v['physicalTuples']} | {v['tuples']} | {v['logicalTuples']} | {a['complete']} / {a['eligible']} | {v['traceability']['full']} | {v['semantics']['confirmed']} / {v['semantics']['unreviewed']} | {d['added']} | {d['removed']} | {d['changed']} |"
        )
    lines.extend(
        [
            "",
            "Counts describe stored paths. No recall or absence inference follows. Changes use the original counting key and compare the selected witness. FR-05 and FR-06 condition entry on the target relation. Historical review labels remain scoped to their original objects.",
            "",
            "Confirmation follows the original execution rules, including only exact prior evidence. The complementary documentary classifications remain separate. The [aggregate JSON](facts.json) supplies branch counts, support levels, units, protocol hashes and scope limits for every pattern.",
            "",
            "## Documentary review",
            "",
        ]
    )
    for k, counts in data["documentary"].items():
        lines.append(f"- {k} has " + ", ".join(f"{v} {s}" for s, v in sorted(counts.items())) + ".")
    lines.extend(
        [
            "",
            "## Competency questions",
            "",
            "Changed example bindings or records affect "
            + (", ".join(sorted(data["changedExamples"])) or "no historical question")
            + ". Offline path counts differ for "
            + (", ".join(sorted(data["competencyChanges"])) or "no comparable question")
            + ". The full Cypher replay and review of changed witnesses remain separate.",
            "",
        ]
    )
    for label, cases in data["changedReadbackCases"].items():
        lines.append(
            f"Recheck {label} readback " + ", ".join(cases) + " against the recovered identity paths."
        )
    lines.extend(
        [
            "",
            "Reproduce from the repository root with `python -B -m src.evaluation.recovery_evaluation build` and check with `python -B -m src.evaluation.recovery_evaluation verify`.",
            "",
        ]
    )
    return "\n".join(lines)


def competency(session):
    """Replay original queries after exhaustive readback and isolate new observations."""
    inputs, prior, _, _ = historical()
    offline = st.load(st.OUT / "facts.json")
    require(inputs == offline["inputs"], "OFFLINE_INPUTS")
    with patch.multiple(cq, DATABASE=rep.DATABASE, NAVIGATION=rep.TARGET, TARGET_COUNTS=rep.target_counts()):
        rows = json.loads(json.dumps(cq.evaluate(session)))
    require(all(q["execution"] == ("excluded" if q["id"] == "E-15" else "ok") for q in rows), "QUERY_FAILURE")
    review = {}
    for q, old in zip(rows, prior["questions"], strict=True):
        label = q["id"]
        require(label == old["id"], "QUESTION_ORDER")
        for field, v in offline["competencyChecks"].get(label, {}).items():
            require(q["counts"][field] == v, "PATH_CROSSCHECK:" + label + field)
        changed = [
            k
            for k in ("examples", "attributes", "identities", "counts", "review", "outcome")
            if old.get(k) != q.get(k)
        ]
        if changed or q.get("review") or label in offline["changedExamples"]:
            review[label] = dict(
                fields=changed, affectedHistoricalWitnesses=offline["changedExamples"].get(label, 0)
            )
    result = dict(
        inputs=inputs,
        readback=st.sha(st.PRIVATE / "readback.json"),
        questions=rows,
        review=review,
        summary=Counter(q.get("outcome", q["execution"]) for q in rows),
    )
    st.publish(st.PRIVATE / "competency.json", result, False)
    return dict(summary=result["summary"], review=sorted(review))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "verify", "competency"])
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if args.action == "competency":
        print(rep.terminal(args.execute, after=competency))
    else:
        verify = args.action == "verify"
        data, review = compute()
        path = st.PRIVATE / "witnesses.json"
        st.publish(path, review, verify)
        data["privateSha256"] = st.sha(path)
        st.publish(st.OUT / "facts.json", data, verify)
        st.publish(st.OUT / "facts.md", report(data), verify)
        print(report(data))
