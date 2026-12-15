"""Bind accepted Step 15 support to curated documentary inventories, never by label."""
from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path

from src.assembly import Assembly, provenance
from src.assembly.neo4j_properties import PACKAGE, MANIFEST
from src.assembly.source_links import MAPPING
from src.assembly.step15 import Inputs
from src.evaluation.step14_extraction_duplicates import Sources, digest
from src.evaluation.step14_identity_preview import require
from src.extraction.deterministic import extract_publication as pub, extract_ciroh_hub as hub
from src.extraction.deterministic.extract_github import RepoContext

BASE = Path("var/study2_step15/source-links/v1")
PARENT = "10cb6b0dd4c2fbde73ef785edc5bb7e5e09b2a735e913b85f102601b2b43da16"
# Prospective inventory pins. HydroShare is also pinned by assembly v2.
INVENTORIES = {
    "github": (
        Path("data/interim/coderepos/ciroh_github_corpus.json"),
        "repos",
        "be5747c29f992362a545f9ff0600b4e4e74b560395e2aecfbf3a1a85f04f0c1c",
    ),
    "ciroh_hub": (
        Path("data/interim/documents/ciroh_hub_corpus.json"),
        "pages",
        "ea2d7a56e5fe2621b8a58405318efae3b178699355f85691bafa3e450aff8baa",
    ),
    "publications": (
        Path("data/interim/papers/ciroh_publication_corpus.json"),
        "publications",
        "6bce89579cb250d4ba94525bc31c327cc1ae7bdb48b71091cb648fd0502f1e25",
    ),
    "hydroshare": (provenance.CORPUS, "", provenance.CORPUS_SHA),
}
ROOT_CLASS = dict(
    publications="Paper", github="Repository", ciroh_hub="DocumentationPage", hydroshare="DatasetResource"
)


class Pins(Inputs):
    """Resolve parent outputs, v2 inputs and inventory digests independently."""

    def __init__(self, base: Assembly):
        """Verify the chain without invoking a previous builder."""
        self.expected = {str(BASE / "manifest.json"): PARENT, str(PACKAGE / "manifest.json"): MANIFEST}
        self.used = {}
        self(BASE / "manifest.json")
        self.expected.update(json.loads(self(PACKAGE / "manifest.json").read_bytes())["inputHashes"])
        for path, h in base.manifest["inputHashes"].items():
            require(self.expected.setdefault(path, h) == h, "PIN_CONFLICT:" + path)
        for path, _, h in INVENTORIES.values():
            require(self.expected.setdefault(str(path), h) == h, "INVENTORY_CONFLICT")
        self.used.update({str(BASE / k): v for k, v in base.manifest["outputHashes"].items()})

    def index_publications(self, sources: Sources) -> None:
        """Index only units loaded from inventories verified through this registry."""
        require(sources.pin is self, "PUBLICATION_REGISTRY_MISMATCH")
        self.revisions = defaultdict(set)
        for unit in sources.units.values():
            self.revisions[unit["canonicalArtifactID"], unit["sourceFile"]].add(
                (unit["rawFileSha256"], unit["canonicalTextSha256"])
            )

    def bind_publication(self, root: dict) -> None:
        """Register a unique frozen unit revision before exposing the curated Paper root."""
        name = root["revision"]
        revisions = self.revisions.get((root["artifact"], name))
        if revisions:
            require(len(revisions) == 1, "AMBIGUOUS_PUBLICATION_REVISION:" + name)
            raw, canonical = next(iter(revisions))
            require(raw and canonical, "MISSING_PUBLICATION_HASH:" + name)
            require(self.expected.setdefault(name, raw) == raw, "PIN_CONFLICT:" + name)
            root["canonicalTextSha256"] = canonical
        # Papers without matching units cannot authorize a textual declaration.
        root["rawFileSha256"] = self.expected.get(name)


def identity(family: str, item: dict, corpus: dict | list) -> tuple:
    """Return original graph key, primary artifact, revision and exact aliases."""
    if family == "ciroh_hub":
        url = item["canonical_url"]
        return hub.make_page_id(url), url, item["content_sha256"], []
    if family == "github":
        ctx = RepoContext.from_repo(item, corpus["schema_version"])
        return ctx.repo_node_id, ctx.html_url, ctx.sha, [ctx.snapshot_url]
    if family == "publications":
        return (
            pub.make_paper_id(pub.canonical_key(item)),
            item["canonical_artifact_id"],
            item["source_files"]["markdown_path"],
            [],
        )
    rid = item["resource_id"]
    return rid, "hydroshare:" + rid, "sha256:" + provenance.CORPUS_SHA, []


