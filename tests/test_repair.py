"""Offline tests for `stock_ontology.repair.repair_ontology` over temporary databases."""

from __future__ import annotations

import importlib
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from stock_ontology.db import OntologyDB
from stock_ontology.models import Edge, Node, Observation
from stock_ontology.registry import create_minimal_registry
from test_db import insert_legacy_edge

DIM = 8


def _load_repair_ontology() -> Callable[..., Any]:
    try:
        module = importlib.import_module("stock_ontology.repair")
    except ModuleNotFoundError:
        pytest.fail("stock_ontology.repair.repair_ontology is missing: repair behavior not implemented")
    fn = getattr(module, "repair_ontology", None)
    assert callable(fn), "stock_ontology.repair has no callable repair_ontology"
    return fn


def _vec(idx: int) -> list[float]:
    v = [0.0] * DIM
    v[idx % DIM] = 1.0
    return v


def _entity(node_id: str, name: str, entity_type: str, aliases: list[str] | None = None) -> Node:
    return Node(
        id=node_id,
        node_type="entity",
        name=name,
        summary=f"{name} summary.",
        aliases=aliases or [],
        facets={"entity_type": entity_type},
    )


def _event(node_id: str, name: str, doc_id: str) -> Node:
    return Node(
        id=node_id, node_type="event", name=name, summary=f"{name}.", source_doc_id=doc_id, facets={"event_type": "news"}
    )


def _edge(edge_id: str, from_id: str, relation: str, to_id: str, doc_id: str | None) -> Edge:
    return Edge(id=edge_id, from_id=from_id, to_id=to_id, relation=relation, source_doc_id=doc_id, facets={"basis": "extracted"})


def _seed(db: OntologyDB) -> None:
    for i, node in enumerate(
        [
            _entity("ent_acme", "Acme Robotics", "company"),
            _entity("ent_beta", "Beta Motion", "company"),
            _entity("ent_jane", "Jane Roe", "person"),
            _event("evt_live", "Live Event", "doc_live"),
            _event("evt_orphan", "Orphan Event", "doc_orphan"),
        ]
    ):
        db.upsert_node(node, embedding=_vec(i))
    db.upsert_ingestion_log("notes/live.md", "doc_live", "hash_live", datetime.now(UTC).isoformat())
    for edge in [
        _edge("e_live_about", "evt_live", "RELATES_TO", "ent_acme", "doc_live"),
        _edge("e_orphan_about", "evt_orphan", "RELATES_TO", "ent_beta", "doc_orphan"),
        _edge("e_partner", "ent_acme", "COMPETES_WITH", "ent_beta", "doc_live"),
        _edge("e_employee", "ent_acme", "HAS_EMPLOYEE", "ent_jane", "doc_live"),
    ]:
        db.upsert_edge(edge)


def _edges(db: OntologyDB) -> set[tuple[str, str, str]]:
    return {
        (r["from_id"], r["relation"], r["to_id"])
        for r in db.conn.execute("SELECT from_id, relation, to_id FROM edges").fetchall()
    }


def _has_vector(db: OntologyDB, node_id: str) -> bool:
    row = db.conn.execute("SELECT COUNT(*) FROM node_vectors WHERE node_id = ?", (node_id,)).fetchone()
    return int(row[0]) > 0


def _snapshot(db: OntologyDB) -> tuple[Any, ...]:
    nodes = sorted(
        tuple(r) for r in db.conn.execute(
            "SELECT id, node_type, name, aliases_json, facets_json, source_doc_id FROM nodes"
        ).fetchall()
    )
    edges = sorted(
        tuple(r) for r in db.conn.execute(
            "SELECT from_id, to_id, relation, facets_json, source_doc_id FROM edges"
        ).fetchall()
    )
    vectors = sorted(r[0] for r in db.conn.execute("SELECT node_id FROM node_vectors").fetchall())
    return nodes, edges, vectors


