"""Build, replay or analyze the single frozen Step 14 confirmatory evaluation."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from . import confirmatory_design as design
from . import projected, workload
from .prepare import publish, require, write

ROOT = projected.DEFAULT.parent / "confirmatory-v1"
PROTOCOL = Path("docs/study2_step14_confirmatory_evaluation_v1.md")
CASES = projected.INVENTORY / "cases.jsonl"
MANIFEST = projected.authority.ROOT / "manifest.json"
PILOTS = [
    projected.DEFAULT.with_name(f"researcher-pilot-v{i}") / "private/mapping.json"
    for i in (1, 2, 3)
]
PINS = {
    PROTOCOL: "bc11439eb1ed08a3ffb18103f23074cb40e8bee9eb29abb143fad697cdad7533",
    Path(
        "src/annotation/alignment_review/confirmatory_design.py"
    ): "ed02ede83045e45b86db0c5b20df1636371656f7eefe59d7b9f0e825cffae17d",
    MANIFEST: "cda29232f06164b54939c4d5c51e3cf20bbd2c4c9beb3927ace5350aae77a533",
    CASES: "1a62e6966c4b9825166b71936aaeb1eeb2ba4bef2835b50c465c0c673325241c",
    PILOTS[0]: "1cc77061aeeea856d75deace4528916c210b6c39903cf4ea18bcc5cbf3f9768d",
    PILOTS[1]: "8c9236ed6c2d0a372edf33f0492c5cd675643a08b6f5cfc9f3bccac9c3778850",
    PILOTS[2]: "664eb4e09f7752c8c3731de5a1cda03b4f221d6ed1f60fc260af79a80e704cbc",
}
sha = projected.authority.sha
CONFIRM = "Confirmatory alignment evaluation"
PRACTICE = "Calibration practice"
ASSETS = {
    "app.py",
    "http_local.py",
    "cases.json",
    "package-manifest.json",
    "static/app.js",
    "static/index.html",
    "static/save_coordinator.js",
    "static/style.css",
}
INSTRUCTIONS = """# Alignment review

Extract this ZIP to a writable local folder. Open a terminal in the extracted Reviewer folder.
Use Python 3.9 or newer. Keep each session and its files together. Use one browser tab.

## Common calibration

Run `python3 calibration/app.py serve --port 8794` and open http://127.0.0.1:8794.
Practice on the two examples. Discuss how to check every identity member, distinguish a
material counterexample from insufficient evidence, and check relation direction.
Keep practice answers in this separate session. Stop the server with Ctrl+C.

## Independent review

Run `python3 app.py serve --port 8794` and open http://127.0.0.1:8794.
Choose Start review. Assess each hypothesis independently using the original evidence.
Supported identity requires review of the complete group. Unsupported requires a material
counterexample. For a relation, check both endpoints, predicate meaning and direction.
Choose Insufficient evidence if you completed the review but cannot establish the
hypothesis. Leave an unfinished case unanswered. Previous allows corrections.

