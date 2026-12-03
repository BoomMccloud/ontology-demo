"""Offline tests for the Research module: overview, companies, themes, and entity and theme pages."""

from __future__ import annotations

import dataclasses
import html
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from web_support import (
    DIM,
    RAW_FACET_TOKEN,
    TEMPLATES_DIR,
    FakeWebLLM,
    raw_facet_paths,
    seed_web_db,
    template_closure,
    unit_vec,
)

from stock_ontology.config import Settings
from stock_ontology.db import OntologyDB
from stock_ontology.models import Edge, Node, Observation
from stock_ontology.web import create_app


def test_web_renders_sentiment_badges_and_edge_overrides(tmp_path: Path) -> None:
    db_path = tmp_path / "web_sentiment.db"
    with OntologyDB(db_path, embedding_dim=DIM, read_only=False) as db:
        aapl = Node(
            id="ent_aapl",
            node_type="entity",
            name="Apple",
            summary="Consumer devices.",
            aliases=["AAPL"],
            facets={"entity_type": "company", "ticker": "AAPL"},
        )
        qcom = Node(
            id="ent_qcom",
            node_type="entity",
            name="Qualcomm",
            summary="Mobile modem supplier.",
            aliases=["QCOM"],
            facets={"entity_type": "company", "ticker": "QCOM"},
        )
        theme = Node(
            id="thm_edge",
            node_type="theme",
            name="Custom Silicon Transition",
            summary="In-house modem shift.",
            facets={"stage": "accelerating"},
        )
        evt_modem = Node(
            id="evt_modem",
            node_type="event",
            name="In-House Modem Launch",
            summary="Apple switches to internal modem.",
            facets={
                "event_type": "news",
                "event_date": "2026-11-18",
                "status": "occurred",
                "sentiment": "mixed",
                "source": {"file_path": "AAPL/2026-11-18_modem.md"},
            },
            source_doc_id="doc_1",
        )
        vw_rumor = Node(
            id="vw_rumor",
            node_type="view",
            name="Modem Loss Rumor",
            summary="Channel rumor warns on QCOM share loss.",
            facets={
                "view_type": "rumor",
                "sentiment": "negative",
                "support_strength": "weak",
                "conviction": "medium",
                "as_of": "2026-11-19",
                "source": {"file_path": "QCOM/2026-11-19_rumor.md"},
            },
            source_doc_id="doc_2",
        )
        evt_legacy = Node(
            id="evt_legacy",
            node_type="event",
            name="Legacy Product Fact",
            summary="Earlier unannotated observation.",
            facets={
                "event_type": "news",
                "event_date": "2026-09-01",
                "status": "occurred",
                "source": {"file_path": "AAPL/2026-09-01_old.md"},
            },
            source_doc_id="doc_0",
        )

        for idx, n in enumerate([aapl, qcom, theme, evt_modem, vw_rumor, evt_legacy]):
            db.upsert_node(n, embedding=unit_vec(idx))

        db.upsert_edge(
            Edge(
                id="ed_aapl",
                from_id="evt_modem",
                to_id="ent_aapl",
                relation="RELATES_TO",
                facets={"sentiment": "positive", "basis": "extracted"},
                source_doc_id="doc_1",
            )
        )
        db.upsert_edge(
            Edge(
                id="ed_qcom",
                from_id="evt_modem",
                to_id="ent_qcom",
                relation="RELATES_TO",
                facets={"sentiment": "negative", "basis": "extracted"},
                source_doc_id="doc_1",
            )
        )
        db.upsert_edge(
            Edge(id="ed_thm", from_id="evt_modem", to_id="thm_edge", relation="RELATES_TO", source_doc_id="doc_1", facets={"basis": "extracted"})
        )
        db.upsert_edge(
            Edge(id="ed_vw", from_id="vw_rumor", to_id="ent_qcom", relation="RELATES_TO", source_doc_id="doc_2", facets={"basis": "extracted"})
        )
        db.upsert_edge(
            Edge(id="ed_leg", from_id="evt_legacy", to_id="ent_aapl", relation="RELATES_TO", source_doc_id="doc_0", facets={"basis": "extracted"})
        )

    settings = Settings(db_path=db_path, embedding_dim=DIM, data_dir=tmp_path)
    app = create_app(settings, llm=FakeWebLLM())
    client = TestClient(app)

    r_ask = client.get("/ask")
    assert r_ask.status_code == 200
    assert "Count negative news &amp; rumors" in r_ask.text

    r_aapl = client.get("/entity/ent_aapl")
    assert r_aapl.status_code == 200
    assert "badge-positive" in r_aapl.text
    assert "entity impact (overall: mixed)" in r_aapl.text
    assert "Legacy Product Fact" in r_aapl.text

    r_qcom = client.get("/entity/ent_qcom")
    assert r_qcom.status_code == 200
    assert "badge-negative" in r_qcom.text
    assert "entity impact (overall: mixed)" in r_qcom.text

    r_theme = client.get("/theme/thm_edge")
    assert r_theme.status_code == 200
    assert "badge-mixed" in r_theme.text


def test_web_1997_home_minimal_link_cap(tmp_path: Path) -> None:
    db_path = tmp_path / "web_minimal_cap.db"
    with OntologyDB(db_path, embedding_dim=DIM, read_only=False) as db:
        for idx in range(12):
            comp = Node(
                id=f"ent_co_{idx:02d}",
                node_type="entity",
                name=f"Company {idx:02d}",
                summary=f"Summary for company {idx:02d}",
                facets={"entity_type": "company", "ticker": f"TK{idx:02d}"},
            )
            db.upsert_node(comp, embedding=unit_vec(idx))
            if idx < 6:
                cons = Node(
                    id=f"vw_cons_{idx:02d}",
                    node_type="view",
                    name=f"Consensus: Buy Company {idx:02d}",
                    summary="Buy thesis.",
                    facets={
                        "view_type": "consensus",
                        "sentiment": "positive",
                        "conviction": "high",
                        "as_of": "2026-11-21",
                    },
                )
                db.upsert_consensus_view(comp.id, cons, unit_vec(idx), [], [])

        for idx in range(7):
            thm = Node(
                id=f"thm_{idx:02d}",
                node_type="theme",
                name=f"Secular Theme {idx:02d}",
                summary=f"Theme narrative {idx:02d}",
                facets={"stage": "accelerating"},
            )
            db.upsert_node(thm, embedding=unit_vec(idx))
            for c_idx in range(max(1, 4 - idx)):
                db.upsert_edge(
                    Edge(
                        id=f"ed_{idx}_{c_idx}",
                        from_id=f"ent_co_{c_idx:02d}",
                        to_id=thm.id,
                        relation="EXPOSED_TO", facets={"basis": "extracted"},
                    )
                )

    settings = Settings(db_path=db_path, embedding_dim=DIM, data_dir=tmp_path)
    client = TestClient(create_app(settings, llm=FakeWebLLM()))

    r_home = client.get("/")
    assert r_home.status_code == 200
    home_text = html.unescape(r_home.text)
    assert "Coverage Desk" not in r_home.text
    assert "All companies »" in home_text
    assert "All themes »" in home_text
    assert "Company 11" not in r_home.text
    assert "Secular Theme 06" not in r_home.text
    # The cap covers the <main> workspace only; the shell navigation is codified separately.
    main_html = r_home.text.split('<main class="portal-pane">', 1)[1].split("</main>", 1)[0]
    assert len(re.findall(r"<a\b", main_html)) <= 25

    r_all_co = client.get("/companies")
    assert r_all_co.status_code == 200
    assert "Company 11" in r_all_co.text

    r_all_th = client.get("/themes")
    assert r_all_th.status_code == 200
    assert "Secular Theme 06" in r_all_th.text


def test_home_themes_table_counts_companies_views_and_events(tmp_path: Path) -> None:
    db_path = tmp_path / "themes_table.db"
    with OntologyDB(db_path, embedding_dim=DIM, read_only=False) as db:
        nodes = [
            Node(id="thm_grid", node_type="theme", name="Grid Buildout", summary="s", facets={"stage": "emerging"}),
            Node(id="ent_a", node_type="entity", name="Alpha Power", summary="s", facets={"entity_type": "company", "ticker": "ALP"}),
            Node(id="ent_b", node_type="entity", name="Beta Wire", summary="s", facets={"entity_type": "company", "ticker": "BTW"}),
            Node(id="vw_1", node_type="view", name="Grid Bull Case", summary="s", facets={"view_type": "analyst_report"}),
            Node(id="vw_2", node_type="view", name="Grid Bear Case", summary="s", facets={"view_type": "analyst_report"}),
            Node(id="evt_1", node_type="event", name="Interconnect Queue Report", summary="s", facets={"event_type": "news"}),
        ]
        for idx, n in enumerate(nodes):
            db.upsert_node(n, embedding=unit_vec(idx))
        for edge in [
            Edge(id="e1", from_id="ent_a", to_id="thm_grid", relation="EXPOSED_TO", facets={"basis": "extracted"}),
            Edge(id="e2", from_id="ent_b", to_id="thm_grid", relation="EXPOSED_TO", facets={"basis": "extracted"}),
            Edge(id="e3", from_id="vw_1", to_id="thm_grid", relation="SUPPORTS", facets={"basis": "extracted"}),
            # A second edge to the same view must not double-count it.
            Edge(id="e4", from_id="vw_1", to_id="thm_grid", relation="RELATES_TO", facets={"basis": "extracted"}),
            Edge(id="e5", from_id="vw_2", to_id="thm_grid", relation="CONTRADICTS", facets={"basis": "extracted"}),
            Edge(id="e6", from_id="evt_1", to_id="thm_grid", relation="RELATES_TO", facets={"basis": "extracted"}),
        ]:
            db.upsert_edge(edge)

    settings = Settings(db_path=db_path, embedding_dim=DIM, data_dir=tmp_path)
    client = TestClient(create_app(settings, llm=FakeWebLLM()))
    r_home = client.get("/")
    assert r_home.status_code == 200

    theme_section = r_home.text.split('aria-label="Browse by Investment Theme"', 1)[1]
    assert '<table class="portal-table">' in theme_section
    assert ">Affected Companies<" in theme_section
    assert ">Views<" in theme_section
    assert ">Events<" in theme_section
    row = theme_section.split('href="/theme/thm_grid"', 1)[1].split("</tr>", 1)[0]
    counts = re.findall(r'<td class="mono u-num">(\d+)</td>', row)
    assert counts == ["2", "2", "1"]


