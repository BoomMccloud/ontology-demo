"""Catalysts resolve from news: suggested links, two verdicts, automatic moves, and a dated history.

Ledger: docs/proposals/catalyst-resolution.md. A processed note's events are offered to the LLM
against the open catalysts of the companies they are about; each answer is stored as a pending
suggestion that only an analyst's accept applies. Everything here runs through the worker with a
fake LLM and reads back through read-only contexts and `GET /thesis/{id}`.

Interface these witnesses fix (in addition to tests/test_claims.py's):
  - LLM: `suggest_catalyst_links(*, catalysts, events, **context) -> CatalystLinkSuggestions` on the
    client the worker's `llm_factory` returns. `catalysts` lists the open catalysts of the companies
    the new events are about, each a mapping or object with `.id`/`["id"]` and `.event`/`["event"]`
    (the watched event text). `events` lists the note's new event nodes, each with `.id` and
    `.name` (mapping keys accepted too). Other keyword arguments are free. The call is not made
    when no offered catalyst is open.
  - `stock_ontology.models.CatalystLinkSuggestions(links=[CatalystLinkSuggestion(...)])`, each link
    with `catalyst_id`, `event_id`, `role` ("occurred" | "followed" | "did_not_follow"), `reason`,
    and `same_as_event_id` (None, or an earlier event this one repeats).
  - The worker queues the suggestion job itself after a `process` job that wrote events about a
    company with an open catalyst; `Worker.run_once(scan=False)` drains it with the process job. A
    failing suggestion call never fails the `process` job or changes its consensus refresh.
  - The worker queues the window job itself on `Worker.run_once()` (default `scan=True`) when an
    open catalyst's `by_date` is before the worker clock's date, and runs it in that pass: each such
    catalyst becomes `did_not_occur`; nothing else changes, thesis status included.
  - Claim kinds through `ProcessingService.submit_claim`: `claim.link.accept {link_id}` and
    `claim.link.reject {link_id}`. Accepting an `occurred` link on an open catalyst sets `occurred`
    and its `event_id`; on an already occurred catalyst it only adds evidence. Accepting `followed`
    or `did_not_follow` before the catalyst occurred is refused as `invalid` and changes nothing.
    Accepting `followed` sets `followed` and moves the thesis to `in` for a `support` catalyst, to
    `out` for a `detract` one, with a non-empty reason. Rejecting changes no verdict.
  - `build_thesis_context(...)`:
      `ctx["suggestions"]`: the thesis's pending suggestions, rows with `.id`, `.catalyst_id`,
        `.event_id`, `.event_name`, `.role`, `.reason`, `.same_as_event_id`.
      catalyst rows add `.occurred_on` and `.followed_on` (the linked event's `event_date`, or None)
        and `.evidence_count` (accepted links counted once per underlying event: a link whose
        `same_as_event_id` names an event already counted adds nothing).
      `ctx["history"]`: dated rows, oldest first (rows of one job in the order written), with `.at`
        (ISO timestamp from the worker clock), `.catalyst_id` (the catalyst concerned; a status row
        names the catalyst whose outcome moved it), `.change` (one of "link_accepted", "link_rejected", "occurred",
        "did_not_occur", "followed", "did_not_follow", "status"), and `.detail` text.
  - The thesis page lists pending suggestions with their reasons and, with note actions on,
    `data-claim-kind="claim.link.accept"` and `data-claim-kind="claim.link.reject"` controls.
  - Table `claim_links` holds every link with an `event_id` column referencing `nodes`; merging an
    event node repoints it, and deleting a linked event node is refused.
"""

from __future__ import annotations

import html
import shutil
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from web_support import DIM, FakeWebLLM, unit_vec

from stock_ontology.config import Settings
from stock_ontology.db import OntologyDB
from stock_ontology.registry import load_registry
from stock_ontology.models import (
    ConsensusSynthesis,
    ExtractedEdge,
    ExtractedEntity,
    ExtractedEvent,
    ExtractedTheme,
    ExtractionResult,
    FacetKV,
    Node,
)
from stock_ontology.services.errors import ServiceError
from stock_ontology.services.processing import ProcessingService, process_job_id
from stock_ontology.web import create_app
from stock_ontology.worker import Worker

