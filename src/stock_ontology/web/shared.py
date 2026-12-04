"""View helpers shared by every web module: rail counts, facet formatting, result links, and note citations."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

from stock_ontology.audit import node_type_label
from stock_ontology.i18n import DEFAULT_LANGUAGE, format_relation_label, translate, translate_enum, translate_facet_label
from stock_ontology.models import Node
from stock_ontology.registry import OntologyRegistry
from stock_ontology.search import node_source_file, resolve_safe_note_path
from stock_ontology.services import GraphStore

GENERAL_FOLDERS = {"_general", "(root)"}


def relationship_graph_view(graph: Mapping[str, Any], *, data_dir: Path | None, lang: str) -> dict[str, Any]:
    """Prepare the shared browser model and resolve record links for either host."""
    nodes = []
    for node in graph["nodes"]:
        node_type = node["node_type"]
        entity_type = node["entity_type"]
        view = {
            "id": node["id"], "name": node["name"], "node_type": node_type,
            "type_label": (translate_enum("entity_type", entity_type, lang=lang) if entity_type
                           else translate_enum("node_type", node_type, lang=lang)),
        }
        if node_type in {"entity", "theme"}:
            view["href"] = f"/{node_type}/{quote(node['id'], safe='')}"
        source_file = node["source_file"]
        if data_dir is not None and source_file and resolve_safe_note_path(data_dir, source_file) is not None:
            view["source_href"] = f"/catalog?{urlencode({'file': source_file})}"
        nodes.append(view)

    edges, edge_indexes = [], {}
    for edge in graph["edges"]:
        edge_indexes[edge["edge_id"]] = len(edges)
        edges.append({
            "from_id": edge["from_id"], "to_id": edge["to_id"], "relation": edge["relation"],
            "label": format_relation_label(edge["relation"], lang=lang),
        })
    return {
        "root_id": graph["root_id"],
        "nodes": nodes,
        "edges": edges,
        "paths": [
            {"start_id": path["start_id"], "edge_indexes": [edge_indexes[edge_id] for edge_id in path["edge_ids"]]}
            for path in graph["paths"]
        ],
        "heading": translate("relationship_graph.heading", lang=lang),
        "empty": translate("relationship_graph.empty", lang=lang),
        "source_label": translate("ontology.source_note", lang=lang),
    }


def editor_node(node: Node, lang: str) -> dict[str, str]:
    """A node as `static/editor.js` shows it: id, "name (type)" label, and registry endpoint type.
    An event's label adds its date and source note, so two reports of one event can be told apart."""
    entity_type = node.facets.get("entity_type") if node.node_type == "entity" else None
    kind = (translate_enum("entity_type", entity_type, lang=lang) if entity_type
            else translate_enum("node_type", node.node_type, lang=lang))
    details = [kind]
    if node.node_type == "event":
        details += filter(None, (str(node.facets.get("event_date") or ""), node_source_file(node)))
    return {"id": node.id, "label": f"{node.name} ({', '.join(details)})", "type": node_type_label(node.node_type, entity_type)}


def relationship_editor_model(registry: OntologyRegistry, nodes: list[Node], lang: str) -> dict[str, Any]:
    """Choices for the relationship editor in `static/editor.js`, shared by the note reader and Ontology page.

    `nodes` are only the nodes the page already shows (its current endpoints); the editor finds any other
    node through `/api/nodes/search`. Each node carries its registry endpoint type so the browser offers only
    endpoints a relation allows. Relation fields leave out `basis`, which a correction sets itself.
    """
    return {
        "placeholders": {
            "node": translate("note_reader.select_node", lang=lang),
            "relation": translate("note_reader.select_relationship", lang=lang),
            "search": translate("note_reader.search_node", lang=lang),
            "none": translate("common.none", lang=lang),
        },
        "nodes": [editor_node(node, lang) for node in sorted(nodes, key=lambda node: node.name.casefold())],
        "relations": [
            {
                "name": relation.name, "label": translate_enum("relation", relation.name, lang=lang),
                "from": relation.from_types, "to": relation.to_types, "symmetric": relation.symmetric,
                "same": relation.correction_types,
                "fields": [
                    {"name": field.name, "label": translate_facet_label(field.name, lang=lang),
                     "kind": field.kind, "required": field.required,
                     "options": [[value, translate_enum(field.name, value, lang=lang)] for value in field.options]}
                    for field in registry.field_specs(None, relation=relation.name) if field.name != "basis"
                ],
            }
            for relation in sorted(registry.relations, key=lambda relation: relation.name)
        ],
    }


def format_facet_value(value: Any, lang: str = DEFAULT_LANGUAGE) -> str:
    """Render any JSON facet value into a human-readable string."""
    if isinstance(value, bool):
        return translate_enum("bool", value, lang=lang)
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    if isinstance(value, dict):
        if {"amount", "currency"} <= set(value):
            prefix = "\u2265 " if value.get("qualifier") == "at_least" else ""
            return f"{prefix}{value['currency']} {value['amount']:,}"
        if set(value) == {"start", "end"}:
            return f"{value['start']} \u2013 {value['end']}"
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def format_facet_pairs(
    facets: dict[str, Any],
    keys: tuple[str, ...] | list[str],
    lang: str = DEFAULT_LANGUAGE,
) -> list[dict[str, str]]:
    pairs: list[dict[str, str]] = []
    for k in keys:
        if k in facets and facets[k] not in (None, "", [], {}):
            pairs.append(
                {
                    "key": k,
                    "label": translate_facet_label(k, lang=lang),
                    "value": format_facet_value(facets[k], lang=lang),
                }
            )
    return pairs