def _seed_presentation_db(db_path: Path) -> None:
    with OntologyDB(db_path, embedding_dim=DIM, read_only=False) as db:
        nodes = [
            Node(
                id="ent_tsmc",
                node_type="entity",
                name="TSMC",
                summary="Leading-edge foundry.",
                aliases=["TSM", "Taiwan Semi"],
                facets={"entity_type": "company", "ticker": "TSM", "sector": "Semiconductors"},
            ),
            Node(
                id="ent_asml",
                node_type="entity",
                name="ASML",
                summary="Lithography tools.",
                facets={"entity_type": "company", "ticker": "ASML"},
            ),
            Node(
                id="ent_wei",
                node_type="entity",
                name="C.C. Wei",
                summary="TSMC chief executive.",
                facets={"entity_type": "person", "role": "ceo", "organization": "TSMC"},
            ),
            Node(
                id="thm_ai",
                node_type="theme",
                name="AI Accelerator Demand",
                summary="Accelerator capacity race.",
                facets={"stage": "accelerating"},
            ),
            Node(
                id="evt_capex",
                node_type="event",
                name="Capex Raise",
                summary="TSMC raises capex guidance.",
                facets={
                    "event_type": "news",
                    "event_date": "2026-11-10",
                    "status": "occurred",
                    "sentiment": "mixed",
                    "source": {"file_path": "TSMC/2026-11-10_capex.md", "author": "Ana Lee", "kind": "meeting"},
                },
                source_doc_id="doc_c",
            ),
            Node(
                id="evt_old",
                node_type="event",
                name="Fab Visit",
                summary="Earlier site visit.",
                facets={"event_type": "news", "event_date": "2026-08-01", "status": "occurred"},
                source_doc_id="doc_o",
            ),
            Node(
                id="vw_rumor",
                node_type="view",
                name="Pricing Rumor",
                summary="Channel hears wafer price hikes.",
                facets={
                    "view_type": "rumor",
                    "sentiment": "negative",
                    "support_strength": "strong",
                    "conviction": "medium",
                    "as_of": "2026-11-12",
                    "source": {"file_path": "TSMC/2026-11-12_rumor.md", "author": "Bo Kim"},
                },
                source_doc_id="doc_r",
            ),
        ]
        for idx, n in enumerate(nodes):
            db.upsert_node(n, embedding=unit_vec(idx))
        for edge in [
            Edge(id="p1", from_id="evt_capex", to_id="ent_tsmc", relation="RELATES_TO", facets={"sentiment": "positive", "basis": "extracted"}, source_doc_id="doc_c"),
            Edge(id="p2", from_id="evt_old", to_id="ent_tsmc", relation="RELATES_TO", source_doc_id="doc_o", facets={"basis": "extracted"}),
            Edge(id="p3", from_id="vw_rumor", to_id="ent_tsmc", relation="RELATES_TO", source_doc_id="doc_r", facets={"basis": "extracted"}),
            Edge(id="p4", from_id="ent_tsmc", to_id="thm_ai", relation="EXPOSED_TO", facets={"sentiment": "positive", "basis": "extracted"}),
            Edge(id="p5", from_id="ent_asml", to_id="ent_tsmc", relation="SUPPLIES_TO", facets={"basis": "extracted"}),
            Edge(id="p6", from_id="ent_wei", to_id="ent_tsmc", relation="WORKS_AT", facets={"basis": "extracted"}),
            Edge(id="p7", from_id="evt_capex", to_id="thm_ai", relation="RELATES_TO", facets={"sentiment": "positive", "basis": "extracted"}, source_doc_id="doc_c"),
            Edge(id="p8", from_id="vw_rumor", to_id="thm_ai", relation="CONTRADICTS", source_doc_id="doc_r", facets={"basis": "extracted"}),
        ]:
            db.upsert_edge(edge)
        old_cons = Node(
            id="vw_cons_old",
            node_type="view",
            name="Consensus: Hold TSMC",
            summary="Hold pending capex clarity.",
            facets={"sentiment": "neutral", "as_of": "2026-09-01", "view_type": "analyst_report"},
        )
        db.upsert_consensus_view("ent_tsmc", old_cons, unit_vec(8), ["evt_old"], [])
        new_cons = Node(
            id="vw_cons_new",
            node_type="view",
            name="Consensus: Buy TSMC",
            summary="Buy on AI demand.",
            facets={
                "sentiment": "positive",
                "support_strength": "strong",
                "conviction": "high",
                "as_of": "2026-11-15",
                "pillars": ["AI wafer demand"], "view_type": "analyst_report",
            },
        )
        db.upsert_consensus_view("ent_tsmc", new_cons, unit_vec(9), ["evt_capex"], ["vw_rumor"])


def test_entity_page_templates_only_see_presentation_models(tmp_path: Path) -> None:
    """Entity pages render from typed presentation models, never raw ontology facets."""
    from stock_ontology.web.research.views import build_entity_context

    db_path = tmp_path / "presentation.db"
    _seed_presentation_db(db_path)
    settings = Settings(db_path=db_path, embedding_dim=DIM, data_dir=tmp_path)
    client = TestClient(create_app(settings, llm=FakeWebLLM()))

    # 1. The rendered pages still show what the ontology holds.
    page = client.get("/entity/ent_tsmc")
    assert page.status_code == 200
    text = page.text
    assert '<span class="mono">(TSM)</span>' in text
    assert "TSM, Taiwan Semi" in text
    events = text.split('id="sec-events"', 1)[1].split("</section>", 1)[0]
    capex = events.split('id="node-evt_capex"', 1)[1].split("</tr>", 1)[0]
    assert '<div class="mono">2026-11-10</div>' in capex
    assert '<span class="badge">news</span>' in capex
    assert '<span class="badge badge-positive">positive</span>' in capex
    assert '<div class="source-cite">occurred</div>' in capex
    assert "entity impact (overall: mixed)" in capex
    assert "Author: Ana Lee" in capex and "Kind: meeting" in capex
    fab = events.split('id="node-evt_old"', 1)[1].split("</tr>", 1)[0]
    assert "entity impact" not in fab
    views = text.split('id="sec-views"', 1)[1].split("</section>", 1)[0]
    assert '<span class="badge badge-negative">negative</span>' in views
    assert '<span class="badge badge-strong">strong</span>' in views
    assert "rumor" in views and "2026-11-12" in views
    assert "Conviction: medium" in views and "Author: Bo Kim" in views
    assert "Prior Superseded Consensus History (1)" in text
    assert '<span class="badge">neutral</span>' in text and "2026-09-01" in text
    themes = text.split('id="sec-themes"', 1)[1].split("</section>", 1)[0]
    assert '<span class="badge badge-accelerating">accelerating</span>' in themes
    assert '<span class="badge badge-positive">positive</span>' in themes
    related = text.split('id="sec-related"', 1)[1].split("</section>", 1)[0]
    assert "ASML" in related and "C.C. Wei" in related
    assert '<td class="mono">person</td>' in related

    theme_page = client.get("/theme/thm_ai")
    assert theme_page.status_code == 200
    t_events = theme_page.text.split('id="sec-events"', 1)[1].split("</section>", 1)[0]
    assert "Capex Raise" in t_events and '<span class="badge badge-positive">positive</span>' in t_events
    assert "Author: Ana Lee" in t_events
    t_views = theme_page.text.split('id="sec-views"', 1)[1].split("</section>", 1)[0]
    assert "Pricing Rumor" in t_views and '<span class="badge badge-negative">negative</span>' in t_views

    # 2. The view model hands templates presentation models only.
    with OntologyDB(db_path, embedding_dim=DIM, read_only=True) as db:
        for entity_id in ("ent_tsmc", "ent_wei", "ent_asml"):
            ctx = build_entity_context(db, entity_id, data_dir=tmp_path, lang="en")
            assert raw_facet_paths(ctx) == [], entity_id
            assert dataclasses.is_dataclass(ctx["entity"]), entity_id
            for key in ("events", "views", "themes", "related_entities", "prior_consensuses"):
                assert all(dataclasses.is_dataclass(item) for item in ctx[key]), (entity_id, key)
        tsmc_ctx = build_entity_context(db, "ent_tsmc", data_dir=tmp_path, lang="en")
        assert dataclasses.is_dataclass(tsmc_ctx["consensus"])
        assert len(tsmc_ctx["events"]) == 2 and len(tsmc_ctx["prior_consensuses"]) == 1

    # 3. No template the entity page renders reads raw facets.
    closure = template_closure("entity.html")
    assert "partials/section_events.html" in closure and "partials/facet_header.html" in closure
    offenders = sorted(
        name for name in closure if RAW_FACET_TOKEN.search((TEMPLATES_DIR / name).read_text(encoding="utf-8"))
    )
    assert offenders == []