# Node names; a seed note creates the nodes, and `_Desk.node_id` finds their IDs.
THEME = "AI Data Center Power Bottleneck"
NVDA = "NVIDIA"
TSMC = "TSMC"
SEED = "seed.md"
SHIPPED_REGISTRY = Path(__file__).resolve().parents[1] / "ontology_registry.json"
CONSENSUS = "Rubin demand is broadening across hyperscalers."

# Catalysts: (event, by_date, polarity, outcome, reason)
SHIP = ("NVIDIA ships Rubin racks to hyperscalers", "2027-01-15", "support",
        "Hyperscaler capex guides up within two quarters.", "Rubin unlocks the next build-out.")
LATER = ("NVIDIA wins a sovereign AI contract", "2027-12-31", "support",
         "Government revenue becomes a reported segment.", "Sovereign demand diversifies buyers.")
RIVAL = ("A rival accelerator matches Rubin on inference cost", "2027-06-30", "detract",
         "NVIDIA cuts Rubin list prices.", "Price parity erodes the moat.")
FOUNDRY = ("TSMC opens a second CoWoS fab", "2027-01-31", "support",
           "Packaging lead times fall below a quarter.", "Capacity was the bottleneck.")

# News events, by note. Each maps to the fake's suggestions: (catalyst event text, role, reason, same-as name).
NOTE_1 = "nvda_1.md"
NOTE_2 = "nvda_2.md"
E_SHIP = "Rubin racks ship to three hyperscalers"
E_CAPEX = "Hyperscalers raise capex guidance on Rubin"
E_RIVAL = "Rival accelerator posts Rubin-level inference cost"
E_OFFICE = "NVIDIA opens a Taipei design office"
E_SHIP_AGAIN = "Report: hyperscalers confirm Rubin rack deliveries"
E_PRICE = "NVIDIA trims Rubin list prices"
EVENTS = {
    NOTE_1: [(E_SHIP, "2026-11-20"), (E_CAPEX, "2026-11-22"), (E_RIVAL, "2026-11-23"), (E_OFFICE, "2026-11-24")],
    NOTE_2: [(E_SHIP_AGAIN, "2026-11-25"), (E_PRICE, "2026-11-26")],
}
R_SHIP = "Rubin racks shipping is the watched event."
R_CAPEX = "Raised capex guidance is the expected outcome."
R_RIVAL = "Inference cost parity is the watched rival event."
R_OFFICE = "A new office could precede a sovereign deal."
R_SHIP_AGAIN = "Second report of the same Rubin deliveries."
R_PRICE = "The list price cut is the expected outcome."
SCRIPT = {
    E_SHIP: [(SHIP[0], "occurred", R_SHIP, None)],
    E_CAPEX: [(SHIP[0], "followed", R_CAPEX, None)],
    E_RIVAL: [(RIVAL[0], "occurred", R_RIVAL, None)],
    E_OFFICE: [(LATER[0], "occurred", R_OFFICE, None)],
    E_SHIP_AGAIN: [(SHIP[0], "occurred", R_SHIP_AGAIN, E_SHIP)],
    E_PRICE: [(RIVAL[0], "followed", R_PRICE, None)],
}


def _field(item: Any, name: str) -> Any:
    return item[name] if isinstance(item, dict) else getattr(item, name)


class _Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 11, 28, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


