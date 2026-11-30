"""Predictions with drivers resolve from news: suggested links, verdicts, status moves, a dated history.

Ledger: docs/proposals/catalyst-resolution.md. A thesis holds predictions. Each has one dated outcome
and any number of drivers. A processed note's events are offered to the LLM against every driver and
outcome of the companies they are about; each answer is a pending suggestion that only an analyst's
accept applies. Only an outcome that happened moves the thesis. Everything here runs through the
worker with a fake LLM and reads back through read-only contexts and `GET` pages. Worker dates are in
2025 and "far" dates in 2999, so a page that asks for today's date gives the same answer as the worker.

Interface these witnesses fix:
  - Claim kinds through `ProcessingService.submit_claim` (theses as in tests/test_claims.py):
      `claim.prediction.add`  {thesis_id, outcome, by_date (YYYY-MM-DD), polarity ("support" |
                               "detract"), reason}                       result {"prediction_id"}
      `claim.driver.add`      {prediction_id, event, by_date, effect ("more_likely" | "less_likely"),
                               reason}                                   result {"driver_id"}
      `claim.prediction.edit` / `.remove` {prediction_id, ...}, `claim.driver.edit` / `.remove` {driver_id, ...}
      `claim.outcome.decide`  {prediction_id, verdict ("happened" | "did_not_happen"), reason}; `invalid`
                               without a reason or while the worker clock's date is not after `by_date`.
      `claim.link.accept` / `claim.link.reject` {link_id}
    A driver's verdict is `open`, `occurred` or `did_not_occur`; an outcome's is `open`, `happened` or
    `did_not_happen`. Accepting an `occurred` link on an open or a closed (`did_not_occur`) driver sets
    `occurred`; accepting `happened` or `did_not_happen` on an open outcome sets that verdict whatever
    its drivers did. An outcome that happened, by link or by decision, moves the thesis `in` for
    `support` and `out` for `detract`, with a non-empty reason. Nothing else moves it.
  - LLM: `suggest_catalyst_links(*, predictions, events, **context) -> CatalystLinkSuggestions`.
    `predictions` lists every prediction of the companies the new events are about, whatever its
    verdicts; each is a mapping or object with `id`, `outcome` and `drivers`, each driver with `id` and
    `event`. `events` lists the note's event nodes, each with `id` and `name`. Other keyword arguments
    and fields are free. No call is made for a company with no prediction.
  - `stock_ontology.models.CatalystLinkSuggestions(links=[CatalystLinkSuggestion(...)])`, each link with
    exactly one of `driver_id` (role "occurred") and `prediction_id` (role "happened" or
    "did_not_happen"), the other None; plus `event_id`, `reason` and `same_as_event_id`.
  - The worker queues the suggestion job itself when a note is first ingested by a `process` job, the
    worker's scan or an operator `ingest` job, and the same pass drains both. Each note is offered once,
    also when the ingesting job dies after the note is logged and a later worker retries it. A note
    logged earlier is not offered by a scan, `--force` or a reopen, even if it was never offered.
    A failing suggestion call never fails the `process` job or changes its consensus.
  - The worker queues the window job itself on `run_once()` when an open driver's `by_date` is before
    the worker clock's date, and runs it in that pass: each such driver becomes `did_not_occur`.
  - `build_thesis_context(...)`:
      `ctx["predictions"]` rows: `.id`, `.outcome`, `.by_date`, `.polarity`, `.reason`, `.verdict`,
        `.verdict_on` (the `event_date` of the event whose accepted link set the verdict, else the
        worker clock's date of the decision, or None), `.awaiting_decision` (open and past its date),
        `.evidence_count`, `.drivers`.
      driver rows: `.id`, `.event`, `.by_date`, `.effect`, `.reason`, `.verdict`, `.occurred_on` (the
        linked event's `event_date`, or None), `.evidence_count`.
      `.evidence_count` counts accepted links once per underlying event: an event that repeats a
        counted one, directly or through another repeat, adds nothing.
      `ctx["suggestions"]`: pending links: `.id`, `.prediction_id` (a driver's own prediction included),
        `.driver_id` (None for an outcome link), `.event_id`, `.event_name`, `.role`, `.reason`,
        `.same_as_event_id`.
      `ctx["history"]`: rows oldest first, rows of one job in the order written: `.at` (worker clock
        ISO timestamp), `.prediction_id`, `.driver_id` (None when the row is about the outcome or the
        status), `.change` ("link_accepted", "link_rejected", "occurred", "did_not_occur", "happened",
        "did_not_happen", "status") and `.detail`. A decision's verdict row has the analyst's reason
        in its detail; a status row names the prediction that moved it. A `claim.thesis.edit` that
        changes the status adds one status row that names no prediction, with the edit's reason in its
        detail; one that leaves the status alone adds none.
  - `GET /thesis/{id}`: one element per prediction carries `data-prediction-id="<id>"`,
    `data-verdict="<verdict>"` and, while it awaits a decision, `data-awaiting-decision`, all in one
    tag; one element per driver carries `data-driver-id`, `data-effect` and `data-verdict` in one tag.
    With note actions on, `data-claim-kind` controls offer the kinds above, `claim.outcome.decide` only
    for a prediction awaiting a decision.
  - Links live in `claim_links` with an `event_id` column referencing `nodes`; every claim table's name
    starts with `claim_`. Merging an event node repoints its claims; deleting a linked one is refused.

Ingested notes are final:
  - Every note with an ingestion log entry is final, including one logged before entity membership was
    recorded (`entities_recorded = 0` and no `note_entities` rows).
  - A writable `OntologyDB` open rebuilds such a note's entity list from the entity endpoints of its own
    non-synthesized `edges` and of its `pending_edges`, without an LLM. It never alters a recorded list.
  - `OntologyDB.get_note_state(file)` and each `get_ingestion_log()` row carry `"disk_state"`:
    `"current"`, `"changed"` (the file's content differs; the recorded `content_hash`, `doc_id` and
    extraction stay) or `"missing"` (the file is gone; the log entry and every artifact stay). Once
    recorded, `services.notes.has_changes(data_dir, log)` no longer reports the note.
  - The `ingest` operator job with `{"force": True}` never re-extracts a logged note; a new one ingests.
  - A moved note keeps its `doc_id` under its new path, `"current"`, with no extraction.
  - The reader, `GET /catalog?file=<rel_path>`, carries `data-note-state="changed"` or `"missing"` for
    such a note, with status 200 and its recorded entities; a current note carries neither. In
    `GET /catalog?view=all`, the note's table row carries the same marker and links to the reader.
  - Every correction of a changed note is refused with a message telling the user to save a "new note".
"""

from __future__ import annotations

import html
import re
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
from stock_ontology.registry import load_registry
from stock_ontology.services.corrections import review_note_correction
from stock_ontology.services.errors import ServiceError
from stock_ontology.services.notes import has_changes
from stock_ontology.services.processing import ProcessingService, process_job_id
from stock_ontology.web import create_app
from stock_ontology.worker import Worker

# Node names; a seed note creates the nodes, and `_Desk.node_id` finds their IDs.
THEME = "AI Data Center Power Bottleneck"
NVDA = "NVIDIA"
TSMC = "TSMC"
AMD = "AMD"
SEED = "seed.md"
SHIPPED_REGISTRY = Path(__file__).resolve().parents[1] / "ontology_registry.json"
CONSENSUS = "Rubin demand is broadening across hyperscalers."

FAR = "2999-12-31"
# Predictions: (outcome, by_date, polarity, reason)
CAPEX = ("Hyperscaler capex guidance rises by a fifth", "2025-04-20", "support", "Rubin unlocks the build-out.")
SOLO = ("Two sovereign buyers name Rubin in budgets", FAR, "support", "Sovereign demand diversifies buyers.")
PRICE = ("NVIDIA cuts Rubin list prices", "2025-04-25", "detract", "Price parity erodes the moat.")
GOV = ("Export licences for Rubin are suspended", "2025-04-20", "detract", "A suspension closes a market.")
CLOUD = ("A fourth cloud lists Rubin instances", FAR, "support", "Breadth of supply shows demand.")
COWOS = ("Packaging lead times fall below a quarter", "2025-04-20", "support", "Capacity was the bottleneck.")
# Drivers: (event, by_date, effect, reason)
SHIP = ("Rubin racks ship to hyperscalers", "2025-04-10", "more_likely", "Shipped racks need power and shells.")
EXPORT = ("A rule limits Rubin exports", FAR, "less_likely", "Lost sales weaken guidance.")
RIVAL = ("A rival matches Rubin on inference cost", FAR, "more_likely", "Parity forces price cuts.")
TENDER = ("The export agency opens a Rubin review", "2025-04-10", "more_likely", "A review precedes suspension.")
BUDGET = ("Lawmakers fund a licence fast track", FAR, "less_likely", "A fast track keeps licences open.")
KEYNOTE = ("A cloud previews Rubin at its keynote", "2025-04-10", "more_likely", "A preview precedes listing.")