def test_theme_page_templates_only_see_presentation_models(tmp_path: Path) -> None:
    """Theme pages render from typed presentation models, never raw ontology facets."""
    from stock_ontology.web.research.views import build_theme_context

    db_path = tmp_path / "presentation.db"
    _seed_presentation_db(db_path)
    note = tmp_path / "TSMC" / "2026-11-10_capex.md"
    note.parent.mkdir(parents=True)
    note.write_text("# Capex Raise Notes\n\nTSMC raises capex.\n", encoding="utf-8")
    settings = Settings(db_path=db_path, embedding_dim=DIM, data_dir=tmp_path)
    client = TestClient(create_app(settings, llm=FakeWebLLM()))

    # 1. The rendered page still shows what the ontology holds.
    page = client.get("/theme/thm_ai")
    assert page.status_code == 200
    text = page.text
    assert '<span class="badge badge-accelerating">STAGE: accelerating</span>' in text
    first = text.split('aria-label="Mentioned in Notes"', 1)[1].split("</section>", 1)[0]
    assert '<a href="/entity/ent_tsmc"><strong>TSMC</strong></a>' in first
    assert '<span class="mono">(TSM)</span>' in first
    assert '<span class="badge badge-positive">positive</span>' in first
    assert "badge-bullish" not in first, "the company's overall stance is not theme exposure"
    assert "(direct)" not in first
    assert ">Capex Raise</a>" in first
    assert ">Pricing Rumor</a>" in first
    assert "&rarr;" not in first
    # ASML only supplies TSMC, so it is not a company the theme affects.
    assert "ent_asml" not in text

    # 2. The view model hands templates presentation models only.
    with OntologyDB(db_path, embedding_dim=DIM, read_only=True) as db:
        ctx = build_theme_context(db, "thm_ai", data_dir=tmp_path, lang="en")
    assert raw_facet_paths(ctx) == []
    assert dataclasses.is_dataclass(ctx["theme"])
    for key in ("exposed_companies", "events", "views"):
        assert ctx[key] and all(dataclasses.is_dataclass(item) for item in ctx[key]), key

    # 3. No template the theme page renders reads raw facets.
    closure = template_closure("theme.html")
    assert "partials/section_events.html" in closure and "partials/facet_generic_table.html" in closure
    offenders = sorted(
        name for name in closure if RAW_FACET_TOKEN.search((TEMPLATES_DIR / name).read_text(encoding="utf-8"))
    )
    assert offenders == []


def test_theme_page_separates_stated_exposure_from_evidence_mentions(tmp_path: Path) -> None:
    from stock_ontology.web.research.views import build_theme_context

    db_path = tmp_path / "theme_split.db"
    with OntologyDB(db_path, embedding_dim=DIM, read_only=False) as db:
        nodes = [
            Node(id="thm_x", node_type="theme", name="Packaging", summary="s", facets={"stage": "emerging"}),
            Node(id="ent_exp", node_type="entity", name="Exposed Co", summary="s", facets={"entity_type": "company"}),
            Node(id="ent_men", node_type="entity", name="Mentioned Co", summary="s", facets={"entity_type": "company"}),
            Node(
                id="evt_x",
                node_type="event",
                name="Yield Miss",
                summary="s",
                facets={"event_type": "news", "event_date": "2026-11-01", "sentiment": "negative"},
            ),
        ]
        for idx, node in enumerate(nodes):
            db.upsert_node(node, embedding=unit_vec(idx))
        for doc_id, file_path in (("doc_a", "X/a.md"), ("doc_b", "X/b.md")):
            db.upsert_ingestion_log(file_path, doc_id, doc_id)
        for edge in [
            Edge(id="e1", from_id="ent_exp", to_id="thm_x", relation="EXPOSED_TO",
                 facets={"basis": "extracted", "sentiment": "positive"}, source_doc_id="doc_a"),
            Edge(id="e2", from_id="ent_exp", to_id="thm_x", relation="EXPOSED_TO",
                 facets={"basis": "extracted", "sentiment": "mixed"}, source_doc_id="doc_b"),
            Edge(id="e3", from_id="evt_x", to_id="thm_x", relation="RELATES_TO", facets={"basis": "extracted"}),
            Edge(id="e4", from_id="evt_x", to_id="ent_exp", relation="RELATES_TO",
                 facets={"basis": "extracted", "sentiment": "positive"}),
            Edge(id="e5", from_id="evt_x", to_id="ent_men", relation="RELATES_TO", facets={"basis": "extracted"}),
        ]:
            db.upsert_edge(edge)

    with OntologyDB(db_path, embedding_dim=DIM, read_only=True) as db:
        ctx = build_theme_context(db, "thm_x", lang="en")

    assert [row.company.name for row in ctx["exposed_companies"]] == ["Exposed Co"]
    assert [row.company.name for row in ctx["mentioned_companies"]] == ["Mentioned Co"]
    exposed = ctx["exposed_companies"][0]
    assert exposed.exposure == "mixed"
    assert sorted(note.sentiment for note in exposed.notes) == ["mixed", "positive"], "each note keeps its stance"
    assert exposed.evidence[0].sentiment == "positive", "the company's RELATES_TO edge sets evidence sentiment"
    mentioned = ctx["mentioned_companies"][0]
    assert mentioned.exposure is None and mentioned.notes == ()
    assert mentioned.evidence[0].sentiment is None, "the event's own sentiment is not company exposure"


# ---------------------------------------------------------------------------
# Proof witnesses: official-edge-facets (theme readers skip `synthesized` edges)
# ---------------------------------------------------------------------------


def _seed_basis_theme_db(db_path: Path) -> None:
    def view(node_id: str, name: str, view_type: str) -> Node:
        return Node(
            id=node_id,
            node_type="view",
            name=name,
            summary=f"{name}.",
            facets={"view_type": view_type, "sentiment": "positive", "as_of": "2026-11-20"},
            source_doc_id="doc_b",
        )

    with OntologyDB(db_path, embedding_dim=DIM, read_only=False) as db:
        nodes = [
            Node(
                id="ent_msft",
                node_type="entity",
                name="Microsoft",
                summary="Cloud and software.",
                facets={"entity_type": "company", "ticker": "MSFT"},
            ),
            Node(
                id="ent_orcl",
                node_type="entity",
                name="Oracle",
                summary="Database and cloud.",
                facets={"entity_type": "company", "ticker": "ORCL"},
            ),
            Node(
                id="thm_eai",
                node_type="theme",
                name="Enterprise AI Monetization",
                summary="Monetizing enterprise AI.",
                facets={"stage": "accelerating"},
            ),
            view("vw_extracted", "Extracted Seat Pricing View", "analyst_report"),
            view("vw_legacy", "Legacy Usage View", "pm_view"),
            view("vw_soft", "Soft Linked Copilot View", "analyst_report"),
        ]
        for idx, n in enumerate(nodes):
            db.upsert_node(n, embedding=unit_vec(idx))
        edges = [
            ("eb1", "vw_extracted", "RELATES_TO", "thm_eai", {"basis": "extracted"}),
            ("eb2", "vw_extracted", "RELATES_TO", "ent_orcl", {"basis": "extracted"}),
            ("eb3", "vw_legacy", "RELATES_TO", "thm_eai", {}),  # no basis counts as extracted
            ("eb4", "vw_legacy", "RELATES_TO", "ent_orcl", {}),
            ("eb5", "vw_soft", "RELATES_TO", "thm_eai", {"basis": "synthesized"}),
            ("eb6", "vw_soft", "RELATES_TO", "ent_msft", {"basis": "extracted"}),
        ]
        for eid, src, rel, dst, facets in edges:
            stored = facets or {"basis": "extracted"}
            db.upsert_edge(Edge(id=eid, from_id=src, to_id=dst, relation=rel, facets=stored, source_doc_id="doc_b"))
        # eb3 and eb4 are legacy rows written before `basis` was required: strip it by raw SQL.
        with db.transaction():
            db.conn.execute(
                "UPDATE edges SET facets_json = json_remove(facets_json, '$.basis') WHERE id IN ('eb3', 'eb4')"
            )
        cons = Node(
            id="vw_cons_msft",
            node_type="view",
            name="Consensus: Buy Microsoft",
            summary="Copilot seats drive upside.",
            facets={"view_type": "consensus", "sentiment": "positive", "pillars": ["Copilot seat growth"]},
        )
        # The theme is LLM-picked evidence for Microsoft's consensus: a synthesized SUPPORTS edge.
        db.upsert_consensus_view("ent_msft", cons, unit_vec(9), ["thm_eai"], [])


def test_theme_readers_skip_synthesized_edges(tmp_path: Path) -> None:
    from stock_ontology.web.research.views import build_entity_context, build_theme_context

    db_path = tmp_path / "basis_theme.db"
    _seed_basis_theme_db(db_path)
    with OntologyDB(db_path, embedding_dim=DIM, read_only=True) as db:
        # Guardrail: the company page still shows the consensus view with its pillars.
        msft_ctx = build_entity_context(db, "ent_msft", lang="en")
        assert msft_ctx["consensus"] is not None
        assert msft_ctx["consensus"].pillars == ("Copilot seat growth",)

        ctx = build_theme_context(db, "thm_eai", lang="en")

    view_names = {v.name for v in ctx["views"]}
    assert {"Extracted Seat Pricing View", "Legacy Usage View"} <= view_names
    assert "Consensus: Buy Microsoft" not in view_names
    assert "Soft Linked Copilot View" not in view_names, "a view linked to the theme only by a synthesized edge is listed"
    companies = {row.company.name for row in [*ctx["exposed_companies"], *ctx["mentioned_companies"]]}
    assert "Oracle" in companies
    assert "Microsoft" not in companies, "Microsoft reaches the theme only through synthesized edges"


def test_find_theme_companies_skips_synthesized_edges(tmp_path: Path) -> None:
    db_path = tmp_path / "basis_theme.db"
    _seed_basis_theme_db(db_path)
    with OntologyDB(db_path, embedding_dim=DIM, read_only=True) as db:
        theme_companies = db.find_theme_companies("thm_eai")

    via_ids = {link.get("via_node_id") for row in theme_companies["companies"] for link in row["links"]}
    assert {"vw_extracted", "vw_legacy"} <= via_ids
    assert "vw_cons_msft" not in via_ids
    assert "vw_soft" not in via_ids, "find_theme_companies links a company through a synthesized edge"
    names = {row["company"]["name"] for row in theme_companies["companies"]}
    assert names == {"Oracle"}, names


