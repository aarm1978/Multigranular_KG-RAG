"""Seal R6 from existing files only. Never connect to a database or execute queries."""
import argparse
from collections import Counter
import re

from src.evaluation import recovery_evaluation as ev

st, rep, require = ev.st, ev.rep, ev.require
RDF = "38c5bd00095701995b8294989ee95e560b771108d292bc53bf16ad4c553909dd"
READBACK = "d11f6c7fab59c11f1208fcbd4e187587eedf9249f0fe9e5d900aa41fb9ad61af"
REPLAY = "eacfea2022515c2c7c8d0d292e81a9968fe7dc55e71d3f50b2fe6aed7b0b8cee"
DECISIONS = {"E-12": "complete", "E-16": "partial", "E-18": "complete"}


def survey(rows):
    """Retain observed statuses and separate the three researcher dispositions."""
    require([q["id"] for q in rows] == list(q["id"] for q in ev.cq.protocol().values()), "QUESTION_ORDER")
    records = []
    for q in rows:
        key = q["id"]
        if key == "E-15":
            require(q["execution"] == "excluded" and "outcome" not in q, "EXCLUSION")
            records.append(dict(id=key, execution="excluded"))
            continue
        observed = q["outcome"]
        require(
            q["execution"] == "ok" and (observed == "pending review") == (key in DECISIONS), "REVIEW_SCOPE"
        )
        final = DECISIONS.get(key, observed)
        require(final in {"complete", "partial", "empty"}, "OUTCOME")
        records.append(
            dict(
                id=key,
                execution="ok",
                observed=observed,
                outcome=final,
                authority="researcher" if key in DECISIONS else "retained observation",
                counts=q["counts"],
                reviewFlags=len(q["review"]),
            )
        )
    counts = Counter(x["outcome"] for x in records if "outcome" in x)
    return dict(questions=records, summary=counts, applicable=sum(counts.values()))


def nwm(q):
    """Keep generic, release and unresolved populations separate."""
    totals = {
        k: dict(
            referents=len(rows),
            **{
                field: sum(x[field] > 0 for x in rows.values())
                for field in ("papers", "repositories", "pages")
            },
        )
        for k, rows in q["NWM"].items()
    }
    require(
        totals["generic"] == dict(referents=17, papers=7, repositories=0, pages=0)
        and q["counts"]["completeReferents"] == 0,
        "NWM_SCOPE",
    )
    return totals


def evidence(w, transition, snapshot):
    """Check original readback IDs against the sealed evidence audit and recovered edges."""
    text = ev.facts.READBACK.read_text()
    cases = {}
    for key, case, relations in [
        ("E-12", "05", ["generatedBy"]),
        ("E-18", "02", ["describesFunction", "describesAlgorithm"]),
    ]:
        block = text.split(f"{key} / {case}", 1)[1].split("\nE-", 1)[0]
        ids = re.findall(r"^Assertion (.+)$", block, re.M)
        require(
            re.findall(r"^Relation (.+)$", block, re.M) == relations and len(ids) == len(relations), "CASE"
        )
        require(all(w["edgeComparison"][i] in {"bindings", "identical"} for i in ids), "EVIDENCE_CHANGE")
        cases[key] = ids
    (generation,) = cases["E-12"]
    function, algorithm = cases["E-18"]
    change = w["changedExamples"]["E-18"]["assertions"][algorithm]
    prior, current = change["memberships"][change["after"]["target"]]
    require(transition["replacements"][prior[0]] == current[0], "XGBOOST_SCOPE")
    ids = {generation, function, algorithm, current[1], prior[1]}
    edges = {x["id"]: x for x in snapshot["edges"] if x["id"] in ids}
    require(
        w["reviewedGeneration"] == generation
        and w["documentary"]["edges"][generation]["assertion"] == edges[generation]
        and edges[generation]["relation"] == "generatedBy"
        and generation not in w["affected"],
        "GENERATION",
    )
    a, b = edges[function], edges[algorithm]
    require(
        a["source"] == b["source"] == "github:repo:648387833"
        and a["relation"] == "describesFunction"
        and b["relation"] == "describesAlgorithm"
        and b == change["before"] == change["after"],
        "PROSE",
    )
    mapping = edges[current[1]]
    require(
        prior[1] not in edges
        and (mapping["source"], mapping["relation"], mapping["target"])
        == (b["target"], "consolidatesTo", current[0]),
        "MEMBERSHIP",
    )


