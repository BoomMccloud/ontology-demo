"""The claim graph: per-company theses under ontology themes, and their catalysts, on every page.

Ledgers: docs/proposals/theme-catalysts-phase-1.md, docs/proposals/catalyst-demo.md,
docs/proposals/claim-contract.md. Claim writes are spooled jobs submitted through
`ProcessingService.submit_claim` and applied by the worker. Pages read them from a read-only database.
`tests/test_claim_contract.py` fixes the claim kinds, the rules the jobs enforce and the thesis page.
These tests add:
  - `claim.thesis.add` writes one Open thesis per company, all in one transaction, and its result's
    `thesis_ids` follow `company_ids`. A company may hold several theses under one theme.
  - `build_thesis_context(db, thesis_id, lang=...)` in `stock_ontology.web.research.views` raises
    `KeyError` for a missing thesis.
  - `build_theme_context(...)["theses"]` rows (`.id`, `.statement`, `.company_id`, `.status`, `.reason`,
    `.new_evidence`, `.catalysts`); each `exposed_companies` row has `.suggested`, True when no thesis on
    the theme names that company.
  - `build_entity_context(...)["theses"]` rows (`.thesis_id`, `.statement`, `.theme_id`, `.status`,
    `.new_evidence`, `.catalysts`).
  - Catalyst rows are the thesis page's everywhere.
  - Theme and company pages link to a thesis with `href="/thesis/{thesis_id}"`.
"""

from __future__ import annotations

import html
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from web_support import DIM, FakeWebLLM, seed_web_db, unit_vec

from stock_ontology.config import Settings
from stock_ontology.db import OntologyDB
from stock_ontology.db.schema import LegacyClaimRowsError
from stock_ontology.models import Edge, Node
from stock_ontology.services.errors import ServiceError
from stock_ontology.services.processing import ProcessingService
from stock_ontology.web import create_app
from stock_ontology.worker import Worker

THEME = "thm_power"
WATCHED = "ent_nvda"  # stated EXPOSED_TO the theme in seed_web_db
HELD = "ent_tsmc"

BULL = "On-device AI drives a hardware upgrade cycle."
BEAR = "On-device AI stays a software feature and lifts no hardware sales."


def _setup(tmp_path: Path) -> tuple[Settings, FakeWebLLM]:
    db_path = tmp_path / "claims.db"
    seed_web_db(db_path)
    settings = Settings(
        db_path=db_path, embedding_dim=DIM, data_dir=tmp_path, registry_path=tmp_path / "missing.json"
    )
    return settings, FakeWebLLM()


def _apply(settings: Settings, llm: FakeWebLLM, kind: str, params: dict[str, Any]) -> dict[str, Any]:
    """Submit one claim job, run the worker once, and return its result; the job must succeed."""
    ref = ProcessingService(settings).submit_claim(kind, params)
    Worker(settings, llm_factory=lambda _settings: llm).run_once(scan=False)
    status = ProcessingService(settings).get_status(ref.job_id)
    assert status["state"] == "succeeded", status
    return status["result"] or {}


def _assert_refused(settings: Settings, llm: FakeWebLLM, kind: str, params: dict[str, Any]) -> None:
    """A refused claim write is rejected at submission or fails its job as invalid."""
    try:
        ref = ProcessingService(settings).submit_claim(kind, params)
    except ServiceError as exc:
        assert exc.code == "invalid", exc
        return
    Worker(settings, llm_factory=lambda _settings: llm).run_once(scan=False)
    status = ProcessingService(settings).get_status(ref.job_id)
    assert status["state"] == "failed" and status["error_code"] == "invalid", (kind, params, status)


def _contexts(settings: Settings, thesis_id: str, company_id: str = WATCHED) -> dict[str, Any]:
    from stock_ontology.web.research.views import (
        build_entity_context,
        build_theme_context,
        build_thesis_context,
    )

    with OntologyDB(settings.db_path, embedding_dim=DIM, read_only=True) as db:
        return {
            "thesis": build_thesis_context(db, thesis_id, lang="en"),
            "theme": build_theme_context(db, THEME, lang="en"),
            "entity": build_entity_context(db, company_id, lang="en"),
        }