# --- Claim forms on the thesis page (proposal claim-contract)


class _FormParser(HTMLParser):
    """Each claim form's kind and the values `static/claims.js` would send: a multi-select's as a list."""

    def __init__(self) -> None:
        super().__init__()
        self.forms: list[tuple[str, dict[str, Any]]] = []
        self._select = ""
        self._open = False

    def handle_endtag(self, tag: str) -> None:
        self._open = self._open and tag != "form"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "form" and "data-claim-kind" in values:
            self.forms.append((str(values["data-claim-kind"]), {}))
            self._open = True
        if not self._open:
            return
        params = self.forms[-1][1]
        if tag == "input":
            params[str(values["name"])] = values.get("value") or ("2999-01-01" if values.get("type") == "date" else "text")
        elif tag == "textarea":
            params[str(values["name"])] = "text"
        elif tag == "select":
            self._select = str(values["name"])
            params[self._select] = [] if "multiple" in values else ""
        elif tag == "option":
            chosen = params[self._select]
            if isinstance(chosen, list):
                chosen.append(values["value"])
            elif not chosen:
                params[self._select] = values["value"]


def test_every_claim_form_sends_what_its_job_takes_and_readers_get_none(tmp_path: Path) -> None:
    from stock_ontology.services.processing import ProcessingService, check_claim
    from stock_ontology.worker import Worker

    db_path = tmp_path / "forms.db"
    seed_web_db(db_path)
    settings = Settings(db_path=db_path, embedding_dim=DIM, data_dir=tmp_path, registry_path=tmp_path / "none.json")
    past = "2019-12-01T00:00:00+00:00"
    with OntologyDB(db_path, embedding_dim=DIM) as db:
        for day, node_id in enumerate(("evt_match", "evt_a", "evt_b"), start=1):
            db.upsert_node(Node(id=node_id, node_type="event", name=node_id, summary="s",
                                facets={"event_type": "news", "status": "occurred", "event_date": f"2020-01-0{day}"}),
                           embedding=unit_vec(day))
            db.upsert_edge(Edge(id=f"edge_{node_id}", from_id=node_id, to_id="ent_nvda", relation="RELATES_TO",
                                facets={"basis": "extracted"}))
        (thesis,) = db.claims.add_theses("thm_power", ["ent_nvda"], "S", "negative", past)

        def catalyst() -> str:
            return db.claims.add_catalyst(thesis, event="E", by_date="2020-01-31", polarity="support", outcome="O",
                                          settle_by="2020-01-31", reason="R", now=past)

        waiting, occurred, graded = catalyst(), catalyst(), catalyst()
        with db.transaction():
            for row in (occurred, graded):
                db.claims.set_occurred(row, "occurred", "evt_match", past)
            db.claims.set_followed(graded, "followed", past)
            db.claims.add_evidence([(thesis, graded, "evt_a", "supports"), (thesis, graded, "evt_b", "contradicts"),
                                    (thesis, None, "evt_a", "supports")], "suggested")
    llm = FakeWebLLM()
    url = f"/thesis/{thesis}"
    readers = TestClient(create_app(settings, llm=llm, agent_model=llm.model)).get(url).text
    assert "data-claim-kind" not in readers and "claims.js" not in readers

    client = TestClient(create_app(settings, llm=llm, agent_model=llm.model, note_actions=True))

    def forms() -> list[tuple[str, dict[str, Any]]]:
        parser = _FormParser()
        parser.feed(client.get(url).text)
        for kind, params in parser.forms:
            check_claim(kind, params)  # every form sends a shape its job takes
        return parser.forms

    def one(kind: str, **match: Any) -> dict[str, Any]:
        (params,) = [p for k, p in forms() if k == f"claim.{kind}" and all(p.get(x) == y for x, y in match.items())]
        return params

    def send(kind: str, params: dict[str, Any]) -> None:
        response = client.post("/api/claims", json={"kind": f"claim.{kind}", "params": params})
        assert response.status_code == 202, response.text
        Worker(settings, llm_factory=lambda _s: None).run_once(scan=False)
        status = ProcessingService(settings).get_status(response.json()["job_id"])
        assert status["state"] == "succeeded", (kind, params, status)

    assert {kind for kind, _ in forms()} == {f"claim.{kind}" for kind in (
        "thesis.reword", "thesis.settle", "thesis.remove", "catalyst.add", "catalyst.remove", "event.match",
        "event.did_not_occur", "prediction.grade", "evidence.link", "evidence.confirm", "evidence.remove")}
    # A grade with records lists them; one by hand is its own form, offered only with no record linked.
    grades = [p for k, p in forms() if k == "claim.prediction.grade"]
    by_records = [p for p in grades if "node_ids" in p]
    assert [(p["catalyst_id"], sorted(p["node_ids"])) for p in by_records] == [
        (occurred, ["evt_a", "evt_b", "evt_match", "evt_q3", "vw_analyst"])]
    assert sorted((p["catalyst_id"], p["followed"]) for p in grades if "node_ids" not in p) == sorted([
        (occurred, "followed"), (graded, "followed")]), "by hand on the Waiting one, and the question asked again"
    assert all("multiple" in tag and "required" in tag for tag in re.findall(
        r'<select name="node_ids"[^>]*>', client.get(url).text)), "records are a required multi-select"

    send("prediction.grade", by_records[0])
    assert [p["catalyst_id"] for k, p in forms() if k == "claim.prediction.grade"] == [graded]
    send("evidence.confirm", one("evidence.confirm", catalyst_id=graded))
    send("prediction.grade", one("prediction.grade"))
    send("event.match", one("event.match", catalyst_id=waiting))
    send("evidence.remove", one("evidence.remove"))
    send("evidence.link", one("evidence.link", catalyst_id=waiting))
    # The thesis's own link form names no catalyst.
    own = [p for k, p in forms() if k == "claim.evidence.link" and "catalyst_id" not in p]
    assert len(own) == 1
    send("evidence.link", own[0])
    send("catalyst.add", one("catalyst.add"))
    send("thesis.reword", one("thesis.reword"))
    send("thesis.settle", one("thesis.settle"))
    assert {k for k, _ in forms()} & {"claim.thesis.settle", "claim.event.match", "claim.prediction.grade"} == set()
    send("thesis.reopen", one("thesis.reopen"))
    send("thesis.remove", one("thesis.remove"))
    assert client.get(url).status_code == 404


def test_the_thesis_page_offers_and_shows_a_measurable_test_in_every_language(tmp_path: Path) -> None:
    from stock_ontology.i18n import SUPPORTED_LANGUAGE_CODES, translate

    db_path = tmp_path / "test.db"
    seed_web_db(db_path)
    settings = Settings(db_path=db_path, embedding_dim=DIM, data_dir=tmp_path,
                        registry_path=Path(__file__).resolve().parents[1] / "ontology_registry.json")
    with OntologyDB(db_path, embedding_dim=DIM) as db:
        (thesis,) = db.claims.add_theses("thm_power", ["ent_nvda"], "S", "negative", "2027-01-01")
        for operator in ("above", "at_least", "below", "at_most"):
            db.claims.add_catalyst(
                thesis, event="E", by_date="2027-01-31", polarity="support", outcome="O", settle_by="2027-01-31",
                reason="R", now="2027-01-01", metric="Gross margin", period_start="2027-01-01", period_end="2027-03-31",
                operator=operator, threshold=46.0)
        db.insert_observation(Observation(
            id="obs_one", company_id="ent_nvda", source_doc_id="doc_gone", metric="Gross margin", kind="actual",
            period_start="2027-01-01", period_end="2027-03-31", low=45, high=46, currency=None, as_of=None,
            words="45% to <46%>"))
    llm = FakeWebLLM()
    client = TestClient(create_app(settings, llm=llm, agent_model=llm.model, note_actions=True))
    for lang in SUPPORTED_LANGUAGE_CODES:
        page = client.get(f"/thesis/{thesis}", params={"lang": lang}).text
        assert page.count('data-observation-id="obs_one"') == 4 and "45% to &lt;46%&gt;" in page
        page = html.unescape(page)

        def said(key: str, lang: str = lang) -> str:
            return translate(f"thesis.{key}", lang=lang)

        for key in ("test", "test_hint", "metric", "period_start", "period_end", "operator", "threshold", "currency"):
            assert said(f"test_{key}" if key in ("metric", "currency") else key) in page, (lang, key)
        for operator in ("above", "at_least", "below", "at_most"):
            assert f"{said(f'operator_{operator}')} <span" in page, (lang, operator)
        for metric, unit in (("Revenue", "money"), ("EPS", "money_per_share"), ("Gross margin", "percent")):
            assert f">{metric} ({said(f'unit_{unit}')})</option>" in page, (lang, metric)
    readers = TestClient(create_app(settings, llm=llm, agent_model=llm.model)).get(f"/thesis/{thesis}").text
    assert readers.count("data-prediction-test") == 4 and "<select" not in readers.split("sec-thesis-catalysts")[1]