class _NewsLLM:
    """Offline fake: scripted extraction per note, a fixed consensus, and scripted link suggestions."""

    model_name = "fake-news"

    def __init__(self, *, fail_suggestions: bool = False) -> None:
        self.fail_suggestions = fail_suggestions
        self.suggest_calls: list[dict[str, Any]] = []
        self.consensus_calls: list[str] = []
        self.event_ids: dict[str, str] = {}

    def format_chain_summary(self) -> str:
        return "fake"

    def close(self) -> None:
        return None

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [unit_vec(0) for _ in texts]

    def extract_document(self, *, source_meta: dict[str, Any], **_: Any) -> ExtractionResult:
        name = Path(str(source_meta["file_path"])).name
        if name == SEED:
            return ExtractionResult(
                entities=[ExtractedEntity(temp_id="e_nvda", name=NVDA, summary="GPU maker.", aliases=["NVDA"],
                                          entity_type="company", facets=[FacetKV(key="sector", value="Semiconductors")]),
                          ExtractedEntity(temp_id="e_tsmc", name=TSMC, summary="Foundry.", aliases=["TSM"],
                                          entity_type="company", facets=[FacetKV(key="sector", value="Semiconductors")])],
                themes=[ExtractedTheme(temp_id="t_power", name=THEME, summary="Power and packaging limits.",
                                      stage="accelerating")],
                edges=[ExtractedEdge(from_ref="e_nvda", to_ref="t_power", relation="EXPOSED_TO",
                                     facets=[FacetKV(key="sentiment", value="positive")]),
                       ExtractedEdge(from_ref="e_tsmc", to_ref="t_power", relation="EXPOSED_TO",
                                     facets=[FacetKV(key="sentiment", value="positive")])],
            )
        events = EVENTS[name]
        return ExtractionResult(
            entities=[ExtractedEntity(temp_id="e_nvda", name="NVIDIA", summary="GPU maker.",
                                      aliases=["NVDA"], entity_type="company")],
            events=[ExtractedEvent(temp_id=f"ev{i}", name=name, summary=f"{name}.", event_type="news",
                                   event_date=day) for i, (name, day) in enumerate(events)],
            edges=[ExtractedEdge(from_ref=f"ev{i}", to_ref="e_nvda", relation="ABOUT") for i in range(len(events))],
        )

    def synthesize_consensus(self, *, company: Node, events: list[Node], **_: Any) -> ConsensusSynthesis:
        self.consensus_calls.append(company.id)
        return ConsensusSynthesis(stance="buy", support_strength="strong", conviction="high", summary=CONSENSUS,
                                  pillars=["Rubin ramp"], supporting_node_ids=[ev.id for ev in events])

    def suggest_catalyst_links(self, *, catalysts: list[Any], events: list[Any], **context: Any) -> Any:
        from stock_ontology.models import CatalystLinkSuggestion, CatalystLinkSuggestions

        offered = {str(_field(c, "event")): str(_field(c, "id")) for c in catalysts}
        new = {str(_field(e, "name")): str(_field(e, "id")) for e in events}
        self.suggest_calls.append({"catalyst_ids": set(offered.values()), "event_names": set(new)})
        if self.fail_suggestions:
            raise RuntimeError("suggestion provider down")
        self.event_ids.update(new)
        links = [
            CatalystLinkSuggestion(
                catalyst_id=offered[watched], event_id=event_id, role=role, reason=reason,
                same_as_event_id=self.event_ids[same_as] if same_as else None,
            )
            for name, event_id in new.items()
            for watched, role, reason, same_as in SCRIPT.get(name, [])
            if watched in offered
        ]
        return CatalystLinkSuggestions(links=links)