def _catalysts(rows: Any) -> list[tuple[Any, ...]]:
    return sorted((*(getattr(c, key) for key in CATALYST_KEYS), c.occurred, c.followed) for c in rows)


def _claim_view(settings: Settings) -> dict[str, Any]:
    """Every thesis on the theme, with its company, status and catalysts, as the theme page shows it."""
    from stock_ontology.web.research.views import build_theme_context

    with OntologyDB(settings.db_path, embedding_dim=DIM, read_only=True) as db:
        theses = build_theme_context(db, THEME, lang="en")["theses"]
    return {t.id: (t.statement, t.company_id, t.status, _catalysts(t.catalysts)) for t in theses}


def _ontology_rows(settings: Settings) -> dict[str, list[tuple[Any, ...]]]:
    with OntologyDB(settings.db_path, embedding_dim=DIM, read_only=True) as db:
        return {
            table: [tuple(r) for r in db.conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()]
            for table in ("nodes", "edges", "pending_edges")
        }


CATALYST_KEYS = ("event", "by_date", "polarity", "outcome", "settle_by", "reason")
SUPPORT = ("Apple ships a model that needs the new chip", "2027-03-31", "support",
           "Owners of older phones upgrade within two quarters", "2027-06-30", "Gated features force upgrades.")
DETRACT = ("A rival runs the same model on last year's phones", "2027-02-28", "detract", "Upgrade intent stays flat",
           "2027-03-31", "Buyers see no hardware reason to switch.")
WAITING = ("open", "open")


def _catalyst_params(thesis_id: str, values: tuple[str, ...]) -> dict[str, str]:
    return {"thesis_id": thesis_id, **dict(zip(CATALYST_KEYS, values, strict=True))}


def _add_thesis(settings: Settings, llm: FakeWebLLM, company: str = WATCHED, statement: str = BULL) -> str:
    return str(_apply(settings, llm, "claim.thesis.add", {
        "theme_id": THEME, "company_ids": [company], "statement": statement, "sentiment": "positive"})["thesis_ids"][0])


