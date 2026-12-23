"""Offline Step 13 supplement. Historical private generators are required, never edited."""
from __future__ import annotations

import ast
import json
import subprocess
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from . import full_corpus_gpt61_batch as batch
from . import full_corpus_gpt61_production as base
from . import source_units as su
from .request_builder import PROJECT_ROOT as ROOT, canonical_json, sha256_bytes as sha, load_yaml_object
from .resumable_production_journal import require, replace_atomic

D = ROOT / "var/study2_step13"
OUT = D / "publications-recovery/v1"
MODEL = "gpt-6.1-sol"
CLOSURE = "3fa9f8fd31ac37691c00ab71d62f92fb5eff4b1f"
OWL = "src/ontology/ciroh_ontology.owl"
SOURCE_COMMIT = "f9bef8832cb398be68d490191fbbc38ab18d3e97"
CLASSIFIER = D / "publication-routing-classifier/v0.3"
PILOT = ROOT / "data/curation/papers/pilot1/publication_pilot1_source_unit_inventory.jsonl"
HINTS = D / "publication-structural-prerouting/v0.1/build_ledger.py"
CORPUS = ROOT / "data/interim/papers/ciroh_publication_corpus.json"
PINS = {
    PILOT: "7a3a4941e6c07deee96b19c7619e0b9c5000ad6fadf5bf17379e37229562b07e",
    HINTS: "415302c96b3cdee8a6beff9429e8d71e64993046d88c501eeb6cac51894d2c05",
    D
    / "publication-classifier-full-population/v0.1/manifest.json": "257ebf963025b1fbaeb733af51327cb0fe27432cb627154aec9dc83a3c30d263",
    D
    / "publications-production-verification/v1/verification.json": "5593af693252a83b4b73267aeffa3607da4e96f36b81052bb6c4b439ce3b975f",
    base.PARENT: base.PARENT_SHA,
}


def unique(pairs: list) -> dict:
    """Reject duplicate keys, including in authentic returned JSON."""
    obj = dict(pairs)
    require(len(obj) == len(pairs), "DUPLICATE_KEY")
    return obj


def read(path: Path) -> dict:
    """Read a local JSON authority."""
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def save(path: Path, value) -> str:
    """Publish once under the recovery lock, or require exact reproducibility."""
    data = value if isinstance(value, bytes) else canonical_json(value) + b"\n"
    if path.exists():
        require(path.read_bytes() == data, "RECOVERY_DRIFT " + path.name)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        replace_atomic(path, data)
    return sha(data)


def verify(pins: dict) -> None:
    """Resolve only the original OWL from Git. Never substitute a current ontology."""
    for rel, digest in pins.items():
        path = ROOT / rel
        data = (
            subprocess.check_output(["git", "show", f"{SOURCE_COMMIT}:{OWL}"], cwd=ROOT)
            if path == ROOT / OWL
            else path.read_bytes()
        )
        require(sha(data) == digest, "HISTORICAL_AUTHORITY_DRIFT " + str(rel))


def authorities() -> SimpleNamespace:
    """Check frozen generators before importing any private helper."""
    verify(PINS)
    parent = read(base.PARENT)
    classifier = read(D / "publication-classifier-full-population/v0.1/manifest.json")
    for pins in (parent["generatorPins"], parent["authorityPins"], classifier["authorityPins"], base.PINS):
        verify(pins)
    source = read(D / "publication-source-unit-extension/v0.2/manifest.v0.2.json")
    require(source["checkpoint"] == SOURCE_COMMIT, "SOURCE_VERSION")
    verify(source["verifiedAuthorityPins"])
    verify(source["prospectiveOntology"]["acceptanceRecords"])
    verify({source["algorithm"]["path"]: source["algorithm"]["sha256"]})
    verification = read(D / "publications-production-verification/v1/verification.json")
    verify(
        {batch.RUN / name: verification["inputHashes"][name] for name in ("run-manifest.json", "head.json")}
    )
    historical = read(batch.RUN / "run-manifest.json")
    entries = historical["requests"]
    require(
        historical["parentPreflightSha256"] == base.PARENT_SHA
        and Counter(x["paperID"] for x in entries)
        == Counter({k: v["requests"] for k, v in verification["coverage"]["paperID"].items()})
        and len({x["identity"]["requestID"] for x in entries})
        == len({x["passIdentity"] for x in entries})
        == 10893,
        "HISTORICAL_REQUEST_COVERAGE",
    )
    by_owner = {x["identity"]["requestID"]: x["paperID"] for x in entries}
    require(
        all(
            by_owner.get(rid) == owner
            for owner, v in verification["coverage"]["paperID"].items()
            for rid in v["exceptionRequestIDs"]
        ),
        "EXCEPTION_OWNER_DRIFT",
    )
    stream = base.load_module("recovery_stream", base.V2 / "stream.py")
    paired = base.load_module(
        "recovery_paired", ROOT / next(p for p in base.PINS if p.endswith("/paired.py"))
    )
    return SimpleNamespace(
        stream=stream,
        paired=paired,
        source=source,
        verification=verification,
        classifier=base.load_module("recovery_classifier", CLASSIFIER / "prepare.py"),
        schema=read(CLASSIFIER / "classifier-output.schema.json"),
        pins=parent["authorityPins"],
    )