def test_the_numbers_section_shows_every_stored_value_as_stored(tmp_path: Path) -> None:
    """Grouped by metric and period, in the order they are listed, with nothing calculated from them."""
    from stock_ontology.web.research.views import build_entity_context

    db_path = tmp_path / "numbers.db"
    _seed_presentation_db(db_path)
    (tmp_path / "a.md").write_text("# Results\n", encoding="utf-8")
    q3, q4 = ("2026-07-01", "2026-09-30"), ("2026-10-01", "2026-12-31")
    with OntologyDB(db_path, embedding_dim=DIM, read_only=False) as db:
        db.upsert_ingestion_log("a.md", "doc_a", "h", "2026-11-01T00:00:00+00:00", entity_ids=())
        db.upsert_ingestion_log("gone.md", "doc_gone", "h", "2026-11-02T00:00:00+00:00", entity_ids=())
        for oid, doc, metric, kind, days, low, high, currency, words in (
            ("old", "doc_a", "Revenue", "actual", q3, 46.72e9, 46.72e9, "USD", "US$46.72B <b>"),
            ("street", "doc_a", "Revenue", "street_estimate", q4, 1_494_240_000_000, 1_494_240_000_000, "TWD", "NT$1,494.24 billion"),
            ("guide", "doc_gone", "Revenue", "guidance", q4, 52.3e9, 54.3e9, "USD", "US$52.3B–$54.3B"),
            ("eps", "doc_a", "EPS", "actual", q3, -0.12, -0.12, "USD", "-US$0.12"),
            ("margin", "doc_a", "Gross margin", "guidance", q4, 65, 67.5, None, "65%–67.5%"),
        ):
            db.insert_observation(Observation(
                id=oid, company_id="ent_tsmc", source_doc_id=doc, metric=metric, kind=kind, period_start=days[0],
                period_end=days[1], low=low, high=high, currency=currency, words=words, as_of=None))
        groups = build_entity_context(db, "ent_tsmc", data_dir=tmp_path)["numbers"]
    assert raw_facet_paths(groups) == []
    assert [(g.metric, g.period_start, g.period_end, [(r.id, r.value) for r in g.rows]) for g in groups] == [
        ("EPS", *q3, [("eps", "USD -0.12")]),
        ("Gross margin", *q4, [("margin", "65%–67.5%")]),
        ("Revenue", *q4, [("guide", "USD 52,300,000,000–54,300,000,000"), ("street", "TWD 1,494,240,000,000")]),
        ("Revenue", *q3, [("old", "USD 46,720,000,000")]),
    ]
    settings = Settings(db_path=db_path, embedding_dim=DIM, data_dir=tmp_path)
    client = TestClient(create_app(settings, llm=FakeWebLLM()))
    section = client.get("/entity/ent_tsmc").text.split('id="sec-numbers"', 1)[1].split("</section>", 1)[0]
    assert "US$46.72B &lt;b&gt;" in section and section.count("data-observation-id=") == 5
    guide = section.split('data-observation-id="guide"', 1)[1].split("</tr>", 1)[0]
    assert "Gone" in guide and "href" not in guide, "a note whose file is gone is named and not linked"
    assert 'href="/catalog?file=a.md' in section.split('data-observation-id="street"', 1)[1].split("</tr>", 1)[0]
    assert "sec-numbers" not in client.get("/entity/ent_asml").text


def test_every_replacement_is_shown_and_an_event_with_no_page_is_a_plain_name(tmp_path: Path) -> None:
    db_path = tmp_path / "marks.db"
    _seed_presentation_db(db_path)
    with OntologyDB(db_path, embedding_dim=DIM) as db:
        for node_id, name in (("evt_new", "Second Raise"), ("evt_alone", "Raise & Pause")):
            db.upsert_node(Node(id=node_id, node_type="event", name=name, summary="", facets={"event_type": "news"}))
        db.upsert_edge(Edge(id="about_new", from_id="evt_new", to_id="ent_tsmc", relation="RELATES_TO", facets={"basis": "extracted"}))
        for newer in ("evt_new", "evt_alone"):
            db.upsert_edge(Edge(id=f"sup_{newer}", from_id=newer, to_id="evt_capex", relation="SUPERSEDES",
                                facets={"basis": "extracted"}))
    client = TestClient(create_app(Settings(db_path=db_path, embedding_dim=DIM, data_dir=tmp_path), llm=FakeWebLLM()))

    def row(url: str, event_id: str) -> str:
        return client.get(url).text.split(f'id="node-{event_id}"', 1)[1].split("</tr>", 1)[0]

    for url in ("/entity/ent_tsmc", "/theme/thm_ai"):
        older = row(url, "evt_capex")
        assert older.count("Replaced by") == 2 and "Replaces" not in older
        assert '<a href="/entity/ent_tsmc#node-evt_new">Second Raise</a>' in older
        assert "Replaced by Raise &amp; Pause</div>" in older and 'href="/"' not in older
    newer = row("/entity/ent_tsmc", "evt_new")
    assert 'Replaces <a href="/entity/ent_tsmc#node-evt_capex">Capex Raise</a>' in newer and "Replaced by" not in newer
    assert "Replace" not in row("/entity/ent_tsmc", "evt_old")


# --- Company page: House view, evidence counts and consensus evidence (proposal company-and-home-pages)


def test_the_company_page_counts_house_view_evidence_and_lists_consensus_evidence(tmp_path: Path) -> None:
    import sqlite3

    from stock_ontology.web.research.views import (
        ConsensusEvidenceLink,
        HouseViewCount,
        build_entity_context,
    )

    db_path = tmp_path / "company.db"
    seed_web_db(db_path)
    now = "2026-11-01T00:00:00+00:00"
    with OntologyDB(db_path, embedding_dim=DIM) as db:
        records = [
            # The company edge says positive, so the page shows positive, not the node's negative.
            ("evt_beat", "event", "Q3 Beat", {"event_type": "earnings", "status": "occurred",
                                              "event_date": "2026-11-01", "sentiment": "negative"}, "positive"),
            ("vw_bear", "view", "Bear Note", {"view_type": "analyst_report", "sentiment": "negative",
                                              "as_of": "2026-11-05"}, None),
            ("vw_pm", "view", "PM Take", {"view_type": "pm_view", "sentiment": "positive", "as_of": "2026-11-06"}, None),
            ("evt_rej_only", "event", "Only Rejected", {"event_type": "news", "status": "occurred",
                                                        "event_date": "2026-11-02", "sentiment": "mixed"}, None),
            # One more record for the open thesis, so its for and against counts differ.
            ("evt_guide", "event", "Guide Up", {"event_type": "news", "status": "occurred",
                                                "event_date": "2026-11-03", "sentiment": "positive"}, None),
        ]
        for idx, (node_id, node_type, name, facets, edge_sentiment) in enumerate(records, start=20):
            db.upsert_node(Node(id=node_id, node_type=node_type, name=name, summary="s", facets=facets),
                           embedding=unit_vec(idx))
            edge_facets = {"basis": "extracted", **({"sentiment": edge_sentiment} if edge_sentiment else {})}
            db.upsert_edge(Edge(id=f"about_{node_id}", from_id=node_id, to_id="ent_nvda", relation="RELATES_TO",
                                facets=edge_facets))
        db.upsert_consensus_view(
            "ent_nvda",
            Node(id="vw_cons_new", node_type="view", name="Consensus: Hold NVIDIA", summary="Hold.",
                 facets={"sentiment": "mixed", "as_of": "2026-11-10"}),
            unit_vec(30), ["evt_beat", "vw_pm"], ["vw_bear"],
        )
        open_id, rejected_id = (
            db.claims.add_theses("thm_power", ["ent_nvda"], statement, sentiment, now)[0]
            for statement, sentiment in (("Power wins", "positive"), ("Power loses", "negative"))
        )
        support = db.claims.add_catalyst(open_id, event="Beat", by_date="2026-12-31", polarity="support",
                                         outcome="Up", settle_by="2026-12-31", reason="R", now=now)
        detract = db.claims.add_catalyst(open_id, event="Miss", by_date="2026-12-31", polarity="detract",
                                         outcome="Down", settle_by="2026-12-31", reason="R", now=now)
        with db.transaction():
            db.claims.set_occurred(support, "occurred", "evt_beat", now)
            db.claims.set_followed(support, "followed", now)
            db.claims.set_occurred(detract, "occurred", "evt_q3", now)
            db.claims.set_thesis_status(rejected_id, "reject", "No", now)
            db.claims.add_evidence([
                (open_id, None, "evt_beat", "supports"),
                (open_id, None, "vw_bear", "contradicts"),
                (open_id, None, "evt_guide", "supports"),
                (open_id, support, "evt_q3", "supports"),
                (open_id, detract, "vw_analyst", "supports"),  # supports a detracting outcome: against
                (open_id, detract, "evt_beat", "contradicts"),  # contradicts a detracting outcome: for
                (rejected_id, None, "evt_rej_only", "supports"),
                (rejected_id, None, "evt_beat", "contradicts"),  # one record linked to both theses
            ], "confirmed")

    def snapshot() -> list[Any]:
        conn = sqlite3.connect(db_path)
        try:
            return [conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()  # noqa: S608
                    for table in ("claim_theses", "claim_catalysts", "claim_evidence", "jobs")]
        finally:
            conn.close()

    before = snapshot()
    client = TestClient(create_app(Settings(db_path=db_path, embedding_dim=DIM, data_dir=tmp_path), llm=FakeWebLLM()))
    page = client.get("/entity/ent_nvda")
    assert page.status_code == 200
    assert snapshot() == before, "the company page writes nothing and queues no job"

    with OntologyDB(db_path, embedding_dim=DIM, read_only=True) as db:
        ctx = build_entity_context(db, "ent_nvda", data_dir=tmp_path, lang="en")
        empty = build_entity_context(db, "ent_tsmc", data_dir=tmp_path, lang="en")
    assert raw_facet_paths(ctx) == []
    for key in ("house_view", "consensus_evidence", "theses"):
        assert all(dataclasses.is_dataclass(item) for item in ctx[key]), key

    # 1. Each record once, by the sentiment the page shows; nothing reachable only through the rejected thesis.
    assert ctx["house_view"] == [HouseViewCount("positive", 3), HouseViewCount("negative", 1), HouseViewCount(None, 1)]

    # 2. For, against and graded per thesis; support on the detracting outcome counts against.
    counts = {row.thesis_id: (row.evidence_for, row.evidence_against, row.graded, row.predictions)
              for row in ctx["theses"]}
    assert counts == {open_id: (3, 2, 1, 2), rejected_id: (1, 1, 0, 0)}

    # 3. Every SUPPORTS and CONTRADICTS record but the pm_view, with its links to our theses.
    rows = {row.id: row for row in ctx["consensus_evidence"]}
    assert set(rows) == {"evt_beat", "vw_bear"}
    beat, bear = rows["evt_beat"], rows["vw_bear"]
    assert (beat.side, beat.node_type, beat.kind, beat.date, beat.sentiment) == (
        "supports", "event", "earnings", "2026-11-01", "positive")
    assert (bear.side, bear.node_type, bear.kind, bear.date, bear.sentiment) == (
        "contradicts", "view", "analyst_report", "2026-11-05", "negative")
    assert set(beat.links) == {
        ConsensusEvidenceLink(open_id, "Power wins", None, None, "supports"),
        ConsensusEvidenceLink(open_id, "Power wins", detract, "Down", "contradicts"),
        ConsensusEvidenceLink(rejected_id, "Power loses", None, None, "contradicts"),
    }
    assert bear.links == (ConsensusEvidenceLink(open_id, "Power wins", None, None, "contradicts"),)

    text = page.text
    house = text.split('id="sec-house-view"', 1)[1].split("</section>", 1)[0]
    assert 'data-house-sentiment="positive">' in house and "data-house-empty" not in house
    theses = text.split('id="sec-theses"', 1)[1].split("</section>", 1)[0]
    open_row = theses.split(f'href="/thesis/{open_id}"', 1)[1].split("</tr>", 1)[0]
    assert '<td class="mono" data-evidence-for>3</td>' in open_row
    assert '<td class="mono" data-evidence-against>2</td>' in open_row
    assert '<td class="mono" data-predictions-graded>1 of 2</td>' in open_row
    evidence = text.split('id="sec-consensus-evidence"', 1)[1].split("</section>", 1)[0]
    assert 'data-record-id="evt_beat"' in evidence and 'data-record-id="vw_bear"' in evidence
    assert "vw_pm" not in evidence and "PM Take" not in evidence
    assert 'href="#node-evt_beat"' in evidence and f'href="/thesis/{rejected_id}"' in evidence

    # 4. A company with no thesis and no consensus shows the empty states.
    assert empty["house_view"] == [] and empty["consensus_evidence"] == [] and empty["theses"] == []
    tsmc = client.get("/entity/ent_tsmc").text
    assert "data-house-empty" in tsmc.split('id="sec-house-view"', 1)[1].split("</section>", 1)[0]
    assert "data-consensus-evidence-empty" in tsmc.split('id="sec-consensus-evidence"', 1)[1].split("</section>", 1)[0]
    # A person has no House view and no consensus evidence section.
    kenji = client.get("/entity/ent_kenji").text
    assert 'id="sec-house-view"' not in kenji and 'id="sec-consensus-evidence"' not in kenji


