"""Per-relation facets, endpoint rules, money magnitudes, and the removed `product` entity type."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

import pytest

from stock_ontology.audit import run_ontology_audit
from stock_ontology.db import OntologyDB
from stock_ontology.llm.prompts import EXTRACTION_SYSTEM_PROMPT
from stock_ontology.models import Edge, ExtractionResult, Node
from stock_ontology.pipeline import IngestionPipeline
from stock_ontology.registry import FacetSchemaError, load_registry, save_registry
from stock_ontology.repair import repair_ontology
from stock_ontology.vocab import ENTITY_TYPE, coerce_facet_value
from test_db import insert_legacy_edge

DIM = 8
SHIPPED = Path(__file__).resolve().parents[1] / "ontology_registry.json"


def _company(node_id: str) -> Node:
    return Node(id=node_id, node_type="entity", name=node_id, summary="c", facets={"entity_type": "company", "sector": "Tech"})


def _theme(node_id: str) -> Node:
    return Node(id=node_id, node_type="theme", name=node_id, summary="t", facets={"stage": "emerging"})


def _person(node_id: str) -> Node:
    facets = {"entity_type": "person", "role": "CEO", "organization": "Acme"}
    return Node(id=node_id, node_type="entity", name=node_id, summary="p", facets=facets)


class _FakeLLM:
    def __init__(self, edges: list[dict[str, Any]], extra_entities: list[dict[str, Any]] | None = None) -> None:
        self.edges = edges
        self.extra_entities = extra_entities or []
        self.calls = 0

    def format_chain_summary(self) -> str:
        return "fake"

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[1.0] + [0.0] * (DIM - 1) for _ in texts]

    def extract_document(self, **_: Any) -> ExtractionResult:
        self.calls += 1
        return ExtractionResult.model_validate(
            {
                "entities": [
                    {"temp_id": "c1", "name": "Acme", "summary": "c", "entity_type": "company",
                     "facets": [{"key": "sector", "value": "Tech"}]},
                    {"temp_id": "p1", "name": "Jo Lee", "summary": "p", "entity_type": "person",
                     "facets": [{"key": "role", "value": "CEO"}, {"key": "organization", "value": "Acme"}]},
                    *self.extra_entities,
                ],
                "themes": [{"temp_id": "t1", "name": "AI Capex", "summary": "t", "stage": "emerging"}],
                "edges": self.edges,
            }
        )


def _ingest(tmp_path: Path, llm: _FakeLLM, registry: Any) -> tuple[Path, Any]:
    data = tmp_path / "data"
    data.mkdir(exist_ok=True)
    (data / "note.md").write_text("Acme note.", encoding="utf-8")
    db_path = tmp_path / "o.db"
    with OntologyDB(db_path, embedding_dim=DIM, registry=registry) as db:
        report = IngestionPipeline(db, llm, data, registry=registry).run()
    return db_path, report


def _edited_registry(tmp_path: Path, edit: Any) -> Any:
    raw = json.loads(SHIPPED.read_text(encoding="utf-8"))
    edit(raw)
    path = tmp_path / "edited.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    return load_registry(path)


def test_exposed_to_requires_sentiment_only_on_that_relation(tmp_path: Path) -> None:
    reg = load_registry(SHIPPED)
    assert reg.relation_required_facets() == {"EXPOSED_TO": ["sentiment"]}
    with OntologyDB(tmp_path / "t.db", embedding_dim=DIM, registry=reg) as db:
        db.upsert_node(_company("c"))
        db.upsert_node(_company("d"))
        db.upsert_node(_theme("t"))
        with pytest.raises(FacetSchemaError):
            db.upsert_edge(Edge(id="e1", from_id="c", to_id="t", relation="EXPOSED_TO", facets={"basis": "extracted"}))
        db.upsert_edge(Edge(id="e2", from_id="c", to_id="t", relation="EXPOSED_TO", facets={"basis": "extracted", "sentiment": "positive"}))
        db.upsert_edge(Edge(id="e3", from_id="c", to_id="d", relation="COMPETE", facets={"basis": "extracted"}))


def test_relation_layer_types_only_its_own_relation(tmp_path: Path) -> None:
    reg = load_registry(SHIPPED)
    with OntologyDB(tmp_path / "t.db", embedding_dim=DIM, registry=reg) as db:
        db.upsert_node(_company("c"))
        db.upsert_node(_company("d"))
        with pytest.raises(FacetSchemaError):
            db.upsert_edge(Edge(id="e1", from_id="c", to_id="d", relation="BUY", facets={"basis": "extracted", "confidence": "certain"}))
        with pytest.raises(FacetSchemaError):
            db.upsert_edge(Edge(id="e2", from_id="c", to_id="d", relation="OWNS", facets={"basis": "extracted", "transaction_value": "$1.45B"}))
        db.upsert_edge(Edge(id="e3", from_id="c", to_id="d", relation="OWNS", facets={"basis": "extracted", "transaction_value": "USD 1.45B"}))
        # `confidence` is undeclared on COMPETE, so it stays free-form there.
        db.upsert_edge(Edge(id="e4", from_id="c", to_id="d", relation="COMPETE", facets={"basis": "extracted", "confidence": "certain"}))
        row = db.conn.execute("SELECT facets_json FROM edges WHERE id = 'e3'").fetchone()
    assert json.loads(row[0])["transaction_value"] == {"amount": 1450000000, "currency": "USD"}


def test_registry_refuses_a_relation_layer_for_an_unknown_relation(tmp_path: Path) -> None:
    def edit(raw: dict) -> None:
        raw["facet_schema"]["relation"]["FROBNICATES"] = {"x": {"kind": "text", "required": False}}

    with pytest.raises(ValueError, match="FROBNICATES"):
        _edited_registry(tmp_path, edit)


def test_write_boundary_refuses_endpoints_the_relation_does_not_allow(tmp_path: Path) -> None:
    reg = load_registry(SHIPPED)
    with OntologyDB(tmp_path / "t.db", embedding_dim=DIM, registry=reg) as db:
        db.upsert_node(_company("c"))
        db.upsert_node(_theme("t"))
        db.upsert_node(_person("p"))
        with pytest.raises(FacetSchemaError):
            db.upsert_edge(Edge(id="e1", from_id="c", to_id="p", relation="WORKS_AT", facets={"basis": "extracted"}))
        db.upsert_edge(Edge(id="e2", from_id="p", to_id="c", relation="WORKS_AT", facets={"basis": "extracted"}))
        with pytest.raises(FacetSchemaError):
            db.update_edge("e2", relation="WORKS_AT", from_id="p", to_id="t", facets={"basis": "extracted"})


def test_symmetric_relation_accepts_allowed_types_in_either_stored_order(tmp_path: Path) -> None:
    def allow(raw: dict) -> None:
        spec = next(r for r in raw["relations"] if r["name"] == "COMPETE")
        spec["from_types"] = ["theme"]
        spec["to_types"] = ["entity:company"]

    reg = _edited_registry(tmp_path, allow)
    with OntologyDB(tmp_path / "t.db", embedding_dim=DIM, registry=reg) as db:
        db.upsert_node(_company("a_company"))
        db.upsert_node(_theme("z_theme"))
        db.upsert_edge(Edge(id="e", from_id="a_company", to_id="z_theme", relation="COMPETE", facets={"basis": "extracted"}))


def test_endpoint_violation_is_held_reported_and_promoted_once_allowed(tmp_path: Path) -> None:
    reg = load_registry(SHIPPED)
    llm = _FakeLLM([{"from_ref": "t1", "to_ref": "p1", "relation": "COMPETE"}])
    db_path, report = _ingest(tmp_path, llm, reg)
    assert report.errors == [] and report.unmapped_relations_pending == {"COMPETE": 1} and llm.calls == 1

    with OntologyDB(db_path, embedding_dim=DIM, read_only=True) as db:
        assert db.conn.execute("SELECT COUNT(*) FROM edges").fetchone()[0] == 0
        audit = run_ontology_audit(db, reg)
    assert audit.summary.pending_endpoint_edges == 1
    issue = audit.pending_endpoint_issues[0]
    # COMPETE is symmetric, so the stored direction follows the node ids.
    assert (issue.relation, {issue.from_type, issue.to_type}, issue.count) == ("COMPETE", {"theme", "entity:person"}, 1)
    assert audit.unmapped_relations == []

    with OntologyDB(db_path, embedding_dim=DIM) as db:
        assert repair_ontology(db, reg).pending_edges_promoted == 0
        assert db.conn.execute("SELECT COUNT(*) FROM pending_edges").fetchone()[0] == 1

    def allow(raw: dict) -> None:
        spec = next(r for r in raw["relations"] if r["name"] == "COMPETE")
        spec["from_types"].append("theme")
        spec["to_types"].append("entity:person")

    allowed = _edited_registry(tmp_path, allow)
    with OntologyDB(db_path, embedding_dim=DIM) as db:
        assert repair_ontology(db, allowed).pending_edges_promoted == 1
        assert db.conn.execute("SELECT COUNT(*) FROM pending_edges").fetchone()[0] == 0
        assert [r[0] for r in db.conn.execute("SELECT relation FROM edges")] == ["COMPETE"]


def test_cli_adoption_promotes_a_relation_in_a_published_registry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from typer.testing import CliRunner

    import stock_ontology.cli as cli_module

    reg = load_registry(SHIPPED)
    llm = _FakeLLM([{"from_ref": "p1", "to_ref": "c1", "relation": "MENTORS"}])
    db_path, _ = _ingest(tmp_path, llm, reg)

    def approve(raw: dict) -> None:
        raw["version"] += 1
        raw["relations"].append(
            {"name": "MENTORS", "description": "Mentorship.", "from_types": ["entity:person"],
             "to_types": ["entity:company"], "aliases": [], "inverse_aliases": [], "alias_facets": {},
             "symmetric": False, "traversal_group": "core"}
        )

    _edited_registry(tmp_path, approve)
    official = tmp_path / "official.json"
    save_registry(reg, official)
    monkeypatch.setenv("EMBEDDING_DIM", str(DIM))
    monkeypatch.setenv("ONTOLOGY_DATA_DIR", str(tmp_path / "data"))
    runner = CliRunner()
    options = ["--db", str(db_path), "--registry", str(official)]
    bootstrap = runner.invoke(cli_module.app, ["registry-apply", *options], input="y\n")
    assert bootstrap.exit_code == 0, bootstrap.output
    publish = runner.invoke(
        cli_module.app, ["registry-publish", str(tmp_path / "edited.json"), *options], input="y\n"
    )
    assert publish.exit_code == 0, publish.output
    result = runner.invoke(cli_module.app, ["registry-apply", *options], input="y\n")
    assert result.exit_code == 0, result.output
    with OntologyDB(db_path, embedding_dim=DIM, read_only=True) as db:
        assert [r[0] for r in db.conn.execute("SELECT relation FROM edges")] == ["MENTORS"]


def test_ingest_regenerates_when_exposed_to_has_no_sentiment(tmp_path: Path) -> None:
    llm = _FakeLLM([{"from_ref": "c1", "to_ref": "t1", "relation": "EXPOSED_TO"}])
    _, report = _ingest(tmp_path, llm, load_registry(SHIPPED))
    assert llm.calls == 3
    assert [path for path, _ in report.errors] == ["note.md"]


def test_extraction_catalog_lists_required_edge_facets(tmp_path: Path) -> None:
    reg = load_registry(SHIPPED)
    (tmp_path / "data").mkdir()
    with OntologyDB(tmp_path / "o.db", embedding_dim=DIM, registry=reg) as db:
        catalog = IngestionPipeline(db, _FakeLLM([]), tmp_path / "data", registry=reg)._build_existing_catalog()
    assert "Required edge facets" in catalog and "- EXPOSED_TO: sentiment" in catalog


@pytest.mark.parametrize(
    ("raw", "amount"),
    [("USD 1.45B", 1_450_000_000), ("US$2.5M", 2_500_000), ("EUR 3K", 3_000), ("USD 1T", 1_000_000_000_000)],
)
def test_money_parses_magnitudes_exactly(raw: str, amount: int) -> None:
    value = coerce_facet_value("money", raw)["amount"]
    assert value == amount and isinstance(value, int)


def test_repair_migrates_edge_money_from_its_source_note(tmp_path: Path) -> None:
    reg = load_registry(SHIPPED)
    data = tmp_path / "data"
    data.mkdir()
    (data / "note.md").write_text("Acme bought Beta for $1.45B.", encoding="utf-8")
    with OntologyDB(tmp_path / "o.db", embedding_dim=DIM) as db:
        db.upsert_node(_company("a"))
        db.upsert_node(_company("b"))
        db.upsert_ingestion_log("note.md", "doc_1", "hash", "2026-01-01")
        insert_legacy_edge(
            db,
            Edge(id="e", from_id="a", to_id="b", relation="OWNS", source_doc_id="doc_1",
                 facets={"basis": "extracted", "transaction_value": "$1.45B"}),
        )
        report = repair_ontology(db, reg, data_dir=data)
        row = db.conn.execute("SELECT facets_json FROM edges WHERE id = 'e'").fetchone()
    assert (report.money_facets_migrated, report.money_facets_unresolved) == (1, 0)
    assert json.loads(row[0])["transaction_value"] == {"amount": 1450000000, "currency": "USD"}


def test_product_is_no_longer_an_entity_type(tmp_path: Path) -> None:
    assert "product" not in ENTITY_TYPE.members
    assert "Product/Tech" not in EXTRACTION_SYSTEM_PROMPT
    assert "Do not extract products" in EXTRACTION_SYSTEM_PROMPT
    reg = load_registry(SHIPPED)
    with OntologyDB(tmp_path / "t.db", embedding_dim=DIM, registry=reg) as db, pytest.raises(FacetSchemaError):
        db.upsert_node(Node(id="x", node_type="entity", name="x", summary="x", facets={"entity_type": "product"}))


# Dated relationships: a relationship's `period` and scope (`role`, `area`, `product_type`) are part of its
# identity within one note. Periods are the shared `Period`, stored as `{start, end}` at the note's level.

_BETA = {"temp_id": "c2", "name": "Beta Tools", "summary": "c", "entity_type": "company",
         "facets": [{"key": "sector", "value": "Tech"}]}


def _edge(relation: str, from_ref: str, to_ref: str, **facets: Any) -> dict[str, Any]:
    return {"from_ref": from_ref, "to_ref": to_ref, "relation": relation,
            "facets": [{"key": key, "value": value if isinstance(value, str) else json.dumps(value)}
                       for key, value in facets.items()]}


def _stored_edges(db_path: Path, relation: str) -> list[dict[str, Any]]:
    with OntologyDB(db_path, embedding_dim=DIM, read_only=True) as db:
        rows = db.conn.execute(
            "SELECT from_id, to_id, facets_json FROM edges WHERE relation = ? ORDER BY id", (relation,)
        ).fetchall()
    return [{"from_id": r[0], "to_id": r[1], **json.loads(r[2])} for r in rows]


def _relationship_rows(page_html: str) -> list[str]:
    section = re.search(r"<table class=\"portal-table\">.*?<tbody>(.*?)</tbody>", page_html, re.S)
    assert section is not None, "the record page lists no relationships"
    return [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", row)))
            for row in re.findall(r"<tr>(.*?)</tr>", section[1], re.S)]


def test_one_note_keeps_relationships_apart_by_period_and_scope_and_both_ends_show_them(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from stock_ontology.config import Settings
    from stock_ontology.registry import CompanySpec, FiscalYearEntry
    from stock_ontology.web import create_app
    from web_support import FakeWebLLM

    reg = load_registry(SHIPPED)
    reg.companies.append(CompanySpec(name="Acme", ticker="ACMX", fiscal_year=[FiscalYearEntry(year_end_month=12)]))
    llm = _FakeLLM(
        [
            _edge("WORKS_AT", "p1", "c1", role="CFO", period={"start": "2019", "end": "2024"}),
            _edge("WORKS_AT", "p1", "c1", role="CEO", period={"start": "2024", "end": "2026-11"}),
            _edge("COMPETE", "c1", "c2", area="Etching"),
            _edge("COMPETE", "c1", "c2", area="lithography"),
            # Differs from "Etching" only in case and spacing: the same edge.
            _edge("COMPETE", "c1", "c2", area="  etching "),
            # Another relation keeps today's identity: two EXPOSED_TO edges with the same ends are one.
            _edge("EXPOSED_TO", "c1", "t1", sentiment="positive"),
            _edge("EXPOSED_TO", "c1", "t1", sentiment="negative"),
        ],
        extra_entities=[_BETA],
    )
    db_path, report = _ingest(tmp_path, llm, reg)
    assert report.errors == [] and llm.calls == 1

    works = _stored_edges(db_path, "WORKS_AT")
    assert sorted((e["role"], e.get("period")) for e in works) == [
        ("CEO", {"start": "2024", "end": "2026-11"}),
        ("CFO", {"start": "2019", "end": "2024"}),
    ], "a CFO and a later CEO link from one note must be two edges, each with its own period"
    competes = _stored_edges(db_path, "COMPETE")
    assert sorted(e["area"].strip().casefold() for e in competes) == ["etching", "lithography"], (
        "two areas are two COMPETE edges; a spelling that differs only in case or spacing is not a third")
    assert len(_stored_edges(db_path, "EXPOSED_TO")) == 1

    # A reader of either end's ontology page sees each relationship with its own period.
    settings = Settings(db_path=db_path, registry_path=tmp_path / "registry.json", data_dir=tmp_path / "data",
                        embedding_dim=DIM)
    save_registry(reg, settings.registry_path)
    with OntologyDB(db_path, embedding_dim=DIM, registry=reg) as db:
        db.record_registry_adoption(reg, from_revision=None, plan="fixture")
        person_id = next(n.id for n in db.list_nodes(node_type="entity") if n.facets.get("entity_type") == "person")
    client = TestClient(create_app(settings, llm=FakeWebLLM()))
    for params in ({"kind": "people", "record": person_id}, {"kind": "companies", "record": "Acme"}):
        page = client.get("/ontology", params={"tab": "registry", "lang": "en", **params})
        assert page.status_code == 200, page.text
        rows = [row for row in _relationship_rows(page.text) if "Jo Lee" in row]
        assert any("CFO" in row and "2019 – 2024" in row and "CEO" not in row for row in rows), (params, rows)
        assert any("CEO" in row and "2024 – 2026-11" in row and "CFO" not in row for row in rows), (params, rows)


def test_same_scope_edges_that_differ_only_in_period_are_two_edges(tmp_path: Path) -> None:
    llm = _FakeLLM([
        _edge("WORKS_AT", "p1", "c1", role="Director", period={"start": "2015", "end": "2018"}),
        _edge("WORKS_AT", "p1", "c1", role="Director", period={"start": "2021-03", "end": "2026"}),
    ])
    db_path, report = _ingest(tmp_path, llm, load_registry(SHIPPED))
    assert report.errors == []
    assert sorted(e["period"]["start"] for e in _stored_edges(db_path, "WORKS_AT")) == ["2015", "2021-03"]


def test_period_is_not_stored_when_reversed_or_on_a_relation_without_one_and_the_note_still_ingests(
    tmp_path: Path,
) -> None:
    llm = _FakeLLM([
        _edge("WORKS_AT", "p1", "c1", role="CFO", period={"start": "2024", "end": "2019"}),
        _edge("EXPOSED_TO", "c1", "t1", sentiment="positive", period={"start": "2019", "end": "2024"}),
    ])
    db_path, report = _ingest(tmp_path, llm, load_registry(SHIPPED))
    assert report.errors == [] and report.files_processed == 1
    [works] = _stored_edges(db_path, "WORKS_AT")
    assert works["role"] == "CFO" and "period" not in works, "a reversed period is never stored"
    [exposed] = _stored_edges(db_path, "EXPOSED_TO")
    assert "period" not in exposed, "only BUY, COMPETE, OWNS and WORKS_AT carry a period"


def test_repair_does_not_merge_one_notes_edges_that_differ_in_period_or_scope(tmp_path: Path) -> None:
    reg = load_registry(SHIPPED)
    with OntologyDB(tmp_path / "o.db", embedding_dim=DIM, registry=reg) as db:
        db.upsert_node(_person("p"))
        db.upsert_node(_company("c"))
        db.upsert_node(_company("d"))
        db.upsert_ingestion_log("note.md", "doc_1", "hash", "2026-01-01", entity_ids=("p", "c", "d"))
        for edge_id, relation, to_id, facets in (
            ("e1", "WORKS_AT", "c", {"role": "CFO", "period": {"start": "2019", "end": "2024"}}),
            ("e2", "WORKS_AT", "c", {"role": "CEO", "period": {"start": "2024", "end": "2026"}}),
            ("e3", "WORKS_AT", "c", {"role": "CEO", "period": {"start": "2010", "end": "2012"}}),
            ("e4", "COMPETE", "d", {"area": "Etching"}),
            ("e5", "COMPETE", "d", {"area": "Lithography"}),
            ("e6", "COMPETE", "d", {"area": "ETCHING "}),
        ):
            source = "p" if relation == "WORKS_AT" else "c"
            insert_legacy_edge(db, Edge(id=edge_id, from_id=source, to_id=to_id, relation=relation,
                                        source_doc_id="doc_1", facets={"basis": "extracted", **facets}))
        report = repair_ontology(db, reg)
        kept = sorted(r[0] for r in db.conn.execute("SELECT id FROM edges"))
    assert kept == ["e1", "e2", "e3", "e4", "e5"], "repair merges only the area that differs in case and spacing"
    assert report.duplicate_edges_deleted == 1


# Supporting unit tests (Build): the one edge-identity rule, and the extraction prompts' period rules.


@pytest.mark.parametrize(
    ("relation", "first", "second", "same"),
    [
        ("WORKS_AT", {"role": "CFO", "period": {"start": "2019", "end": "2024"}},
         {"role": "CFO", "period": {"start": "2010", "end": "2012"}}, False),
        ("WORKS_AT", {"role": "CFO"}, {"role": "CEO"}, False),
        ("WORKS_AT", {"role": "CFO"}, {"role": "  cfo "}, True),
        ("COMPETE", {"area": "Etching"}, {"area": "ETCHING"}, True),
        ("BUY", {"product_type": "HBM"}, {"product_type": "DRAM"}, False),
        ("BUY", {"confidence": "high"}, {"confidence": "low"}, True),
        ("OWNS", {"period": {"start": "2019", "end": "2024"}}, {}, False),
        ("WORKS_AT", {}, {"basis": "extracted"}, True),
        ("EXPOSED_TO", {"sentiment": "positive"}, {"sentiment": "negative"}, True),
        # Only the four relations declare a period; elsewhere it is not part of identity.
        ("EXPOSED_TO", {"period": {"start": "2019", "end": "2024"}}, {}, True),
    ],
)
def test_edge_identity_is_the_relations_text_and_period_facets(
    relation: str, first: dict[str, Any], second: dict[str, Any], same: bool,
) -> None:
    reg = load_registry(SHIPPED)
    ends = ("a", "b", "doc_1")
    assert (reg.edge_identity(relation, first, *ends) == reg.edge_identity(relation, second, *ends)) is same


def test_edge_identity_keeps_two_notes_apart() -> None:
    reg = load_registry(SHIPPED)
    facets = {"role": "CFO", "period": {"start": "2019", "end": "2024"}}
    assert reg.edge_identity("WORKS_AT", facets, "a", "b", "doc_1") != reg.edge_identity("WORKS_AT", facets, "a", "b", "doc_2")


def test_period_is_a_relation_facet_only_on_buy_compete_owns_and_works_at() -> None:
    reg = load_registry(SHIPPED)
    dated = {name for name in reg.facet_schema["relation"] if "period" in reg.edge_facet_keys(name)}
    assert dated == {"BUY", "COMPETE", "OWNS", "WORKS_AT"}
    assert all(reg.facet_keys_of_kind(None, "period", relation=name) == ["period"] for name in dated)


def test_entity_prompts_ask_for_a_closed_period_at_the_notes_level_and_no_denied_relationship() -> None:
    from stock_ontology.llm.prompts import ENTITY_STAGE_PROMPT

    for prompt in (EXTRACTION_SYSTEM_PROMPT, ENTITY_STAGE_PROMPT):
        assert '`period` facet as `{"start": ..., "end": ...}`' in prompt
        assert "`YYYY`, `YYYY-MM` or `YYYY-MM-DD`" in prompt
        assert "the note's own date" in prompt
        assert "omit `period`" in prompt.lower()
        assert "Never emit a relationship the document denies" in prompt