def check_document(root: dict, doc: list) -> None:
    """Match the document revision even for an intermediate assertion witness."""
    family = root["family"]
    key = root["artifact"] if family == "publications" else root["original"]
    require(doc[:2] == [family, key], "WRONG_DOCUMENT_OWNER")
    if family == "publications":
        valid = doc[2] == root["revision"] and doc[3] == root["rawFileSha256"]
    elif family == "ciroh_hub":
        valid = doc[2:] == [root["artifact"], root["revision"], root["revision"]]
    else:
        valid = doc[2] == root["revision"]
    require(valid, "WRONG_DOCUMENT_REVISION")


def check_span(root: dict, span: list, evidence: dict) -> None:
    """Cross-check the resolver's literal coordinates with an independent inventory owner."""
    doc, start, end, h = span
    check_document(root, doc)
    # Nonpublication ownership comes from the pinned request in Sources.span.
    # Identifiers copied onto the quote are additional consistency checks.
    family, owner = doc[:2]
    if family == "publications":
        require("sourceArtifactID" in evidence, "MISSING_PUBLICATION_ID")
        if "sourceArtifact" in evidence:
            require(evidence["sourceArtifact"] == owner, "WRONG_DOCUMENT_OWNER")
    if "artifactFamily" in evidence:
        require(evidence["artifactFamily"] == family, "WRONG_DOCUMENT_FAMILY")
    for field in ("sourceArtifactID", "canonicalArtifactID", "canonicalPaperID"):
        if field in evidence:
            require(evidence[field] == owner, "WRONG_DOCUMENT_OWNER:" + field)
    if family == "hydroshare" and "resource_id" in evidence:
        require(evidence["resource_id"] == owner, "WRONG_DOCUMENT_OWNER:resource_id")
    if family == "github" and "repo_id" in evidence:
        require(f"github:repo:{evidence['repo_id']}" == owner, "WRONG_DOCUMENT_OWNER:repo_id")
    if "authorityTextSha256" in evidence:
        require(evidence["authorityTextSha256"] == doc[-1], "WRONG_DOCUMENT_REVISION")
    text = evidence["evidenceText"]
    require(
        text.strip()
        and 0 <= start < end
        and end - start == len(text)
        and digest(text) == h == evidence["evidenceHash"],
        "INVALID_LITERAL_SPAN",
    )