def test_repair_removes_orphan_artifacts_and_canonicalizes_edges(tmp_path: Path) -> None:
    with OntologyDB(tmp_path / "ontology.db", embedding_dim=DIM, read_only=False) as db:
        _seed(db)
        assert ("ent_acme", "COMPETES_WITH", "ent_beta") in _edges(db)
        repair_ontology = _load_repair_ontology()
        repair_ontology(db, create_minimal_registry())

        # Orphan doc (no ingestion log entry): its node, vector, and edges are gone.
        assert db.get_node("evt_orphan") is None
        assert not _has_vector(db, "evt_orphan")
        assert db.conn.execute(
            "SELECT COUNT(*) FROM edges WHERE source_doc_id = 'doc_orphan'"
        ).fetchone()[0] == 0
        # Logged doc artifacts and canonical entities are kept.
        assert db.get_node("evt_live") is not None
        assert db.get_node("ent_beta") is not None

        edges = _edges(db)
        assert ("evt_live", "RELATES_TO", "ent_acme") in edges
        assert ("ent_acme", "COMPETE", "ent_beta") in edges
        assert ("ent_jane", "WORKS_AT", "ent_acme") in edges
        assert {rel for _, rel, _ in edges}.isdisjoint({"COMPETES_WITH", "HAS_EMPLOYEE"})


def test_repair_merges_exact_duplicates_within_same_type_only(tmp_path: Path) -> None:
    with OntologyDB(tmp_path / "ontology.db", embedding_dim=DIM, read_only=False) as db:
        db.upsert_node(_entity("ent_gamma_a", "Gamma Labs", "company", ["GML"]), embedding=_vec(0))
        db.upsert_node(_entity("ent_gamma_b", "gamma labs", "company", ["Gamma Laboratories"]), embedding=_vec(1))
        db.upsert_node(_entity("ent_gamma_person", "Gamma Labs", "person"), embedding=_vec(2))
        db.upsert_node(_event("evt_g", "Gamma Event", "doc_g"), embedding=_vec(3))
        db.upsert_ingestion_log("notes/g.md", "doc_g", "hash_g", datetime.now(UTC).isoformat())
        db.upsert_edge(_edge("e_g_a", "evt_g", "RELATES_TO", "ent_gamma_a", "doc_g"))
        insert_legacy_edge(db, _edge("e_g_b", "evt_g", "MENTIONS", "ent_gamma_b", "doc_g"))

        repair_ontology = _load_repair_ontology()
        repair_ontology(db, create_minimal_registry())

        companies = [
            n for n in db.list_all_nodes()
            if n.node_type == "entity" and n.facets.get("entity_type") == "company"
        ]
        assert len(companies) == 1
        survivor = companies[0]
        loser = ({"ent_gamma_a", "ent_gamma_b"} - {survivor.id}).pop()
        assert db.get_node(loser) is None
        assert not _has_vector(db, loser)
        assert {"GML", "Gamma Laboratories"} <= set(survivor.aliases)
        # Edges are repointed to the survivor, not dropped.
        assert {("evt_g", "RELATES_TO", survivor.id), ("evt_g", "MENTIONS", survivor.id)} <= _edges(db)
        # A same-named entity of a different entity_type is not merged.
        assert db.get_node("ent_gamma_person") is not None


def test_repair_is_idempotent(tmp_path: Path) -> None:
    with OntologyDB(tmp_path / "ontology.db", embedding_dim=DIM, read_only=False) as db:
        _seed(db)
        repair_ontology = _load_repair_ontology()
        registry = create_minimal_registry()
        repair_ontology(db, registry)
        after_first = _snapshot(db)
        repair_ontology(db, registry)
        assert _snapshot(db) == after_first


# ---------------------------------------------------------------------------
# Ingestion follow-ups: self-loop counts, merged survivors, re-embedding
# ---------------------------------------------------------------------------


def _seed_duplicates_with_cross_edge(db: OntologyDB) -> None:
    """Two exact-duplicate companies joined by an edge that becomes a self-loop after merge."""
    db.upsert_node(_entity("ent_delta_a", "Delta Power", "company", ["DPW"]), embedding=_vec(0))
    db.upsert_node(_entity("ent_delta_b", "delta power", "company", ["Delta Power Systems"]), embedding=_vec(1))
    db.upsert_edge(_edge("e_delta_loop", "ent_delta_a", "SUPPLIES_TO", "ent_delta_b", None))