# News events, by note. SCRIPT maps each to the fake's suggestions: (watched text, role, reason, same-as name).
NOTE_1 = "nvda_1.md"
NOTE_2 = "nvda_2.md"
NOTE_3 = "nvda_3.md"
NOTE_4 = "nvda_4.md"
E_SHIP = "Three hyperscalers receive Rubin racks"
E_CAPEX = "Hyperscalers raise capex guidance on Rubin"
E_RIVAL = "Rival accelerator posts Rubin-level inference cost"
E_OFFICE = "NVIDIA opens a Taipei design office"
E_PRICE = "NVIDIA trims Rubin list prices"
E_SHIP_AGAIN = "Report: hyperscalers confirm Rubin rack deliveries"
E_SHIP_THIRD = "Supplier repeats the Rubin delivery report"
E_REVIEW = "Export agency began reviewing Rubin in April"
E_CLOUD = "A fourth cloud puts Rubin instances on its price list"
E_LATEST = "NVIDIA publishes Rubin benchmark results"
EVENTS = {
    NOTE_1: [(E_SHIP, "2025-02-20"), (E_CAPEX, "2025-02-22"), (E_RIVAL, "2025-02-23"),
             (E_OFFICE, "2025-02-24"), (E_PRICE, "2025-02-25")],
    NOTE_2: [(E_SHIP_AGAIN, "2025-02-26"), (E_SHIP_THIRD, "2025-02-27")],
    NOTE_3: [(E_REVIEW, "2025-04-08"), (E_CLOUD, "2025-05-12")],
    NOTE_4: [(E_LATEST, "2025-05-13")],
}
SCRIPT = {
    E_SHIP: [(SHIP[0], "occurred", "Delivered racks are the watched event.", None),
             (CAPEX[0], "happened", "Deliveries of this size show the raise.", None)],
    E_CAPEX: [(CAPEX[0], "happened", "The raise is the outcome.", None),
              (SOLO[0], "happened", "The raise cites two sovereign budgets.", None)],
    E_RIVAL: [(RIVAL[0], "occurred", "Cost parity is the watched event.", None)],
    E_OFFICE: [(EXPORT[0], "occurred", "The office hints at an export rule.", None)],
    E_PRICE: [(PRICE[0], "happened", "The trim is the outcome.", None)],
    E_SHIP_AGAIN: [(SHIP[0], "occurred", "A second report of the same deliveries.", E_SHIP),
                   (CAPEX[0], "happened", "A second report of the same raise.", E_SHIP)],
    E_SHIP_THIRD: [(SHIP[0], "occurred", "A third report of the same deliveries.", E_SHIP_AGAIN),
                   (CAPEX[0], "happened", "A third report of the same raise.", E_SHIP_AGAIN)],
    E_REVIEW: [(TENDER[0], "occurred", "The review opened before its date.", None)],
    E_CLOUD: [(CLOUD[0], "happened", "The listing is the outcome.", None)],
}


def _field(item: Any, name: str) -> Any:
    return item[name] if isinstance(item, dict) else getattr(item, name)


class _WorkerDied(BaseException):
    """The worker process stops: no job code handles it, and its job keeps its lease until that expires."""


