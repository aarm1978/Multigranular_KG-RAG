"""Step 17 source selections. No graph assertions or semantic production results."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from src.annotation.publication_step8.contracts import canonical_text
from src.evaluation.hydroshare_readme_recovery import physical_comparison
from src.extraction.deterministic.extract_publication import normalize_doi
from src.preprocessing import build_ciroh_hub_corpus as hub, build_github_corpus as gh
from .evidence import Evidence, relative, require, safe, sha


@dataclass
class Document:
    """Selected source components before interchange serialization."""

    title: str
    fields: dict
    lineage: dict
    body: str = ""
    path: str | None = None
    columns: tuple = ()
    rows: list = field(default_factory=list)


def select(record: dict, keys: str) -> dict:
    """Project named keys without synthesizing defaults."""
    return {key: record[key] for key in keys.split() if key in record}


def publication(r: dict, ev: Evidence, counts: Counter) -> list[Document]:
    """Use Phase A bibliographic precedence and one full Marker representation."""
    name = r["source_files"]["markdown_path"]
    require(name.startswith("data/raw/papers/markdowns/") and name.endswith(".md"), "marker_path")
    path = safe(ev.root, name)
    data = path.read_bytes()
    raw, text = ev.units.get((r["canonical_artifact_id"], name), (None, None))
    source = ev.physical(path, data, raw)
    body = canonical_text(data)
    require(body.strip(), "empty_marker")
    require(text is None or text == sha(body.encode()), "canonical_conflict")
    counts["unit_revision_matched" if raw else "no_unit_revision"] += 1
    b = r["bibliographic"]
    fields = select(b, "title year venue volume issue pages publisher language")
    fields["authors"] = [a["display_name"] for a in b["authors"]]
    ids = {x["scheme"]: x["value"] for x in r["identifiers"]}
    doi = ids.get("doi")
    fields["doi"] = doi
    if not doi or normalize_doi(ids.get("url")) != normalize_doi(doi):
        fields["url"] = ids.get("url")
    normalized = " ".join(body.split())
    abstract = b.get("abstract")
    if (
        (b.get("abstract_source") or {}).get("source_type") == "bibtex_explicit"
        and abstract
        and " ".join(abstract.split()) not in normalized
    ):
        fields["abstract"] = abstract
    fields["explicit_keywords"] = [
        k["value"]
        for k in r["content"]["explicit_keywords"]
        if k["source_type"] == "bibtex_explicit" and " ".join(k["value"].split()) not in normalized
    ]
    lineage = dict(
        source=source,
        reader="canonical_text",
        historical_canonical_sha256=text,
        metadata=["bibliographic", "identifiers", "content.explicit_keywords"],
        correction_of=(r.get("bibliographic_relations") or {}).get("correction_of"),
    )
    return [Document(b.get("title") or r["canonical_artifact_id"], fields, lineage, body)]


def page(r: dict, ev: Evidence, counts: Counter) -> list[Document]:
    """Verify exact materialized page, front matter, route and normalized body."""
    name = r["corpus_path"]
    require(not hub.exclusion_rule(name) and Path(name).suffix.lower() in hub.PAGE_SUFFIXES, "excluded_page")
    path = safe(ev.root, "data/raw/documents/" + name)
    data = path.read_bytes()
    source = ev.physical(path, data, r["file_sha256"])
    try:
        decoded = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        decoded = data.decode("utf-8", errors="replace")
        counts["decode_replacement"] += 1
    front, body = hub.parse_front_matter(decoded, name)
    require(
        front == r["front_matter"] and body == r["content_mdx"] and sha(body.encode()) == r["content_sha256"],
        "page_drift",
    )
    url = hub.build_canonical_url(hub.classify_source_group(name), name, r["path"], r["slug"])
    require(url == r["canonical_url"] and r["page_key"] == "hub-page:" + url, "route_drift")
    fields = {k: v for k, v in front.items() if k not in ("source_path", "generated_from_js")}
    fields["canonical_url"] = url
    counts["metadata_only"] += int(not body.strip())
    counts["materialized_js"] += int(r["generated_from_js"])
    lineage = dict(
        source=source,
        reader="parse_front_matter",
        metadata=["front_matter", "canonical_url"],
        historical_content_sha256=r["content_sha256"],
        original_source=r["source_path"],
    )
    return [Document(r.get("title") or url, fields, lineage, body)]


def notebook(data: bytes) -> tuple[str, list[int]]:
    """Extract Markdown sources only, without interpreting notebook code or outputs."""
    cells = json.loads(data)["cells"]
    require(isinstance(cells, list), "invalid_notebook")
    blocks, indices = [], []
    for index, cell in enumerate(cells):
        require(cell["cell_type"] in ("code", "raw", "markdown"), "invalid_cell")
        if cell["cell_type"] != "markdown":
            continue
        source = cell["source"]
        if isinstance(source, list):
            require(all(isinstance(x, str) for x in source), "invalid_cell")
            source = "".join(source)
        require(isinstance(source, str), "invalid_cell")
        indices.append(index)
        blocks.append(source)
    return "\n\n".join(blocks), indices


def file_body(path: Path, data: bytes, info: dict, counts: Counter) -> tuple[str, str]:
    """Give every acquired path one disposition, including exclusions."""
    suffix, name = path.suffix.lower(), path.name.lower()
    if not data:
        return "", "empty"
    if suffix == ".ipynb":
        body, info["markdown_cells"] = notebook(data)
        info["reader"] = "markdown_cells"
        return (body, "included") if body.strip() else ("", "notebook_without_markdown")
    if suffix in {".md", ".markdown", ".rst", ".txt", ".cff", ".yaml", ".yml", ".toml", ".cfg", ".lock"} or (
        name in {"setup.py", "pipfile"}
        or (
            not suffix
            and name.startswith(
                (
                    "license",
                    "licence",
                    "readme",
                    "changelog",
                    "contributing",
                    "authors",
                    "citation",
                    "copying",
                    "notice",
                    "install",
                )
            )
        )
    ):
        try:
            data.decode("utf-8-sig")
            info["encoding"] = "utf-8-sig"
        except UnicodeDecodeError:
            info["encoding"] = "latin-1"
            counts["decode_fallback"] += 1
        info["reader"] = "read_text_tolerant"
        body = gh.read_text_tolerant(path)
        require(sha(path.read_bytes()) == sha(data), "download_changed")
        require("\0" not in body, "binary_text")
        return (body, "included") if body.strip() else ("", "empty")
    if suffix in {".py", ".sh", ".js", ".r", ".cpp", ".c", ".java", ".ts", ".jl"}:
        return "", "standalone_program"
    return "", "unclassified"


def original(ev: Evidence, base: str, names: str, lineage: dict) -> dict:
    """Read only enumerated original metadata files and retain their byte evidence."""
    values = {}
    lineage["sources"] = {}
    for name in names.split():
        path = safe(ev.root, base + "/" + name)
        data = path.read_bytes()
        lineage["sources"][name] = ev.physical(path, data)
        values[name] = json.loads(data) if name.endswith(".json") else ET.fromstring(data)
    return values


def github(r: dict, ev: Evidence, counts: Counter) -> list[Document]:
    """Retain the manifest once and open only historically downloaded paths."""
    base = "data/raw/coderepos/" + r["name"]
    lineage = dict(archive=r["archive"], inventory=[], metadata=["repo_metadata.json", "contributors.json"])
    files = original(
        ev, base, "repo_metadata.json archive_info.json contributors.json files_manifest.json", lineage
    )
    m = files["repo_metadata.json"]
    contributors = files["contributors.json"]
    archive = files["archive_info.json"]
    require(
        m["id"] == r["repo_id"]
        and m["html_url"] == r["html_url"]
        and m["full_name"] == r["full_name"]
        and all(archive.get(k) == v for k, v in r["archive"].items()),
        "repository_drift",
    )
    require(gh.build_contributors(contributors) == r["contributors"], "contributors_drift")
    manifest = files["files_manifest.json"]
    require(gh.build_files(manifest)["inventory"] == r["files"]["inventory"], "manifest_drift")
    require(
        all(m.get(k) == r.get(k) for k in ("description", "homepage", "language"))
        and (m.get("topics") or []) == r.get("topics", [])
        and gh.build_license(m) == r.get("license")
        and (m.get("default_branch") or archive.get("default_branch")) == r.get("default_branch")
        and all(bool(m.get(k)) == bool(r.get(k)) for k in ("fork", "archived")),
        "metadata_drift",
    )
    fields = select(m, "full_name html_url description homepage language topics default_branch fork archived")
    fields["default_branch"] = m.get("default_branch") or archive.get("default_branch")
    fields["license"] = select(m.get("license") or {}, "name spdx_id")
    fields["contributors"] = [select(x, "login type contributions") for x in contributors]
    title = m["full_name"]
    primary = Document(title, fields, lineage, columns=("path", "size_bytes"))
    docs = [primary]
    seen = set()
    readme = r["readme"]
    matched = False
    for x in sorted(manifest, key=lambda item: item["path"]):
        name = x["path"]
        relative(name)
        require(
            name not in seen
            and type(x["size_bytes"]) is int
            and x["size_bytes"] >= 0
            and type(x["downloaded"]) is bool,
            "invalid_inventory",
        )
        seen.add(name)
        primary.rows.append([name, x["size_bytes"]])
        info = select(x, "path size_bytes downloaded selection_reason")
        lineage["inventory"].append(info)
        counts["inventory"] += 1
        if not x["downloaded"]:
            counts["inventory_only"] += 1
            info["disposition"] = "inventory_only"
            continue
        counts["downloaded"] += 1
        path = safe(ev.root, base + "/contents/" + name)
        data = path.read_bytes()
        info["source"] = ev.physical(path, data)
        counts["historical_bytes" if info["source"]["historical_sha256"] else "current_bytes_only"] += 1
        require(len(data) == x["size_bytes"], "download_size")
        body, disposition = file_body(path, data, info, counts)
        if readme["present"] and readme["source_path"] == name:
            require(
                disposition in ("empty", "included")
                and (body if disposition == "included" else gh.read_text_tolerant(path)) == readme["text"],
                "readme_drift",
            )
            matched = True
            if disposition == "included":
                body = readme["text"]
                info["projection"] = "readme.text"
        info["disposition"] = disposition
        counts[disposition] += 1
        if disposition == "included":
            detail = select(info, "source reader markdown_cells encoding projection")
            docs.append(Document(f"{title} / {name}", dict(full_name=title, path=name), detail, body, name))
    require(matched == readme["present"], "missing_readme")
    return docs


def relations(r: dict) -> list[dict]:
    """Keep distinct XML predicates and attach complementary native labels once."""
    result = []
    for x in r["typed_relations"] + r["geospatial_relations"]:
        entry = select(x, "predicate_qname name target")
        if entry not in result:
            result.append(entry)
    for x in r["relations_from_meta"]:
        label = x.get("relation_label")
        targets = [e for e in result if e["target"] == x["target"]]
        if not targets:
            result.append(select(x, "relation_label target"))
        elif label and not any(
            label in (e.get("name"), e.get("predicate_qname"), e.get("relation_label")) for e in targets
        ):
            labels = targets[0].setdefault("relation_labels", [])
            if label not in labels:
                labels.append(label)
    return result


def science(value):
    """Remove contact fields and data URLs from structured scientific metadata."""
    if isinstance(value, dict):
        return {
            k: science(v)
            for k, v in value.items()
            if not (
                k.lower() == "app_icon" and isinstance(v, str) and not v.startswith(("http://", "https://"))
            )
            if k.lower() not in {"email", "address", "phone", "fax", "contact", "tool_icon_data_url_summary"}
            and not re.search(r"(^|[_ -])(email|phone|fax|address)($|[_ -])", k, re.I)
        }
    if isinstance(value, list):
        return [science(x) for x in value]
    if isinstance(value, str):
        if value.lstrip().lower().startswith(("data:", "mailto:")):
            return None
        return re.sub(r"(?:mailto:)?\b[\w.+-]+@[\w.-]+\.\w+", "", value, flags=re.I)
    return value


def hydro_fields(r: dict, m: dict, system: dict, xml: ET.Element) -> dict:
    """Prefer declared science fields, complementary system data and native XML."""
    fields = select(r, "title abstract citation language subjects awards rights")
    fields["url"] = m.get("url") or system.get("resource_url")
    fields.update(select(r["system_metadata"], "doi content_types date_created date_last_updated"))
    fields["resource_type"] = (
        m.get("type")
        or system.get("resource_type")
        or next((x.tag.split("}")[-1] for x in xml if x.tag.endswith("Resource")), None)
    )
    for key in ("creators", "contributors"):
        fields[key] = [select(p, "name organization identifiers") for p in r[key]]
    fields["spatial_coverage"] = m.get("spatial_coverage") or r.get("spatial_coverage")
    fields["temporal_coverage"] = m.get("period_coverage") or r.get("temporal_coverage")
    fields["additional_metadata"] = m.get("additional_metadata")
    # Only raw declarations can supply services. Phase A also has extension-derived URLs.
    for name in ("data_services", "wms_url", "wcs_url", "service_url"):
        fields[name] = m.get(name) or system.get(name)
    fields["relations"] = relations(r)
    fields["tool_config"] = select(
        r.get("tool_config") or {},
        "app_home_page_url request_url_base request_url_base_file tool_version testing_protocol_url "
        "tool_icon_url supported_file_extensions supported_resource_types supported_sharing_status",
    )
    # Phase A removes %0A in tool URL templates. Keep the declared XML literal instead.
    for tag, key in [("RequestUrlBase", "request_url_base"), ("RequestUrlBaseFile", "request_url_base_file")]:
        elem = xml.find(f".//{{*}}{tag}//{{*}}value")
        if elem is not None:
            value = elem.get("{http://www.w3.org/1999/02/22-rdf-syntax-ns#}resource") or "".join(
                elem.itertext()
            )
            if value.strip():
                fields["tool_config"][key] = value
    return science(fields)


def hydroshare(r: dict, ev: Evidence, counts: Counter) -> list[Document]:
    """Represent explicit resource declarations, inventory and original README texts."""
    rid = r["resource_id"]
    base = "data/raw/datasets/" + rid
    lineage = dict(
        metadata=["meta_dump.json", "sys_meta_dump.json", "raw_metadata.xml"],
        projections=["typed_relations", "geospatial_relations", "relations_from_meta", "tool_config"],
        inventory=r["files"],
    )
    files = original(
        ev, base, "meta_dump.json sys_meta_dump.json raw_metadata.xml file_inventory.json", lineage
    )
    system = files["sys_meta_dump.json"]
    require(system["resource_id"] == rid and files["file_inventory.json"] == r["files"], "resource_drift")
    require(isinstance(files["meta_dump.json"], dict), "invalid_science_metadata")
    fields = hydro_fields(r, files["meta_dump.json"], system, files["raw_metadata.xml"])
    title = r.get("title") or fields.get("url") or "HydroShare"
    paths = sorted(x["file_path"] for x in r["files"])
    require(len(set(paths)) == len(paths), "duplicate_inventory")
    for name in paths:
        relative(name)
    counts["inventory"] += len(paths)
    docs = [Document(title, fields, lineage, columns=("file_path",), rows=[[p] for p in paths])]
    readers = r["documentation"]["readme_files"]
    counts["readme_resources"] += int(bool(readers))
    for x in sorted(readers, key=lambda item: item["source_file"]):
        name = x["source_file"]
        path = safe(ev.root, base + "/" + name)
        comparison = physical_comparison(x, rid, ev.root)
        require(comparison["comparison"] == "exact_decoded_text_match", "missing_physical_readme")
        source = ev.measured(path, comparison["physicalBytesSha256"], comparison["physicalByteCount"])
        prior = ev.readmes.get((rid, name))
        require(not prior or comparison["decodedTextSha256"] == prior["decodedTextSha256"], "readme_conflict")
        counts["readmes"] += 1
        counts["historical_bytes" if prior else "current_bytes_only"] += 1
        info = dict(source=source, reader="documentation.readme_files.readme_text_raw", comparison=comparison)
        docs.append(
            Document(
                f"{title} / {name}", dict(title=r.get("title"), path=name), info, x["readme_text_raw"], name
            )
        )
    return docs


READERS = dict(publications=publication, github=github, hydroshare=hydroshare, ciroh_hub=page)