def test_repair_counts_self_loops_and_lists_merged_survivors(tmp_path: Path) -> None:
    with OntologyDB(tmp_path / "ontology.db", embedding_dim=DIM, read_only=False) as db:
        _seed_duplicates_with_cross_edge(db)
        report = _load_repair_ontology()(db, create_minimal_registry())

        survivors = [n.id for n in db.list_all_nodes() if n.node_type == "entity"]
        assert len(survivors) == 1
        assert db.conn.execute("SELECT COUNT(*) FROM edges").fetchone()[0] == 0
        assert report.nodes_merged == 1

        assert getattr(report, "self_loops_deleted", None) == 1, (
            "repair deleted a self-loop edge but did not count it"
        )
        assert getattr(report, "merged_survivor_ids", None) == survivors, (
            "repair does not report the IDs of merged survivors"
        )
        assert report.total_changes == 2


class _RepairEmbedLLM:
    def __init__(self) -> None:
        self.seen_texts: list[str] = []

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self.seen_texts.extend(texts)
        out = []
        for text in texts:
            v = [0.0] * DIM
            v[(len(text) % (DIM - 2)) + 2] = 1.0
            out.append(v)
        return out


def _load_reembed_nodes() -> Callable[..., Any] | None:
    for module_name in ("stock_ontology.repair", "stock_ontology.pipeline"):
        fn = getattr(importlib.import_module(module_name), "reembed_nodes", None)
        if callable(fn):
            return fn
    return None


def test_reembed_gives_merged_survivor_a_fresh_embedding(tmp_path: Path) -> None:
    from stock_ontology.pipeline import node_embedding_text

    with OntologyDB(tmp_path / "ontology.db", embedding_dim=DIM, read_only=False) as db:
        _seed_duplicates_with_cross_edge(db)
        report = _load_repair_ontology()(db, create_minimal_registry())
        survivor_id = next(n.id for n in db.list_all_nodes() if n.node_type == "entity")
        stale = db.get_node_embeddings([survivor_id])[survivor_id]

        reembed_nodes = _load_reembed_nodes()
        assert reembed_nodes is not None, (
            "no reembed_nodes(db, llm, node_ids) to recompute merged survivors' embeddings"
        )
        llm = _RepairEmbedLLM()
        reembed_nodes(db, llm, getattr(report, "merged_survivor_ids", [survivor_id]))

        survivor = db.get_node(survivor_id)
        assert survivor is not None
        expected_text = node_embedding_text(survivor)
        # The fresh text includes the loser's labels unioned into the survivor.
        assert "Delta Power Systems" in expected_text
        assert expected_text in llm.seen_texts
        fresh = db.get_node_embeddings([survivor_id])[survivor_id]
        assert fresh == pytest.approx(llm.embed_texts([expected_text])[0])
        assert fresh != pytest.approx(stale)


# ---------------------------------------------------------------------------
# Proof witnesses: exact-entity-merge (repair applies only approved merge suggestions)
# ---------------------------------------------------------------------------


def _merge_suggestion(sid: str, a: Node, b: Node, status: str) -> dict[str, Any]:
    return {
        "id": sid,
        "node_type": "company",
        "node_a_id": a.id,
        "node_a_name": a.name,
        "node_b_id": b.id,
        "node_b_name": b.name,
        "reason": "vector_similarity",
        "distance": 0.05,
        "status": status,
        "reviewer_note": None,
        "first_seen_at": "2026-11-22T09:00:00+00:00",
        "last_seen_at": "2026-11-22T09:00:00+00:00",
    }