def test_analyst_records_per_company_theses_with_catalysts_and_teammates_see_them_everywhere(
    tmp_path: Path,
) -> None:
    settings, llm = _setup(tmp_path)
    ontology_before = _ontology_rows(settings)

    # The same wording applied to two companies makes two theses, one per company.
    nvda_bull, tsmc_bull = _apply(settings, llm, "claim.thesis.add", {
        "theme_id": THEME, "company_ids": [WATCHED, HELD], "statement": BULL, "sentiment": "positive",
    })["thesis_ids"]
    assert nvda_bull != tsmc_bull
    # A company can hold a second thesis under the same theme.
    nvda_bear = _add_thesis(settings, llm, statement=BEAR)
    _apply(settings, llm, "claim.thesis.settle", {
        "thesis_id": tsmc_bull, "status": "accept", "reason": "Already fabs the chip the model needs.",
    })

    support_id = _apply(settings, llm, "claim.catalyst.add", _catalyst_params(nvda_bull, SUPPORT))["catalyst_id"]
    detract_id = _apply(settings, llm, "claim.catalyst.add", _catalyst_params(nvda_bull, DETRACT))["catalyst_id"]
    assert support_id != detract_id
    rows = sorted([(*SUPPORT, *WAITING), (*DETRACT, *WAITING)])

    # The thesis page: one company, its status, and every catalyst, all Waiting.
    ctx = _contexts(settings, nvda_bull)
    header = ctx["thesis"]["thesis"]
    assert (header.id, header.statement, header.theme_id, header.company_id, header.status) == (
        nvda_bull, BULL, THEME, WATCHED, "open",
    )
    assert _catalysts(ctx["thesis"]["catalysts"]) == rows
    assert {c.id for c in ctx["thesis"]["catalysts"]} == {support_id, detract_id}
    other = _contexts(settings, tsmc_bull, company_id=HELD)["thesis"]
    assert (other["thesis"].company_id, other["thesis"].status, other["thesis"].reason) == (
        HELD, "accept", "Already fabs the chip the model needs.",
    )
    assert other["catalysts"] == [], "a catalyst belongs to one thesis, not to every thesis with that wording"

    # The theme page: every thesis with its own company, status and catalysts.
    assert _claim_view(settings) == {
        nvda_bull: (BULL, WATCHED, "open", rows),
        tsmc_bull: (BULL, HELD, "accept", []),
        nvda_bear: (BEAR, WATCHED, "open", []),
    }
    exposed = {row.company.id: row for row in ctx["theme"]["exposed_companies"]}
    assert exposed[WATCHED].suggested is False, "a company with a thesis on the theme is no longer suggested"

    # The company page: that company's theses only, each with its status and catalysts.
    company = {row.thesis_id: row for row in ctx["entity"]["theses"]}
    assert set(company) == {nvda_bull, nvda_bear}
    assert (company[nvda_bull].statement, company[nvda_bull].theme_id, company[nvda_bull].status) == (
        BULL, THEME, "open",
    )
    assert _catalysts(company[nvda_bull].catalysts) == rows
    assert _catalysts(company[nvda_bear].catalysts) == []

    client = TestClient(create_app(settings, llm=llm, agent_model=llm.model))
    page = client.get(f"/thesis/{nvda_bull}")
    assert page.status_code == 200, page.text
    thesis_page = html.unescape(page.text)
    for text in (BULL, "NVIDIA", *SUPPORT[:2], *SUPPORT[3:], *DETRACT[:2], *DETRACT[3:]):
        assert text in thesis_page, text
    theme_page = html.unescape(client.get(f"/theme/{THEME}").text)
    entity_page = html.unescape(client.get(f"/entity/{WATCHED}").text)
    for thesis_id in (nvda_bull, tsmc_bull, nvda_bear):
        assert f'href="/thesis/{thesis_id}"' in theme_page, thesis_id
    for text in (*SUPPORT[:2], *SUPPORT[3:5], DETRACT[0], DETRACT[3]):
        assert text in theme_page and text in entity_page, text
    assert f'href="/thesis/{nvda_bull}"' in entity_page and f'href="/thesis/{nvda_bear}"' in entity_page
    assert f'href="/thesis/{tsmc_bull}"' not in entity_page
    for url_page in (thesis_page, theme_page, entity_page):
        for word in ("Candidate", "Predictions", "Drivers", "Verdict", "History"):
            assert f">{word}<" not in url_page, word

    # Refusals write nothing.
    shown = _claim_view(settings)
    for kind, params in [
        ("claim.catalyst.add", {k: v for k, v in _catalyst_params(nvda_bull, SUPPORT).items() if k != "thesis_id"}),
        ("claim.catalyst.add", {**_catalyst_params(nvda_bear, SUPPORT), "outcome": ""}),
        ("claim.catalyst.add", {**_catalyst_params(nvda_bear, SUPPORT), "polarity": "neutral"}),
        ("claim.catalyst.add", {**_catalyst_params(nvda_bear, SUPPORT), "by_date": "end of Q2"}),
        ("claim.catalyst.edit", {"catalyst_id": support_id, "by_date": "2027-04-30"}),
        ("claim.prediction.add", _catalyst_params(nvda_bear, SUPPORT)),
        ("claim.thesis.add", {"theme_id": THEME, "company_ids": [], "statement": BULL, "sentiment": "positive"}),
        ("claim.thesis.add", {"theme_id": THEME, "company_ids": [HELD, THEME], "statement": BEAR, "sentiment": "negative"}),
        ("claim.thesis.settle", {"thesis_id": nvda_bear, "status": "reject", "reason": ""}),
        ("claim.thesis.edit", {"thesis_id": nvda_bear, "status": "reject", "reason": "R"}),
        ("claim.membership.add", {"thesis_id": nvda_bull, "company_id": HELD, "status": "in",
                                  "reason": "Ships in volume."}),
    ]:
        _assert_refused(settings, llm, kind, params)
    assert _claim_view(settings) == shown, "a refused claim write leaves every thesis and catalyst as it was"

    # Rewording and settling change the shown values and nothing else.
    _apply(settings, llm, "claim.thesis.reword", {"thesis_id": nvda_bull, "statement": "Reworded."})
    _apply(settings, llm, "claim.thesis.settle", {
        "thesis_id": nvda_bear, "status": "reject", "reason": "The upgrade data already contradicts it.",
    })
    view = _claim_view(settings)
    assert view[nvda_bull] == ("Reworded.", WATCHED, "open", rows)
    assert view[nvda_bear][2] == "reject"
    assert "The upgrade data already contradicts it." in html.unescape(client.get(f"/theme/{THEME}").text)

    # Remove takes a catalyst, then whole theses, off every page.
    _apply(settings, llm, "claim.catalyst.remove", {"catalyst_id": support_id})
    assert [c.id for c in _contexts(settings, nvda_bull)["thesis"]["catalysts"]] == [detract_id]
    _apply(settings, llm, "claim.thesis.remove", {"thesis_id": nvda_bull})
    _apply(settings, llm, "claim.thesis.remove", {"thesis_id": nvda_bear})
    assert set(_claim_view(settings)) == {tsmc_bull}
    ctx = _contexts(settings, tsmc_bull)
    assert ctx["entity"]["theses"] == []
    exposed = {row.company.id: row for row in ctx["theme"]["exposed_companies"]}
    assert exposed[WATCHED].suggested is True, "a stated-exposure company no thesis names is suggested"
    assert client.get(f"/thesis/{nvda_bull}").status_code == 404
    assert f'href="/thesis/{nvda_bull}"' not in html.unescape(client.get(f"/entity/{WATCHED}").text)
    with OntologyDB(settings.db_path, embedding_dim=DIM, read_only=True) as db:
        assert db.conn.execute("SELECT COUNT(*) FROM claim_catalysts").fetchone()[0] == 0, "they went with their thesis"

    assert _ontology_rows(settings) == ontology_before, "claim jobs must not change nodes, edges, or pending_edges"