class _Desk:
    """One workspace: the seeded graph, a notes folder, one worker clock, and the fake LLM."""

    def __init__(self, tmp_path: Path, llm: _NewsLLM) -> None:
        db_path = tmp_path / "ontology.db"
        notes = tmp_path / "notes"
        notes.mkdir()
        self.settings = Settings(db_path=db_path, embedding_dim=DIM, data_dir=notes,
                                 registry_path=tmp_path / "registry.json")
        shutil.copy(SHIPPED_REGISTRY, self.settings.registry_path)
        registry = load_registry(self.settings.registry_path)
        with OntologyDB(db_path, embedding_dim=DIM, registry=registry) as db:
            db.record_registry_adoption(registry, from_revision=None, plan="fixture")
        self.llm = llm
        self.clock = _Clock()
        self.jobs = ProcessingService(self.settings)
        seeded = self.process(SEED)
        assert seeded["state"] == "succeeded", seeded

    def worker(self) -> Worker:
        return Worker(self.settings, llm_factory=lambda _settings: self.llm, clock=self.clock)

    def drain(self) -> None:
        self.worker().run_once(scan=False)

    def claim(self, kind: str, params: dict[str, Any]) -> dict[str, Any]:
        self.clock.advance(minutes=1)
        ref = self.jobs.submit_claim(kind, params)
        self.drain()
        status = self.jobs.get_status(ref.job_id)
        assert status["state"] == "succeeded", (kind, params, status)
        return status["result"] or {}

    def refused(self, kind: str, params: dict[str, Any]) -> None:
        self.clock.advance(minutes=1)
        try:
            ref = self.jobs.submit_claim(kind, params)
        except ServiceError as exc:
            assert exc.code == "invalid", exc
            return
        self.drain()
        status = self.jobs.get_status(ref.job_id)
        assert (status["state"], status["error_code"]) == ("failed", "invalid"), (kind, params, status)

    def thesis(self, company: str, statement: str) -> str:
        (thesis_id,) = self.claim("claim.thesis.add", {
            "theme_id": self.node_id(THEME), "company_ids": [self.node_id(company)], "statement": statement,
        })["thesis_ids"]
        return thesis_id

    def catalyst(self, thesis_id: str, values: tuple[str, ...]) -> str:
        event, by_date, polarity, outcome, reason = values
        return str(self.claim("claim.catalyst.add", {
            "thesis_id": thesis_id, "event": event, "by_date": by_date, "polarity": polarity,
            "outcome": outcome, "reason": reason,
        })["catalyst_id"])

    def process(self, name: str) -> dict[str, Any]:
        self.clock.advance(minutes=1)
        path = self.settings.data_dir / name
        path.write_text(f"# {name}\n\nRubin news.\n", encoding="utf-8")
        ref = self.jobs.request_processing(name)
        self.drain()
        return self.jobs.get_status(ref.job_id)

    def read(self) -> OntologyDB:
        return OntologyDB(self.settings.db_path, embedding_dim=DIM, read_only=True)

    def context(self, thesis_id: str) -> dict[str, Any]:
        from stock_ontology.web.research.views import build_thesis_context

        with self.read() as db:
            return build_thesis_context(db, thesis_id, lang="en")

    def ontology_rows(self) -> dict[str, list[tuple[Any, ...]]]:
        with self.read() as db:
            return {
                table: [tuple(r) for r in db.conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()]
                for table in ("nodes", "edges", "pending_edges")
            }

    def node_id(self, name: str) -> str:
        with self.read() as db:
            (found,) = [r[0] for r in db.conn.execute("SELECT id FROM nodes WHERE name = ?", (name,))]
        return str(found)

    event_id = node_id


def _suggestions(ctx: dict[str, Any]) -> dict[tuple[str, str, str], Any]:
    """Pending suggestions keyed by (catalyst id, event name, role)."""
    rows = ctx.get("suggestions")
    assert rows is not None, "build_thesis_context must list the thesis's pending suggestions"
    return {(s.catalyst_id, s.event_name, s.role): s for s in rows}


def _catalyst(ctx: dict[str, Any], catalyst_id: str) -> Any:
    (row,) = [c for c in ctx["catalysts"] if c.id == catalyst_id]
    return row


def _verdicts(ctx: dict[str, Any]) -> dict[str, tuple[str, str]]:
    return {c.id: (c.occurred, c.followed) for c in ctx["catalysts"]}


def _changes(ctx: dict[str, Any]) -> list[tuple[str | None, str]]:
    rows = ctx.get("history")
    assert rows is not None, "build_thesis_context must list the thesis's dated history"
    return [(h.catalyst_id, h.change) for h in rows]