def test_evidence_sides_count_each_record_once_per_side_and_flip_on_a_detracting_prediction() -> None:
    from stock_ontology.web.research.views import _evidence_sides

    def link(node_id: str, polarity: str) -> dict[str, str]:
        return {"node_id": node_id, "polarity": polarity}

    thesis = {
        "evidence": [link("a", "supports"), link("b", "contradicts")],
        "catalysts": [
            {"polarity": "support", "evidence": [link("a", "supports"), link("c", "contradicts")]},
            {"polarity": "detract", "evidence": [link("d", "supports"), link("e", "contradicts"), link("b", "supports")]},
        ],
    }
    assert _evidence_sides(thesis) == {"supports": {"a", "e"}, "contradicts": {"b", "c", "d"}}


# --- Home: Needs review, New evidence and Coming up (proposal home-page)
#
# Interface this witness fixes. The demo and test day is the environment variable `ONTOLOGY_TODAY`
# (an ISO day), read by `Settings.from_env`; unset, the day is the real UTC day. On `GET /`, above the
# Companies and Themes tables, three sections in this order, each with `data-home-empty` inside when it
# has nothing:
#   - `id="home-needs-review"`: `data-question-count="<n>"` beside its heading. An event heading carries
#     `data-event-group="<event node id>"`; each question line carries `data-question="<2..7>"` and
#     `data-catalyst-id`, an event-raised one also `data-event-id`, and links `/thesis/<id>`. Date
#     questions (2, 3, 5) come after every event group.
#   - `id="home-new-evidence"`: one row per record, `data-new-evidence="<node id>"`, holding the record's
#     name and date and a `/thesis/<id>` link for each Undecided thesis it bears on. A rumor's row holds
#     `data-rumor-link="<node id>"` with `data-side="supports"` or `"contradicts"` per record that backs or
#     contradicts it.
#   - `id="home-coming-up"`: one row per catalyst date, `data-coming-up="<catalyst id>"` with
#     `data-date-kind="by_date"` or `"settle_by"`, holding the date and a `/thesis/<id>` link.

_HOME_DAY = "2027-03-15"
_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_HOME_MARKS = ("data-event-group", "data-question", "data-new-evidence", "data-rumor-link", "data-coming-up")
_QUESTION_TEXT = {
    2: "The date has passed. Is one of our records the event?",
    3: "The date has passed and we have no record of it. Mark it Did not occur?",
    4: "Does this show our prediction came true?",
    5: "The settle by date has passed. Did our prediction come true?",
    6: "We graded this Came true, and a new event contradicts it. Change the grade?",
    7: "We graded this Did not come true, and a new event supports it. Change the grade?",
}