def test_merging_companies_or_themes_moves_their_theses_and_catalysts_to_the_survivor(tmp_path: Path) -> None:
    settings, llm = _setup(tmp_path)
    with OntologyDB(settings.db_path, embedding_dim=DIM, read_only=False) as db:
        db.upsert_node(
            Node(id="ent_nvda_corp", node_type="entity", name="NVIDIA Corporation", summary="s",
                 facets={"entity_type": "company"}),
            embedding=unit_vec(9),
        )
        db.upsert_node(
            Node(id="thm_power_dup", node_type="theme", name="Data Center Power Limits", summary="s",
                 facets={"stage": "accelerating"}),
            embedding=unit_vec(10),
        )
    loser_thesis = _add_thesis(settings, llm)
    survivor_thesis = _add_thesis(settings, llm, "ent_nvda_corp")
    (dup_theme_thesis,) = _apply(settings, llm, "claim.thesis.add", {
        "theme_id": "thm_power_dup", "company_ids": [HELD], "statement": BEAR, "sentiment": "negative",
    })["thesis_ids"]
    catalyst_id = _apply(settings, llm, "claim.catalyst.add", _catalyst_params(loser_thesis, SUPPORT))["catalyst_id"]

    with OntologyDB(settings.db_path, embedding_dim=DIM, read_only=False) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.conn.execute("DELETE FROM nodes WHERE id = ?", (WATCHED,))
        db.conn.rollback()
        db.merge_node_into(WATCHED, "ent_nvda_corp")
        db.merge_node_into("thm_power_dup", THEME)

    view = _claim_view(settings)
    assert view == {
        loser_thesis: (BULL, "ent_nvda_corp", "open", [(*SUPPORT, *WAITING)]),
        survivor_thesis: (BULL, "ent_nvda_corp", "open", []),
        dup_theme_thesis: (BEAR, HELD, "open", []),
    }, "a merge repoints each thesis and keeps both, with no uniqueness rule on theme and company"
    ctx = _contexts(settings, loser_thesis, company_id="ent_nvda_corp")
    assert [c.id for c in ctx["thesis"]["catalysts"]] == [catalyst_id]
    assert {row.thesis_id for row in ctx["entity"]["theses"]} == {loser_thesis, survivor_thesis}


# --- computed labels (proposal claim-contract)