def test_repair_applies_only_approved_merge_suggestions(tmp_path: Path) -> None:
    from stock_ontology.registry import OntologyRegistry

    omega_a = _entity("ent_omega_a", "Omega Grid", "company")
    omega_b = _entity("ent_omega_b", "Omega Grid Solutions", "company", ["OGS"])
    sigma_a = _entity("ent_sigma_a", "Sigma Chips", "company")
    sigma_b = _entity("ent_sigma_b", "Sigma Semi", "company")
    tau_a = _entity("ent_tau_a", "Tau Power", "company")
    tau_b = _entity("ent_tau_b", "Tau Energy", "company")

    raw = create_minimal_registry().model_dump(mode="json")
    raw["suggestions"]["merges"] = [
        _merge_suggestion("merge_omega", omega_a, omega_b, "approved"),
        _merge_suggestion("merge_sigma", sigma_a, sigma_b, "pending"),
        _merge_suggestion("merge_tau", tau_a, tau_b, "rejected"),
    ]
    registry = OntologyRegistry.model_validate(raw)

    with OntologyDB(tmp_path / "ontology.db", embedding_dim=DIM, read_only=False) as db:
        for i, node in enumerate([omega_a, omega_b, sigma_a, sigma_b, tau_a, tau_b]):
            db.upsert_node(node, embedding=_vec(i))
        db.upsert_node(_event("evt_omega", "Omega Contract", "doc_omega"), embedding=_vec(6))
        db.upsert_ingestion_log("notes/omega.md", "doc_omega", "hash_omega", datetime.now(UTC).isoformat())
        db.upsert_edge(_edge("e_omega_a", "evt_omega", "RELATES_TO", "ent_omega_a", "doc_omega"))
        insert_legacy_edge(db, _edge("e_omega_b", "evt_omega", "MENTIONS", "ent_omega_b", "doc_omega"))

        report = _load_repair_ontology()(db, registry)

        omega_left = [nid for nid in ("ent_omega_a", "ent_omega_b") if db.get_node(nid) is not None]
        assert len(omega_left) == 1, "repair did not merge the nodes of an approved merge suggestion"
        survivor = db.get_node(omega_left[0])
        assert survivor is not None
        loser = ({"ent_omega_a", "ent_omega_b"} - {survivor.id}).pop()
        assert not _has_vector(db, loser)
        assert {"Omega Grid", "Omega Grid Solutions", "OGS"} <= set(survivor.aliases) | {survivor.name}
        assert {("evt_omega", "RELATES_TO", survivor.id), ("evt_omega", "MENTIONS", survivor.id)} <= _edges(db)
        assert survivor.id in report.merged_survivor_ids
        assert getattr(report, "approved_merges_applied", None) == 1, (
            "RepairReport does not count approved merge suggestions applied"
        )

        # Pending and rejected pairs are never merged.
        for nid in ("ent_sigma_a", "ent_sigma_b", "ent_tau_a", "ent_tau_b"):
            assert db.get_node(nid) is not None, f"{nid} was merged without an approved suggestion"

        # Re-running with the approved pair already merged changes nothing.
        before = _snapshot(db)
        _load_repair_ontology()(db, registry)
        assert _snapshot(db) == before


# ---------------------------------------------------------------------------
# Proof witnesses: official-edge-facets (repair backfills edge `basis`)
# ---------------------------------------------------------------------------


def _consensus(node_id: str) -> Node:
    return Node(
        id=node_id,
        node_type="view",
        name=f"Consensus {node_id}",
        summary="House view.",
        facets={"view_type": "consensus", "sentiment": "positive", "pillars": ["Demand holds"]},
    )


def _edge_rows(db: OntologyDB) -> list[tuple[str, str, str, dict[str, Any]]]:
    import json

    return [
        (r["from_id"], r["relation"], r["to_id"], json.loads(r["facets_json"]))
        for r in db.conn.execute("SELECT from_id, relation, to_id, facets_json FROM edges").fetchall()
    ]