def test_news_suggests_catalyst_links_and_accepted_ones_set_verdicts_move_status_and_keep_a_history(
    tmp_path: Path,
) -> None:
    desk = _Desk(tmp_path, _NewsLLM())
    bull = desk.thesis(NVDA, "Rubin extends NVIDIA's lead.")
    bear = desk.thesis(NVDA, "Rivals close the gap on Rubin.")
    foundry = desk.thesis(TSMC, "CoWoS capacity frees up.")
    ship = desk.catalyst(bull, SHIP)
    later = desk.catalyst(bull, LATER)
    rival = desk.catalyst(bear, RIVAL)
    cowos = desk.catalyst(foundry, FOUNDRY)

    # News arrives: the worker asks about the open catalysts of the company the events are about.
    status = desk.process(NOTE_1)
    assert status["state"] == "succeeded", status
    assert desk.llm.suggest_calls, "a processed note about a company with open catalysts must ask for links"
    offered = set().union(*(call["catalyst_ids"] for call in desk.llm.suggest_calls))
    assert offered == {ship, later, rival}, "only the open catalysts of the companies the events are about"
    assert cowos not in offered

    bull_ctx = desk.context(bull)
    pending = _suggestions(bull_ctx)
    assert set(pending) == {(ship, E_SHIP, "occurred"), (ship, E_CAPEX, "followed"), (later, E_OFFICE, "occurred")}
    assert pending[(ship, E_SHIP, "occurred")].reason == R_SHIP
    assert pending[(ship, E_SHIP, "occurred")].event_id == desk.event_id(E_SHIP)
    assert set(_suggestions(desk.context(bear))) == {(rival, E_RIVAL, "occurred")}
    # Nothing applies before an analyst accepts.
    assert _verdicts(bull_ctx) == {ship: ("open", "open"), later: ("open", "open")}
    assert _verdicts(desk.context(bear)) == {rival: ("open", "open")}
    assert desk.context(bull)["thesis"].status == "candidate"

    client = TestClient(create_app(desk.settings, llm=desk.llm, agent_model=FakeWebLLM().model, note_actions=True))
    page = html.unescape(client.get(f"/thesis/{bull}").text)
    for text in (R_SHIP, R_CAPEX, R_OFFICE, E_SHIP, 'data-claim-kind="claim.link.accept"',
                 'data-claim-kind="claim.link.reject"'):
        assert text in page, text

    # Claim jobs from here on never touch the ontology.
    ontology_before = desk.ontology_rows()

    # The outcome can't be graded before the event occurred.
    desk.refused("claim.link.accept", {"link_id": pending[(ship, E_CAPEX, "followed")].id})
    assert _verdicts(desk.context(bull))[ship] == ("open", "open")

    # Rejecting a wrong suggestion leaves the verdicts alone.
    desk.claim("claim.link.reject", {"link_id": pending[(later, E_OFFICE, "occurred")].id})
    ctx = desk.context(bull)
    assert _verdicts(ctx)[later] == ("open", "open")
    assert (later, E_OFFICE, "occurred") not in _suggestions(ctx)

    # Accepting the occurrence sets the verdict, its event and its date.
    desk.claim("claim.link.accept", {"link_id": pending[(ship, E_SHIP, "occurred")].id})
    ctx = desk.context(bull)
    row = _catalyst(ctx, ship)
    assert (row.occurred, row.followed, row.occurred_on, row.followed_on) == ("occurred", "open", "2026-11-20", None)
    with desk.read() as db:
        assert db.claims.get_catalyst(ship)["event_id"] == desk.event_id(E_SHIP)
    assert ctx["thesis"].status == "candidate", "an occurrence alone does not move the thesis"

    # Accepting the outcome now grades it and moves the support catalyst's thesis in.
    desk.claim("claim.link.accept", {"link_id": pending[(ship, E_CAPEX, "followed")].id})
    ctx = desk.context(bull)
    row = _catalyst(ctx, ship)
    assert (row.occurred, row.followed, row.occurred_on, row.followed_on) == (
        "occurred", "followed", "2026-11-20", "2026-11-22",
    )
    assert ctx["thesis"].status == "in" and ctx["thesis"].reason, "a followed support catalyst moves the thesis in"
    assert (row.event, row.outcome, row.by_date) == (SHIP[0], SHIP[3], SHIP[1]), "the original expectation is kept"

    # A detract catalyst's followed outcome moves its thesis out.
    desk.claim("claim.link.accept", {"link_id": _suggestions(desk.context(bear))[(rival, E_RIVAL, "occurred")].id})
    assert desk.ontology_rows() == ontology_before, "claim jobs must not change nodes, edges, or pending_edges"
    status = desk.process(NOTE_2)
    assert status["state"] == "succeeded", status
    bear_pending = _suggestions(desk.context(bear))
    assert set(bear_pending) == {(rival, E_PRICE, "followed")}
    desk.claim("claim.link.accept", {"link_id": bear_pending[(rival, E_PRICE, "followed")].id})
    bear_ctx = desk.context(bear)
    assert _verdicts(bear_ctx)[rival] == ("occurred", "followed")
    assert bear_ctx["thesis"].status == "out" and bear_ctx["thesis"].reason

    # Repeated coverage of one underlying event counts once.
    pending = _suggestions(desk.context(bull))
    assert set(pending) == {(ship, E_SHIP_AGAIN, "occurred")}, "only the new note's events are suggested"
    again = pending[(ship, E_SHIP_AGAIN, "occurred")]
    assert again.same_as_event_id == desk.event_id(E_SHIP)
    assert _catalyst(desk.context(bull), ship).evidence_count == 2
    ontology_before = desk.ontology_rows()
    desk.claim("claim.link.accept", {"link_id": again.id})
    ctx = desk.context(bull)
    row = _catalyst(ctx, ship)
    assert row.evidence_count == 2, "a repeat of an already counted event adds no evidence"
    assert (row.occurred, row.occurred_on) == ("occurred", "2026-11-20"), "a repeat leaves the verdict as first set"
    with desk.read() as db:
        assert db.claims.get_catalyst(ship)["event_id"] == desk.event_id(E_SHIP)

    # The window passes: only overdue open catalysts become did not occur; no status moves.
    desk.clock.now = datetime(2027, 2, 15, 9, 0, tzinfo=UTC)
    desk.worker().run_once()
    assert _verdicts(desk.context(foundry)) == {cowos: ("did_not_occur", "open")}
    assert desk.context(foundry)["thesis"].status == "candidate", "a missed window leaves the status unchanged"
    assert _verdicts(desk.context(bull)) == {ship: ("occurred", "followed"), later: ("open", "open")}
    assert desk.context(bull)["thesis"].status == "in"
    assert [(h.catalyst_id, h.change, h.at[:10]) for h in desk.context(foundry)["history"]] == [
        (cowos, "did_not_occur", "2027-02-15"),
    ]

    # The dated history records each link, verdict and status change in order.
    history = desk.context(bull)["history"]
    assert _changes(desk.context(bull)) == [
        (later, "link_rejected"),
        (ship, "link_accepted"), (ship, "occurred"),
        (ship, "link_accepted"), (ship, "followed"), (ship, "status"),
        (ship, "link_accepted"),
    ], "the refused accept records nothing"
    stamps = [h.at for h in history]
    assert stamps == sorted(stamps) and all(datetime.fromisoformat(s) for s in stamps)
    status_row = next(h for h in history if h.change == "status")
    assert status_row.detail, "the automatic move records its reasoning"
    assert [(h.catalyst_id, h.change) for h in desk.context(bear)["history"]] == [
        (rival, "link_accepted"), (rival, "occurred"), (rival, "link_accepted"), (rival, "followed"), (rival, "status"),
    ]

    page = html.unescape(client.get(f"/thesis/{bull}").text)
    for text in (E_SHIP, E_CAPEX, "2026-11-20", "2026-11-22", ctx["thesis"].reason):
        assert text in page, text
    assert 'data-claim-kind="claim.link.accept"' not in page, "no pending suggestion is left on this thesis"

    assert desk.ontology_rows() == ontology_before, "claim and window jobs must not change nodes, edges, or pending_edges"