def test_every_page_shows_the_same_computed_labels_and_a_page_without_note_actions_offers_no_write(tmp_path: Path) -> None:
    """Past due, past settle by, by hand and new evidence are worked out from records on every page."""
    settings, llm = _setup(tmp_path)
    thesis_id, settled_id = _add_thesis(settings, llm), _add_thesis(settings, llm, statement=BEAR)
    with OntologyDB(settings.db_path, embedding_dim=DIM) as db:
        for node_id, name in (("evt_match", "Matched news"), ("evt_new", "Later news")):
            db.upsert_node(Node(id=node_id, node_type="event", name=name, summary="s",
                                facets={"event_type": "news", "status": "occurred", "event_date": "2020-01-01"}),
                           embedding=unit_vec(11))
            db.upsert_edge(Edge(id=f"edge_{node_id}", from_id=node_id, to_id=WATCHED, relation="RELATES_TO",
                                facets={"basis": "extracted"}))

        def catalyst(by: str, settle: str) -> str:
            return db.claims.add_catalyst(thesis_id, event="E", by_date=by, polarity="support", outcome="O",
                                          settle_by=settle, reason="R", now="2019-12-01T00:00:00+00:00")

        due, ahead = catalyst("2020-01-01", "2020-01-02"), catalyst("2999-01-01", "2999-01-02")
        late, hand, graded, missed = (catalyst("2020-01-01", "2020-01-02") for _ in range(4))
        with db.transaction():
            for row in (late, hand, graded):
                db.claims.set_occurred(row, "occurred", "evt_match", "now")
            db.claims.set_occurred(missed, "did_not_occur", None, "now")
            for row in (hand, graded):
                db.claims.set_followed(row, "followed", "now")
            db.claims.record_evidence(thesis_id, graded, "evt_new", "supports")
            db.claims.record_evidence(thesis_id, hand, "evt_new", "contradicts")
            db.claims.set_thesis_status(settled_id, "reject", "R", "now")
            db.claims.add_evidence([(settled_id, None, "evt_new", "contradicts"), (thesis_id, None, "evt_new", "supports")],
                                   "suggested")
    expected = {due: (True, False, False), ahead: (False, False, False), late: (False, True, False),
                hand: (False, False, True), graded: (False, False, False), missed: (False, False, False)}
    ctx, settled = _contexts(settings, thesis_id), _contexts(settings, settled_id)
    theme_rows = {t.id: t for t in ctx["theme"]["theses"]}
    entity_rows = {t.thesis_id: t for t in ctx["entity"]["theses"]}
    for rows in (ctx["thesis"]["catalysts"], theme_rows[thesis_id].catalysts, entity_rows[thesis_id].catalysts):
        assert {c.id: (c.past_due, c.past_settle_by, c.by_hand) for c in rows} == expected
        assert {c.id: (c.event_name, c.event_date) for c in rows}[late] == ("Matched news", "2020-01-01")
    for rows, new in ((theme_rows, "theme"), (entity_rows, "entity")):
        assert (rows[settled_id].new_evidence, rows[thesis_id].new_evidence) == (("contradicts",), ()), new
    assert (settled["thesis"]["thesis"].new_evidence, ctx["thesis"]["thesis"].new_evidence) == (("contradicts",), ())

    client = TestClient(create_app(settings, llm=llm, agent_model=llm.model))
    readonly = client.get(f"/thesis/{thesis_id}").text
    assert "data-claim-kind" not in readonly, "a page without note actions offers no write"
    assert [readonly.count(mark) for mark in ("data-past-due", "data-past-settle-by", "data-by-hand")] == [1, 1, 1]
    for url in (f"/thesis/{thesis_id}", f"/theme/{THEME}", f"/entity/{WATCHED}"):
        page = html.unescape(client.get(url).text)
        for text in ("Past due", "Past settle by", "Graded by hand, no record", "Came true", "Did not occur", "Matched news"):
            assert text in page, (url, text)
    for url in (f"/thesis/{settled_id}", f"/theme/{THEME}", f"/entity/{WATCHED}"):
        page = html.unescape(client.get(url).text)
        assert "New evidence against" in page and "New evidence for" not in page, url