def test_repair_backfills_edge_basis_and_is_idempotent(tmp_path: Path) -> None:
    with OntologyDB(tmp_path / "ontology.db", embedding_dim=DIM, read_only=False) as db:
        _seed(db)
        bear = Node(
            id="vw_bear",
            node_type="view",
            name="Bear Channel Check",
            summary="Orders slipping.",
            facets={"view_type": "analyst_report", "sentiment": "negative"},
            source_doc_id="doc_live",
        )
        db.upsert_node(bear, embedding=_vec(5))
        db.upsert_edge(
            Edge(
                id="e_bear_about",
                from_id="vw_bear",
                to_id="ent_acme",
                relation="RELATES_TO",
                facets={"role": "subject", "confidence": "high", "basis": "extracted"},
                source_doc_id="doc_live",
            )
        )
        db.upsert_consensus_view("ent_acme", _consensus("vw_cons_old"), _vec(6), ["evt_live"], [])
        db.upsert_consensus_view("ent_acme", _consensus("vw_cons_new"), _vec(7), ["evt_live"], ["vw_bear"])
        # Legacy rows: no edge carries `basis` yet.
        with db.transaction():
            db.conn.execute("UPDATE edges SET facets_json = json_remove(facets_json, '$.basis')")

        consensus_ids = {"vw_cons_old", "vw_cons_new"}
        assert {rel for f, rel, t, _ in _edge_rows(db) if {f, t} & consensus_ids} >= {
            "RELATES_TO",
            "SUPPORTS",
            "CONTRADICTS",
            "SUPERSEDES",
        }

        repair_ontology = _load_repair_ontology()
        registry = create_minimal_registry()
        first = repair_ontology(db, registry)
        assert first.total_changes > 0

        rows = _edge_rows(db)
        wrong = [
            (f, rel, t, facets.get("basis"))
            for f, rel, t, facets in rows
            if facets.get("basis") != ("synthesized" if {f, t} & consensus_ids else "extracted")
        ]
        assert wrong == [], f"edges with the wrong or missing basis after repair: {wrong}"
        bear_about = next(facets for f, rel, t, facets in rows if (f, rel, t) == ("vw_bear", "RELATES_TO", "ent_acme"))
        assert bear_about["role"] == "subject" and bear_about["confidence"] == "high"

        before = _snapshot(db)
        second = repair_ontology(db, registry)
        assert second.total_changes == 0
        assert _snapshot(db) == before


# ---------------------------------------------------------------------------
# typed-registry-schema: repair runs the facet migration and stamps the version
# ---------------------------------------------------------------------------


def test_repair_migrates_facet_kinds_without_recording_adoption(tmp_path: Path) -> None:
    import json

    from stock_ontology.registry import load_registry

    repair_ontology = _load_repair_ontology()
    reg = load_registry(Path(__file__).resolve().parents[1] / "ontology_registry.json")
    # Opened without a registry, as the CLI does: nothing is migrated or stamped on open.
    with OntologyDB(tmp_path / "repair.db", embedding_dim=DIM) as db:
        db.conn.execute(
            "INSERT INTO nodes (id, node_type, name, summary, facets_json, created_at, updated_at) "
            "VALUES ('vw', 'view', 'v', 'v', ?, '2026-01-01', '2026-01-01')",
            (json.dumps({"view_type": "rumor", "target_price": " USD 630 "}),),
        )
        db.conn.commit()
        assert db.get_metadata("registry_version") is None

        report = repair_ontology(db, reg)
        assert report.money_facets_migrated == 1
        assert report.total_changes == 1
        row = db.conn.execute("SELECT facets_json FROM nodes WHERE id = 'vw'").fetchone()
        assert json.loads(row[0])["target_price"] == {"amount": 630, "currency": "USD"}
        assert db.get_metadata("registry_version") is None

        again = repair_ontology(db, reg)
        assert again.facets_migrated == 0 and again.total_changes == 0


# ---------------------------------------------------------------------------
# registry-schema-v2: repair drops an optional enum outside its vocabulary, as ingest does
# ---------------------------------------------------------------------------


def test_repair_drops_unknown_optional_enums_on_nodes_and_edges(tmp_path: Path) -> None:
    import json

    repair_ontology = _load_repair_ontology()
    with OntologyDB(tmp_path / "repair.db", embedding_dim=DIM) as db:
        db.upsert_node(_entity("ent_acme", "Acme", "company"), embedding=_vec(0))
        db.upsert_node(_event("evt_a", "Acme News", "doc_a"), embedding=_vec(1))
        db.upsert_ingestion_log("notes/a.md", "doc_a", "hash_a", datetime.now(UTC).isoformat())
        db.upsert_edge(_edge("e_a", "evt_a", "RELATES_TO", "ent_acme", "doc_a"))
        # Legacy rows written before optional enums were checked against their vocabulary.
        db.conn.execute(
            "UPDATE nodes SET facets_json = ? WHERE id = 'evt_a'",
            (json.dumps({"event_type": "news", "status": "Maybe", "sentiment": "Positive", "event_date": "2026-11-01"}),),
        )
        db.conn.execute(
            "UPDATE edges SET facets_json = ? WHERE id = 'e_a'",
            (json.dumps({"basis": "extracted", "sentiment": "giddy", "role": "subject"}),),
        )
        db.conn.commit()

        report = repair_ontology(db, create_minimal_registry())
        assert report.facets_canonicalized == 2
        event = db.get_node("evt_a")
        assert event is not None
        # The unknown optional enum is dropped, a known one canonicalized, and other kinds kept.
        assert event.facets == {"event_type": "news", "sentiment": "positive", "event_date": "2026-11-01"}
        row = db.conn.execute("SELECT facets_json FROM edges WHERE id = 'e_a'").fetchone()
        assert json.loads(row[0]) == {"basis": "extracted", "role": "subject"}


