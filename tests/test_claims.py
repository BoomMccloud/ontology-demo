"""The claim graph: per-company theses under ontology themes, each tested by predictions with drivers.

Ledgers: docs/proposals/theme-catalysts-phase-1.md, docs/proposals/catalyst-demo.md,
docs/proposals/catalyst-resolution.md. Claim writes are spooled jobs submitted through
`ProcessingService.submit_claim` and applied by the worker. Pages read them from a read-only database.

Interface these witnesses fix:
  - `ProcessingService.submit_claim(kind, params) -> JobRef`, kinds:
      `claim.thesis.add`      {theme_id, company_ids: [one or more company ids], statement,
                               status: "candidate" (default) | "in", reason}
                               One thesis per company, all in one transaction.
                                                                  result {"thesis_ids": [...]} in
                                                                  `company_ids` order
      `claim.thesis.edit`     {thesis_id, any of statement, status ("candidate" | "in" | "out"), reason}
                               `in` and `out` need a reason.
      `claim.thesis.remove`   {thesis_id}; its predictions and their drivers go with it.
      `claim.prediction.*` and `claim.driver.*` as tests/test_catalyst_resolution.py fixes them.
    Verdicts start `open`; no add or edit sets one to anything else. `claim.membership.*` and
    `claim.catalyst.*` kinds no longer exist. A refused write raises `ServiceError("invalid", ...)` at
    submission or fails its job with `error_code == "invalid"`.
  - `build_thesis_context(db, thesis_id, lang=...)` in `stock_ontology.web.research.views`, raising
    `KeyError` for a missing thesis: `ctx["thesis"]` (`.id`, `.statement`, `.theme_id`, `.company_id`,
    `.status`, `.reason`) and `ctx["predictions"]` rows.
  - Prediction rows everywhere: `.id`, `.outcome`, `.by_date` ISO string, `.polarity`, `.reason`,
    `.verdict`, `.awaiting_decision` and `.drivers`, whose rows have `.id`, `.event`, `.by_date`,
    `.effect`, `.reason` and `.verdict`.
  - `build_theme_context(...)["theses"]` rows (`.id`, `.statement`, `.company_id`, `.status`,
    `.predictions`); each `exposed_companies` row has `.suggested`, True when no thesis on the theme
    names that company.
  - `build_entity_context(...)["theses"]` rows (`.thesis_id`, `.statement`, `.theme_id`, `.status`,
    `.predictions`).
  - `GET /thesis/{thesis_id}` renders the thesis page; theme and company pages link to it with
    `href="/thesis/{thesis_id}"`.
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
from stock_ontology.models import Node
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


def _predictions(rows: Any) -> list[tuple[Any, ...]]:
    return sorted(
        (p.outcome, p.by_date, p.polarity, p.reason, p.verdict, tuple(sorted(
            (d.event, d.by_date, d.effect, d.reason, d.verdict) for d in p.drivers
        ))) for p in rows
    )


def _claim_view(settings: Settings) -> dict[str, Any]:
    """Every thesis on the theme, with its company, status, reason and predictions, as the theme page shows it."""
    from stock_ontology.web.research.views import build_theme_context

    with OntologyDB(settings.db_path, embedding_dim=DIM, read_only=True) as db:
        theses = build_theme_context(db, THEME, lang="en")["theses"]
    return {t.id: (t.statement, t.company_id, t.status, _predictions(t.predictions)) for t in theses}


def _ontology_rows(settings: Settings) -> dict[str, list[tuple[Any, ...]]]:
    with OntologyDB(settings.db_path, embedding_dim=DIM, read_only=True) as db:
        return {
            table: [tuple(r) for r in db.conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()]
            for table in ("nodes", "edges", "pending_edges")
        }


SUPPORT = ("Owners of older phones upgrade within two quarters", "2027-06-30", "support", "Upgrades are the thesis.")
DETRACT = ("Upgrade intent stays flat", "2027-03-31", "detract", "Buyers see no hardware reason to switch.")
MORE = ("Apple ships a model that needs the new chip", "2027-01-31", "more_likely", "Gated features force upgrades.")
LESS = ("A rival runs the same model on last year's phones", "2027-02-28", "less_likely", "The old phones suffice.")


def _prediction_params(thesis_id: str, values: tuple[str, ...]) -> dict[str, str]:
    outcome, by_date, polarity, reason = values
    return {"thesis_id": thesis_id, "outcome": outcome, "by_date": by_date, "polarity": polarity, "reason": reason}


def _driver_params(prediction_id: str, values: tuple[str, ...]) -> dict[str, str]:
    event, by_date, effect, reason = values
    return {"prediction_id": prediction_id, "event": event, "by_date": by_date, "effect": effect, "reason": reason}


def test_analyst_records_per_company_theses_with_predictions_and_teammates_see_them_everywhere(
    tmp_path: Path,
) -> None:
    settings, llm = _setup(tmp_path)
    ontology_before = _ontology_rows(settings)

    # The same wording applied to two companies makes two theses, one per company.
    nvda_bull, tsmc_bull = _apply(settings, llm, "claim.thesis.add", {
        "theme_id": THEME, "company_ids": [WATCHED, HELD], "statement": BULL,
    })["thesis_ids"]
    assert nvda_bull != tsmc_bull
    # A company can hold a second thesis under the same theme.
    (nvda_bear,) = _apply(settings, llm, "claim.thesis.add", {
        "theme_id": THEME, "company_ids": [WATCHED], "statement": BEAR,
    })["thesis_ids"]
    _apply(settings, llm, "claim.thesis.edit", {
        "thesis_id": tsmc_bull, "status": "in", "reason": "Already fabs the chip the model needs.",
    })

    support_id = _apply(settings, llm, "claim.prediction.add", _prediction_params(nvda_bull, SUPPORT))["prediction_id"]
    detract_id = _apply(settings, llm, "claim.prediction.add", _prediction_params(nvda_bull, DETRACT))["prediction_id"]
    assert support_id != detract_id
    more_id = _apply(settings, llm, "claim.driver.add", _driver_params(support_id, MORE))["driver_id"]
    less_id = _apply(settings, llm, "claim.driver.add", _driver_params(support_id, LESS))["driver_id"]
    assert more_id != less_id

    support_row = (*SUPPORT, "open", ((*LESS, "open"), (*MORE, "open")))
    detract_row = (*DETRACT, "open", ())  # a prediction can have no drivers

    # The thesis page: one company, its status, and every prediction and driver, all open.
    ctx = _contexts(settings, nvda_bull)
    header = ctx["thesis"]["thesis"]
    assert (header.id, header.statement, header.theme_id, header.company_id, header.status) == (
        nvda_bull, BULL, THEME, WATCHED, "candidate",
    )
    assert _predictions(ctx["thesis"]["predictions"]) == sorted([support_row, detract_row])
    assert {c.id for c in ctx["thesis"]["predictions"]} == {support_id, detract_id}
    other = _contexts(settings, tsmc_bull, company_id=HELD)["thesis"]
    assert (other["thesis"].company_id, other["thesis"].status, other["thesis"].reason) == (
        HELD, "in", "Already fabs the chip the model needs.",
    )
    assert other["predictions"] == [], "a prediction belongs to one thesis, not to every thesis with that wording"

    # The theme page: every thesis with its own company, status and predictions.
    assert _claim_view(settings) == {
        nvda_bull: (BULL, WATCHED, "candidate", sorted([support_row, detract_row])),
        tsmc_bull: (BULL, HELD, "in", []),
        nvda_bear: (BEAR, WATCHED, "candidate", []),
    }
    exposed = {row.company.id: row for row in ctx["theme"]["exposed_companies"]}
    assert exposed[WATCHED].suggested is False, "a company with a thesis on the theme is no longer suggested"

    # The company page: that company's theses only, each with its status and predictions.
    company = {row.thesis_id: row for row in ctx["entity"]["theses"]}
    assert set(company) == {nvda_bull, nvda_bear}
    assert (company[nvda_bull].statement, company[nvda_bull].theme_id, company[nvda_bull].status) == (
        BULL, THEME, "candidate",
    )
    assert _predictions(company[nvda_bull].predictions) == sorted([support_row, detract_row])
    assert _predictions(company[nvda_bear].predictions) == []

    client = TestClient(create_app(settings, llm=llm, agent_model=llm.model))
    page = client.get(f"/thesis/{nvda_bull}")
    assert page.status_code == 200, page.text
    thesis_page = html.unescape(page.text)
    for text in (BULL, "NVIDIA", SUPPORT[0], SUPPORT[3], DETRACT[0], DETRACT[3], MORE[0], MORE[3], LESS[0]):
        assert text in thesis_page, text
    theme_page = html.unescape(client.get(f"/theme/{THEME}").text)
    entity_page = html.unescape(client.get(f"/entity/{WATCHED}").text)
    for thesis_id in (nvda_bull, tsmc_bull, nvda_bear):
        assert f'href="/thesis/{thesis_id}"' in theme_page, thesis_id
    for text in (SUPPORT[0], SUPPORT[1], DETRACT[0], MORE[0], LESS[0]):
        assert text in theme_page and text in entity_page, text
    assert f'href="/thesis/{nvda_bull}"' in entity_page and f'href="/thesis/{nvda_bear}"' in entity_page
    assert f'href="/thesis/{tsmc_bull}"' not in entity_page

    # Refusals write nothing.
    shown = _claim_view(settings)
    no_thesis = _prediction_params(nvda_bull, SUPPORT)
    del no_thesis["thesis_id"]
    for kind, params in [
        ("claim.prediction.add", no_thesis),
        ("claim.prediction.add", _prediction_params("ths_missing", SUPPORT)),
        ("claim.prediction.add", {**_prediction_params(nvda_bear, SUPPORT), "outcome": ""}),
        ("claim.prediction.add", {**_prediction_params(nvda_bear, SUPPORT), "polarity": "neutral"}),
        ("claim.prediction.add", {**_prediction_params(nvda_bear, SUPPORT), "by_date": "end of Q2"}),
        ("claim.prediction.add", {**_prediction_params(nvda_bear, SUPPORT), "verdict": "happened"}),
        ("claim.prediction.edit", {"prediction_id": support_id, "verdict": "did_not_happen"}),
        ("claim.driver.add", _driver_params("prd_missing", MORE)),
        ("claim.driver.add", {**_driver_params(detract_id, MORE), "effect": "support"}),
        ("claim.driver.add", {**_driver_params(detract_id, MORE), "verdict": "occurred"}),
        ("claim.driver.edit", {"driver_id": more_id, "verdict": "did_not_occur"}),
        ("claim.catalyst.add", _prediction_params(nvda_bear, SUPPORT)),
        ("claim.thesis.add", {"theme_id": THEME, "company_ids": [], "statement": BULL}),
        ("claim.thesis.add", {"theme_id": THEME, "company_ids": [HELD, THEME], "statement": BEAR}),
        ("claim.thesis.edit", {"thesis_id": nvda_bear, "status": "out", "reason": ""}),
        ("claim.membership.add", {"thesis_id": nvda_bull, "company_id": HELD, "status": "in",
                                  "reason": "Ships in volume."}),
    ]:
        _assert_refused(settings, llm, kind, params)
    assert _claim_view(settings) == shown, "a refused claim write leaves every thesis, prediction and driver as it was"

    # Edits change the shown values; verdicts stay open.
    _apply(settings, llm, "claim.prediction.edit", {
        "prediction_id": detract_id, "by_date": "2027-09-30", "outcome": "Upgrade intent falls.",
    })
    _apply(settings, llm, "claim.driver.edit", {"driver_id": less_id, "by_date": "2027-04-30"})
    _apply(settings, llm, "claim.thesis.edit", {
        "thesis_id": nvda_bear, "status": "out", "reason": "The upgrade data already contradicts it.",
    })
    view = _claim_view(settings)
    edited_less = (LESS[0], "2027-04-30", *LESS[2:], "open")
    assert view[nvda_bull][3] == sorted([
        (*SUPPORT, "open", (edited_less, (*MORE, "open"))),
        ("Upgrade intent falls.", "2027-09-30", "detract", DETRACT[3], "open", ()),
    ])
    assert view[nvda_bear][2] == "out"

    # Remove takes a driver, a prediction with its drivers, then whole theses, off every page.
    _apply(settings, llm, "claim.driver.remove", {"driver_id": more_id})
    shown_drivers = {d.id for p in _contexts(settings, nvda_bull)["thesis"]["predictions"] for d in p.drivers}
    assert shown_drivers == {less_id}
    _apply(settings, llm, "claim.prediction.remove", {"prediction_id": support_id})
    assert [p.id for p in _contexts(settings, nvda_bull)["thesis"]["predictions"]] == [detract_id]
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
        left = [db.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("claim_predictions", "claim_drivers")]
    assert left == [0, 0], "a removed thesis takes its predictions and drivers with it"

    assert _ontology_rows(settings) == ontology_before, "claim jobs must not change nodes, edges, or pending_edges"


def test_merging_companies_or_themes_moves_their_theses_and_predictions_to_the_survivor(tmp_path: Path) -> None:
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
    (loser_thesis,) = _apply(settings, llm, "claim.thesis.add", {
        "theme_id": THEME, "company_ids": [WATCHED], "statement": BULL,
    })["thesis_ids"]
    (survivor_thesis,) = _apply(settings, llm, "claim.thesis.add", {
        "theme_id": THEME, "company_ids": ["ent_nvda_corp"], "statement": BULL,
    })["thesis_ids"]
    (dup_theme_thesis,) = _apply(settings, llm, "claim.thesis.add", {
        "theme_id": "thm_power_dup", "company_ids": [HELD], "statement": BEAR,
    })["thesis_ids"]
    prediction_id = _apply(
        settings, llm, "claim.prediction.add", _prediction_params(loser_thesis, SUPPORT))["prediction_id"]
    _apply(settings, llm, "claim.driver.add", _driver_params(prediction_id, MORE))

    with OntologyDB(settings.db_path, embedding_dim=DIM, read_only=False) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.conn.execute("DELETE FROM nodes WHERE id = ?", (WATCHED,))
        db.conn.rollback()
        db.merge_node_into(WATCHED, "ent_nvda_corp")
        db.merge_node_into("thm_power_dup", THEME)

    view = _claim_view(settings)
    assert view == {
        loser_thesis: (BULL, "ent_nvda_corp", "candidate",
                       [(*SUPPORT, "open", ((*MORE, "open"),))]),
        survivor_thesis: (BULL, "ent_nvda_corp", "candidate", []),
        dup_theme_thesis: (BEAR, HELD, "candidate", []),
    }, "a merge repoints each thesis and keeps both, with no uniqueness rule on theme and company"
    ctx = _contexts(settings, loser_thesis, company_id="ent_nvda_corp")
    assert [p.id for p in ctx["thesis"]["predictions"]] == [prediction_id]
    assert {row.thesis_id for row in ctx["entity"]["theses"]} == {loser_thesis, survivor_thesis}


# --- evidence counts and awaiting decisions (proposal catalyst-resolution)


def _evidence(
    tmp_path: Path, *links: tuple[str, str, str | None, str],
) -> dict[str, int]:
    """Store (target, event, repeats, state) links on one thesis, whose targets are a `driver` and the
    `outcome` of its first prediction and the `other` outcome of its second; their evidence counts."""
    from stock_ontology.web.research.views import build_thesis_context

    settings, llm = _setup(tmp_path)
    (thesis_id,) = _apply(settings, llm, "claim.thesis.add", {
        "theme_id": THEME, "company_ids": [WATCHED], "statement": BULL})["thesis_ids"]
    first, second = (_apply(settings, llm, "claim.prediction.add", _prediction_params(thesis_id, values))["prediction_id"]
                     for values in (SUPPORT, DETRACT))
    driver = _apply(settings, llm, "claim.driver.add", _driver_params(first, MORE))["driver_id"]
    targets = {"driver": {"driver_id": driver, "prediction_id": None, "role": "occurred"},
               "outcome": {"driver_id": None, "prediction_id": first, "role": "happened"},
               "denied": {"driver_id": None, "prediction_id": first, "role": "did_not_happen"},
               "other": {"driver_id": None, "prediction_id": second, "role": "happened"}}
    with OntologyDB(settings.db_path, embedding_dim=DIM) as db:
        for idx, event in enumerate(sorted({e for _t, e, _r, _s in links} | {r for _t, _e, r, _s in links if r})):
            db.upsert_node(Node(id=event, node_type="event", name=event, summary="s", facets={"event_type": "news"}),
                           embedding=unit_vec(idx + 2))
        for at, (target, event, repeats, state) in enumerate(links):
            with db.transaction():
                db.claims.add_links([{**targets[target], "event_id": event, "reason": "R", "same_as_event_id": repeats}],
                                    f"2026-01-01T00:00:{at:02}+00:00")
                link_id = db.conn.execute("SELECT id FROM claim_links ORDER BY created_at DESC LIMIT 1").fetchone()[0]
                db.claims.set_link_state(link_id, state, "now")
    with OntologyDB(settings.db_path, embedding_dim=DIM, read_only=True) as db:
        ctx = build_thesis_context(db, thesis_id, lang="en")
    rows = {p.id: p for p in ctx["predictions"]}
    for row in (*rows.values(), *rows[first].drivers):
        assert sum(not item.repeat for item in row.evidence) == row.evidence_count, "each counted row is not a repeat"
    return {"driver": rows[first].drivers[0].evidence_count, "outcome": rows[first].evidence_count,
            "other": rows[second].evidence_count}


@pytest.mark.parametrize(("links", "expected"), [
    pytest.param([("outcome", "a", None, "accepted"), ("outcome", "b", "a", "accepted"),
                  ("outcome", "c", "b", "accepted")], {"outcome": 1}, id="repeat-of-a-repeat"),
    pytest.param([("outcome", "c", "b", "accepted"), ("outcome", "b", "a", "accepted"),
                  ("outcome", "a", None, "accepted")], {"outcome": 1}, id="repeats-accepted-first"),
    pytest.param([("outcome", "a", None, "suggested"), ("outcome", "b", "a", "accepted"),
                  ("outcome", "c", "a", "accepted")], {"outcome": 1}, id="two-repeats-of-a-pending-event"),
    pytest.param([("outcome", "a", None, "rejected"), ("outcome", "b", "a", "accepted"),
                  ("outcome", "c", "a", "accepted")], {"outcome": 1}, id="two-repeats-of-a-rejected-event"),
    pytest.param([("outcome", "b", "a", "accepted"), ("outcome", "c", "a", "accepted")], {"outcome": 1},
                 id="two-repeats-of-an-event-never-linked"),
    pytest.param([("outcome", "a", None, "accepted"), ("outcome", "b", "a", "rejected"),
                  ("outcome", "c", "b", "accepted")], {"outcome": 1}, id="repeat-through-a-rejected-link"),
    pytest.param([("outcome", "a", None, "accepted"), ("driver", "b", "a", "accepted"),
                  ("outcome", "c", "b", "accepted")], {"driver": 1, "outcome": 1}, id="repeat-through-another-target"),
    pytest.param([("outcome", "a", None, "accepted"), ("denied", "a", None, "accepted")], {"outcome": 1},
                 id="one-event-in-both-roles"),
    pytest.param([("driver", "a", None, "accepted"), ("outcome", "a", None, "accepted"),
                  ("other", "a", None, "accepted")], {"driver": 1, "outcome": 1, "other": 1}, id="once-in-each-target"),
    pytest.param([("outcome", "a", "b", "accepted"), ("outcome", "b", "a", "accepted")], {"outcome": 1}, id="a-cycle"),
    pytest.param([("outcome", "a", None, "accepted"), ("outcome", "b", None, "accepted"),
                  ("outcome", "c", None, "suggested"), ("outcome", "d", None, "rejected")], {"outcome": 2},
                 id="distinct-events"),
])
def test_evidence_counts_each_underlying_event_once_per_target(
    tmp_path: Path, links: list[tuple[str, str, str | None, str]], expected: dict[str, int],
) -> None:
    assert _evidence(tmp_path, *links) == {"driver": 0, "outcome": 0, "other": 0, **expected}


def test_only_an_open_outcome_past_its_date_awaits_a_decision_on_every_page(tmp_path: Path) -> None:
    settings, llm = _setup(tmp_path)
    (thesis_id,) = _apply(settings, llm, "claim.thesis.add", {
        "theme_id": THEME, "company_ids": [WATCHED], "statement": BULL})["thesis_ids"]
    past, ahead, graded = (
        _apply(settings, llm, "claim.prediction.add", {**_prediction_params(thesis_id, SUPPORT), "by_date": day})["prediction_id"]
        for day in ("2020-01-01", "2999-01-01", "2020-01-01")
    )
    _apply(settings, llm, "claim.outcome.decide", {
        "prediction_id": graded, "verdict": "did_not_happen", "reason": "No upgrades."})
    ctx = _contexts(settings, thesis_id)
    expected = {past: True, ahead: False, graded: False}
    for rows in (ctx["thesis"]["predictions"], ctx["theme"]["theses"][0].predictions, ctx["entity"]["theses"][0].predictions):
        assert {p.id: p.awaiting_decision for p in rows} == expected
    readonly = TestClient(create_app(settings, llm=llm, agent_model=llm.model)).get(f"/thesis/{thesis_id}").text
    assert "data-claim-kind" not in readonly, "a page without note actions offers no write"
    assert readonly.count("data-awaiting-decision") == 1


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
        tables = {str(r[0]) for r in db.conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert {"claim_theses", "claim_predictions", "claim_drivers", "claim_links", "claim_history"} <= tables
        assert not {"claim_memberships", "claim_catalysts"} & tables, "the old tables are gone"
        assert {"company_id", "status", "reason"} <= _columns(db.conn, "claim_theses")
        assert {"thesis_id", "outcome", "polarity", "verdict"} <= _columns(db.conn, "claim_predictions")
        assert {"prediction_id", "driver_id"} <= _columns(db.conn, "claim_links")
    (thesis_id,) = _apply(settings, FakeWebLLM(), "claim.thesis.add", {
        "theme_id": THEME, "company_ids": [WATCHED], "statement": BULL,
    })["thesis_ids"]
    assert set(_claim_view(settings)) == {thesis_id}


def test_opening_a_phase_1_database_with_empty_claim_tables_gives_the_new_shape(tmp_path: Path) -> None:
    _assert_new_claim_shape(_phase_1_database(tmp_path / "empty", with_rows=False))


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
            assert "thesis_id" in _columns(conn, "claim_catalysts"), "a refused open drops no table"
            assert _columns(conn, "claim_predictions") == set(), "and creates none"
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