Changes autosave. Choose Pause before a break. To resume after closing the app, run the
same command from the same folder and choose Resume review. After the last case use
Save & finish. Export the confirmatory results from this folder with
`python3 app.py export --output results.json`. The export includes timing and unanswered
cases. Use a fresh filename for any later export. Return the confirmatory export to
the study coordinator. Keep the calibration session separate.
"""


def selection():
    """Validate frozen inputs and enumerate the one authorized draw and assignments."""
    for p, digest in PINS.items():
        require(sha(p) == digest, f"Frozen input drift: {p}")
    projected.authority.verify(projected.authority.ROOT)
    rows = list(projected.rows(CASES))
    align = MANIFEST.parent / "alignment"
    # Relate every workload key and its design fields to the population before drawing.
    lookup = {design.key(r): r for r in rows}
    checked = set()
    for file in (projected.authority.AUTO, projected.authority.REL):
        for f in projected.rows(align / file):
            identity = "groupID" in f
            k = design.key(
                dict(
                    frameKey=f["groupID"]
                    if identity
                    else [f["subject"], f["predicate"], f["object"]]
                )
            )
            r = lookup[k]
            require(
                k not in checked
                and f["authority"] == "automatic_prediction"
                and r["phase"] == ("Identity" if identity else "Typed relation")
                and r["scope"] == f["identityScope" if identity else "evidenceScope"]
                and r["groupSize"] == f.get("size")
                and r["predicate"] == f.get("predicate"),
                "Frame join drift",
            )
            checked.add(k)
    require(
        checked == lookup.keys()
        and Counter(r["phase"] for r in rows)
        == {"Identity": 1629, "Typed relation": 221},
        "Incomplete population",
    )
    exposed = {
        design.key(v)
        for path in PILOTS
        for v in json.loads(path.read_bytes())["cases"].values()
    }
    # v2/v3 also contain exact reprojections of the earlier surviving v1 cases.
    sample, strata = design.draw(rows)
    assignments = design.allocate(sample, exposed)
    selected = {design.key(r) for r in sample}
    practice = design.calibration(rows, selected, exposed)
    require(
        len(selected) == 240
        and selected == {design.key(r) for rr in assignments.values() for r in rr}
        and not exposed.intersection(design.key(r) for r in assignments[1]),
        "Invalid assignment",
    )
    return assignments, practice, strata, exposed


def package(directory, materials, cases, reviewer, purpose):
    """Relabel cases locally, keeping full mappings in the custodian directory."""
    public = dict(evaluator=reviewer, purpose=purpose, cases=[])
    private, counts = {}, []
    for i, r in enumerate(cases, 1):
        cid = f"C{i:02}"
        original, mapping = materials[design.key(r)]
        c = dict(original, id=cid)
        frame = dict(
            size=r["groupSize"],
            predicate=r["predicate"],
            endpointSizes=r["endpointSizes"],
        )
        metrics = workload.measure(c, frame, mapping["frameKey"])
        require(all(metrics[k] == r[k] for k in metrics), "Reviewer workload drift")
        require(
            set(mapping["representatives"]) == {m["id"] for m in c["occurrences"]},
            "Representative binding drift",
        )
        public["cases"].append(c)
        private[cid] = mapping
        counts.append(dict(metrics, case=cid))
    publish(directory, public, private, counts, MANIFEST.parent)
    return sha(directory / "reviewer/cases.json")


def archive(path, evaluation, calibration):
    """Distribute only allowlisted application files and instructions with stable ZIP bytes."""
    with ZipFile(path, "x") as z:

        def add(name, data):
            info = ZipInfo(path.stem + "/" + name, date_time=(2026, 11, 28, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            z.writestr(info, data, compress_type=ZIP_DEFLATED)

        add("README.md", INSTRUCTIONS.encode())
        for prefix, folder in (("", evaluation), ("calibration/", calibration)):
            files = {
                p.relative_to(folder).as_posix()
                for p in folder.rglob("*")
                if p.is_file()
            }
            require(files == ASSETS, "Unexpected reviewer file")
            for name in sorted(files):
                add(prefix + name, (folder / name).read_bytes())


def build(output):
    """Materialize deterministic blinded ZIPs and a private weighted case ledger atomically."""
    require(not output.exists(), "Output already exists")
    assignments, practice, strata, exposed = selection()
    all_rows = [r for rr in assignments.values() for r in rr] + practice
    keys = {
        k: [r["frameKey"] for r in all_rows if r["phase"] == phase]
        for k, phase in (("identity", "Identity"), ("relations", "Typed relation"))
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        tmp = Path(tmp)
        combined = tmp / "source"
        projected.prepare(combined, "preparation", keys)
        blinded = json.loads((combined / "reviewer/cases.json").read_bytes())["cases"]
        mappings = json.loads((combined / "private/mapping.json").read_bytes())["cases"]
        materials = {
            design.key(mappings[c["id"]]): (c, mappings[c["id"]]) for c in blinded
        }
        require(len(materials) == 242, "Calibration overlap or missing case")
        stage = tmp / "release"
        (stage / "private").mkdir(parents=True)
        practice_dir = tmp / "practice"
        package(practice_dir, materials, practice, "Calibration", PRACTICE)
        (practice_dir / "private/mapping.json").rename(
            stage / "private/calibration.json"
        )
        ledger, loads, hashes = [], {}, {}
        for i, rr in assignments.items():
            name = f"Reviewer-{i}"
            directory = tmp / name
            digest = package(directory, materials, rr, name, CONFIRM)
            (directory / "private/mapping.json").rename(
                stage / "private" / (name + ".json")
            )
            archive(
                stage / (name + ".zip"),
                directory / "reviewer",
                practice_dir / "reviewer",
            )
            load = Counter()
            for j, r in enumerate(rr, 1):
                h = r["stratum"]
                ledger.append(
                    dict(
                        reviewer=name,
                        case=f"C{j:02}",
                        frameKey=r["frameKey"],
                        phase=r["phase"],
                        stratum=h,
                        pilotExposed=design.key(r) in exposed,
                        inclusionProbability=strata[h]["inclusionProbability"],
                        designWeight=strata[h]["designWeight"],
                    )
                )
                load.update(
                    {
                        r["phase"]: 1,
                        "identityMembers": r["groupSize"] or 0,
                        **{
                            k: r[k]
                            for k in ("artifacts", "evidenceDisplays", "evidenceWords")
                        },
                    }
                )
            loads[name] = dict(load, largestGroup=max(r["groupSize"] or 0 for r in rr))
            hashes[name] = dict(package=digest, zip=sha(stage / (name + ".zip")))
        write(
            stage / "private/design.json",
            dict(
                seed=design.SEED,
                protocolCommit="a298d9d444ff5d55cd77b10152263a3fc5678c44",
                inputHashes={str(p): d for p, d in PINS.items()},
                strata=strata,
                assignments=ledger,
                reviewers=hashes,
                workload=loads,
            ),
        )
        stage.rename(output)
    return loads


def results(directory, exports):
    """Join final exports by reviewer, exact package digest and neutral case alias."""
    frozen = json.loads((directory / "private/design.json").read_bytes())
    records = {}
    received = set()
    for path in exports:
        report = json.loads(path.read_bytes())
        name = report["evaluator"]
        require(
            name in frozen["reviewers"]
            and name not in received
            and report["purpose"] == CONFIRM
            and report["packageSha256"] == frozen["reviewers"][name]["package"],
            "Wrong or duplicate reviewer export",
        )
        received.add(name)
        expected = {
            r["case"]: r["phase"]
            for r in frozen["assignments"]
            if r["reviewer"] == name
        }
        require(
            len(report["cases"]) == len(expected)
            and {r["case"] for r in report["cases"]} == expected.keys(),
            "Incomplete or duplicated export case list",
        )
        for r in report["cases"]:
            answer = r["judgment"]
            require(
                r["phase"] == expected[r["case"]]
                and (answer is None or answer in design.CATEGORIES[:3])
                and (
                    r["phase"] != "Identity"
                    or answer != "Supported"
                    or r["completeReview"] is True
                ),
                "Invalid judgment",
            )
            records[name, r["case"]] = answer or "Missing"
    observations = defaultdict(list)
    missing = Counter()
    missing_h = Counter()
    for r in frozen["assignments"]:
        ans = records.get((r["reviewer"], r["case"]), "Missing")
        observations[r["stratum"]].append(ans)
        if ans == "Missing":
            missing[r["reviewer"]] += 1
            missing_h[r["stratum"]] += 1
    return dict(
        populations=design.analyze(frozen["strata"], observations),
        missingByReviewer=missing,
        missingByStratum=missing_h,
        absentExports=sorted(set(frozen["reviewers"]) - received),
    )


def verify(directory):
    """Replay frozen selection, evidence assembly, weights, ZIPs and private crosswalks byte for byte."""
    with tempfile.TemporaryDirectory() as tmp:
        replay = Path(tmp) / "release"
        loads = build(replay)
        for p in replay.rglob("*"):
            if p.is_file():
                require(
                    sha(p) == sha(directory / p.relative_to(replay)),
                    "Replay drift: " + p.name,
                )
    return loads


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("build", "verify", "analyze"))
    parser.add_argument("--directory", type=Path, default=ROOT)
    parser.add_argument("--exports", type=Path, nargs="+")
    args = parser.parse_args()
    if args.mode == "analyze" and not args.exports:
        parser.error("Supply the available final reviewer exports")
    operation = {"build": build, "verify": verify}
    outcome = (
        results(args.directory, args.exports)
        if args.mode == "analyze"
        else operation[args.mode](args.directory)
    )
    print(json.dumps(outcome, indent=2))