# ---------------------------------------------------------------------------
# registry-schema-v2 R1: repair promotes pending edges the registry now maps
# ---------------------------------------------------------------------------


def _registry_mapping_sells_to_as_inverse_of_buy():
    reg = create_minimal_registry()
    buy = next(r for r in reg.relations if r.name == "BUY")
    buy.inverse_aliases = [*buy.inverse_aliases, "SELLS_TO"]
    return reg


def _company(node_id: str) -> Node:
    return Node(id=node_id, node_type="entity", name=node_id, summary=node_id, facets={"entity_type": "company"})


def test_repair_promotes_pending_edge_through_inverse_alias_and_keeps_unmapped_ones(tmp_path: Path) -> None:
    import json

    repair_ontology = _load_repair_ontology()
    with OntologyDB(tmp_path / "pending.db", embedding_dim=DIM) as db:
        for i, nid in enumerate(("ent_seller", "ent_buyer")):
            db.upsert_node(_company(nid), embedding=_vec(i))
        db.insert_pending_edge(
            Edge(id="p_sell", from_id="ent_seller", to_id="ent_buyer", relation="sells-to", facets={"basis": "extracted", "note": "x"})
        )
        db.insert_pending_edge(Edge(id="p_frob", from_id="ent_seller", to_id="ent_buyer", relation="FROBNICATES", facets={"basis": "extracted"}))

        # Under a registry that maps neither, nothing moves.
        assert repair_ontology(db, create_minimal_registry()).pending_edges_promoted == 0
        assert db.conn.execute("SELECT COUNT(*) FROM pending_edges").fetchone()[0] == 2

        report = repair_ontology(db, _registry_mapping_sells_to_as_inverse_of_buy())
        assert report.pending_edges_promoted == 1 and report.total_changes >= 1
        rows = db.conn.execute("SELECT from_id, relation, to_id, facets_json FROM edges").fetchall()
        # The inverse alias flips direction: the buyer BUYs from the seller.
        assert [(r[0], r[1], r[2]) for r in rows] == [("ent_buyer", "BUY", "ent_seller")]
        assert json.loads(rows[0][3]) == {"basis": "extracted", "note": "x"}
        assert [r[0] for r in db.conn.execute("SELECT relation FROM pending_edges")] == ["FROBNICATES"]


def test_repair_stays_strict_on_a_legacy_unmapped_edge_it_must_rewrite(tmp_path: Path) -> None:
    from stock_ontology.registry import FacetSchemaError

    repair_ontology = _load_repair_ontology()
    with OntologyDB(tmp_path / "legacy.db", embedding_dim=DIM) as db:
        for i, nid in enumerate(("ent_a", "ent_b")):
            db.upsert_node(_company(nid), embedding=_vec(i))
        # A legacy row in `edges` with an unmapped relation and no `basis`: backfilling it is a rewrite.
        insert_legacy_edge(db, Edge(id="e_old", from_id="ent_a", to_id="ent_b", relation="PARTNERS_WITH", facets={}))
        with pytest.raises(FacetSchemaError, match="PARTNERS_WITH"):
            repair_ontology(db, create_minimal_registry())
        # The run rolled back: the row is untouched and was not moved to pending.
        assert db.conn.execute("SELECT relation, facets_json FROM edges").fetchall()[0][1] == "{}"
        assert db.conn.execute("SELECT COUNT(*) FROM pending_edges").fetchone()[0] == 0