@pytest.mark.parametrize("case", ["suggestion call fails", "no open catalyst"])
def test_ingestion_and_consensus_are_unchanged_when_suggesting_fails_or_has_nothing_to_ask(
    tmp_path: Path, case: str,
) -> None:
    desk = _Desk(tmp_path, _NewsLLM(fail_suggestions=case == "suggestion call fails"))
    thesis = desk.thesis(NVDA, "Rubin extends NVIDIA's lead.")
    if case == "suggestion call fails":
        ship = desk.catalyst(thesis, SHIP)
    else:
        ship = desk.catalyst(desk.thesis(TSMC, "CoWoS capacity frees up."), FOUNDRY)

    status = desk.process(NOTE_1)
    assert status["state"] == "succeeded", status
    with desk.read() as db:
        consensus = db.conn.execute(
            "SELECT summary FROM nodes WHERE node_type = 'view' AND id IN "
            "(SELECT from_id FROM edges WHERE to_id = ? AND relation = 'ABOUT') AND summary = ?",
            (desk.node_id(NVDA), CONSENSUS),
        ).fetchall()
        assert consensus, "the consensus refresh ran as usual"
        assert db.conn.execute("SELECT COUNT(*) FROM nodes WHERE node_type = 'event' AND name = ?",
                               (E_SHIP,)).fetchone()[0] == 1
        process = db.jobs.get(process_job_id(NOTE_1, status["revision"]))
        assert process is not None and process.state == "succeeded"
        others = [(j[0], j[1]) for j in db.conn.execute(
            "SELECT kind, state FROM jobs WHERE kind NOT LIKE 'claim.%' AND kind != 'process'")]

    if case == "suggestion call fails":
        assert desk.llm.suggest_calls, "the worker asked for links and the call failed"
        assert others, "the failed suggestion is a job of its own, not part of the process job"
        assert _suggestions(desk.context(thesis)) == {}
        assert _verdicts(desk.context(thesis)) == {ship: ("open", "open")}
    else:
        assert desk.llm.suggest_calls == [], "no open catalyst on the company, so no suggestion call"
        assert _suggestions(desk.context(thesis)) == {}
        assert others == [], "nothing to ask, so no suggestion job"