def closure():
    """Check byte bindings and reconcile saved observations without rerunning evaluation."""
    pins, old, _, _ = ev.historical()
    rdf = ev.doc.read(rep.RDF / "manifest.json", RDF)
    require(rdf["inputHashes"] == rep.rdf_inputs(), "RDF_INPUTS")
    for name, h in rdf["outputHashes"].items():
        require(st.sha(rep.RDF / name) == h, "RDF_OUTPUT")
    summary = st.load(rep.RDF / "summary.json")
    db = ev.doc.read(st.PRIVATE / "readback.json", READBACK)
    cq = ev.doc.read(st.PRIVATE / "competency.json", REPLAY)
    reports = {
        name: st.sha(st.OUT / name) for name in ("facts.json", "structure.json", "representations.json")
    }
    facts = st.load(st.OUT / "facts.json")
    plan = st.load(st.OUT / "representations.json")
    structure = st.load(st.OUT / "structure.json")["stages"]["70"]["full"]
    require(
        cq["inputs"] == facts["inputs"] == pins
        and cq["readback"] == READBACK
        and db["database"] == rep.DATABASE
        and db["manifest"] == rep.TARGET.manifest,
        "REPLAY_BINDINGS",
    )
    for k in ("nodes", "edges"):
        require(db["counts"][k] == summary[k] == plan["target"][k] == structure[k], "GRAPH_COUNTS")
    require(
        db["verification"]["canonicals"]
        == st.load(st.OUT / "structure.json")["consolidation"]["full"]["identity"]["canonicalGroups"]
        and db["verification"]["families"] == sorted(rep.neo.FAMILIES),
        "READBACK",
    )
    w = ev.doc.read(st.PRIVATE / "witnesses.json", facts["privateSha256"])
    transition = ev.doc.read(st.PRIVATE / "transition.json", plan["transitionSha256"])
    evidence(w, transition, ev.doc.read(rep.TARGET.path / "snapshot.json", structure["sourceSha256"]))
    rows = cq["questions"]
    result = survey(rows)
    require(Counter(q.get("outcome", q["execution"]) for q in rows) == cq["summary"], "OBSERVATIONS")
    for q, original in zip(rows, old["questions"], strict=True):
        require(q.get("queries") == original.get("queries"), "QUERY_DRIFT")
        for name, n in facts["competencyChecks"].get(q["id"], {}).items():
            require(q["counts"][name] == n, "PATH_CHECK")
    return dict(
        version="R6-closure/1",
        executionCommit="b7c13f784f22af5ec286a6d516be49d493c66cc5",
        hashes=dict(
            rdfManifest=RDF,
            readback=READBACK,
            competency=REPLAY,
            protocol=pins[str(ev.cq.DOC)],
            historicalReadback=pins[str(ev.facts.READBACK)],
            **reports,
        ),
        rdf=dict(
            summary=summary, outputs=rdf["outputHashes"], verification="independent researcher-terminal parse"
        ),
        neo4j=db,
        observed=cq["summary"],
        nwm=nwm(rows[15]),
        readbackCases={"E-12": "05", "E-18": "02"},
        changedFields={k: x["fields"] for k, x in cq["review"].items() if x["fields"]},
        **result,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "verify"])
    data = closure()
    path = st.OUT / "closure.json"
    st.publish(path, data, parser.parse_args().action == "verify")
    print(data["summary"], st.sha(path))