class _Clock:
    def __init__(self) -> None:
        self.now = datetime(2025, 3, 1, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


class _NewsLLM:
    """Offline fake: scripted extraction per note, a fixed consensus, and scripted link suggestions."""

    model_name = "fake-news"

    def __init__(self, *, fail_suggestions: bool = False) -> None:
        self.fail_suggestions = fail_suggestions
        self.die_at = ""  # "consensus", or the name of a note whose extraction the worker dies in
        self.suggest_calls: list[dict[str, Any]] = []
        self.consensus_calls: list[str] = []
        self.event_ids: dict[str, str] = {}
        self.extract_calls: list[str] = []

    def format_chain_summary(self) -> str:
        return "fake"

    def close(self) -> None:
        return None

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [unit_vec(0) for _ in texts]

    def extract_document(self, *, source_meta: dict[str, Any], **_: Any) -> ExtractionResult:
        name = Path(str(source_meta["file_path"])).name
        self.extract_calls.append(name)
        self._die(name)
        if name == SEED:
            return ExtractionResult(
                entities=[ExtractedEntity(temp_id="e_nvda", name=NVDA, summary="GPU maker.", aliases=["NVDA"],
                                          entity_type="company", facets=[FacetKV(key="sector", value="Semiconductors")]),
                          ExtractedEntity(temp_id="e_tsmc", name=TSMC, summary="Foundry.", aliases=["TSM"],
                                          entity_type="company", facets=[FacetKV(key="sector", value="Semiconductors")]),
                          ExtractedEntity(temp_id="e_amd", name=AMD, summary="Rival.", aliases=["AMD Inc"],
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

    def _die(self, point: str) -> None:
        if self.die_at == point:
            self.die_at = ""
            raise _WorkerDied

    def synthesize_consensus(self, *, company: Node, events: list[Node], **_: Any) -> ConsensusSynthesis:
        self._die("consensus")
        self.consensus_calls.append(company.id)
        return ConsensusSynthesis(stance="buy", support_strength="strong", conviction="high", summary=CONSENSUS,
                                  pillars=["Rubin ramp"], supporting_node_ids=[ev.id for ev in events])

    def suggest_catalyst_links(self, *, predictions: list[Any], events: list[Any], **context: Any) -> Any:
        from stock_ontology.models import CatalystLinkSuggestion, CatalystLinkSuggestions

        targets: dict[str, dict[str, str]] = {}
        for prediction in predictions:
            targets[str(_field(prediction, "outcome"))] = {"prediction_id": str(_field(prediction, "id"))}
            for driver in _field(prediction, "drivers"):
                targets[str(_field(driver, "event"))] = {"driver_id": str(_field(driver, "id"))}
        new = {str(_field(e, "name")): str(_field(e, "id")) for e in events}
        self.suggest_calls.append({"offered": {i for target in targets.values() for i in target.values()},
                                   "event_names": set(new)})
        if self.fail_suggestions:
            raise RuntimeError("suggestion provider down")
        self.event_ids.update(new)
        return CatalystLinkSuggestions(links=[
            CatalystLinkSuggestion(
                **targets[watched], event_id=event_id, role=role, reason=reason,
                same_as_event_id=self.event_ids.get(same_as) if same_as else None,
            )
            for name, event_id in new.items()
            for watched, role, reason, same_as in SCRIPT.get(name, [])
            if watched in targets
        ])


def _days(name: str) -> str:
    """The days the note's events are dated: the pipeline keeps only a date the note states."""
    return " ".join(day for _, day in EVENTS.get(name, []) if day)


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

    def prediction(self, thesis_id: str, values: tuple[str, ...], *drivers: tuple[str, ...]) -> list[str]:
        """Add a prediction and its drivers; the IDs, the prediction's first."""
        outcome, by_date, polarity, reason = values
        prediction_id = str(self.claim("claim.prediction.add", {
            "thesis_id": thesis_id, "outcome": outcome, "by_date": by_date, "polarity": polarity, "reason": reason,
        })["prediction_id"])
        return [prediction_id, *(
            str(self.claim("claim.driver.add", {
                "prediction_id": prediction_id, "event": event, "by_date": day, "effect": effect, "reason": why,
            })["driver_id"])
            for event, day, effect, why in drivers
        )]

    def accept(self, thesis_id: str, target: str, event: str) -> None:
        """Accept the pending link from `event` to a driver or a prediction's outcome."""
        self.claim("claim.link.accept", {"link_id": _suggestions(self.context(thesis_id))[(target, event)].id})

    def client(self) -> TestClient:
        return TestClient(create_app(self.settings, llm=self.llm, agent_model=FakeWebLLM().model, note_actions=True))

    def process(self, name: str) -> dict[str, Any]:
        self.clock.advance(minutes=1)
        path = self.settings.data_dir / name
        path.write_text(f"# {name}\n\nRubin news. {_days(name)}\n", encoding="utf-8")
        ref = self.jobs.request_processing(name)
        self.drain()
        return self.jobs.get_status(ref.job_id)

    def edit_file(self, name: str, text: str = "# Rewritten\n\nRubin news, rewritten.\n") -> None:
        (self.settings.data_dir / name).write_text(text, encoding="utf-8")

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



def _suggestions(ctx: dict[str, Any]) -> dict[tuple[str, str], Any]:
    """Pending suggestions keyed by (driver ID, or prediction ID for an outcome link; event name)."""
    rows = ctx["suggestions"]
    keyed = {(s.driver_id or s.prediction_id, s.event_name): s for s in rows}
    assert len(keyed) == len(rows), "one suggestion per target and event"
    return keyed


def _predictions(ctx: dict[str, Any]) -> dict[str, Any]:
    return {p.id: p for p in ctx["predictions"]}


def _drivers(ctx: dict[str, Any]) -> dict[str, Any]:
    return {d.id: d for p in ctx["predictions"] for d in p.drivers}


def _verdicts(ctx: dict[str, Any]) -> dict[str, str]:
    """Every outcome's and driver's verdict, by prediction or driver ID."""
    return {row.id: row.verdict for p in ctx["predictions"] for row in (p, *p.drivers)}


def _history(ctx: dict[str, Any]) -> list[tuple[str, str | None, str]]:
    return [(h.prediction_id, h.driver_id, h.change) for h in ctx["history"]]


def _tag(page: str, attribute: str, value: str) -> str:
    """The one opening tag on the page carrying this attribute and value."""
    tags = [t for t in re.findall(r"<[a-z][^>]*>", page) if f'{attribute}="{value}"' in t]
    tags = [t for t in tags if "data-verdict=" in t]
    assert len(tags) == 1, (attribute, value, tags)
    return tags[0]


def _unfinished_jobs(desk: _Desk) -> list[tuple[str, str, str]]:
    with desk.read() as db:
        return [(str(r[0]), str(r[1]), str(r[2] or "")) for r in db.conn.execute(
            "SELECT kind, state, error FROM jobs WHERE state != 'succeeded'")]


def test_news_links_grade_drivers_and_outcomes_and_only_an_outcome_that_happened_moves_the_thesis(
    tmp_path: Path,
) -> None:
    desk = _Desk(tmp_path, _NewsLLM())
    bull = desk.thesis(NVDA, "Rubin extends NVIDIA's lead.")
    capex, ship, export = desk.prediction(bull, CAPEX, SHIP, EXPORT)
    lone = desk.thesis(NVDA, "Sovereign demand carries Rubin.")
    (solo,) = desk.prediction(lone, SOLO)
    bear = desk.thesis(NVDA, "Rivals close the gap on Rubin.")
    price, rival = desk.prediction(bear, PRICE, RIVAL)
    foundry = desk.thesis(TSMC, "CoWoS capacity frees up.")
    (cowos,) = desk.prediction(foundry, COWOS)

    # A prediction has one outcome and its drivers, including none, all open.
    ctx = desk.context(bull)
    row = _predictions(ctx)[capex]
    assert (row.outcome, row.by_date, row.polarity, row.reason, row.verdict, row.verdict_on) == (*CAPEX, "open", None)
    assert [(d.id, d.event, d.by_date, d.effect, d.reason, d.verdict, d.occurred_on) for d in row.drivers] == [
        (ship, *SHIP, "open", None), (export, *EXPORT, "open", None),
    ]
    assert list(_predictions(desk.context(lone))[solo].drivers) == []
    assert _predictions(desk.context(lone))[solo].awaiting_decision is False, "its date has not passed"

    # News arrives: every driver and outcome of the company the events are about is offered, no other's.
    status = desk.process(NOTE_1)
    assert status["state"] == "succeeded", status
    assert desk.llm.suggest_calls, "a processed note about a company with a prediction must ask for links"
    offered = set().union(*(call["offered"] for call in desk.llm.suggest_calls))
    assert offered == {capex, ship, export, solo, price, rival}
    assert cowos not in offered

    # A driver suggestion and an outcome suggestion on one event are separate. Nothing applies yet.
    pending = _suggestions(desk.context(bull))
    assert {key: (s.prediction_id, s.driver_id, s.role) for key, s in pending.items()} == {
        (ship, E_SHIP): (capex, ship, "occurred"), (capex, E_SHIP): (capex, None, "happened"),
        (capex, E_CAPEX): (capex, None, "happened"), (export, E_OFFICE): (capex, export, "occurred"),
    }
    assert pending[(ship, E_SHIP)].reason == SCRIPT[E_SHIP][0][2]
    assert pending[(ship, E_SHIP)].event_id == desk.node_id(E_SHIP)
    assert set(_suggestions(desk.context(lone))) == {(solo, E_CAPEX)}
    assert set(_suggestions(desk.context(bear))) == {(rival, E_RIVAL), (price, E_PRICE)}
    assert set(_verdicts(desk.context(bull)).values()) == {"open"}
    assert desk.context(bull)["thesis"].status == "candidate"

    client = desk.client()
    page = html.unescape(client.get(f"/thesis/{bull}").text)
    for text in (CAPEX[0], SHIP[0], EXPORT[0], E_SHIP, SCRIPT[E_SHIP][0][2], SCRIPT[E_CAPEX][0][2], *(
        f'data-claim-kind="claim.{kind}"' for kind in (
            "link.accept", "link.reject", "prediction.add", "prediction.edit", "prediction.remove",
            "driver.add", "driver.edit", "driver.remove",
        )
    )):
        assert text in page, text
    assert 'data-effect="more_likely"' in _tag(page, "data-driver-id", ship)
    assert 'data-effect="less_likely"' in _tag(page, "data-driver-id", export)

    # Claim jobs from here to the next note never touch the ontology.
    ontology_before = desk.ontology_rows()

    # Rejecting a wrong suggestion changes no verdict.
    desk.claim("claim.link.reject", {"link_id": pending[(export, E_OFFICE)].id})
    ctx = desk.context(bull)
    assert _verdicts(ctx)[export] == "open" and (export, E_OFFICE) not in _suggestions(ctx)

    # Accepting a driver link marks the driver and changes no status.
    desk.accept(bear, rival, E_RIVAL)
    ctx = desk.context(bear)
    assert (_verdicts(ctx)[rival], _drivers(ctx)[rival].occurred_on) == ("occurred", "2025-02-23")
    assert _verdicts(ctx)[price] == "open", "a driver that happened does not grade the outcome"
    assert ctx["thesis"].status == "candidate", "a driver never moves the thesis"

    # Accepting an outcome link while no driver happened grades it and moves the thesis, with a reason.
    desk.accept(bull, capex, E_CAPEX)
    ctx = desk.context(bull)
    assert _verdicts(ctx) == {capex: "happened", ship: "open", export: "open"}
    assert _predictions(ctx)[capex].verdict_on == "2025-02-22"
    assert ctx["thesis"].status == "in" and ctx["thesis"].reason
    # The same event is evidence under another prediction, which has no driver, and counts there too.
    desk.accept(lone, solo, E_CAPEX)
    ctx = desk.context(lone)
    assert (_verdicts(ctx), ctx["thesis"].status) == ({solo: "happened"}, "in")
    assert _predictions(ctx)[solo].evidence_count == 1
    # A detract outcome that happened moves its thesis out.
    desk.accept(bear, price, E_PRICE)
    ctx = desk.context(bear)
    assert (_verdicts(ctx)[price], ctx["thesis"].status) == ("happened", "out") and ctx["thesis"].reason

    # One event accepted for a driver and for the outcome counts once in each.
    desk.accept(bull, ship, E_SHIP)
    desk.accept(bull, capex, E_SHIP)
    ctx = desk.context(bull)
    assert (_drivers(ctx)[ship].verdict, _drivers(ctx)[ship].occurred_on) == ("occurred", "2025-02-20")
    assert (_drivers(ctx)[ship].evidence_count, _predictions(ctx)[capex].evidence_count) == (1, 2)
    assert _drivers(ctx)[export].evidence_count == 0, "a rejected link is not evidence"
    assert desk.ontology_rows() == ontology_before, "claim jobs must not change nodes, edges, or pending_edges"

    # Repeated coverage of it, and a repeat of the repeat, adds nothing in either.
    assert desk.process(NOTE_2)["state"] == "succeeded"
    pending = _suggestions(desk.context(bull))
    assert set(pending) == {(t, e) for t in (ship, capex) for e in (E_SHIP_AGAIN, E_SHIP_THIRD)}
    assert pending[(ship, E_SHIP_AGAIN)].same_as_event_id == desk.node_id(E_SHIP)
    for target, event in pending:
        desk.accept(bull, target, event)
    ctx = desk.context(bull)
    assert (_drivers(ctx)[ship].evidence_count, _predictions(ctx)[capex].evidence_count) == (1, 2)
    assert (_drivers(ctx)[ship].occurred_on, _predictions(ctx)[capex].verdict_on) == ("2025-02-20", "2025-02-22"), (
        "more evidence leaves a verdict as first set"
    )

    # The dated history lists each step in order.
    history = ctx["history"]
    assert _history(ctx) == [
        (capex, export, "link_rejected"),
        (capex, None, "link_accepted"), (capex, None, "happened"), (capex, None, "status"),
        (capex, ship, "link_accepted"), (capex, ship, "occurred"),
        (capex, None, "link_accepted"),
        *((capex, s.driver_id, "link_accepted") for s in pending.values()),
    ]
    stamps = [h.at for h in history]
    assert stamps == sorted(stamps) and all(datetime.fromisoformat(s) for s in stamps)
    assert all(h.detail for h in history if h.change in ("happened", "occurred", "status"))
    assert _history(desk.context(bear)) == [
        (price, rival, "link_accepted"), (price, rival, "occurred"),
        (price, None, "link_accepted"), (price, None, "happened"), (price, None, "status"),
    ]

    page = html.unescape(client.get(f"/thesis/{bull}").text)
    for text in (E_SHIP, E_CAPEX, "2025-02-20", "2025-02-22", ctx["thesis"].reason):
        assert text in page, text
    for attribute, target, verdict in (
        ("data-prediction-id", capex, "happened"), ("data-driver-id", ship, "occurred"),
        ("data-driver-id", export, "open"),
    ):
        assert f'data-verdict="{verdict}"' in _tag(page, attribute, target)
    assert 'data-claim-kind="claim.link.accept"' not in page, "no pending suggestion is left on this thesis"


def test_a_passed_driver_date_closes_the_driver_and_a_passed_outcome_date_waits_for_the_analyst(
    tmp_path: Path,
) -> None:
    desk = _Desk(tmp_path, _NewsLLM())
    watch = desk.thesis(NVDA, "Rubin keeps its markets open.")
    gov, tender, budget = desk.prediction(watch, GOV, TENDER, BUDGET)
    cloud, keynote = desk.prediction(watch, CLOUD, KEYNOTE)
    foundry = desk.thesis(TSMC, "CoWoS capacity frees up.")
    (cowos,) = desk.prediction(foundry, COWOS)
    before = desk.context(watch)

    # An outcome can't be decided before its date has passed.
    for prediction in (gov, cloud):
        desk.refused("claim.outcome.decide", {"prediction_id": prediction, "verdict": "happened", "reason": "Early."})
    assert (_verdicts(desk.context(watch)), _history(desk.context(watch))) == (_verdicts(before), [])

    # The dates pass: only overdue open drivers close; outcomes wait and no status moves.
    desk.clock.now = datetime(2025, 5, 15, 9, 0, tzinfo=UTC)
    ontology_before = desk.ontology_rows()
    desk.worker().run_once()
    ctx = desk.context(watch)
    assert _verdicts(ctx) == {
        gov: "open", tender: "did_not_occur", budget: "open", cloud: "open", keynote: "did_not_occur",
    }
    assert {p.id: p.awaiting_decision for p in ctx["predictions"]} == {gov: True, cloud: False}
    assert ctx["thesis"].status == "candidate"
    assert sorted((h.driver_id, h.change, h.at[:10]) for h in ctx["history"]) == sorted(
        (driver, "did_not_occur", "2025-05-15") for driver in (tender, keynote)
    )
    assert _verdicts(desk.context(foundry)) == {cowos: "open"}
    assert _predictions(desk.context(foundry))[cowos].awaiting_decision is True
    assert _history(desk.context(foundry)) == [], "a passed outcome date decides nothing"
    assert desk.ontology_rows() == ontology_before

    client = desk.client()
    page = html.unescape(client.get(f"/thesis/{watch}").text)
    assert "data-awaiting-decision" in _tag(page, "data-prediction-id", gov)
    assert "data-awaiting-decision" not in _tag(page, "data-prediction-id", cloud)
    assert 'data-verdict="did_not_occur"' in _tag(page, "data-driver-id", tender)
    assert page.count('data-claim-kind="claim.outcome.decide"') == 1

    # A late report of a closed driver is still offered, and accepting it reopens the driver as occurred.
    assert desk.process(NOTE_3)["state"] == "succeeded"
    assert desk.llm.suggest_calls[-1]["offered"] == {gov, tender, budget, cloud, keynote}
    assert set(_suggestions(desk.context(watch))) == {(tender, E_REVIEW), (cloud, E_CLOUD)}
    desk.accept(watch, tender, E_REVIEW)
    ctx = desk.context(watch)
    assert (_drivers(ctx)[tender].verdict, _drivers(ctx)[tender].occurred_on) == ("occurred", "2025-04-08")
    assert (_verdicts(ctx)[gov], ctx["thesis"].status) == ("open", "candidate")
    desk.clock.advance(days=1)
    desk.worker().run_once()
    assert _verdicts(desk.context(watch))[tender] == "occurred", "a later pass does not close it again"

    # A closed driver does not block outcome evidence.
    desk.accept(watch, cloud, E_CLOUD)
    ctx = desk.context(watch)
    assert (_verdicts(ctx)[cloud], _verdicts(ctx)[keynote]) == ("happened", "did_not_occur")
    assert (_predictions(ctx)[cloud].verdict_on, ctx["thesis"].status) == ("2025-05-12", "in")

    # The analyst's decision on a passed outcome needs a reason, grades it, and moves the thesis as a link does.
    desk.refused("claim.outcome.decide", {"prediction_id": gov, "verdict": "happened", "reason": "  "})
    desk.claim("claim.outcome.decide", {
        "prediction_id": gov, "verdict": "happened", "reason": "The agency confirmed it by phone."})
    ctx = desk.context(watch)
    row = _predictions(ctx)[gov]
    assert (row.verdict, row.verdict_on, row.awaiting_decision) == ("happened", "2025-05-16", False)
    assert ctx["thesis"].status == "out" and ctx["thesis"].reason
    assert _history(ctx)[2:] == [
        (gov, tender, "link_accepted"), (gov, tender, "occurred"),
        (cloud, None, "link_accepted"), (cloud, None, "happened"), (cloud, None, "status"),
        (gov, None, "happened"), (gov, None, "status"),
    ]
    assert "The agency confirmed it by phone." in ctx["history"][-2].detail
    # Deciding that it did not happen grades it and moves nothing.
    desk.claim("claim.outcome.decide", {
        "prediction_id": cowos, "verdict": "did_not_happen", "reason": "Lead times stayed at five months."})
    ctx = desk.context(foundry)
    assert (_verdicts(ctx), ctx["thesis"].status) == ({cowos: "did_not_happen"}, "candidate")
    assert _predictions(ctx)[cowos].awaiting_decision is False
    assert _history(ctx) == [(cowos, None, "did_not_happen")]

    page = html.unescape(client.get(f"/thesis/{watch}").text)
    assert 'data-verdict="happened"' in _tag(page, "data-prediction-id", gov)
    assert 'data-verdict="occurred"' in _tag(page, "data-driver-id", tender)
    for text in (E_REVIEW, E_CLOUD, "2025-04-08", "2025-05-12", "2025-05-16", "The agency confirmed it by phone."):
        assert text in page, text
    assert "data-awaiting-decision" not in page and "claim.outcome.decide" not in page
    assert {kind for kind, _, _ in _unfinished_jobs(desk)} <= {"claim.outcome.decide"}, "only the refused decisions"


@pytest.mark.parametrize("case", ["suggestion call fails", "no prediction"])
def test_ingestion_and_consensus_are_unchanged_when_suggesting_fails_or_has_nothing_to_ask(
    tmp_path: Path, case: str,
) -> None:
    desk = _Desk(tmp_path, _NewsLLM(fail_suggestions=case == "suggestion call fails"))
    thesis = desk.thesis(NVDA, "Rubin extends NVIDIA's lead.")
    if case == "suggestion call fails":
        desk.prediction(thesis, CAPEX, SHIP)
    else:
        desk.prediction(desk.thesis(TSMC, "CoWoS capacity frees up."), COWOS)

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

    assert _suggestions(desk.context(thesis)) == {}
    if case == "suggestion call fails":
        assert desk.llm.suggest_calls, "the worker asked for links and the call failed"
        assert others, "the failed suggestion is a job of its own, not part of the process job"
        assert set(_verdicts(desk.context(thesis)).values()) == {"open"}
    else:
        assert desk.llm.suggest_calls == [], "no prediction on the company, so no suggestion call"
        assert others == [], "nothing to ask, so no suggestion job"


def _times_offered(desk: _Desk, event: str) -> int:
    return sum(event in call["event_names"] for call in desk.llm.suggest_calls)


def _submit_ingest(desk: _Desk, *, force: bool = False) -> None:
    desk.jobs.submit_operator("ingest", {
        "force": force, "rebuild_consensus": False, "data_dir": str(desk.settings.data_dir),
        "registry_path": str(desk.settings.registry_path),
    })


def _pass(desk: _Desk, path: str) -> None:
    """One worker pass on an ingestion path; a spooled `process` or `ingest` job is already queued."""
    desk.clock.advance(minutes=1)
    desk.worker().run_once(scan=path == "scan")


@pytest.mark.parametrize(("path", "die_at"), [
    pytest.param("scan", "", id="scan"),
    pytest.param("ingest", "", id="ingest"),
    pytest.param("scan", "consensus", id="scan-dies-in-consensus"),
    pytest.param("ingest", "consensus", id="ingest-dies-in-consensus"),
    pytest.param("process", "consensus", id="process-dies-in-consensus"),
    pytest.param("scan", NOTE_2, id="scan-dies-in-the-next-note"),
    pytest.param("ingest", NOTE_2, id="ingest-dies-in-the-next-note"),
])
def test_a_note_first_ingested_on_any_path_gets_its_suggestions_once(tmp_path: Path, path: str, die_at: str) -> None:
    desk = _Desk(tmp_path, _NewsLLM())
    assert desk.process(NOTE_4)["state"] == "succeeded"  # logged before any prediction exists
    bull = desk.thesis(NVDA, "Rubin extends NVIDIA's lead.")
    capex, ship, export = desk.prediction(bull, CAPEX, SHIP, EXPORT)
    expected = {(ship, E_SHIP), (capex, E_SHIP), (capex, E_CAPEX), (export, E_OFFICE)}
    notes = [NOTE_1]
    if path != "process":
        notes.append(NOTE_2)
        expected |= {(t, e) for t in (ship, capex) for e in (E_SHIP_AGAIN, E_SHIP_THIRD)}
    for note in notes:
        desk.edit_file(note, f"# {note}\n\nRubin news.\n")
    if path == "ingest":
        _submit_ingest(desk)
    elif path == "process":
        desk.jobs.request_processing(NOTE_1)

    if die_at:
        desk.llm.die_at = die_at
        with pytest.raises(_WorkerDied):
            _pass(desk, path)
        with desk.read() as db:
            assert db.get_note_state(NOTE_1) is not None, "the worker died after the note was logged"
        desk.clock.advance(days=1)  # its lease expires, and a new worker takes the job up
    _pass(desk, path)
    if die_at == NOTE_2:
        _pass(desk, "scan")  # a retried job may leave a note it never reached to the next scan

    assert desk.llm.extract_calls.count(NOTE_1) == 1
    assert _unfinished_jobs(desk) == []
    assert set(_suggestions(desk.context(bull))) == expected
    page = html.unescape(desk.client().get(f"/thesis/{bull}").text)
    assert E_CAPEX in page and 'data-claim-kind="claim.link.accept"' in page
    assert {event: _times_offered(desk, event) for note in notes for event, _ in EVENTS[note]} == {
        event: 1 for note in notes for event, _ in EVENTS[note]}

    # A logged note is not offered by a later scan, a forced ingest, or a reopen.
    calls = len(desk.llm.suggest_calls)
    _pass(desk, "scan")
    _submit_ingest(desk, force=True)
    _pass(desk, "ingest")
    with OntologyDB(desk.settings.db_path, embedding_dim=DIM, read_only=False):
        pass
    _pass(desk, "scan")
    assert len(desk.llm.suggest_calls) == calls
    assert _times_offered(desk, E_LATEST) == 0, "a note logged before the prediction is not a new one"
    assert set(_suggestions(desk.context(bull))) == expected

    # The suggestions are ordinary ones: accepting the outcome's grades it.
    desk.accept(bull, capex, E_CAPEX)
    ctx = desk.context(bull)
    assert (_verdicts(ctx)[capex], ctx["thesis"].status) == ("happened", "in")


def test_a_direct_status_edit_adds_one_dated_history_row_and_other_edits_add_none(tmp_path: Path) -> None:
    desk = _Desk(tmp_path, _NewsLLM())
    bull = desk.thesis(NVDA, "Rubin extends NVIDIA's lead.")
    (capex,) = desk.prediction(bull, CAPEX)
    assert desk.process(NOTE_1)["state"] == "succeeded"
    desk.accept(bull, capex, E_CAPEX)
    moved = [(capex, None, "link_accepted"), (capex, None, "happened"), (capex, None, "status")]
    assert _history(desk.context(bull)) == moved

    edits: list[tuple[str, str, datetime]] = []
    for status, reason in (("out", "The raise was a restatement."), ("candidate", "Waiting for the filing."),
                           ("in", "The filing confirms the raise.")):
        desk.claim("claim.thesis.edit", {"thesis_id": bull, "status": status, "reason": reason})
        edits.append((status, reason, desk.clock.now))
        # The page's form posts the whole thesis; with the status unchanged, no edit adds a row.
        for changes in (
            {"statement": f"Rubin extends NVIDIA's lead, {status}."},
            {"statement": "Rubin extends the lead.", "status": status, "reason": reason},
            {"reason": reason},
        ):
            desk.claim("claim.thesis.edit", {"thesis_id": bull, **changes})

    ctx = desk.context(bull)
    assert ctx["thesis"].status == "in"
    assert _history(ctx) == moved + [(None, None, "status")] * len(edits)
    for row, (_status, reason, at) in zip(ctx["history"][len(moved):], edits, strict=True):
        assert reason in row.detail and datetime.fromisoformat(row.at) == at
    page = html.unescape(desk.client().get(f"/thesis/{bull}").text)
    for _status, reason, _at in edits:
        assert reason in page, "a later edit leaves the earlier reason on the thesis's history"


def test_merging_or_deleting_a_linked_event_keeps_claim_links_consistent(tmp_path: Path) -> None:
    desk = _Desk(tmp_path, _NewsLLM())
    bull = desk.thesis(NVDA, "Rubin extends NVIDIA's lead.")
    capex, ship, export = desk.prediction(bull, CAPEX, SHIP, EXPORT)
    assert desk.process(NOTE_1)["state"] == "succeeded"
    desk.accept(bull, ship, E_SHIP)
    desk.accept(bull, capex, E_SHIP)
    shipped, raised, office = (desk.node_id(name) for name in (E_SHIP, E_CAPEX, E_OFFICE))

    with OntologyDB(desk.settings.db_path, embedding_dim=DIM, read_only=False) as db:
        for event_id in (office, shipped):  # a pending suggestion alone, and an accepted link
            with pytest.raises(sqlite3.IntegrityError):
                db.conn.execute("DELETE FROM nodes WHERE id = ?", (event_id,))
            db.conn.rollback()
        # The survivor holds a pending link to the same outcome; the loser's accepted one is kept.
        db.merge_node_into(shipped, raised)
        db.merge_node_into(office, raised)
        for table in [str(r[0]) for r in db.conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'claim_%'"
        )]:
            values = {value for row in db.conn.execute(f"SELECT * FROM {table}") for value in tuple(row)}
            assert not {shipped, office} & values, f"{table} still names a merged event"
        assert db.conn.execute("PRAGMA foreign_key_check").fetchall() == []
    ctx = desk.context(bull)
    assert _verdicts(ctx) == {capex: "happened", ship: "occurred", export: "open"}
    assert (_drivers(ctx)[ship].evidence_count, _predictions(ctx)[capex].evidence_count) == (1, 1)
    assert {(key[0], s.event_id) for key, s in _suggestions(ctx).items()} == {(export, raised)}


# --- Claim shapes of older databases

_OLD_THESES = """
CREATE TABLE claim_theses (
    id TEXT PRIMARY KEY, theme_id TEXT NOT NULL REFERENCES nodes(id),{company}
    statement TEXT NOT NULL, {status}created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
"""
_PHASE_1_DDL = _OLD_THESES.format(company="", status="") + """
CREATE TABLE claim_memberships (
    id TEXT PRIMARY KEY, thesis_id TEXT NOT NULL REFERENCES claim_theses(id) ON DELETE CASCADE,
    company_id TEXT NOT NULL REFERENCES nodes(id), status TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, UNIQUE (thesis_id, company_id)
);
CREATE TABLE claim_catalysts (
    id TEXT PRIMARY KEY, membership_id TEXT NOT NULL REFERENCES claim_memberships(id) ON DELETE CASCADE,
    event TEXT NOT NULL, by_date TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE claim_predictions (
    id TEXT PRIMARY KEY, catalyst_id TEXT NOT NULL REFERENCES claim_catalysts(id) ON DELETE CASCADE,
    direction TEXT NOT NULL CHECK(direction IN ('entry', 'exit')), expected_effect TEXT NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
"""
_ONE_EVENT_DDL = _OLD_THESES.format(
    company=" company_id TEXT NOT NULL REFERENCES nodes(id),",
    status="status TEXT NOT NULL DEFAULT 'candidate', reason TEXT NOT NULL DEFAULT '', ",
) + """
CREATE TABLE claim_catalysts (
    id TEXT PRIMARY KEY, thesis_id TEXT NOT NULL REFERENCES claim_theses(id) ON DELETE CASCADE,
    event TEXT NOT NULL, by_date TEXT NOT NULL, polarity TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
    outcome TEXT NOT NULL, occurred TEXT NOT NULL DEFAULT 'open', event_id TEXT REFERENCES nodes(id),
    followed TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE claim_links (
    id TEXT PRIMARY KEY, catalyst_id TEXT NOT NULL REFERENCES claim_catalysts(id) ON DELETE CASCADE,
    event_id TEXT NOT NULL REFERENCES nodes(id), role TEXT NOT NULL CHECK(role IN ('occurred', 'followed',
    'did_not_follow')), state TEXT NOT NULL DEFAULT 'suggested', reason TEXT NOT NULL DEFAULT '',
    same_as_event_id TEXT REFERENCES nodes(id), created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    UNIQUE (catalyst_id, event_id, role)
);
CREATE TABLE claim_history (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, thesis_id TEXT NOT NULL REFERENCES claim_theses(id) ON DELETE CASCADE,
    catalyst_id TEXT, at TEXT NOT NULL, change TEXT NOT NULL CHECK(change IN ('link_accepted',
    'link_rejected', 'occurred', 'did_not_occur', 'followed', 'did_not_follow', 'status')),
    detail TEXT NOT NULL DEFAULT ''
);
"""
_PHASE_1_ROWS = (
    "INSERT INTO claim_theses VALUES ('old_thesis', '{theme}', 'Old thesis.', 'now', 'now')",
    "INSERT INTO claim_memberships VALUES ('old_member', 'old_thesis', '{company}', 'in', 'Ships.', 'now', 'now')",
)
_ONE_EVENT_ROWS = (
    "INSERT INTO claim_theses VALUES ('old_thesis', '{theme}', '{company}', 'Old thesis.', 'candidate', '', 'now', 'now')",
    "INSERT INTO claim_catalysts VALUES ('old_catalyst', 'old_thesis', 'It ships.', '2025-04-10', 'support', 'Why.', "
    "'It sells.', 'open', NULL, 'open', 'now', 'now')",
    "INSERT INTO claim_history (thesis_id, catalyst_id, at, change) VALUES ('old_thesis', 'old_catalyst', 'now', 'status')",
)


def _claim_dump(path: Path) -> dict[str, tuple[str, list[tuple[Any, ...]]]]:
    """Each claim table's definition and rows."""
    conn = sqlite3.connect(path)
    try:
        return {str(name): (str(sql), conn.execute(f"SELECT * FROM {name} ORDER BY 1").fetchall()) for name, sql in
                conn.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name LIKE 'claim_%'").fetchall()}
    finally:
        conn.close()


def _give_old_claims(desk: _Desk, ddl: str, rows: tuple[str, ...]) -> None:
    ids = {"theme": desk.node_id(THEME), "company": desk.node_id(NVDA)}
    conn = sqlite3.connect(desk.settings.db_path)
    try:
        for (name,) in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'claim_%'"
        ).fetchall():
            conn.execute(f"DROP TABLE {name}")
        conn.executescript(ddl)
        for row in rows:
            conn.execute(row.format(**ids))
        conn.commit()
    finally:
        conn.close()


@pytest.mark.parametrize("ddl", [pytest.param(_PHASE_1_DDL, id="phase-1"), pytest.param(_ONE_EVENT_DDL, id="one-event")])
def test_opening_empty_old_claim_tables_gives_the_new_shape_which_reopening_keeps(tmp_path: Path, ddl: str) -> None:
    desk = _Desk(tmp_path, _NewsLLM())
    _give_old_claims(desk, ddl, ())
    bull = desk.thesis(NVDA, "Rubin extends NVIDIA's lead.")
    capex, ship = desk.prediction(bull, CAPEX, SHIP)
    assert desk.process(NOTE_1)["state"] == "succeeded"
    desk.accept(bull, ship, E_SHIP)
    desk.accept(bull, capex, E_CAPEX)

    kept = _claim_dump(desk.settings.db_path)
    assert sum(len(rows) for _, rows in kept.values()) > 0
    for _ in range(2):
        with OntologyDB(desk.settings.db_path, embedding_dim=DIM, read_only=False):
            pass
    assert _claim_dump(desk.settings.db_path) == kept, "reopening the new shape changes no claim"
    assert _verdicts(desk.context(bull)) == {capex: "happened", ship: "occurred"}


@pytest.mark.parametrize(("ddl", "rows"), [
    pytest.param(_PHASE_1_DDL, _PHASE_1_ROWS, id="phase-1"),
    pytest.param(_ONE_EVENT_DDL, _ONE_EVENT_ROWS, id="one-event"),
    pytest.param(_ONE_EVENT_DDL, _ONE_EVENT_ROWS[:1], id="one-event-thesis-only"),
])
def test_opening_old_claim_tables_that_hold_a_row_refuses_and_drops_nothing(
    tmp_path: Path, ddl: str, rows: tuple[str, ...],
) -> None:
    desk = _Desk(tmp_path, _NewsLLM())
    _give_old_claims(desk, ddl, rows)
    held = _claim_dump(desk.settings.db_path)
    with pytest.raises(Exception, match=r"(?i)claim"):
        with OntologyDB(desk.settings.db_path, embedding_dim=DIM, read_only=False):
            pass
    assert _claim_dump(desk.settings.db_path) == held


# --- Ingested notes are final


def _note_events(desk: _Desk, note: str) -> dict[str, list[str]]:
    """Every event node named in the note's script, by name, with the IDs stored under that name."""
    with desk.read() as db:
        return {name: sorted(str(r[0]) for r in db.conn.execute(
            "SELECT id FROM nodes WHERE node_type = 'event' AND name = ?", (name,)))
            for name, _day in EVENTS[note]}


def _claim_state(desk: _Desk, thesis_id: str) -> tuple[Any, ...]:
    ctx = desk.context(thesis_id)
    return _verdicts(ctx), {k: v.id for k, v in _suggestions(ctx).items()}, _claim_dump(desk.settings.db_path)


def _note_state(desk: _Desk, note: str) -> dict[str, Any]:
    with desk.read() as db:
        state = db.get_note_state(note)
        log = db.get_ingestion_log()
    assert state is not None, f"{note} keeps its ingestion log entry"
    assert log[note].get("disk_state") == state.get("disk_state")
    return {**state, "has_changes": has_changes(desk.settings.data_dir, log)}


def _note_entity_names(desk: _Desk, note: str) -> list[str]:
    with desk.read() as db:
        state = db.get_note_state(note)
        assert state is not None
        return sorted(node.name for node in db.list_note_entities(state["doc_id"]))


def _reader(client: TestClient, note: str) -> tuple[int, str]:
    response = client.get("/catalog", params={"file": note})
    return response.status_code, html.unescape(response.text)


def _catalog_state(client: TestClient, note: str) -> str:
    """How the catalog's list of all notes marks the note: "changed", "missing", "" for neither, or
    "not listed"."""
    response = client.get("/catalog", params={"view": "all"})
    assert response.status_code == 200
    rows = [row.split("</tr>")[0] for row in html.unescape(response.text).split("<tr")[1:]]
    rows = [row for row in rows if re.search(rf"file={re.escape(note)}\b", row)]
    if not rows:
        return "not listed"
    (row,) = rows
    marks = re.findall(r'data-note-state="(\w+)"', row)
    assert len(marks) <= 1, marks
    return marks[0] if marks else ""


def _force(desk: _Desk) -> None:
    desk.clock.advance(minutes=1)
    ref = desk.jobs.submit_operator("ingest", {
        "force": True, "rebuild_consensus": False, "data_dir": str(desk.settings.data_dir),
        "registry_path": str(desk.settings.registry_path),
    })
    desk.drain()
    status = desk.jobs.get_status(ref.job_id)
    assert status["state"] == "succeeded", status


def _make_old(desk: _Desk, *notes: str) -> None:
    """Put the notes' log rows as they were before entity membership was recorded."""
    conn = sqlite3.connect(desk.settings.db_path)
    try:
        for note in notes:
            conn.execute("DELETE FROM note_entities WHERE doc_id = (SELECT doc_id FROM ingestion_log WHERE "
                         "file_path = ?)", (note,))
            conn.execute("UPDATE ingestion_log SET entities_recorded = 0 WHERE file_path = ?", (note,))
        conn.commit()
    finally:
        conn.close()


def _rows(desk: _Desk) -> dict[str, list[tuple[Any, ...]]]:
    conn = sqlite3.connect(desk.settings.db_path)
    try:
        return {table: conn.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall()
                for table in ("ingestion_log", "note_entities", "nodes", "edges", "pending_edges")}
    finally:
        conn.close()


def _open(desk: _Desk) -> None:
    with OntologyDB(desk.settings.db_path, embedding_dim=DIM, read_only=False):
        pass


AGES = pytest.mark.parametrize("old", [False, True], ids=["recorded", "old"])


def _linked_note(tmp_path: Path, old: bool) -> tuple[
    _Desk, str, list[str], dict[str, list[str]], tuple[Any, ...], dict[str, Any], TestClient,
]:
    """A processed NOTE_1 with accepted links and a pending suggestion on its events."""
    desk = _Desk(tmp_path, _NewsLLM())
    bull = desk.thesis(NVDA, "Rubin extends NVIDIA's lead.")
    targets = desk.prediction(bull, CAPEX, SHIP)
    first = desk.process(NOTE_1)
    assert first["state"] == "succeeded", first
    desk.accept(bull, targets[1], E_SHIP)
    assert (targets[0], E_CAPEX) in _suggestions(desk.context(bull)), "a suggestion stays pending"
    if old:
        _make_old(desk, SEED, NOTE_1)
    events = _note_events(desk, NOTE_1)
    assert all(len(ids) == 1 for ids in events.values()), events
    claims = _claim_state(desk, bull)
    return desk, bull, targets, events, claims, _note_state(desk, NOTE_1), desk.client()


@AGES
def test_an_ingested_note_keeps_its_facts_and_claim_links_when_its_file_changes(tmp_path: Path, old: bool) -> None:
    desk, bull, _targets, events, claims, recorded, client = _linked_note(tmp_path, old)

    # The file changes on disk: Process and a scan keep the original facts and flag the note.
    desk.edit_file(NOTE_1)
    desk.clock.advance(minutes=1)
    edited = desk.jobs.request_processing(NOTE_1)
    desk.drain()
    status = desk.jobs.get_status(edited.job_id)
    assert status["state"] == "succeeded", status
    desk.worker().run_once()
    assert desk.llm.extract_calls.count(NOTE_1) == 1, "an ingested note is never extracted again"
    assert _note_events(desk, NOTE_1) == events
    assert _claim_state(desk, bull) == claims, "links, suggestions and verdicts survive the edit"
    state = _note_state(desk, NOTE_1)
    assert (state["disk_state"], state["content_hash"], state["doc_id"]) == (
        "changed", recorded["content_hash"], recorded["doc_id"],
    )
    assert state["has_changes"] is False, "a recorded changed note does not keep the scan busy"
    assert _unfinished_jobs(desk) == []
    status_code, page = _reader(client, NOTE_1)
    assert status_code == 200 and 'data-note-state="changed"' in page and NVDA in page
    assert _catalog_state(client, NOTE_1) == "changed"

    # A new unrelated note still ingests.
    desk.edit_file(NOTE_4, "# nvda_4.md\n\nBenchmarks.\n")
    desk.clock.advance(minutes=1)
    desk.worker().run_once()
    assert len(_note_events(desk, NOTE_4)[E_LATEST]) == 1
    assert _note_state(desk, NOTE_4)["disk_state"] == "current"
    status_code, page = _reader(client, NOTE_4)
    assert status_code == 200 and 'data-note-state="changed"' not in page and 'data-note-state="missing"' not in page
    assert _catalog_state(client, NOTE_4) == ""


@AGES
def test_an_ingested_note_keeps_its_facts_and_claim_links_when_its_file_is_deleted(tmp_path: Path, old: bool) -> None:
    desk, bull, targets, events, claims, recorded, client = _linked_note(tmp_path, old)

    # The file is deleted: its facts stay, the note is recorded missing, and later notes ingest.
    (desk.settings.data_dir / NOTE_1).unlink()
    desk.clock.advance(minutes=1)
    desk.worker().run_once()
    assert _unfinished_jobs(desk) == [], "a deleted linked note fails no job and blocks no scan"
    assert _note_events(desk, NOTE_1) == events
    assert _claim_state(desk, bull) == claims, "links, suggestions and verdicts survive the delete"
    state = _note_state(desk, NOTE_1)
    assert (state["disk_state"], state["doc_id"]) == ("missing", recorded["doc_id"])
    assert state["has_changes"] is False, "a recorded missing note does not keep the scan busy"
    status_code, page = _reader(client, NOTE_1)
    assert status_code == 200 and 'data-note-state="missing"' in page and NVDA in page
    assert _catalog_state(client, NOTE_1) == "missing"

    desk.edit_file(NOTE_4, "# nvda_4.md\n\nBenchmarks.\n")
    desk.clock.advance(minutes=1)
    desk.worker().run_once()
    assert len(_note_events(desk, NOTE_4)[E_LATEST]) == 1
    assert _unfinished_jobs(desk) == []

    # The pending suggestion on the deleted note's event is still usable.
    desk.accept(bull, targets[0], E_CAPEX)
    assert _verdicts(desk.context(bull))[targets[0]] == "happened"


def test_an_old_note_is_final_when_its_file_changes_or_is_deleted_and_ingest_force_skips_it(tmp_path: Path) -> None:
    desk = _Desk(tmp_path, _NewsLLM())
    for note in (NOTE_1, NOTE_2, NOTE_3):
        assert desk.process(note)["state"] == "succeeded"
    recorded = {note: _note_state(desk, note) for note in (NOTE_1, NOTE_2, NOTE_3)}
    facts = [_note_events(desk, note) for note in recorded]
    _make_old(desk, SEED, NOTE_1, NOTE_2, NOTE_3)

    desk.edit_file(NOTE_1)
    (desk.settings.data_dir / NOTE_2).unlink()
    desk.clock.advance(minutes=1)
    desk.worker().run_once()
    _force(desk)
    assert [desk.llm.extract_calls.count(note) for note in (SEED, NOTE_1, NOTE_2, NOTE_3)] == [1, 1, 1, 1], (
        "a note with a log entry is never extracted again"
    )
    assert [_note_events(desk, note) for note in recorded] == facts
    states = {note: _note_state(desk, note) for note in recorded}
    assert {note: s["disk_state"] for note, s in states.items()} == {
        NOTE_1: "changed", NOTE_2: "missing", NOTE_3: "current"}
    for note, state in states.items():
        assert (state["doc_id"], state["content_hash"]) == (recorded[note]["doc_id"], recorded[note]["content_hash"])
    assert _unfinished_jobs(desk) == []
    client = desk.client()
    for note, marker in ((NOTE_1, "changed"), (NOTE_2, "missing"), (NOTE_3, "")):
        status_code, page = _reader(client, note)
        assert (status_code, re.findall(r'data-note-state="(\w+)"', page)) == (200, [marker] if marker else []), note
        assert NVDA in page
        assert _catalog_state(client, note) == marker


def test_the_catalog_shows_changed_and_missing_notes(tmp_path: Path) -> None:
    desk = _Desk(tmp_path, _NewsLLM())
    for note in (NOTE_1, NOTE_2):
        assert desk.process(note)["state"] == "succeeded"
    client = desk.client()
    assert [_catalog_state(client, note) for note in (SEED, NOTE_1, NOTE_2)] == ["", "", ""]
    desk.edit_file(NOTE_1)
    (desk.settings.data_dir / NOTE_2).unlink()
    desk.clock.advance(minutes=1)
    desk.worker().run_once()
    assert [_catalog_state(client, note) for note in (SEED, NOTE_1, NOTE_2)] == ["", "changed", "missing"]


def test_a_writable_open_rebuilds_an_old_notes_entity_list_and_makes_it_correctable(tmp_path: Path) -> None:
    desk = _Desk(tmp_path, _NewsLLM())
    for note in (NOTE_1, NOTE_2, NOTE_3):
        assert desk.process(note)["state"] == "succeeded"
    doc_id = _note_state(desk, NOTE_1)["doc_id"]
    tsmc, amd, event = desk.node_id(TSMC), desk.node_id(AMD), desk.node_id(E_OFFICE)
    _make_old(desk, NOTE_1, NOTE_2)
    conn = sqlite3.connect(desk.settings.db_path)
    try:
        # A held edge to TSMC is the note's own; a synthesized edge to AMD is not.
        conn.execute("INSERT INTO pending_edges VALUES ('held', ?, ?, 'UNREVIEWED_RELATION', '{}', ?, '2025-01-01')",
                     (event, tsmc, doc_id))
        conn.execute("INSERT INTO edges VALUES ('synth', ?, ?, 'ABOUT', '{\"basis\": \"synthesized\"}', ?, "
                     "'2025-01-01')", (event, amd, doc_id))
        # Recorded lists an analyst has already corrected: one shortened, one emptied.
        conn.execute("DELETE FROM note_entities WHERE entity_id = ? AND doc_id = (SELECT doc_id FROM ingestion_log "
                     "WHERE file_path = ?)", (tsmc, SEED))
        conn.execute("DELETE FROM note_entities WHERE doc_id = (SELECT doc_id FROM ingestion_log WHERE file_path = ?)",
                     (NOTE_3,))
        conn.commit()
    finally:
        conn.close()
    before = _rows(desk)
    extractions = list(desk.llm.extract_calls)

    _open(desk)
    assert _note_entity_names(desk, NOTE_1) == [NVDA, TSMC], "entity endpoints of its own and held edges, no others"
    assert _note_entity_names(desk, NOTE_2) == [NVDA]
    assert _note_entity_names(desk, SEED) == [AMD, NVDA], "a recorded list is never altered"
    assert _note_entity_names(desk, NOTE_3) == [], "a recorded empty list is never altered"
    rebuilt = _rows(desk)
    assert {t: rebuilt[t] for t in ("nodes", "edges", "pending_edges")} == {
        t: before[t] for t in ("nodes", "edges", "pending_edges")}
    _open(desk)
    assert _rows(desk) == rebuilt, "reopening changes nothing"

    # The reader shows it as extracted, and entity and relationship corrections apply without an extraction.
    status_code, page = _reader(desk.client(), NOTE_1)
    assert status_code == 200 and 'data-note-status="extracted"' in page and 'data-note-state="' not in page
    state = _note_state(desk, NOTE_1)
    for kind, entity in (("note.entity.delete", tsmc), ("note.entity.add", amd)):
        desk.clock.advance(minutes=1)
        ref = desk.jobs.submit_correction(kind, NOTE_1, {"entity_id": entity, "expected_hash": state["content_hash"]})
        desk.drain()
        assert desk.jobs.get_status(ref.job_id)["state"] == "succeeded", (kind, desk.jobs.get_status(ref.job_id))
    with desk.read() as db:
        edge = next(e for e in db.list_note_edges(doc_id) if e["from_id"] == event and e["edge_id"] != "synth")
        reviewed = review_note_correction(
            db, desk.settings.data_dir.resolve() / NOTE_1, desk.settings.data_dir, kind="relationship_delete",
            changes={}, edge_id=edge["edge_id"],
        )
    desk.clock.advance(minutes=1)
    ref = desk.jobs.submit_correction("note.ontology.correction", NOTE_1, reviewed)
    desk.drain()
    assert desk.jobs.get_status(ref.job_id)["state"] == "succeeded", desk.jobs.get_status(ref.job_id)
    with desk.read() as db:
        assert edge["edge_id"] not in {e["edge_id"] for e in db.list_note_edges(doc_id)}
    _open(desk)
    assert _note_entity_names(desk, NOTE_1) == [AMD, NVDA], "a correction survives the next open"
    assert desk.llm.extract_calls == extractions


@AGES
def test_a_correction_on_a_changed_note_says_to_save_a_new_note(tmp_path: Path, old: bool) -> None:
    desk = _Desk(tmp_path, _NewsLLM())
    assert desk.process(NOTE_1)["state"] == "succeeded"
    if old:
        _make_old(desk, NOTE_1)
        _open(desk)
    state = _note_state(desk, NOTE_1)
    with desk.read() as db:
        edge = db.list_note_edges(state["doc_id"])[0]
    desk.edit_file(NOTE_1)
    changes = {"from_id": edge["from_id"], "relation": edge["relation"], "to_id": edge["to_id"]}

    with desk.read() as db, pytest.raises(ServiceError, match=r"(?i)new note") as refused:
        review_note_correction(
            db, desk.settings.data_dir.resolve() / NOTE_1, desk.settings.data_dir,
            kind="relationship_delete", changes={}, edge_id=edge["edge_id"],
        )
    assert refused.value.code == "conflict"

    client = desk.client()
    for url, payload in (
        ("/api/notes/relationship", {"edge_id": edge["edge_id"], "changes": changes}),
        ("/api/notes/relationship/add", {"changes": changes}),
        ("/api/notes/relationship/delete", {"edge_id": edge["edge_id"]}),
    ):
        response = client.post(url, json={"file": NOTE_1, "expected_hash": state["content_hash"], **payload})
        assert response.status_code == 409, (url, response.text)
        assert "new note" in response.json()["detail"].lower(), (url, response.text)
    ref = desk.jobs.submit_correction("note.entity.add", NOTE_1, {
        "entity_id": desk.node_id(TSMC), "expected_hash": state["content_hash"]})
    desk.drain()
    status = desk.jobs.get_status(ref.job_id)
    assert status["state"] == "failed" and "new note" in str(status["error"]).lower(), status


def test_ingest_force_skips_ingested_notes_and_new_and_moved_notes_behave_as_before(tmp_path: Path) -> None:
    desk = _Desk(tmp_path, _NewsLLM())
    assert desk.process(NOTE_1)["state"] == "succeeded"
    events = _note_events(desk, NOTE_1)
    (desk.settings.data_dir / NOTE_2).write_text("# nvda_2.md\n\nMore Rubin news.\n", encoding="utf-8")

    _force(desk)
    assert desk.llm.extract_calls.count(SEED) == 1 and desk.llm.extract_calls.count(NOTE_1) == 1, (
        "ingest --force never re-extracts a fully ingested note", desk.llm.extract_calls,
    )
    assert desk.llm.extract_calls.count(NOTE_2) == 1, "a new note still ingests under --force"
    assert _note_events(desk, NOTE_1) == events
    assert _note_state(desk, NOTE_2)["disk_state"] == "current"

    # A moved note is relinked: same doc, new path, not changed, missing, or re-extracted.
    doc_id = _note_state(desk, NOTE_2)["doc_id"]
    moved = "moved/" + NOTE_2
    (desk.settings.data_dir / "moved").mkdir()
    (desk.settings.data_dir / NOTE_2).rename(desk.settings.data_dir / moved)
    desk.clock.advance(minutes=1)
    desk.worker().run_once()
    with desk.read() as db:
        assert db.get_note_state(NOTE_2) is None, "the old path is not left behind as a missing note"
    state = _note_state(desk, moved)
    assert (state["doc_id"], state["disk_state"], state["has_changes"]) == (doc_id, "current", False)
    assert desk.llm.extract_calls.count(NOTE_2) == 1
    assert _unfinished_jobs(desk) == []
