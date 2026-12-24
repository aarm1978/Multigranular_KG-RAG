"""R5 offline recovery packages. Each stage publishes once and replays separately."""
import argparse
from contextlib import contextmanager, ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import yaml

from src.assembly import Assembly, VERSION, documentary, navigation, neo4j_properties as historical
from src.assembly import recovery_alignment as align, recovery_provenance as support
from src.assembly import source_links as links, source_policy, step15 as a

require, sha, load = a.require, a.sha, a.prod.load
BASE = Path("var/study2_step15")
ASSEMBLY = BASE / "assembly-extended/v1"
LINKS = BASE / "source-links-extended/v1"
ORDER70 = BASE / "source-navigation-extended/v1"
ROOTS = dict(order60=align.OUTPUT, assembly=ASSEMBLY, links=LINKS, order70=ORDER70)
MAPPING = align.GRAPH / "graph/node-mapping.jsonl"
V2, STAMP = historical.PACKAGE, historical.MANIFEST


def check(root):
    """Verify sealed package members and every recorded dependency, including parent manifests."""
    stamp = load(root / "manifest.sha256")
    require(sha(root / "manifest.json") == stamp, "MANIFEST_DRIFT:" + str(root))
    mf = load(root / "manifest.json")
    require(mf["complete"] and mf["ontologyVersion"] == "0.1.9", "INCOMPLETE")
    for k, h in mf["outputHashes"].items():
        require(sha(root / k) == h, "OUTPUT_DRIFT:" + k)
    for path, h in mf["inputHashes"].items():
        require(sha(Path(path)) == h, "INPUT_DRIFT:" + path)
    return stamp


def write_manifest(stage, summary, inputs, **fields):
    """Bind all staged bytes without introducing temporary paths."""
    a.prod.save(stage / "summary.json", summary)
    data = dict(
        complete=True,
        ontologyVersion="0.1.9",
        inputHashes=inputs,
        outputHashes={p.name: sha(p) for p in stage.iterdir()},
        **fields
    )
    (stage / "manifest.json").write_bytes(a.encoded(data))


def assembly(stage):
    """Extend the trust registry with Order 60 and the historical metadata pins."""
    pin = align.Inputs()
    pin.expected[str(V2 / "manifest.json")] = STAMP
    pin.package(V2)
    stamp = check(align.OUTPUT)
    require(stamp == "3ff63511e40ac2ab3352fe420818231d82abca5a94b6b7688e55cf90acdd93b6", "ORDER60_DRIFT")
    pin.expected[str(align.OUTPUT / "manifest.json")] = stamp
    pin.package(align.OUTPUT)
    summary = support.build(stage, pin)
    write_manifest(
        stage,
        summary,
        pin.used,
        version=VERSION,
        inheritedGraphSha256=pin.used[str(align.OUTPUT / "snapshot.json")],
    )


@contextmanager
def parents(navigation_stage):
    """Bind the native single-process readers to verified recovery parents for this operation."""
    stamp = check(ASSEMBLY)
    with ExitStack() as stack:
        for module in (links, documentary, historical):
            stack.enter_context(patch.multiple(module, PACKAGE=ASSEMBLY, MANIFEST=stamp))
        for module in (links, documentary):
            stack.enter_context(patch.object(module, "MAPPING", MAPPING))
        if navigation_stage:
            parent = check(LINKS)
            for module in (navigation, documentary):
                stack.enter_context(patch.multiple(module, BASE=LINKS, PARENT=parent))
        yield


@contextmanager
def reader(root=ORDER70):
    """Open the appropriate verified Step 15 graph and read-only provenance index."""
    require(root in (ASSEMBLY, LINKS, ORDER70), "UNKNOWN_PACKAGE")
    with parents(root == ORDER70):
        check(root)
        with Assembly(root) as base:
            yield base


def derivative(stage, nav, build):
    """Run native source policies and full graph, index and documentary replay checks."""
    with parents(nav), Assembly(LINKS if nav else ASSEMBLY) as base:
        pin = documentary.Pins(base) if nav else links.Pins(base)
        for module in (links, source_policy, documentary, navigation):
            path = Path(module.__file__).relative_to(Path.cwd())
            pin.expected.setdefault(str(path), sha(path))
            pin(path)
        runner = Path(__file__).resolve().relative_to(Path.cwd())
        pin.expected.setdefault(str(runner), sha(runner))
        pin(runner)
        spec = yaml.safe_load(pin(a.SPEC).read_bytes())
        require(spec["ontology"]["version"] == "0.1.9", "ONTOLOGY")
        signatures = a.Signatures(spec)
        graph = base.graph()
        classes = a.validate(graph, signatures)
        if nav:
            selection = pin(align.Inputs().order50 / "selections.jsonl")
            summary = navigation.package(stage, base, pin, graph, signatures, build)
            require(summary["complete"] and not summary["unresolved"], "UNRESOLVED_NAVIGATION")
            roots = [x["source"] for x in a.d.rows(stage / navigation.AUDIT) if x["status"] == "inventory"]
            papers = {x["retained"] for x in roots if x["family"] == "publications"}
            selected = {x["ownerGraphID"] for x in a.d.rows(selection)}
            require(
                papers == selected and {x["family"] for x in roots} == documentary.INVENTORIES.keys(),
                "OWNER_COVERAGE",
            )
            return
        candidates = links.candidates(base, pin, classes)
        weaker = links._precedence_map(yaml.safe_load(pin(links.PUBLICATIONS).read_bytes()))
        added, delta, stats = source_policy.plan(graph, candidates, signatures, weaker)
        graph["edges"].extend(added)
        graph["snapshot_type"] = source_policy.POLICY
        a.validate(graph, signatures)
        summary = dict(
            stats,
            complete=True,
            unresolved=0,
            nodes=len(classes),
            edges=len(graph["edges"]),
            added=len(added),
            reused=sum(x["disposition"] == "reused" for x in delta),
        )
        if build:
            links.write(stage, base, graph, delta, summary, pin.used)
        links.check(stage, base, graph, delta, summary, pin.used)


def run(name, action):
    """Rebuild in scratch for the initial stages and use native replay for both derivatives."""
    root = ROOTS[name]
    build = action == "build"
    require(action in ("build", "verify"), "UNKNOWN_ACTION")
    if build:
        require(not root.exists(), "FRESH_OUTPUT_REQUIRED:" + str(root))
        root.parent.mkdir(parents=True, exist_ok=True)
    else:
        check(root)
    with TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp) / "package"
        stage.mkdir()
        if name == "order60":
            inputs, summary = align.build(stage)
            write_manifest(stage, summary, inputs, version="order60-extended/1")
        elif name == "assembly":
            assembly(stage)
        else:
            derivative(stage if build else root, name == "order70", build)
        if build:
            a.prod.save(stage / "manifest.sha256", sha(stage / "manifest.json"))
            check(stage)
            stage.rename(root)
        elif name in ("order60", "assembly"):
            require(load(stage / "manifest.json") == load(root / "manifest.json"), "REPLAY_DRIFT")
    return dict(package=str(root), manifest=sha(root / "manifest.json"), summary=load(root / "summary.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=ROOTS)
    parser.add_argument("action", choices=("build", "verify"))
    args = parser.parse_args()
    print(json.dumps(run(args.stage, args.action), sort_keys=True))