class _MarkedParser(HTMLParser):
    """Each element carrying one of `_HOME_MARKS`, in document order: its attributes, its text and the
    hrefs inside it."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[dict[str, Any]] = []
        self._open: list[tuple[int, dict[str, Any]]] = []
        self._depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {k: v or "" for k, v in attrs}
        for _, item in self._open:
            if "href" in values:
                item["hrefs"].append(values["href"])
        if tag in _VOID_TAGS:
            return
        self._depth += 1
        if any(mark in values for mark in _HOME_MARKS):
            item = {"attrs": values, "text": "", "hrefs": [values["href"]] if "href" in values else []}
            self.found.append(item)
            self._open.append((self._depth, item))

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID_TAGS:
            return
        while self._open and self._open[-1][0] >= self._depth:
            self._open.pop()
        self._depth -= 1

    def handle_data(self, data: str) -> None:
        for _, item in self._open:
            item["text"] += data


def _home_section(page: str, section_id: str) -> str:
    assert f'id="{section_id}"' in page, f"Home has no {section_id} section"
    return page.split(f'id="{section_id}"', 1)[1].split("</section>", 1)[0]


def _marked(section: str) -> list[dict[str, Any]]:
    parser = _MarkedParser()
    parser.feed(section)
    return parser.found


def _home_client(monkeypatch: Any, tmp_path: Path, db_path: Path, day: str | None) -> TestClient:
    """The app as an operator starts it, with `ONTOLOGY_TODAY` set to `day` or unset."""
    env_file = tmp_path / "empty.env"
    env_file.write_text("", encoding="utf-8")
    monkeypatch.setenv("EMBEDDING_DIM", str(DIM))
    if day is None:
        monkeypatch.delenv("ONTOLOGY_TODAY", raising=False)
    else:
        monkeypatch.setenv("ONTOLOGY_TODAY", day)
    settings = Settings.from_env(db_path=db_path, data_dir=tmp_path, env_file=env_file)
    return TestClient(create_app(settings, llm=FakeWebLLM()))


def _home_sections(client: TestClient) -> tuple[str, dict[str, str]]:
    response = client.get("/")
    assert response.status_code == 200
    page = html.unescape(response.text)
    return page, {key: _home_section(page, f"home-{key}") for key in ("needs-review", "new-evidence", "coming-up")}


def test_home_lists_what_needs_review_new_evidence_and_what_is_coming_up(monkeypatch: Any, tmp_path: Path) -> None:
    import sqlite3
    from datetime import UTC, datetime

    db_path = tmp_path / "home.db"
    made = "2027-01-05T00:00:00+00:00"
    records = [
        # (id, type, name, facets, companies it is about)
        ("evt_watch", "event", "Alpha reports Q4", {"event_type": "earnings", "event_date": "2027-02-10"}, ["ent_alpha"]),
        ("evt_link1", "event", "Alpha wins a hyperscaler", {"event_type": "news", "event_date": "2027-03-05"}, ["ent_alpha"]),
        ("evt_link2", "event", "Alpha guides lower", {"event_type": "earnings", "event_date": "2027-03-10"}, ["ent_alpha"]),
        ("evt_against", "event", "Alpha loses a customer", {"event_type": "news", "event_date": "2027-03-12"}, ["ent_alpha"]),
        ("vw_link", "view", "Broker on the hyperscaler win", {"view_type": "analyst_report", "as_of": "2027-03-08"}, ["ent_alpha"]),
        ("evt_recent", "event", "Alpha and Beta sign a supply deal", {"event_type": "news", "event_date": "2027-03-08"},
         ["ent_alpha", "ent_beta"]),
        ("vw_rumor", "view", "Chat says Alpha cut an order", {"view_type": "rumor", "as_of": "2027-03-11"}, ["ent_alpha"]),
        ("evt_backer", "event", "A supplier confirms the cut", {"event_type": "news", "event_date": "2027-03-12"}, ["ent_alpha"]),
        ("vw_doubter", "view", "Broker doubts the cut", {"view_type": "analyst_report", "as_of": "2027-03-13"}, ["ent_alpha"]),
        ("vw_outcome", "view", "Broker on Alpha margins", {"view_type": "analyst_report", "as_of": "2027-03-12"}, ["ent_alpha"]),
        ("vw_old", "view", "Broker's old Alpha note", {"view_type": "analyst_report", "as_of": "2026-12-20"}, ["ent_alpha"]),
        ("evt_confirmed", "event", "Alpha opens a plant", {"event_type": "news", "event_date": "2027-03-09"}, ["ent_alpha"]),
        ("evt_settled_only", "event", "Alpha settles a suit", {"event_type": "news", "event_date": "2027-03-10"}, ["ent_alpha"]),
    ]
    with OntologyDB(db_path, embedding_dim=DIM, read_only=False) as db:
        db.upsert_node(Node(id="thm_x", node_type="theme", name="Rack Power", summary="s", facets={"stage": "emerging"}),
                       embedding=unit_vec(0))
        for idx, (company, name, ticker) in enumerate((("ent_alpha", "Alpha Chips", "ALC"), ("ent_beta", "Beta Grid", "BTG"))):
            db.upsert_node(Node(id=company, node_type="entity", name=name, summary="s",
                                facets={"entity_type": "company", "ticker": ticker}), embedding=unit_vec(idx + 1))
        for idx, (node_id, node_type, name, facets, about) in enumerate(records, start=3):
            full = {**facets, "status": "occurred"} if node_type == "event" else facets
            db.upsert_node(Node(id=node_id, node_type=node_type, name=name, summary="s", facets=full),
                           embedding=unit_vec(idx))
            for company in about:
                db.upsert_edge(Edge(id=f"about_{node_id}_{company}", from_id=node_id, to_id=company,
                                    relation="RELATES_TO", facets={"basis": "extracted"}))
        db.upsert_edge(Edge(id="back_rumor", from_id="evt_backer", to_id="vw_rumor", relation="SUPPORTS",
                            facets={"basis": "extracted"}))
        db.upsert_edge(Edge(id="doubt_rumor", from_id="vw_doubter", to_id="vw_rumor", relation="CONTRADICTS",
                            facets={"basis": "extracted"}))

    # No thesis yet: each section shows its empty state, and the tables Home shows today stay.
    page, sections = _home_sections(_home_client(monkeypatch, tmp_path, db_path, _HOME_DAY))
    for key, section in sections.items():
        assert "data-home-empty" in section and not _marked(section), key
    browse = page.index('aria-label="Browse by Company"')
    assert page.index('id="home-needs-review"') < page.index('id="home-new-evidence"') < page.index(
        'id="home-coming-up"') < browse
    assert 'href="/entity/ent_alpha"' in page[browse:] and 'aria-label="Browse by Investment Theme"' in page

    with OntologyDB(db_path, embedding_dim=DIM, read_only=False) as db:
        claims = db.claims
        bull, settled = (claims.add_theses("thm_x", ["ent_alpha"], s, "positive", made)[0]
                         for s in ("Alpha takes the hyperscalers", "Alpha keeps its margins"))
        (beta,) = claims.add_theses("thm_x", ["ent_beta"], "Beta grows with Alpha", "positive", made)

        def catalyst(thesis: str, event: str, by: str, settle: str, outcome: str) -> str:
            return claims.add_catalyst(thesis, event=event, by_date=by, polarity="support", outcome=outcome,
                                       settle_by=settle, reason="R", now=made)

        # By and settle by dates around 2027-03-15: past, inside the next 30 days, and beyond them.
        due_some = catalyst(bull, "Alpha reports Q4 results", "2027-03-01", "2027-03-20", "Q4 revenue beats")
        due_none = catalyst(bull, "Alpha announces a buyback", "2027-01-20", "2027-06-30", "Buyback lifts EPS")
        two_links = catalyst(bull, "Alpha's Q4 call", "2027-03-01", "2027-06-30", "Hyperscaler orders grow")
        settle_passed = catalyst(bull, "Alpha's Q4 margins", "2027-02-28", "2027-03-10", "Gross margin expands")
        graded_against = catalyst(bull, "Alpha's Q4 mix", "2027-03-01", "2027-03-30", "Data center mix rises")
        graded_not = catalyst(bull, "Alpha's Q4 pricing", "2027-03-01", "2027-08-01", "Prices fall")
        waiting_soon = catalyst(bull, "Alpha's investor day", "2027-03-25", "2027-06-30", "New roadmap lands")
        settle_soon = catalyst(bull, "Alpha's Q4 opex", "2027-03-01", "2027-04-01", "Opex stays flat")
        far = catalyst(bull, "Alpha's Q1 report", "2027-05-30", "2027-07-30", "Q1 beats")
        s_due = catalyst(settled, "Settled: Q4 results", "2027-03-01", "2027-03-20", "Settled: revenue beats")
        s_occurred = catalyst(settled, "Settled: Q4 call", "2027-03-01", "2027-03-25", "Settled: orders grow")
        s_soon = catalyst(settled, "Settled: investor day", "2027-03-25", "2027-06-30", "Settled: roadmap lands")
        with db.transaction():
            for occurred in (two_links, settle_passed, graded_against, graded_not, settle_soon, s_occurred):
                claims.set_occurred(occurred, "occurred", "evt_watch", made)
            claims.set_followed(graded_against, "followed", made)
            claims.set_followed(graded_not, "did_not_follow", made)
            claims.set_thesis_status(settled, "accept", "The case is made.", made)
            claims.add_evidence([
                (bull, two_links, "evt_link1", "supports"),
                (bull, two_links, "evt_link2", "contradicts"),
                (bull, two_links, "vw_link", "supports"),  # a view raises no question
                (bull, graded_not, "evt_link1", "supports"),  # against Did not come true
                (bull, graded_against, "evt_against", "contradicts"),  # against Came true
                (bull, settle_soon, "vw_outcome", "supports"),  # an outcome with no question
                (bull, None, "evt_recent", "supports"),
                (bull, None, "vw_rumor", "contradicts"),
                (bull, None, "vw_old", "supports"),  # older than 30 days
                (beta, None, "evt_recent", "supports"),
                (settled, None, "evt_recent", "contradicts"),
                (settled, None, "evt_settled_only", "supports"),
                (settled, s_occurred, "evt_link1", "supports"),
            ], "suggested")
            claims.add_evidence([(bull, None, "evt_confirmed", "supports")], "confirmed")

    def snapshot() -> list[Any]:
        conn = sqlite3.connect(db_path)
        try:
            return [conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()  # noqa: S608
                    for table in ("claim_theses", "claim_catalysts", "claim_evidence", "jobs")]
        finally:
            conn.close()

    before = snapshot()
    page, sections = _home_sections(_home_client(monkeypatch, tmp_path, db_path, _HOME_DAY))
    assert snapshot() == before, "Home writes nothing and queues no job"
    main = page.split('<main class="portal-pane">', 1)[1].split("</main>", 1)[0]
    assert "data-claim-kind" not in main, "Home offers no answer; the PM answers on the thesis page"
    assert settled not in "".join(sections.values()), "a settled thesis raises and lists nothing"
    for catalyst_id in (s_due, s_occurred, s_soon, far):
        assert catalyst_id not in "".join(sections.values()), catalyst_id

    # 1. Needs review: each linked event is its own question, grouped by event; date questions last.
    review = sections["needs-review"]
    assert "data-home-empty" not in review
    assert re.search(r'data-question-count="7"', review), "a count of the waiting questions"
    assert 'data-question="1"' not in review and "Is this the event we watch for?" not in review
    group, asked = None, []
    for item in _marked(review):
        attrs = item["attrs"]
        if "data-event-group" in attrs:
            group = attrs["data-event-group"]
            continue
        if "data-question" not in attrs:
            continue
        number, catalyst_id = int(attrs["data-question"]), attrs["data-catalyst-id"]
        event = attrs.get("data-event-id")
        asked.append((number, catalyst_id, event, group if event else None))
        assert _QUESTION_TEXT[number] in item["text"], (number, item["text"])
        assert f"/thesis/{bull}" in item["hrefs"], (number, item["hrefs"])
        assert "Alpha takes the hyperscalers" in item["text"], (number, item["text"])
    event_raised = [q for q in asked if q[2]]
    assert sorted(event_raised) == sorted([
        (4, two_links, "evt_link1", "evt_link1"), (4, two_links, "evt_link2", "evt_link2"),
        (7, graded_not, "evt_link1", "evt_link1"), (6, graded_against, "evt_against", "evt_against"),
    ]), "event-raised questions, each under its own event's heading"
    assert sorted(q[:2] for q in asked[len(event_raised):]) == sorted([
        (2, due_some), (3, due_none), (5, settle_passed)]), "date questions come after every event group"
    assert all(q[2] is None for q in asked[len(event_raised):])

    # 2. New evidence: one row per record, every Undecided thesis or outcome it bears on; a rumor's backers.
    rows: dict[str, dict[str, Any]] = {}
    for item in _marked(sections["new-evidence"]):
        if "data-new-evidence" in item["attrs"]:
            node_id = item["attrs"]["data-new-evidence"]
            assert node_id not in rows, f"one row per record: {node_id}"
            rows[node_id] = item
    assert set(rows) == {"evt_recent", "vw_rumor", "vw_outcome"}, (
        "no record older than 30 days, no confirmed link, nothing only on a settled thesis, and no link on an "
        "outcome with a question")
    assert {h for h in rows["evt_recent"]["hrefs"] if h.startswith("/thesis/")} == {f"/thesis/{bull}", f"/thesis/{beta}"}
    assert {h for h in rows["vw_outcome"]["hrefs"] if h.startswith("/thesis/")} == {f"/thesis/{bull}"}
    for node_id, name, day in (("evt_recent", "Alpha and Beta sign a supply deal", "2027-03-08"),
                               ("vw_rumor", "Chat says Alpha cut an order", "2027-03-11")):
        assert name in rows[node_id]["text"] and day in rows[node_id]["text"], node_id
    backers = {(m["attrs"]["data-rumor-link"], m["attrs"].get("data-side")) for m in _marked(sections["new-evidence"])
               if "data-rumor-link" in m["attrs"]}
    assert backers == {("evt_backer", "supports"), ("vw_doubter", "contradicts")}

    # 3. Coming up: the next 30 days of a Waiting event's by date and an occurred, Waiting prediction's settle by.
    coming = {(m["attrs"]["data-coming-up"], m["attrs"].get("data-date-kind")): m for m in _marked(sections["coming-up"])
              if "data-coming-up" in m["attrs"]}
    assert set(coming) == {(waiting_soon, "by_date"), (settle_soon, "settle_by")}
    assert "2027-03-25" in coming[(waiting_soon, "by_date")]["text"]
    assert "2027-04-01" in coming[(settle_soon, "settle_by")]["text"]
    assert all(f"/thesis/{bull}" in m["hrefs"] for m in coming.values())

    # 4. Unset, the same database is read on the real day.
    real_day = datetime.now(UTC).date().isoformat()
    _, unset = _home_sections(_home_client(monkeypatch, tmp_path, db_path, None))
    _, on_real_day = _home_sections(_home_client(monkeypatch, tmp_path, db_path, real_day))
    assert unset == on_real_day
    assert unset != sections or real_day == _HOME_DAY


def test_each_catalyst_state_raises_its_one_home_question_from_the_thesis_page_fields() -> None:
    from types import SimpleNamespace

    from stock_ontology.web.research.views import CatalystRow, EvidenceRow, RecordOption, _home_questions

    nodes = {"evt_a": SimpleNamespace(node_type="event"), "evt_b": SimpleNamespace(node_type="event"),
             "vw_a": SimpleNamespace(node_type="view")}

    def link(node_id: str, polarity: str = "supports", basis: str = "suggested") -> EvidenceRow:
        return EvidenceRow(node_id=node_id, name=node_id, date="2027-03-01", polarity=polarity, basis=basis)

    def row(occurred: str = "open", followed: str = "open", *evidence: EvidenceRow, **flags: Any) -> CatalystRow:
        fields = {"past_due": False, "past_settle_by": False, "by_hand": False, **flags}
        return CatalystRow(id="cat", event="E", by_date="2027-03-01", polarity="support", outcome="O",
                           settle_by="2027-03-20", reason="R", occurred=occurred, followed=followed, event_id=None,
                           event_name=None, event_date=None, evidence=tuple(evidence), **fields)

    match = (RecordOption(id="evt_a", name="A", date="2027-02-10"),)
    cases = {
        "waiting, date ahead": (row(), ()),
        "past due, an eligible event": (row(past_due=True, did_not_occur=True, matches=match), ((2, None),)),
        "past due, no eligible event": (row(past_due=True, did_not_occur=True), ((3, None),)),
        "occurred, two new events and a view": (
            row("occurred", "open", link("evt_a"), link("evt_b", "contradicts"), link("vw_a")),
            ((4, "evt_a"), (4, "evt_b"))),
        "occurred, a considered event only": (row("occurred", "open", link("evt_a", basis="confirmed")), ()),
        "occurred, past settle by, only a view": (row("occurred", "open", link("vw_a"), past_settle_by=True),
                                                  ((5, None),)),
        "came true, a new event against": (
            row("occurred", "followed", link("evt_a", "contradicts"), link("evt_b"), grade_again=True),
            ((6, "evt_a"),)),
        "did not come true, a new event for": (
            row("occurred", "did_not_follow", link("evt_b", "supports"), grade_again=True), ((7, "evt_b"),)),
        "graded, nothing against": (row("occurred", "followed", link("evt_a")), ()),
        "did not occur": (row("did_not_occur", "open"), ()),
    }
    for name, (catalyst, expected) in cases.items():
        assert _home_questions(catalyst, nodes) == expected, name


def test_home_context_holds_only_prepared_rows_and_keeps_the_page_on_an_empty_database(tmp_path: Path) -> None:
    from stock_ontology.web.research.views import (
        ComingUpRow,
        HomeEventGroup,
        HomeQuestion,
        NewEvidenceRow,
        build_home_context,
    )

    db_path = tmp_path / "home_ctx.db"
    made = "2027-01-05T00:00:00+00:00"
    with OntologyDB(db_path, embedding_dim=DIM, read_only=False) as db:
        db.upsert_node(Node(id="thm_x", node_type="theme", name="Rack Power", summary="s", facets={"stage": "emerging"}),
                       embedding=unit_vec(0))
        db.upsert_node(Node(id="ent_alpha", node_type="entity", name="Alpha Chips", summary="s",
                            facets={"entity_type": "company", "ticker": "ALC"}), embedding=unit_vec(1))
        for idx, (node_id, day) in enumerate((("evt_watch", "2027-02-10"), ("evt_new", "2027-03-05")), start=2):
            db.upsert_node(Node(id=node_id, node_type="event", name=node_id, summary="s",
                                facets={"event_type": "news", "event_date": day, "status": "occurred"}),
                           embedding=unit_vec(idx))
            db.upsert_edge(Edge(id=f"about_{node_id}", from_id=node_id, to_id="ent_alpha", relation="RELATES_TO",
                                facets={"basis": "extracted"}))
        claims = db.claims
        (bull,) = claims.add_theses("thm_x", ["ent_alpha"], "Alpha wins", "positive", made)
        due = claims.add_catalyst(bull, event="Q4", by_date="2027-03-01", polarity="support", outcome="Beats",
                                  settle_by="2027-03-20", reason="R", now=made)
        linked = claims.add_catalyst(bull, event="Call", by_date="2027-03-01", polarity="support", outcome="Grows",
                                     settle_by="2027-04-01", reason="R", now=made)
        with db.transaction():
            claims.set_occurred(linked, "occurred", "evt_watch", made)
            claims.add_evidence([(bull, linked, "evt_new", "supports"), (bull, None, "evt_new", "supports")],
                                "suggested")

    with OntologyDB(db_path, embedding_dim=DIM, read_only=True) as db:
        ctx = build_home_context(db, lang="en", today="2027-03-15")
    home = {key: ctx[key] for key in ("question_count", "question_groups", "date_questions", "new_evidence", "coming_up")}
    assert raw_facet_paths(home) == []
    assert ctx["question_count"] == 2
    assert [type(g) for g in ctx["question_groups"]] == [HomeEventGroup]
    assert all(type(q) is HomeQuestion for g in ctx["question_groups"] for q in g.questions)
    assert [(q.number, q.catalyst_id) for q in ctx["date_questions"]] == [(2, due)]
    assert [(type(r), r.node_id) for r in ctx["new_evidence"]] == [(NewEvidenceRow, "evt_new")]
    assert [(type(r), r.date_kind) for r in ctx["coming_up"]] == [(ComingUpRow, "settle_by")]
    for value in (*ctx["question_groups"], *ctx["date_questions"], *ctx["new_evidence"], *ctx["coming_up"]):
        assert dataclasses.is_dataclass(value) and type(value).__dataclass_params__.frozen  # type: ignore[attr-defined]


def test_home_windows_hold_today_and_thirty_days_either_way_and_not_thirty_one(monkeypatch: Any, tmp_path: Path) -> None:
    """Coming up holds today through today plus 30; New evidence holds today minus 30 through today."""
    from datetime import date, timedelta

    def day(offset: int) -> str:
        return (date.fromisoformat(_HOME_DAY) + timedelta(days=offset)).isoformat()

    db_path = tmp_path / "home_window.db"
    made = "2027-01-05T00:00:00+00:00"
    records = {"evt_watch": day(-40), "evt_today": day(0), "evt_back_30": day(-30), "evt_back_31": day(-31)}
    with OntologyDB(db_path, embedding_dim=DIM, read_only=False) as db:
        db.upsert_node(Node(id="thm_x", node_type="theme", name="Rack Power", summary="s", facets={"stage": "emerging"}),
                       embedding=unit_vec(0))
        db.upsert_node(Node(id="ent_alpha", node_type="entity", name="Alpha Chips", summary="s",
                            facets={"entity_type": "company", "ticker": "ALC"}), embedding=unit_vec(1))
        for idx, (node_id, when) in enumerate(records.items(), start=2):
            db.upsert_node(Node(id=node_id, node_type="event", name=node_id, summary="s",
                                facets={"event_type": "news", "event_date": when, "status": "occurred"}),
                           embedding=unit_vec(idx))
            db.upsert_edge(Edge(id=f"about_{node_id}", from_id=node_id, to_id="ent_alpha", relation="RELATES_TO",
                                facets={"basis": "extracted"}))
        claims = db.claims
        (bull,) = claims.add_theses("thm_x", ["ent_alpha"], "Alpha wins", "positive", made)

        def catalyst(name: str, by: str, settle: str) -> str:
            return claims.add_catalyst(bull, event=f"{name} event", by_date=by, polarity="support",
                                       outcome=f"{name} outcome", settle_by=settle, reason="R", now=made)

        by = {offset: catalyst(f"by {offset}", day(offset), day(90)) for offset in (0, 30, 31)}
        settle = {offset: catalyst(f"settle {offset}", day(-41), day(offset)) for offset in (0, 30, 31)}
        with db.transaction():
            for catalyst_id in settle.values():
                claims.set_occurred(catalyst_id, "occurred", "evt_watch", made)
            claims.add_evidence([(bull, None, node_id, "supports")
                                 for node_id in ("evt_today", "evt_back_30", "evt_back_31")], "suggested")

    _, sections = _home_sections(_home_client(monkeypatch, tmp_path, db_path, _HOME_DAY))
    coming = {(m["attrs"]["data-coming-up"], m["attrs"].get("data-date-kind")) for m in _marked(sections["coming-up"])
              if "data-coming-up" in m["attrs"]}
    assert coming == {(by[0], "by_date"), (by[30], "by_date"), (settle[0], "settle_by"), (settle[30], "settle_by")}, (
        "Coming up holds today and today plus 30, and not today plus 31")
    evidence = {m["attrs"]["data-new-evidence"] for m in _marked(sections["new-evidence"])
                if "data-new-evidence" in m["attrs"]}
    assert evidence == {"evt_today", "evt_back_30"}, "New evidence holds today and today minus 30, not minus 31"