# The Phase 1 claim tables exactly as theme-catalysts-phase-1 created them.
_PHASE_1_CLAIM_DDL = """
CREATE TABLE claim_theses (
    id TEXT PRIMARY KEY,
    theme_id TEXT NOT NULL REFERENCES nodes(id),
    statement TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX idx_claim_theses_theme ON claim_theses(theme_id);
CREATE TABLE claim_memberships (
    id TEXT PRIMARY KEY,
    thesis_id TEXT NOT NULL REFERENCES claim_theses(id) ON DELETE CASCADE,
    company_id TEXT NOT NULL REFERENCES nodes(id),
    status TEXT NOT NULL CHECK(status IN ('in', 'candidate')),
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (thesis_id, company_id)
);
CREATE INDEX idx_claim_memberships_company ON claim_memberships(company_id);
CREATE TABLE claim_catalysts (
    id TEXT PRIMARY KEY,
    membership_id TEXT NOT NULL REFERENCES claim_memberships(id) ON DELETE CASCADE,
    event TEXT NOT NULL,
    by_date TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX idx_claim_catalysts_membership ON claim_catalysts(membership_id);
CREATE TABLE claim_predictions (
    id TEXT PRIMARY KEY,
    catalyst_id TEXT NOT NULL REFERENCES claim_catalysts(id) ON DELETE CASCADE,
    direction TEXT NOT NULL CHECK(direction IN ('entry', 'exit')),
    expected_effect TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX idx_claim_predictions_catalyst ON claim_predictions(catalyst_id);
"""