def test_merging_or_deleting_a_linked_event_keeps_claim_links_consistent(tmp_path: Path) -> None:
    desk = _Desk(tmp_path, _NewsLLM())
    bull = desk.thesis(NVDA, "Rubin extends NVIDIA's lead.")
    ship = desk.catalyst(bull, SHIP)
    desk.catalyst(bull, LATER)
    assert desk.process(NOTE_1)["state"] == "succeeded"
    pending = _suggestions(desk.context(bull))
    desk.claim("claim.link.accept", {"link_id": pending[(ship, E_SHIP, "occurred")].id})
    office = desk.event_id(E_OFFICE)  # only a pending suggestion points at it
    capex = desk.event_id(E_CAPEX)

    with OntologyDB(desk.settings.db_path, embedding_dim=DIM, read_only=False) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.conn.execute("DELETE FROM nodes WHERE id = ?", (office,))
        db.conn.rollback()
        db.merge_node_into(office, capex)
        linked = {str(r[0]) for r in db.conn.execute("SELECT event_id FROM claim_links")}
        assert office not in linked and capex in linked, "a merge repoints the event's links to the survivor"
        assert db.conn.execute("PRAGMA foreign_key_check").fetchall() == []
    pending = _suggestions(desk.context(bull))
    assert {(key[0], key[2]) for key in pending} >= {(ship, "followed")}
    assert all(s.event_id != office for s in pending.values())
