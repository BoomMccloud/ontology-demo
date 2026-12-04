"""Read-only graph queries shared by the web entity page and the CLI entity read.

This is a thin layer over the existing `OntologyDB` overview methods; moving query meaning
out of storage is a later phase. It also adds the consensus status from the refresh rows,
so a consensus whose replacement is pending or failed is shown as stale.
"""

from __future__ import annotations

from typing import Any, TypedDict

from stock_ontology.config import Settings
from stock_ontology.db import OntologyDB, node_to_dict, reconcile_sentiment
from stock_ontology.models import Node
from stock_ontology.registry import OntologyRegistry
from stock_ontology.search import node_source_file

# Adapters annotate the read-only connection with this name instead of importing storage.
GraphStore = OntologyDB

__all__ = ["GraphQueries", "GraphStore", "node_to_dict", "open_graph", "reconcile_sentiment"]


def open_graph(settings: Settings, registry: OntologyRegistry | None = None) -> OntologyDB:
    """Open `ontology.db` read-only (`PRAGMA query_only = ON`). Raises FileNotFoundError."""
    return OntologyDB(
        settings.db_path, embedding_dim=settings.embedding_dim, read_only=True, registry=registry
    )


class RelationshipNode(TypedDict):
    id: str
    name: str
    node_type: str
    entity_type: str | None
    source_file: str


class RelationshipEdge(TypedDict):
    edge_id: str
    from_id: str
    to_id: str
    relation: str


class RelationshipPath(TypedDict):
    start_id: str
    edge_ids: tuple[str, ...]


class RelationshipGraph(TypedDict):
    root_id: str
    nodes: list[RelationshipNode]
    edges: list[RelationshipEdge]
    paths: list[RelationshipPath]


def _toward_root(node_id: str, parents: dict[str, tuple[str, str]]) -> tuple[str, ...]:
    """Follow the parents in the breadth-first neighborhood back toward the root."""
    edges: list[str] = []
    while node_id in parents:
        node_id, edge_id = parents[node_id]
        edges.append(edge_id)
    return tuple(edges)