def build_rail_context(db: GraphStore) -> dict[str, Any]:
    """Compute lightweight sidebar navigation counts from read-only GraphStore."""
    stats = db.get_stats()
    all_entities = db.list_nodes(node_type="entity", limit=1000)
    company_count = sum(
        1
        for ent in all_entities
        if ent.facets.get("entity_type", "entity") == "company"
    )
    other_entity_count = len(all_entities) - company_count
    return {
        "total_nodes": stats["total_nodes"],
        "total_edges": stats["total_edges"],
        "company_count": company_count,
        "other_entity_count": other_entity_count,
        "theme_count": stats["nodes"]["theme"],
        "doc_count": stats["ingested_files"],
    }


def resolve_result_href(db: GraphStore, node: Node) -> str:
    if node.node_type == "entity":
        return f"/entity/{node.id}"
    if node.node_type == "theme":
        return f"/theme/{node.id}"
    for edge in db.get_incident_edges(node.id):
        nb = edge["neighbor"]
        if nb["node_type"] == "entity":
            return f"/entity/{nb['id']}#node-{node.id}"
    for edge in db.get_incident_edges(node.id):
        nb = edge["neighbor"]
        if nb["node_type"] == "theme":
            return f"/theme/{nb['id']}#node-{node.id}"
    return "/"


@dataclass(frozen=True)
class EventMark:
    """Another event that replaces this one (`replaced_by`) or that this one `replaces`. `href` is its row,
    or None when no page has one."""

    kind: str
    name: str
    href: str | None


def event_marks(db: GraphStore, node_ids: Iterable[str]) -> dict[str, tuple[EventMark, ...]]:
    """The marks of each event in `node_ids` that replaces another or is replaced, by event ID."""
    pairs = db.event_replacements(node_ids)
    nodes = db.get_nodes([node_id for pair in pairs for node_id in pair])
    links = {node.id: (node.name, href if (href := resolve_result_href(db, node)) != "/" else None) for node in nodes}
    marks: dict[str, tuple[EventMark, ...]] = {}
    for newer, older in pairs:
        marks[older] = (*marks.get(older, ()), EventMark("replaced_by", *links[newer]))
        marks[newer] = (*marks.get(newer, ()), EventMark("replaces", *links[older]))
    return marks


def strip_markdown_markers(line: str) -> str:
    cleaned = re.sub(r"^#{1,6}\s*", "", line.strip())
    cleaned = re.sub(r"^\s*[-*+]\s+", "", cleaned)
    cleaned = re.sub(r"^\s*\d+\.\s+", "", cleaned)
    cleaned = cleaned.replace("**", "").replace("__", "").replace("`", "")
    cleaned = re.sub(r"\*([^*\n]+)\*", r"\1", cleaned)
    cleaned = re.sub(r"(?<!\w)_([^_\n]+)_(?!\w)", r"\1", cleaned)
    return cleaned.strip()


def extract_title_and_excerpt(text: str, stem: str) -> tuple[str, str]:
    lines = text.splitlines()
    title = ""
    excerpt = ""

    for line in lines:
        s = line.strip()
        if not s:
            continue
        if s.startswith("# "):
            title = strip_markdown_markers(s)
            break
        if not title and s.startswith("## "):
            title = strip_markdown_markers(s)

    if not title:
        title = stem.replace("_", " ").replace("-", " ").title()

    for line in lines:
        s = line.strip()
        if (
            not s
            or s.startswith("#")
            or s.startswith("|")
            or re.match(r"^[-*_]{3,}$", s)
        ):
            continue
        cleaned = strip_markdown_markers(s)
        if cleaned and cleaned != title:
            excerpt = cleaned[:177] + "..." if len(cleaned) > 180 else cleaned
            break

    return title, excerpt


def format_source_citation(
    file_path: str | None, data_dir: Path | None = None
) -> tuple[str, bool]:
    """Return `(human_label, note_exists_on_disk)` for a note's `file_path`."""
    if not file_path or not str(file_path).strip():
        return "", False

    raw = str(file_path).strip()
    if data_dir is not None:
        candidate = resolve_safe_note_path(data_dir, raw)
        if candidate is not None:
            text = candidate.read_text(encoding="utf-8", errors="replace")
            title, _ = extract_title_and_excerpt(text, candidate.stem)
            return title, True

    parts = [p for p in raw.replace("\\", "/").split("/") if p]
    filename = parts[-1] if parts else raw
    stem = re.sub(r"\.(?:md|markdown|txt)$", "", filename, flags=re.IGNORECASE)
    folder = parts[0] if len(parts) > 1 and parts[0] not in GENERAL_FOLDERS else ""

    date_match = re.match(r"^(\d{4}-\d{2}-\d{2})[_\-\s]+(.+)$", stem)
    if date_match:
        date_str, rest = date_match.group(1), date_match.group(2)
    else:
        date_str, rest = "", stem

    tokens = [tok for tok in re.split(r"[\s_-]+", rest) if tok]
    title_part = " ".join(tok if tok.isupper() else tok.title() for tok in tokens)

    if folder and title_part:
        base = f"{folder} — {title_part}"
    else:
        base = title_part or folder or stem
    label = f"{base} ({date_str})" if date_str else base
    return label, False