def reconcile(owners: list, historical: dict, missing: set) -> None:
    """Require a disjoint exhaustive partition, preserving all terminal exceptions."""
    require(
        len(owners) == len(set(owners)) == 228
        and len(historical) == 216
        and missing == set(su.PILOT_ARTIFACT_IDS)
        and missing.isdisjoint(historical)
        and set(owners) == set(historical) | missing,
        "OWNER_PARTITION",
    )
    exceptions = [rid for x in historical.values() for rid in x["exceptionRequestIDs"]]
    require(
        len(exceptions) == len(set(exceptions)) == 7
        and sum(x["requests"] for x in historical.values()) == 10893
        and all(
            x["requests"] > 0 and x["accepted"] + len(x["exceptionRequestIDs"]) == x["requests"]
            for x in historical.values()
        ),
        "HISTORICAL_COVERAGE",
    )


def inventory(a: SimpleNamespace) -> list:
    """Rebuild only the pilot complement of completed production under contract 0.1.2."""
    corpus, records = su.load_phase_a_records(CORPUS, su.PILOT_ARTIFACT_IDS)
    old = {u["sourceUnitID"]: u for u in map(json.loads, PILOT.read_bytes().splitlines())}
    historical = a.verification["coverage"]["paperID"]
    owners = [str(r["local_paper_id"]) for r in corpus["publications"]]
    reconcile(owners, historical, {u["paperID"] for u in old.values()})
    papers = Counter(
        n["attributes"]["canonicalArtifactId"]
        for n in read(CORPUS.with_name("publication_nodes_edges.json"))["nodes"]
        if n["class"] == "Paper" and n["attributes"]["recordType"]
    )
    require(
        papers == Counter(r["canonical_artifact_id"] for r in corpus["publications"]) and len(papers) == 228,
        "PAPER_COVERAGE",
    )
    units = []
    coverage = {k: dict(stage="historical", **v) for k, v in historical.items()}
    for record in records:
        owner = str(record["local_paper_id"])
        path = record["source_files"]["markdown_path"]
        su.validate_source_file(ROOT / path, path, path)
        rows, _ = su.build_document_units(
            record, (ROOT / path).read_bytes(), corpus["schema_version"], corpus["phase_a_version"]
        )
        for u in rows:
            prior = old.pop(u["sourceUnitID"])
            require(
                prior["contractVersion"] == "0.1.1"
                and u["contractVersion"] == "0.1.2"
                and all(prior[k] == u[k] for k in prior if k not in ("contractVersion", "inputHash"))
                and u["validationResults"]["valid"],
                "PILOT_COMPATIBILITY " + u["sourceUnitID"],
            )
        units.extend(rows)
        coverage[owner] = dict(
            stage="recovery", eligibility=dict(Counter(u["eligibility"] for u in rows)), primary=True
        )
    require(
        not old and len(units) == 358 and sum(u["requestEligible"] for u in units) == 267, "UNIT_PARTITION"
    )
    digest = save(OUT / "units.jsonl", su.serialize_inventory(units))
    save(
        OUT / "source.json",
        dict(
            checkpoint=CLOSURE,
            ontologyCommit=SOURCE_COMMIT,
            algorithm=a.source["algorithm"],
            prospectiveOntology=a.source["prospectiveOntology"],
            pilotSha256=PINS[PILOT],
            inventorySha256=digest,
            owners=coverage,
            historicalVerificationSha256=PINS[
                D / "publications-production-verification/v1/verification.json"
            ],
        ),
    )
    return units


def nested(module, names: set, **bindings) -> dict:
    """Reuse pinned nested builders without invoking their historical main programs."""
    path = Path(module.__file__)
    main = next(
        n for n in ast.parse(path.read_bytes()).body if isinstance(n, ast.FunctionDef) and n.name == "main"
    )
    funcs = [n for n in main.body if isinstance(n, ast.FunctionDef) and n.name in names]
    require(len(funcs) == len(names), "MISSING_FROZEN_BUILDER")
    ns = {**vars(module), **bindings}
    exec(compile(ast.Module(body=funcs, type_ignores=[]), str(path), "exec"), ns)
    return ns