class GraphQueries:
    def __init__(self, db: OntologyDB) -> None:
        self.db = db

    def find_entity(self, query: str) -> Node | None:
        node = self.db.get_node(query)
        if node is not None and node.node_type == "entity":
            return node
        return self.db.find_by_name_or_alias(query, node_type="entity")

    def relationship_graph(
        self, start_node_id: str, *, focus_node_ids: list[str] | None = None, max_hops: int = 2
    ) -> RelationshipGraph:
        """Build a bounded graph from stored edges and optional question-specific endpoints.

        An explicit empty focus returns the root alone. In a focused graph, a record
        outside the root's neighborhood never introduces a fabricated connection.
        """
        neighborhood = self.db.traverse_bfs(start_node_id, max_hops=max(1, min(max_hops, 3)))
        hops = {node["id"]: node["hop"] for node in neighborhood["nodes"]}
        edges = {
            edge["edge_id"]: edge for edge in neighborhood["edges"]
            if edge["from_id"] in hops and edge["to_id"] in hops
        }
        parents: dict[str, tuple[str, str]] = {}
        endpoints: dict[str, tuple[str, str]] = {}
        for edge_id, edge in edges.items():
            nearer, farther = sorted((edge["from_id"], edge["to_id"]), key=hops.__getitem__)
            endpoints[edge_id] = (nearer, farther)
            if hops[farther] == hops[nearer] + 1:
                parents.setdefault(farther, (nearer, edge_id))

        if focus_node_ids is None:
            paths = {
                (edge_id, *_toward_root(nearer, parents)): farther
                for edge_id, (nearer, farther) in endpoints.items()
            }
        else:
            paths = {_toward_root(node_id, parents): node_id for node_id in dict.fromkeys(focus_node_ids[:40])}
            paths.pop((), None)

        # When a path also appears as the end of a longer path, display it once.
        shorter_paths = {path[index:] for path in paths for index in range(1, len(path))}
        display_paths: list[RelationshipPath] = [
            RelationshipPath(start_id=start_id, edge_ids=path)
            for path, start_id in paths.items() if path not in shorter_paths
        ][:40]
        display_edge_ids = dict.fromkeys(edge_id for path in display_paths for edge_id in path["edge_ids"])
        display_edges: list[RelationshipEdge] = [
            {"edge_id": edge_id, "from_id": edges[edge_id]["from_id"], "to_id": edges[edge_id]["to_id"],
             "relation": edges[edge_id]["relation"]}
            for edge_id in display_edge_ids
        ]
        display_node_ids = {start_node_id}
        for edge in display_edges:
            display_node_ids.update((edge["from_id"], edge["to_id"]))
        nodes_by_id = {node.id: node for node in self.db.get_nodes([node_id for node_id in hops if node_id in display_node_ids])}
        display_nodes: list[RelationshipNode] = [
            {"id": node.id, "name": node.name, "node_type": node.node_type,
             "entity_type": node.facets.get("entity_type") if node.node_type == "entity" else None,
             "source_file": node_source_file(node)}
            for node_id in hops if (node := nodes_by_id.get(node_id)) is not None
        ]
        return {"root_id": start_node_id, "nodes": display_nodes, "edges": display_edges, "paths": display_paths}

    def consensus_status(self, entity_id: str) -> dict[str, Any]:
        """`current`, `pending`, `failed`, or `unavailable`; a shown consensus is stale unless current."""
        has_consensus = self.db.get_entity_consensus(entity_id) is not None
        refresh = self.db.jobs.consensus_state(entity_id)
        state = refresh["state"] if refresh and refresh["completed_revision"] < refresh["target_revision"] else "current"
        if not has_consensus:
            return {"state": "unavailable" if state == "current" else state, "stale": False}
        return {"state": state, "stale": state != "current"}

    def entity_overview(self, entity_id: str) -> dict[str, Any]:
        """Entity, consensus with its status, and cited evidence. Raises KeyError."""
        overview = self.db.get_entity_overview(entity_id)
        entity = overview["entity"]
        if entity["node_type"] != "entity":
            raise KeyError(entity_id)
        nodes = {node.id: node for node in self.db.get_nodes([item["id"] for item in overview["events"] + overview["views"]])}

        def cited(item: dict[str, Any]) -> dict[str, Any]:
            node = nodes.get(item["id"])
            return {
                "id": item["id"], "name": item["name"], "summary": item["summary"],
                "relation": item.get("relation"), "sentiment": item.get("effective_sentiment"),
                "date": (item.get("facets") or {}).get("event_date"),
                "source": {"file": node_source_file(node) if node else "", "doc_id": node.source_doc_id if node else None},
            }

        consensus = overview["consensus"]
        status = self.consensus_status(entity_id)
        consensus_json = None
        if consensus is not None:
            facets = consensus.get("facets", {})
            citations = sorted(
                edge["neighbor"]["id"]
                for edge in self.db.get_incident_edges(consensus["id"])
                if edge["relation"] in ("SUPPORTS", "CONTRADICTS") and edge["direction"] == "incoming"
            )
            consensus_json = {
                "id": consensus["id"], "summary": consensus["summary"], "sentiment": facets.get("sentiment"),
                "support_strength": facets.get("support_strength"), "conviction": facets.get("conviction"),
                "pillars": facets.get("pillars", []), "as_of": facets.get("as_of"), "citations": citations,
                "state": status["state"], "stale": status["stale"],
            }
        return {
            "entity": {
                "id": entity["id"], "name": entity["name"], "aliases": entity.get("aliases", []),
                "facets": entity.get("facets", {}),
            },
            "consensus": consensus_json,
            "consensus_status": status["state"],
            "events": [cited(item) for item in overview["events"]],
            "views": [cited(item) for item in overview["views"]],
            "themes": [{"id": t["id"], "name": t["name"], "relation": t.get("relation")} for t in overview["themes"]],
            "related_entities": [
                {"id": r["id"], "name": r["name"], "relation": r.get("relation")} for r in overview["related_entities"]
            ],
        }