def test_repair_reads_a_missing_currency_from_the_source_note(tmp_path: Path) -> None:
    import json

    from stock_ontology.registry import load_registry

    repair_ontology = _load_repair_ontology()
    reg = load_registry(Path(__file__).resolve().parents[1] / "ontology_registry.json")
    data = tmp_path / "data"
    data.mkdir()
    (data / "note.md").write_text("Acme PT $650. Local PT NT$3,100. Both $700 and NT$700 appear.", encoding="utf-8")
    prices = {"vw_usd": 650, "vw_twd": "3100+", "vw_mixed": 700, "vw_absent": 999, "vw_text": "a lot", "vw_coded": "US$600"}
    with OntologyDB(tmp_path / "repair.db", embedding_dim=DIM) as db:
        for node_id, price in prices.items():
            facets = {"view_type": "analyst_report", "target_price": price, "source": {"file_path": "note.md"}}
            db.conn.execute(
                "INSERT INTO nodes (id, node_type, name, summary, facets_json, created_at, updated_at) "
                "VALUES (?, 'view', ?, 'v', ?, '2026-01-01', '2026-01-01')",
                (node_id, node_id, json.dumps(facets)),
            )
        db.conn.commit()

        report = repair_ontology(db, reg, data_dir=data)

        stored = {
            r[0]: json.loads(r[1])["target_price"] for r in db.conn.execute("SELECT id, facets_json FROM nodes")
        }
        assert stored == {
            "vw_usd": {"amount": 650, "currency": "USD"},
            "vw_twd": {"amount": 3100, "currency": "TWD", "qualifier": "at_least"},
            "vw_mixed": 700,
            "vw_absent": 999,
            "vw_text": "a lot",
            "vw_coded": {"amount": 600, "currency": "USD"},
        }
        assert (report.money_facets_migrated, report.money_facets_unresolved) == (3, 3)


def test_repair_keeps_the_facts_of_changed_and_missing_notes(tmp_path: Path) -> None:
    """A changed or missing note keeps its ingestion log entry, so `repair` never treats its
    artifacts as orphans (proposal catalyst-resolution)."""
    with OntologyDB(tmp_path / "ontology.db", embedding_dim=DIM, read_only=False) as db:
        _seed(db)
        for i, (node_id, doc_id, rel, state) in enumerate([
            ("evt_changed", "doc_changed", "notes/changed.md", "changed"),
            ("evt_missing", "doc_missing", "notes/missing.md", "missing"),
        ], start=5):
            db.upsert_node(_event(node_id, f"Event {state}", doc_id), embedding=_vec(i))
            db.upsert_ingestion_log(rel, doc_id, f"hash_{state}", datetime.now(UTC).isoformat(), entity_ids=())
            db.update_ingestion_stat(rel, 1, 1, disk_state=state)
        repair_ontology = _load_repair_ontology()
        repair_ontology(db, create_minimal_registry())

        assert db.get_node("evt_orphan") is None, "a real orphan is still removed"
        log = db.get_ingestion_log()
        for node_id, rel, state in (("evt_changed", "notes/changed.md", "changed"),
                                    ("evt_missing", "notes/missing.md", "missing")):
            assert db.get_node(node_id) is not None and _has_vector(db, node_id), node_id
            assert log[rel]["disk_state"] == state


def test_repair_counts_orphan_observations_and_merges_keep_both_companies_numbers(tmp_path: Path) -> None:
    with OntologyDB(tmp_path / "ontology.db", embedding_dim=DIM, read_only=False) as db:
        for node_id in ("ent_one", "ent_two"):  # exact duplicates
            db.upsert_node(Node(id=node_id, node_type="entity", name="Twin", summary="", facets={
                "entity_type": "company", "sector": "Tech"}))
        db.upsert_ingestion_log("a.md", "doc_a", "h", entity_ids=())
        for oid, company, doc in (("o1", "ent_one", "doc_a"), ("o2", "ent_two", "doc_a"), ("gone", "ent_one", "doc_gone")):
            db.insert_observation(Observation(
                id=oid, company_id=company, source_doc_id=doc, metric="Revenue", kind="actual", period_start="2026-10-01",
                period_end="2026-12-31", low=5e9, high=5e9, currency="USD", words="$5B", as_of=None))
        report = _load_repair_ontology()(db, create_minimal_registry())
        assert (report.orphan_observations_deleted, report.nodes_merged, report.total_changes) == (1, 1, 2)
        (survivor,) = db.list_nodes(node_type="entity")
        assert [row["id"] for row in db.list_observations(survivor.id)] == ["o1", "o2"]