class Documents:
    """Resolve original owner IDs through Step 14 and the four curated inventories."""

    def __init__(self, base: Assembly, pin: Pins):
        """Only matched deterministic roots enter the documentary registry."""
        self.pin = pin
        self.sources = Sources(pin)
        pin.index_publications(self.sources)
        self.reps = {}
        with pin(MAPPING).open() as f:
            for line in f:
                m = json.loads(line)
                require(m["original"] not in self.reps, "AMBIGUOUS_MAPPING")
                self.reps[m["original"]] = m["representative"]
        self.roots = {}
        self.alias = {}
        self.files = {}
        for family, (path, field, _) in INVENTORIES.items():
            corpus = json.loads(pin(path).read_bytes())
            for i, item in enumerate(corpus[field] if field else corpus):
                oid, artifact, revision, aliases = identity(family, item, corpus)
                owner = self.reps[oid]
                (s,) = (
                    s
                    for s in base.lookup("nodes", owner)
                    if s["route"] == "deterministic" and s["original"] == oid and s["family"] == family
                )
                pin(Path(s["authority"]["file"]), s["authority"]["sha256"])
                n = s["record"]
                # HydroShare retains the first declaration, which can be another resource's
                # relation. The inventory ID still certifies the root, never that declaration.
                matches = (
                    n["attributes"]["resourceId"] == oid
                    if family == "hydroshare"
                    else n["evidence"]["sourceArtifact"] == artifact
                )
                require(
                    n["curationStatus"] == "curated"
                    and n["class"] == ROOT_CLASS[family]
                    and matches
                    and owner not in self.roots,
                    "ROOT_DRIFT:" + oid,
                )
                if family == "publications":
                    require(n["internalLineage"]["markdownPath"] == revision, "PAPER_REVISION:" + oid)
                if family == "ciroh_hub":
                    require(n["attributes"]["contentSha256"] == revision, "PAGE_REVISION:" + oid)
                    self.files.setdefault(item["source_path"], []).append(owner)
                pointer = f"/{field}/{i}" if field else f"/{i}"
                self.roots[owner] = dict(
                    family=family,
                    artifact=artifact,
                    original=oid,
                    retained=owner,
                    revision=revision,
                    inventory=pin.ref(path, jsonPointer=pointer),
                    authority=s["authority"],
                )
                if family == "github":
                    self.roots[owner]["metadataVersion"] = item["archive"]["downloaded_at_epoch"]
                if family == "publications":
                    pin.bind_publication(self.roots[owner])
                for key in [oid, artifact, *aliases]:
                    require(self.alias.setdefault((family, key), owner) == owner, "AMBIGUOUS_OWNER:" + key)

    def resolve(self, doc: list) -> str:
        """Resolve only explicit family-scoped identifiers."""
        owner = self.alias[doc[0], doc[1]]
        check_document(self.roots[owner], doc)
        return owner

    def deterministic(self, s: dict) -> set:
        """Include secondary declarations, retaining configured Hub source metadata separately."""
        n = s["record"]
        family = s["family"]
        attrs = n.get("attributes", {})
        e = n["evidence"]
        key = e["sourceArtifact"]
        owners = set()
        if family == "ciroh_hub" and key == hub.DEFAULT_SOURCE_REPOSITORY_URL:
            if n.get("class") == "RepoFile":
                owners.update(self.files[attrs["path"]])
            elif n.get("relation") == "hasSourceFile":
                owners.add(self.alias[family, n["source"]])
            else:
                require(
                    n["internalLineage"]["phaseAField"].startswith("source_repository_configuration")
                    or n.get("relation") == "hasFile",
                    "UNKNOWN_HUB_CONFIGURATION",
                )
        else:
            primary = self.alias[family, key]
            revision = self.roots[primary]["revision"]
            if family == "ciroh_hub" or (family == "github" and key != self.roots[primary]["artifact"]):
                require(e["version"] == revision, "STRUCTURED_REVISION_DRIFT:" + key)
            if family == "github" and key == self.roots[primary]["artifact"]:
                require(
                    e["version"] == self.roots[primary]["metadataVersion"], "METADATA_VERSION_DRIFT:" + key
                )
            owners.add(primary)
        for d in attrs.get("sourceDeclarations", []):
            if not isinstance(d, dict):
                continue
            source = d.get("sourceArtifact") or d.get("pageUrl")
            if source:
                owner = self.alias[family, source]
                if family == "ciroh_hub" and "version" in d:
                    require(d["version"] == self.roots[owner]["revision"], "DECLARATION_REVISION_DRIFT")
                if family == "publications":
                    require(self.reps[s["declaringPapers"][source]] == owner, "DECLARING_PAPER_DRIFT")
                owners.add(owner)
        return owners

    def native(self, s: dict):
        """Re-read the pinned source units and check every occurrence, including connected ones."""
        row = s["record"]
        family = row["provenance"]["family"]
        original = s["original"]
        try:
            require(row["graphID"] == original, "OCCURRENCE_DRIFT")
            spans = provenance.native(row, self.sources, self.pin)["spans"]
            require(spans == s["spans"], "SPAN_DRIFT")
            n = row["nativeRecord"]
            for span, e in zip(spans, n.get("evidenceOccurrences", n.get("boundEvidence")), strict=True):
                owner = self.resolve(span[0])
                check_span(self.roots[owner], span, e)
                yield owner, span, e
        except (ValueError, LookupError, TypeError) as exc:
            reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            raise ValueError(f"NATIVE_BINDING:{family}:{original}:{reason}") from None

    def edge_owners(self, s: dict) -> set:
        """Use assertion support only. Alignment hypotheses cannot certify a documentary path."""
        route = s["route"]
        if route == "deterministic":
            return self.deterministic(s)
        if route == "source_link":
            row = s["record"]
            owner = self.reps[row["support"]["originalOwner"]]
            require(
                owner == row["source"] and self.roots[owner]["family"] == row["family"], "SOURCE_LINK_OWNER"
            )
            return {owner}
        if route in ("native", "derived"):
            owners = {
                self.resolve(span[0])
                for item in s["spans"]
                for span in (item.values() if isinstance(item, dict) else [item])
            }
            require(len(owners) == 1, "MIXED_ASSERTION_OWNERS")
            return owners
        require(route in ("membership", "typed"), "UNKNOWN_ASSERTION_ROUTE")
        return set()