def _phase_1_database(tmp_path: Path, *, with_rows: bool) -> Settings:
    tmp_path.mkdir()
    settings, _llm = _setup(tmp_path)
    conn = sqlite3.connect(settings.db_path)
    try:
        for (name,) in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'claim_%'"
        ).fetchall():
            conn.execute(f"DROP TABLE {name}")
        conn.executescript(_PHASE_1_CLAIM_DDL)
        if with_rows:
            conn.execute("INSERT INTO claim_theses VALUES ('ths_p1', ?, 'Phase 1 thesis.', 'now', 'now')", (THEME,))
            conn.execute(
                "INSERT INTO claim_memberships VALUES ('mbr_p1', 'ths_p1', ?, 'in', 'Ships.', 'now', 'now')",
                (WATCHED,),
            )
        conn.commit()
    finally:
        conn.close()
    return settings


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {str(r[1]) for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


# The one-event claim tables as catalyst-demo created them, before any link or history.
_ONE_EVENT_CLAIM_DDL = """
CREATE TABLE claim_theses (
    id TEXT PRIMARY KEY,
    theme_id TEXT NOT NULL REFERENCES nodes(id),
    company_id TEXT NOT NULL REFERENCES nodes(id),
    statement TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'candidate',
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE claim_catalysts (
    id TEXT PRIMARY KEY,
    thesis_id TEXT NOT NULL REFERENCES claim_theses(id) ON DELETE CASCADE,
    event TEXT NOT NULL,
    by_date TEXT NOT NULL,
    polarity TEXT NOT NULL,
    outcome TEXT NOT NULL,
    occurred TEXT NOT NULL DEFAULT 'open',
    event_id TEXT REFERENCES nodes(id),
    followed TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _assert_new_claim_shape(settings: Settings) -> None:
    with OntologyDB(settings.db_path, embedding_dim=DIM) as db:
        tables = {str(r[0]) for r in db.conn.execute("SELECT name FROM sqlite_master WHERE name LIKE 'claim_%'")}
        assert tables == {"claim_theses", "claim_catalysts", "claim_evidence"}, "the old tables are gone"
        assert {"company_id", "sentiment", "status", "reason"} <= _columns(db.conn, "claim_theses")
        assert {"thesis_id", "outcome", "polarity", "settle_by"} <= _columns(db.conn, "claim_catalysts")
    thesis_id = _add_thesis(settings, FakeWebLLM())
    assert set(_claim_view(settings)) == {thesis_id}


def test_opening_a_phase_1_database_with_empty_claim_tables_gives_the_new_shape(tmp_path: Path) -> None:
    _assert_new_claim_shape(_phase_1_database(tmp_path / "empty", with_rows=False))


def test_opening_a_database_from_before_thesis_sentiment_gives_the_new_shape_or_refuses(tmp_path: Path) -> None:
    for name, with_row in (("empty", False), ("full", True)):
        settings, llm = _setup(tmp_path / name)
        thesis_id = _add_thesis(settings, llm) if with_row else None
        conn = sqlite3.connect(settings.db_path)
        try:
            conn.execute("ALTER TABLE claim_theses DROP COLUMN sentiment")
            conn.commit()
        finally:
            conn.close()
        if not with_row:
            _assert_new_claim_shape(settings)
            continue
        with pytest.raises(LegacyClaimRowsError, match="claim_theses"):
            OntologyDB(settings.db_path, embedding_dim=DIM)
        conn = sqlite3.connect(settings.db_path)
        try:
            assert conn.execute("SELECT id FROM claim_theses").fetchall() == [(thesis_id,)]
        finally:
            conn.close()


def test_a_thesis_shows_what_the_pm_said_it_means_for_its_company_and_nothing_changes_it(tmp_path: Path) -> None:
    settings, llm = _setup(tmp_path)
    (bear,) = _apply(settings, llm, "claim.thesis.add", {
        "theme_id": THEME, "company_ids": [WATCHED], "statement": BEAR, "sentiment": "negative"})["thesis_ids"]
    _apply(settings, llm, "claim.thesis.settle", {"thesis_id": bear, "status": "accept", "reason": "Units fell."})
    _apply(settings, llm, "claim.thesis.reopen", {"thesis_id": bear, "reason": "New data."})
    _apply(settings, llm, "claim.thesis.reword", {"thesis_id": bear, "statement": f"{BEAR} Still."})
    with OntologyDB(settings.db_path, embedding_dim=DIM, read_only=True) as db:
        assert db.claims.get_thesis(bear)["sentiment"] == "negative"
    client = TestClient(create_app(settings, llm=llm, agent_model=llm.model, note_actions=True))
    for url in (f"/thesis/{bear}", f"/theme/{THEME}", f"/entity/{WATCHED}"):
        page = client.get(url).text
        assert 'data-thesis-sentiment="negative"' in page, url
        assert "Undecided" in page, url
    form = client.get(f"/theme/{THEME}").text.split('data-claim-kind="claim.thesis.add"')[1].split("</form>")[0]
    assert '<select name="sentiment" required>' in form
    assert [v for v in ("positive", "negative", "neutral") if f'value="{v}"' in form] == ["positive", "negative"]
    assert '<option value="" ' in form, "the PM chooses; nothing is chosen for them"


def test_opening_a_one_event_database_without_links_gives_the_new_shape_or_refuses(tmp_path: Path) -> None:
    for name, with_row in (("empty", False), ("full", True)):
        settings = _phase_1_database(tmp_path / name, with_rows=False)
        conn = sqlite3.connect(settings.db_path)
        try:
            for table in ("claim_predictions", "claim_catalysts", "claim_memberships", "claim_theses"):
                conn.execute(f"DROP TABLE {table}")
            conn.executescript(_ONE_EVENT_CLAIM_DDL)
            if with_row:
                conn.execute("INSERT INTO claim_theses VALUES ('ths_1', ?, ?, 'T', 'candidate', '', 'now', 'now')",
                             (THEME, WATCHED))
            conn.commit()
        finally:
            conn.close()
        if not with_row:
            _assert_new_claim_shape(settings)
            continue
        with pytest.raises(LegacyClaimRowsError, match="claim_theses"):
            OntologyDB(settings.db_path, embedding_dim=DIM)
        conn = sqlite3.connect(settings.db_path)
        try:
            assert conn.execute("SELECT id FROM claim_theses").fetchall() == [("ths_1",)]
            assert "settle_by" not in _columns(conn, "claim_catalysts"), "a refused open drops no table"
            assert _columns(conn, "claim_evidence") == set(), "and creates none"
        finally:
            conn.close()


def test_opening_a_phase_1_database_whose_claim_tables_hold_rows_refuses_and_keeps_them(tmp_path: Path) -> None:
    full = _phase_1_database(tmp_path / "full", with_rows=True)
    with pytest.raises(Exception, match=r"(?i)claim"):
        with OntologyDB(full.db_path, embedding_dim=DIM):
            pass
    conn = sqlite3.connect(full.db_path)
    try:
        kept = (
            conn.execute("SELECT id, statement FROM claim_theses").fetchall(),
            conn.execute("SELECT id, company_id, status FROM claim_memberships").fetchall(),
        )
    finally:
        conn.close()
    assert kept == ([("ths_p1", "Phase 1 thesis.")], [("mbr_p1", WATCHED, "in")]), "a refused open drops no row"