def classifier_builder(a: SimpleNamespace, units: list):
    """Reproduce direct and inherited structural hints without eligibility changes."""
    module = base.load_module("recovery_hints", HINTS)
    evidence = nested(module, {"evidence"})["evidence"]
    sections = {(u["paperID"], u["sectionID"]): u for u in units}
    hints = {}
    for u in units:
        if not u["requestEligible"]:
            continue
        hits, flags = evidence(u, "direct")
        direct = {x["categoryID"] for x in hits if x["evidenceMode"] == "direct"}
        context = {x["categoryID"] for x in hits if x["evidenceMode"] != "direct"}
        for sid in u["sectionPath"]:
            if sid == u["sectionID"]:
                continue
            hits, extra = evidence(sections[u["paperID"], sid], "inherited_context_hint")
            context.update(x["categoryID"] for x in hits)
            flags.extend(extra)
        hints[u["sourceUnitID"]] = dict(
            directCategoryCandidates=sorted(direct),
            contextualCategoryHints=sorted(context),
            scopeReviewFlags=flags,
        )
    return nested(
        a.classifier,
        {"inputunit", "body"},
        sections=sections,
        hints=hints,
        categories=read(CLASSIFIER / "classifier-contract.v0.3.json")["categories"],
        schema=a.schema,
    )["body"]


def classifications(a: SimpleNamespace, units: list):
    """Keep v0.3 packing and schema; bind the model-only substitution explicitly."""
    body = classifier_builder(a, units)
    p = a.classifier
    current = []
    groups = []
    for u in sorted(units, key=lambda x: (x["paperID"], x["startOffsetInDocument"], x["sourceUnitID"])):
        if not u["requestEligible"]:
            continue
        trial = current + [u]
        if current and (
            u["paperID"] != current[0]["paperID"]
            or len(trial) > p.MAX_UNITS
            or sum(len(x["text"].encode()) for x in trial) > p.MAX_TEXT_BYTES
            or len(body(trial)["input"].encode()) > p.MAX_INPUT_BYTES
        ):
            groups.append(current)
            current = []
        current.append(u)
    if current:
        groups.append(current)
    fields = (
        "sourceUnitID",
        "paperID",
        "sourceFile",
        "textHash",
        "inputHash",
        "rawFileSha256",
        "canonicalTextSha256",
        "startOffsetInDocument",
        "endOffsetInDocument",
    )
    for group in groups:
        b = body(group)
        require(
            b["model"] == "gpt-5.6-sol"
            and b["max_output_tokens"] == 4096
            and len(b["input"].encode()) <= p.MAX_INPUT_BYTES
            and sum(len(x["text"].encode()) for x in group) <= p.MAX_TEXT_BYTES,
            "CLASSIFIER_CONFIG",
        )
        original = sha(canonical_json(b))
        b["model"] = MODEL
        digest = sha(canonical_json(b))
        rid = "recovery-classify-" + digest[:24]
        binding = dict(
            requestID=rid,
            requestBodySha256=digest,
            providerInputSha256=sha(b["input"].encode()),
            schemaSha256=sha(canonical_json(a.schema)),
            sources=[{k: u[k] for k in fields} for u in group],
            classifierModelSubstitution=dict(
                original="gpt-5.6-sol", actual=MODEL, originalBodySha256=original
            ),
        )
        yield dict(body=b, binding=binding)


def route(a: SimpleNamespace, units: list, records: list, export_hash: str):
    """Apply the pinned v0.3 selector and v0.4 provenance checks to this population."""
    require(__debug__, "SELECTOR_REQUIRES_ASSERTIONS")
    old = a.stream.old
    adapter = base.load_module("recovery_endpoints", D / "publication-reference-provisioning/v0.2/adapter.py")
    data, epins = adapter.authorities()
    env = dict(
        inv={u["sourceUnitID"]: u for u in units},
        authority=read(OUT / "source.json"),
        selector=base.load_module("recovery_selector", D / "publication-menu-selection/v0.3/refine.py"),
        adapter=adapter,
        mapping=read(D / "publication-category-mapping/v0.1/category-target-mapping.v0.1.json"),
        profile=load_yaml_object(old.native.V015_SCHEMA013.target_inventory_path),
        data=data,
        endpointPins=epins,
        pins={
            "historicalPreflightSha256": base.PARENT_SHA,
            "recoverySourceSha256": sha((OUT / "source.json").read_bytes()),
        },
    )
    require(
        Counter(x["sourceUnitID"] for x in records)
        == Counter(u["sourceUnitID"] for u in units if u["requestEligible"]),
        "CLASSIFICATION_COVERAGE",
    )
    rows = []
    direct = {
        x["operational_id"]
        for x in env["profile"]["node_targets"] + env["profile"]["relation_targets"]
        if env["selector"].base.direct(x)
    }
    for x in records:
        c = x["outcome"]["classification"]
        uid = x["sourceUnitID"]
        u = env["inv"][uid]
        meta = x["outcome"]["sourceMetadata"]
        require(
            c["sourceUnitID"] == uid and all(u[k] == v for k, v in meta.items()),
            "CLASSIFICATION_SOURCE_BINDING_DRIFT",
        )
        selection = env["selector"].assemble(c, env["mapping"], env["profile"])
        menus = selection["menus"]
        require(
            not selection.get("coverageGaps") and not selection.get("unresolvedEndpointBranches"),
            "MENU_DEPENDENCY_HOLD",
        )
        represented = set()
        for menu in menus:
            tids = menu["nodeTargetIDs"] + menu["relationTargetIDs"]
            require(
                len(tids) == len(set(tids)) == menu["targetCount"] and set(tids) <= direct, "TARGET_DRIFT"
            )
            represented.update(tids)
            for activation in menu["relationActivationProvenance"]:
                expected = sorted(
                    k["id"]
                    for k in env["mapping"]["categories"]
                    if k["id"] in c["categoryIDs"]
                    and activation["relationID"] in k["proposedRelationTargets"]
                )
                require(
                    activation["selectedCategoryIDs"] == expected and bool(expected),
                    "RELATION_PROVENANCE_DRIFT",
                )
                activation["hasDirectThematicCategoryAnchor"] = bool(
                    set(expected) & set(menu["classifierCategoryAnchors"])
                )
            for audit in menu["endpointAudit"]:
                require(any(v["status"] == "viable" for v in audit["branches"]), "NO_SAME_MENU_BRANCH")
                for branch in audit["branches"]:
                    require(branch["status"] in ("viable", "conditional"), "UNRESOLVED_BRANCH")
                    for side in branch["endpoints"]:
                        require(
                            set(side["candidateTargetIDs"]) <= set(menu["nodeTargetIDs"]), "DEPENDENCY_LOST"
                        )
            menu["passIdentity"] = uid + "/" + menu["menuID"]
        require(set(selection.get("categoryLinkedTargetIDs", [])) <= represented, "OPPORTUNITY_LOST")
        require(bool(menus) == (c["classificationStatus"] == "proposed"), "PASS_DISPOSITION")
        rows.append(
            dict(
                sourceUnitID=uid,
                paperID=u["paperID"],
                sourceMetadata=meta,
                classification=c,
                classifierRequestID=x["requestID"],
                classificationExportSha256=export_hash,
                disposition=selection["disposition"],
                menus=menus,
                conditionalEndpointBranches=selection.get("conditionalEndpointBranches", []),
            )
        )
    return env, rows


def extractions(a: SimpleNamespace, units: list, records: list, export_hash: str):
    """Rebind only recovery provenance; prove original provider input and schema survive."""
    env, rows = route(a, units, records, export_hash)
    old = a.stream.old
    old.EXPORT_SHA = export_hash
    save(OUT / "routing.json", rows)
    seen = set()
    for row in rows:
        for menu in row["menus"]:
            require(menu["passIdentity"] not in seen, "DUPLICATE_PASS")
            seen.add(menu["passIdentity"])
            p, refs, _ = a.stream.build(env, row, menu)
            q = p["request"]
            q["prospectiveSourceUnitAuthority"][
                "manifestPath"
            ] = "var/study2_step13/publications-recovery/v1/source.json"
            del q["requestID"], q["requestInputSha256"]
            q["requestID"] = "publication-recovery-" + sha(canonical_json(q))[:24]
            q["requestInputSha256"] = sha(canonical_json(q))
            require(
                old.native.build_provider_input(q) == p["providerInput"]
                and old.native.derive_prospective_endpoint_binding_schema(q) == p["schema"],
                "SEMANTIC_DRIFT",
            )
            p["binding"].update(requestID=q["requestID"], requestInputSha256=q["requestInputSha256"])
            prepared = batch.variant(p, a.paired)
            prepared["binding"]["productionModelProvenance"].update(
                parentPreflightSha256=export_hash, parentKind="recovery-classification-export"
            )
            require(
                prepared["binding"]["referenceIndexSha256"] == sha(canonical_json(refs)), "REFERENCE_DRIFT"
            )
            prepared["references"] = refs
            prepared["providerInput"] = p["providerInput"].decode()
            yield prepared
