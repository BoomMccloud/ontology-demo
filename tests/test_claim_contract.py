"""The claim layer keeps the data contract: PMs match events, weigh evidence, grade and settle.

Ledger: docs/proposals/claim-contract.md. The contract is Part 2 of the data-model blob and the
questions blob its Frame names. A thesis holds catalysts. Each has one watched event (C4), one
expected outcome (C5) and evidence (C6). Everything here runs through the worker with a fake LLM and
reads back through read-only contexts and `GET /thesis/{id}`. Page dates use the real day unless the demo and
test day `ONTOLOGY_TODAY` is set, then that day; unset, a date in 2025 has passed on a page and one in 2999 has not.

Interface these witnesses fix:
  - The only claim kinds, through `ProcessingService.submit_claim`:
      `claim.thesis.add`     {theme_id, company_ids, statement, sentiment ("positive" | "negative")}  result {"thesis_ids"}; always Open
      `claim.thesis.reword`  {thesis_id, statement}
      `claim.thesis.settle`  {thesis_id, status ("accept" | "reject"), reason}
      `claim.thesis.reopen`  {thesis_id, reason}
      `claim.thesis.remove`  {thesis_id}
      `claim.catalyst.add`   {thesis_id, event, by_date, polarity ("support" | "detract"), outcome,
                              settle_by, reason}                     result {"catalyst_id"}
          Optionally a measurable test: metric, period_start, period_end, operator, threshold and currency.
      `claim.catalyst.remove`    {catalyst_id}, while Waiting
      `claim.event.match`        {catalyst_id, event_id}
      `claim.event.did_not_occur` {catalyst_id}
      `claim.prediction.grade`   {catalyst_id, followed ("followed" | "did_not_follow" | "open"), node_ids}
          On a Waiting prediction: `followed` or `did_not_follow`, with the records that show it, or by
          hand with `node_ids` empty. Each record is stored as evidence that agrees with the grade.
          On a graded one, only while a New linked event disagrees: the same value keeps the grade, the
          other one changes it, `open` puts it back to waiting; `node_ids` is empty and no polarity
          changes. Every grade takes in the catalyst's New evidence.
      `claim.evidence.link`  {thesis_id, catalyst_id (None for the thesis itself), node_id,
                              polarity ("supports" | "contradicts")}; a record already linked there is refused
      `claim.evidence.confirm` / `claim.evidence.remove` {thesis_id, catalyst_id, node_id}
    A refused write raises `ServiceError` at submission or fails its job, as `invalid` or `not_found`,
    and leaves every claim row as it was. Days are the worker clock's: a catalyst's `created_at` is its
    time, and a date has passed on the day after it. Did not occur reads `ONTOLOGY_TODAY` when set; timestamps
    stay the worker clock's.
  - Tables `claim_theses` (main's columns plus `sentiment`), `claim_catalysts` (main's plus `settle_by` and the test) and
    `claim_evidence(thesis_id, catalyst_id, node_id, polarity, basis)`, and no other `claim_*` table.
  - LLM: `suggest_evidence(*, theses, records, **context) -> EvidenceSuggestions`, in place of
    `suggest_catalyst_links`. `theses` lists every Open thesis of the companies the note's records are
    about, each a mapping or object with `id`, `statement` and `catalysts`, which hold at least the
    ones whose event occurred, each with `id` and `outcome`. `records` lists the note's records that can
    be thesis evidence, each with `id` and `name`. Other fields and keyword arguments are free.
    `stock_ontology.models.EvidenceSuggestions(links=[EvidenceSuggestion(thesis_id=..., catalyst_id=...
    or None, node_id=..., polarity=...)])`; no other field is required. No call is made, and no job
    queued, with no such thesis or no such record. A link that names a thesis, catalyst or record not
    offered, a catalyst of another thesis, or a record about another company is dropped. One that names
    a catalyst of its own thesis that can't take the record is never stored on that catalyst.
  - The worker queues `catalyst.suggest` itself when a note is first ingested on any path, as before,
    and has no `catalyst.window` kind.
  - `build_thesis_context(...)`: `ctx["thesis"]` as before; `ctx["evidence"]`, the thesis's own; and
    `ctx["catalysts"]` rows: `.id`, `.event`, `.by_date`, `.polarity`, `.outcome`, `.settle_by`,
    `.reason`, `.occurred`, `.followed`, `.event_id`, `.event_name`, `.event_date`, `.past_due` (Waiting
    past its by date), `.past_settle_by` (occurred, ungraded, past its settle by), `.by_hand` (graded,
    and no linked record agrees) and `.evidence`. Evidence rows: `.node_id`, `.name`, `.date`,
    `.polarity`, `.basis`.
  - `GET /thesis/{id}`: one tag per catalyst carries `data-catalyst-id`, `data-occurred`,
    `data-followed` and, when true, `data-past-due`, `data-past-settle-by` and `data-by-hand`. One tag
    per evidence row carries `data-evidence-node`, `data-polarity` and `data-basis`. Actions are
    `<form data-claim-kind="...">`, those about one catalyst with `name="catalyst_id" value="<id>"`, and
    are present only in a state that allows them. A match form offers each eligible event as
    `value="<event id>"` and nothing ineligible. Labels are the contract's fixed words.
"""

from __future__ import annotations

import html
import re
import shutil
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from web_support import DIM, FakeWebLLM, unit_vec

from stock_ontology.config import Settings
from stock_ontology.db import OntologyDB
from stock_ontology.db.schema import LegacyClaimRowsError
from stock_ontology.models import (
    ConsensusSynthesis,
    ExtractedEdge,
    ExtractedEntity,
    ExtractedEvent,
    ExtractedTheme,
    ExtractedView,
    ExtractionResult,
    FacetKV,
    Node,
)
from stock_ontology.registry import load_registry
from stock_ontology.services.errors import ServiceError
from stock_ontology.services.processing import JOB_KINDS, ProcessingService, process_job_id
from stock_ontology.web import create_app
from stock_ontology.worker import Worker

THEME = "AI Data Center Power Bottleneck"
NVDA = "NVIDIA"
TSMC = "TSMC"
SEED = "seed.md"
SHIPPED_REGISTRY = Path(__file__).resolve().parents[1] / "ontology_registry.json"
CONSENSUS = "Rubin demand is broadening across hyperscalers."
FAR = "2999-12-31"
VIEW_TYPES = ("analyst_report", "rumor", "pm_view")
CLAIM_KINDS = {f"claim.{kind}" for kind in (
    "thesis.add", "thesis.reword", "thesis.settle", "thesis.reopen", "thesis.remove", "catalyst.add",
    "catalyst.remove", "event.match", "event.did_not_occur", "prediction.grade", "evidence.link",
    "evidence.confirm", "evidence.remove",
)}


@dataclass(frozen=True)
class _Record:
    name: str
    kind: str  # an event_type or a view_type
    day: str | None
    status: str = "occurred"
    about: str = NVDA


# The catalysts below are added on 2025-03-01 with a by date of 2025-04-10, unless a test says otherwise.
ADDED = "2025-03-01"
BY = "2025-04-10"
SETTLE = "2025-06-30"
NEWS = "Rubin racks reach three hyperscalers"
EARNINGS = "NVIDIA reports its first Rubin quarter"
MEETING = "NVIDIA hosts its Rubin supplier day"
NEWS_2 = "A fourth hyperscaler receives Rubin racks"
DAY_BEFORE = "Rubin racks leave the plant"
DAY_AFTER = "Rubin racks reach a fifth hyperscaler"
FACT = "Rack power draw measured at a customer site"
WATCH_EVENT = "Rubin general availability date"
RUMORED = "Racks rumored at a sixth hyperscaler"
UPCOMING = "Racks due at a seventh hyperscaler"
UNDATED = "Racks reach an eighth hyperscaler"
OTHER = "TSMC opens a packaging line"
REPORT = "Broker lifts Rubin estimates"
CHECK = "Suppliers see Rubin pull-in"
RUMOR = "Chat says a Rubin order was cut"
OWN = "Our own read of Rubin demand"
UNDATED_VIEW = "Broker repeats its Rubin call"
OTHER_VIEW = "Broker lifts TSMC estimates"
EARLY_VIEW = "Broker previews Rubin shipments"
TYPES = "types.md"
VIEWS = "views.md"
LATER = "later.md"
E_GUIDE = "Hyperscalers raise capex guidance on Rubin"
E_CUT = "A hyperscaler trims capex guidance"
V_CUT = "Channel hears of trimmed guidance"
E_LAST = "NVIDIA publishes Rubin benchmark results"
NOTES: dict[str, list[_Record]] = {
    TYPES: [
        _Record(NEWS, "news", ADDED), _Record(EARNINGS, "earnings", BY), _Record(MEETING, "meeting", "2025-03-20"),
        _Record(NEWS_2, "news", "2025-03-21"), _Record(DAY_BEFORE, "news", "2025-02-28"),
        _Record(DAY_AFTER, "news", "2025-04-11"), _Record(FACT, "meeting", "2025-03-20"),
        _Record(WATCH_EVENT, "news", "2025-03-20"), _Record(RUMORED, "news", "2025-03-20", "rumored"),
        _Record(UPCOMING, "news", "2025-03-20", "upcoming"), _Record(UNDATED, "news", None),
        _Record(OTHER, "news", "2025-03-20", about=TSMC),
    ],
    VIEWS: [
        _Record(REPORT, "analyst_report", "2025-03-20"), _Record(CHECK, "meeting", "2025-03-21"),
        _Record(RUMOR, "rumor", "2025-03-22"), _Record(OWN, "pm_view", "2025-03-22"),
        _Record(UNDATED_VIEW, "analyst_report", None), _Record(OTHER_VIEW, "analyst_report", "2025-03-22", about=TSMC),
        _Record(EARLY_VIEW, "analyst_report", "2025-03-19"),
    ],
    LATER: [
        _Record(E_GUIDE, "news", "2025-03-25"), _Record(E_CUT, "news", "2025-03-26"),
        _Record(V_CUT, "meeting", "2025-03-26"),
    ],
    "last.md": [_Record(E_LAST, "news", "2025-03-28")],
    "internal.md": [_Record("Our take after the supplier day", "pm_view", "2025-03-28"),
                    _Record("A report with no day", "analyst_report", None),
                    _Record("A tape-out is expected", "news", "2025-03-28", "upcoming")],
}

BULL = "Rubin extends NVIDIA's lead."
BEAR = "Rivals close the gap on Rubin."


def _catalyst(outcome: str = "Data center revenue beats", *, polarity: str = "support", by: str = BY,
              settle: str = SETTLE) -> dict[str, str]:
    return {"event": f"Watched before: {outcome}", "by_date": by, "polarity": polarity, "outcome": outcome,
            "settle_by": settle, "reason": f"Why it matters: {outcome}"}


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

    def to(self, day: str) -> None:
        self.now = datetime.fromisoformat(f"{day}T09:00:00+00:00")


class _NewsLLM:
    """Offline fake: scripted extraction per note, a fixed consensus, and scripted evidence suggestions."""

    model_name = "fake-claims"

    def __init__(self) -> None:
        self.fail_suggestions = False
        self.die_at = ""  # "consensus", or the name of a note whose extraction the worker dies in
        self.notes = dict(NOTES)
        # Record name -> [(a thesis's statement or a catalyst's outcome, polarity)]
        self.script: dict[str, list[tuple[str, str]]] = {}
        # Links answered whatever was offered: (thesis ID, catalyst ID, record name, polarity).
        self.stray: list[tuple[str, str | None, str, str]] = []
        self.lookup: Callable[[str], str] = str
        self.suggest_calls: list[dict[str, Any]] = []
        self.consensus_calls: list[str] = []
        self.extract_calls: list[str] = []

    def format_chain_summary(self) -> str:
        return "fake"

    def close(self) -> None:
        return None

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [unit_vec(0) for _ in texts]

    def _die(self, point: str) -> None:
        if self.die_at == point:
            self.die_at = ""
            raise _WorkerDied

    def extract_document(self, *, source_meta: dict[str, Any], **_: Any) -> ExtractionResult:
        name = Path(str(source_meta["file_path"])).name
        self.extract_calls.append(name)
        self._die(name)
        companies = [
            ExtractedEntity(temp_id=f"e_{key}", name=company, summary=f"{company}, a chip company.", aliases=[key],
                            entity_type="company", facets=[FacetKV(key="sector", value="Semiconductors")])
            for key, company in (("NVDA", NVDA), ("TSM", TSMC))
        ]
        if name == SEED:
            return ExtractionResult(
                entities=companies,
                themes=[ExtractedTheme(temp_id="t", name=THEME, summary="Power limits.", stage="accelerating")],
                edges=[ExtractedEdge(from_ref=c.temp_id, to_ref="t", relation="EXPOSED_TO",
                                     facets=[FacetKV(key="sentiment", value="positive")]) for c in companies],
            )
        records = list(enumerate(self.notes[name]))
        ref = {NVDA: "e_NVDA", TSMC: "e_TSM"}
        return ExtractionResult(
            entities=[c for c in companies if any(r.about == c.name for _, r in records)],
            events=[ExtractedEvent(temp_id=f"r{i}", name=r.name, summary=f"{r.name}.", event_type=r.kind,
                                   event_date=r.day, status=r.status)
                    for i, r in records if r.kind not in VIEW_TYPES],
            views=[ExtractedView(temp_id=f"r{i}", name=r.name, summary=f"{r.name}.", view_type=r.kind, as_of=r.day)
                   for i, r in records if r.kind in VIEW_TYPES],
            edges=[ExtractedEdge(from_ref=f"r{i}", to_ref=ref[r.about], relation="RELATES_TO") for i, r in records],
        )

    def synthesize_consensus(self, *, company: Node, events: list[Node], **_: Any) -> ConsensusSynthesis:
        self._die("consensus")
        self.consensus_calls.append(company.id)
        return ConsensusSynthesis(sentiment="positive", support_strength="strong", conviction="high", summary=CONSENSUS,
                                  pillars=["Rubin ramp"], supporting_node_ids=[ev.id for ev in events])

    def suggest_evidence(self, *, theses: list[Any], records: list[Any], **_: Any) -> Any:
        from stock_ontology.models import EvidenceSuggestion, EvidenceSuggestions

        targets: dict[str, tuple[str, str | None]] = {}
        for thesis in theses:
            thesis_id = str(_field(thesis, "id"))
            targets[str(_field(thesis, "statement"))] = (thesis_id, None)
            for catalyst in _field(thesis, "catalysts"):
                targets[str(_field(catalyst, "outcome"))] = (thesis_id, str(_field(catalyst, "id")))
        new = {str(_field(r, "name")): str(_field(r, "id")) for r in records}
        self.suggest_calls.append({
            "theses": {t for t, _ in targets.values()}, "catalysts": {c for _, c in targets.values() if c},
            "records": set(new),
        })
        if self.fail_suggestions:
            raise RuntimeError("suggestion provider down")
        stray = [(thesis, catalyst, self.lookup(name), polarity) for thesis, catalyst, name, polarity in self.stray]
        answers = [(*targets[target], node_id, polarity) for name, node_id in new.items()
                   for target, polarity in self.script.get(name, []) if target in targets]
        return EvidenceSuggestions(links=[
            EvidenceSuggestion(thesis_id=thesis_id, catalyst_id=catalyst_id, node_id=node_id, polarity=polarity)
            for thesis_id, catalyst_id, node_id, polarity in [*answers, *stray]
        ])


class _Desk:
    """One workspace: the seeded graph, a notes folder, one worker clock, and the fake LLM."""

    def __init__(self, tmp_path: Path) -> None:
        db_path = tmp_path / "ontology.db"
        notes = tmp_path / "notes"
        notes.mkdir()
        self.settings = Settings(db_path=db_path, embedding_dim=DIM, data_dir=notes,
                                 registry_path=tmp_path / "registry.json")
        shutil.copy(SHIPPED_REGISTRY, self.settings.registry_path)
        registry = load_registry(self.settings.registry_path)
        with OntologyDB(db_path, embedding_dim=DIM, registry=registry) as db:
            db.record_registry_adoption(registry, from_revision=None, plan="fixture")
        self.llm = _NewsLLM()
        self.clock = _Clock()
        self.jobs = ProcessingService(self.settings)
        self.llm.lookup = self.node_id
        self.process(SEED)

    def worker(self) -> Worker:
        return Worker(self.settings, llm_factory=lambda _settings: self.llm, clock=self.clock)

    def drain(self) -> None:
        self.worker().run_once(scan=False)

    # --- claims

    def claim(self, kind: str, **params: Any) -> dict[str, Any]:
        self.clock.advance(minutes=1)
        ref = self.jobs.submit_claim(f"claim.{kind}", params)
        self.drain()
        status = self.jobs.get_status(ref.job_id)
        assert status["state"] == "succeeded", (kind, params, status)
        return status["result"] or {}

    def refused(self, kind: str, **params: Any) -> None:
        """The write is refused, at submission or by its job, and no claim row changes."""
        assert f"claim.{kind}" in JOB_KINDS, f"claim.{kind} is not a claim kind"
        before = _claim_dump(self.settings.db_path)
        self.clock.advance(minutes=1)
        try:
            ref = self.jobs.submit_claim(f"claim.{kind}", params)
        except ServiceError as exc:
            assert exc.code in ("invalid", "not_found"), exc
        else:
            self.drain()
            status = self.jobs.get_status(ref.job_id)
            assert status["state"] == "failed", (kind, params, status)
            assert status["error_code"] in ("invalid", "not_found"), (kind, params, status)
        assert _claim_dump(self.settings.db_path) == before, (kind, params)

    def thesis(self, company: str = NVDA, statement: str = BULL) -> str:
        (thesis_id,) = self.claim("thesis.add", theme_id=self.node_id(THEME), company_ids=[self.node_id(company)],
                                  statement=statement, sentiment="positive")["thesis_ids"]
        return str(thesis_id)

    def catalyst(self, thesis_id: str, outcome: str = "Data center revenue beats", **changes: str) -> str:
        return str(self.claim("catalyst.add", thesis_id=thesis_id, **_catalyst(outcome, **changes))["catalyst_id"])

    def match(self, catalyst_id: str, event: str) -> None:
        self.claim("event.match", catalyst_id=catalyst_id, event_id=self.node_id(event))

    def occurred(self, thesis_id: str, outcome: str = "Data center revenue beats", event: str = MEETING) -> str:
        """Add a catalyst and match its event, dated 2025-03-20 by default."""
        catalyst_id = self.catalyst(thesis_id, outcome)
        self.match(catalyst_id, event)
        return catalyst_id

    def grade(self, catalyst_id: str, followed: str, *records: str) -> None:
        self.claim("prediction.grade", catalyst_id=catalyst_id, followed=followed,
                   node_ids=[self.node_id(r) for r in records])

    def link(self, thesis_id: str, catalyst_id: str | None, record: str, polarity: str = "supports") -> None:
        self.claim("evidence.link", thesis_id=thesis_id, catalyst_id=catalyst_id, node_id=self.node_id(record),
                   polarity=polarity)

    def settle(self, thesis_id: str, status: str = "accept", reason: str = "The case is made.") -> None:
        self.claim("thesis.settle", thesis_id=thesis_id, status=status, reason=reason)

    # --- notes

    def process(self, name: str) -> dict[str, Any]:
        self.clock.advance(minutes=1)
        self.write(name)
        ref = self.jobs.request_processing(name)
        self.drain()
        status = self.jobs.get_status(ref.job_id)
        assert status["state"] == "succeeded", status
        return status

    def write(self, name: str, text: str = "Rubin news.") -> None:
        days = " ".join(r.day for r in self.llm.notes.get(name, []) if r.day)
        (self.settings.data_dir / name).write_text(f"# {name}\n\n{text} {days}\n", encoding="utf-8")

    def submit_ingest(self, *, force: bool = False) -> None:
        self.jobs.submit_operator("ingest", {
            "force": force, "rebuild_consensus": False, "data_dir": str(self.settings.data_dir),
            "registry_path": str(self.settings.registry_path),
        })

    # --- reads

    def read(self) -> OntologyDB:
        return OntologyDB(self.settings.db_path, embedding_dim=DIM, read_only=True)

    def context(self, thesis_id: str) -> dict[str, Any]:
        from stock_ontology.web.research.views import build_thesis_context

        with self.read() as db:
            return build_thesis_context(db, thesis_id, lang="en")

    def status(self, thesis_id: str) -> tuple[str, str]:
        thesis = self.context(thesis_id)["thesis"]
        return thesis.status, thesis.reason

    def row(self, thesis_id: str, catalyst_id: str) -> Any:
        (found,) = [c for c in self.context(thesis_id)["catalysts"] if c.id == catalyst_id]
        return found

    def verdict(self, thesis_id: str, catalyst_id: str) -> tuple[str, str]:
        row = self.row(thesis_id, catalyst_id)
        return row.occurred, row.followed

    def evidence(self, thesis_id: str, catalyst_id: str | None = None) -> dict[str, tuple[str, str]]:
        """(polarity, basis) by record name, on one catalyst or on the thesis itself."""
        rows = self.row(thesis_id, catalyst_id).evidence if catalyst_id else self.context(thesis_id)["evidence"]
        found = {e.name: (e.polarity, e.basis) for e in rows}
        assert len(found) == len(list(rows)), "one link per target and record"
        return found

    def client(self) -> TestClient:
        return TestClient(create_app(self.settings, llm=self.llm, agent_model=FakeWebLLM().model, note_actions=True))

    def page(self, thesis_id: str) -> str:
        response = self.client().get(f"/thesis/{thesis_id}")
        assert response.status_code == 200
        return html.unescape(response.text)

    def ontology_rows(self) -> dict[str, list[tuple[Any, ...]]]:
        with self.read() as db:
            return {table: [tuple(r) for r in db.conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()]
                    for table in ("nodes", "edges", "pending_edges")}

    def node_id(self, name: str) -> str:
        with self.read() as db:
            (found,) = [r[0] for r in db.conn.execute("SELECT id FROM nodes WHERE name = ?", (name,))]
        return str(found)


def _claim_dump(path: Path) -> dict[str, tuple[str, list[tuple[Any, ...]]]]:
    """Each claim table's definition and rows."""
    conn = sqlite3.connect(path)
    try:
        return {str(name): (str(sql), sorted(conn.execute(f"SELECT * FROM {name}").fetchall(), key=repr))
                for name, sql in conn.execute(
                    "SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name LIKE 'claim_%'").fetchall()}
    finally:
        conn.close()


def _claim_columns(path: Path) -> dict[str, set[str]]:
    conn = sqlite3.connect(path)
    try:
        return {table: {str(r[1]) for r in conn.execute(f"PRAGMA table_info({table})")} for table in _claim_dump(path)}
    finally:
        conn.close()


def _unfinished_jobs(desk: _Desk) -> list[tuple[str, str, str]]:
    with desk.read() as db:
        return [(str(r[0]), str(r[1]), str(r[2] or "")) for r in db.conn.execute(
            "SELECT kind, state, error FROM jobs WHERE state != 'succeeded'")]


def _jobs(desk: _Desk, kind: str) -> int:
    with desk.read() as db:
        return int(db.conn.execute("SELECT COUNT(*) FROM jobs WHERE kind = ?", (kind,)).fetchone()[0])


def _catalyst_tag(page: str, catalyst_id: str) -> str:
    tags = [t for t in re.findall(r"<[a-z][^>]*>", page) if f'data-catalyst-id="{catalyst_id}"' in t]
    assert len(tags) == 1, (catalyst_id, tags)
    return tags[0]


def _evidence_tags(page: str, node_id: str) -> list[str]:
    return [t for t in re.findall(r"<[a-z][^>]*>", page) if f'data-evidence-node="{node_id}"' in t]


def _forms(page: str, kind: str, catalyst_id: str | None = None) -> list[str]:
    """The bodies of the page's forms of one claim kind, about one catalyst if given."""
    found = re.findall(rf'<form\b[^>]*data-claim-kind="claim\.{re.escape(kind)}"[^>]*>(.*?)</form>', page, re.DOTALL)
    return [body for body in found if catalyst_id is None or f'value="{catalyst_id}"' in body]


# --- C4: matching the watched event


def test_only_an_eligible_event_matches_a_waiting_catalyst(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    bull = desk.thesis()
    first, second, third = (desk.catalyst(bull, f"Outcome {n}") for n in "abc")
    bear = desk.thesis(statement=BEAR)
    rival = desk.catalyst(bear, "Rivals win share", polarity="detract")
    for note in (TYPES, VIEWS):
        desk.process(note)
    ontology = desk.ontology_rows()
    row = desk.row(bull, first)
    stored = _catalyst("Outcome a")
    assert {key: getattr(row, key) for key in stored} == stored
    assert (row.occurred, row.followed, row.event_id) == ("open", "open", None)

    # Type, status, date and company. Each differs from a match accepted below in one rule.
    for event in (RUMORED, UPCOMING, UNDATED, OTHER, DAY_BEFORE, DAY_AFTER, REPORT, OWN, NVDA):
        desk.refused("event.match", catalyst_id=first, event_id=desk.node_id(event))
    desk.refused("event.match", catalyst_id=first, event_id="evt_missing")
    desk.refused("event.match", catalyst_id="cat_missing", event_id=desk.node_id(NEWS))
    (form,) = _forms(desk.page(bull), "event.match", first)
    for event in (NEWS, EARNINGS, MEETING, NEWS_2, FACT, WATCH_EVENT):
        assert f'value="{desk.node_id(event)}"' in form, event
    for event in (RUMORED, UPCOMING, UNDATED, OTHER, DAY_BEFORE, DAY_AFTER, REPORT, OWN):
        assert desk.node_id(event) not in form, event

    # News on the day it was added, earnings on the by date (which has passed by then), and a meeting.
    desk.match(first, NEWS)
    desk.clock.to("2025-04-20")
    desk.match(second, EARNINGS)
    desk.match(third, MEETING)
    for catalyst, event, day in ((first, NEWS, ADDED), (second, EARNINGS, BY), (third, MEETING, "2025-03-20")):
        row = desk.row(bull, catalyst)
        assert (row.occurred, row.followed, row.event_id, row.event_name, row.event_date) == (
            "occurred", "open", desk.node_id(event), event, day)

    # One answer sets one catalyst: the same event is matched again, on its own, for another thesis.
    assert desk.verdict(bear, rival) == ("open", "open")
    desk.match(rival, NEWS)
    assert desk.verdict(bear, rival) == ("occurred", "open")

    desk.refused("event.match", catalyst_id=first, event_id=desk.node_id(NEWS_2))
    desk.refused("event.did_not_occur", catalyst_id=first)
    assert [desk.status(t) for t in (bull, bear)] == [("open", ""), ("open", "")]
    assert desk.ontology_rows() == ontology, "claim jobs never write the ontology"


def test_a_passed_date_only_asks_and_did_not_occur_needs_it(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    bull = desk.thesis()
    due, kept = desk.catalyst(bull, "Outcome due"), desk.catalyst(bull, "Outcome kept")
    far = desk.catalyst(bull, "Outcome far", by=FAR, settle=FAR)
    desk.process(TYPES)
    graded = desk.occurred(bull, "Outcome to settle")
    before = _claim_dump(desk.settings.db_path)

    desk.clock.to(BY)
    desk.refused("event.did_not_occur", catalyst_id=due)  # the by date itself has not passed
    desk.clock.to("2025-08-01")
    jobs = _all_jobs(desk)
    for _ in range(3):
        desk.worker().run_once()
        desk.clock.advance(days=1)
    assert _claim_dump(desk.settings.db_path) == before, "a passed date marks nothing"
    assert _all_jobs(desk) == jobs, "a passed date queues nothing"
    assert "catalyst.window" not in JOB_KINDS
    assert {c.id: (c.past_due, c.past_settle_by) for c in desk.context(bull)["catalysts"]} == {
        due: (True, False), kept: (True, False), far: (False, False), graded: (False, True)}

    page = desk.page(bull)
    assert "data-past-due" in _catalyst_tag(page, due) and "data-past-due" not in _catalyst_tag(page, far)
    assert "data-past-settle-by" in _catalyst_tag(page, graded)
    assert "data-past-settle-by" not in _catalyst_tag(page, due)
    assert _forms(page, "event.did_not_occur", due) and not _forms(page, "event.did_not_occur", far)

    desk.refused("event.did_not_occur", catalyst_id=far)
    desk.claim("event.did_not_occur", catalyst_id=due)
    row = desk.row(bull, due)
    assert (row.occurred, row.followed, row.event_id, row.past_due) == ("did_not_occur", "open", None, False)
    tag = _catalyst_tag(desk.page(bull), due)
    assert 'data-occurred="did_not_occur"' in tag and "data-past-due" not in tag
    assert desk.verdict(bull, kept) == ("open", "open")
    assert desk.status(bull) == ("open", "")

    # It is never graded, matched, or given evidence.
    desk.refused("event.match", catalyst_id=due, event_id=desk.node_id(NEWS))
    desk.refused("event.did_not_occur", catalyst_id=due)
    for followed in ("followed", "did_not_follow", "open"):
        desk.refused("prediction.grade", catalyst_id=due, followed=followed, node_ids=[])
    desk.refused("evidence.link", thesis_id=bull, catalyst_id=due, node_id=desk.node_id(NEWS_2), polarity="supports")


def _all_jobs(desk: _Desk) -> list[str]:
    with desk.read() as db:
        return sorted(str(r[0]) for r in db.conn.execute("SELECT job_id FROM jobs"))


# --- C6: evidence


def test_only_dated_external_records_about_the_company_are_evidence(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    bull = desk.thesis()
    bear = desk.thesis(statement=BEAR)
    for note in (TYPES, VIEWS):
        desk.process(note)
    catalyst = desk.occurred(bull)  # its event is dated 2025-03-20
    waiting = desk.catalyst(bull, "Outcome waiting")
    with desk.read() as db:
        consensus = [str(r[0]) for r in db.conn.execute(
            "SELECT n.id FROM nodes n JOIN edges e ON e.from_id = n.id WHERE e.relation = 'RELATES_TO' AND e.to_id = ? "
            "AND json_extract(n.facets_json, '$.view_type') = 'consensus'", (desk.node_id(NVDA),))]
    assert consensus, "the company has a consensus view"

    def refuse(target: str | None, node_id: str, polarity: str = "supports", thesis: str = bull) -> None:
        desk.refused("evidence.link", thesis_id=thesis, catalyst_id=target, node_id=node_id, polarity=polarity)

    for target in (None, catalyst):
        for record in (RUMORED, UPCOMING, UNDATED, OTHER, OWN, UNDATED_VIEW, OTHER_VIEW, NVDA):
            refuse(target, desk.node_id(record))
        for node_id in (*consensus, "vw_missing"):
            refuse(target, node_id)
        refuse(target, desk.node_id(NEWS_2), polarity="support")
    # On a catalyst: only once its event occurred, dated on or after it, under its own thesis.
    for record in (NEWS, DAY_BEFORE, EARLY_VIEW):
        refuse(catalyst, desk.node_id(record))
    refuse(waiting, desk.node_id(NEWS_2))
    refuse(catalyst, desk.node_id(NEWS_2), thesis=bear)

    on_catalyst = {MEETING: "supports", FACT: "contradicts", WATCH_EVENT: "supports", NEWS_2: "supports",
                   EARNINGS: "contradicts", REPORT: "supports", CHECK: "contradicts", RUMOR: "contradicts"}
    for record, polarity in on_catalyst.items():
        desk.link(bull, catalyst, record, polarity)
    # On the thesis, a record from before any event is fine, and so is one already on a catalyst.
    on_thesis = {DAY_BEFORE: "contradicts", EARLY_VIEW: "supports", FACT: "supports", RUMOR: "supports"}
    for record, polarity in on_thesis.items():
        desk.link(bull, None, record, polarity)
    assert desk.evidence(bull, catalyst) == {r: (p, "suggested") for r, p in on_catalyst.items()}
    assert desk.evidence(bull) == {r: (p, "suggested") for r, p in on_thesis.items()}
    (fact,) = [e for e in desk.context(bull)["evidence"] if e.name == FACT]
    (view,) = [e for e in desk.context(bull)["evidence"] if e.name == EARLY_VIEW]
    assert [(e.node_id, e.date) for e in (fact, view)] == [
        (desk.node_id(FACT), "2025-03-20"), (desk.node_id(EARLY_VIEW), "2025-03-19")]
    assert desk.evidence(bear) == {}
    assert (desk.verdict(bull, catalyst), desk.status(bull)) == (("occurred", "open"), ("open", ""))

    # One row per target and record, also on the thesis itself.
    refuse(None, desk.node_id(FACT), polarity="contradicts")
    refuse(catalyst, desk.node_id(FACT), polarity="supports")

    page = desk.page(bull)
    tags = _evidence_tags(page, desk.node_id(DAY_BEFORE))
    assert len(tags) == 1 and 'data-polarity="contradicts"' in tags[0] and 'data-basis="suggested"' in tags[0]
    assert len(_evidence_tags(page, desk.node_id(FACT))) == 2
    for word in ("Undecided", "Positive", "Waiting", "Occurred", "Supports", "Contradicts", "New"):
        assert re.search(rf">[^<>]*\b{word}\b", page), word


def test_a_link_is_confirmed_only_when_it_agrees_with_the_grade_and_removed_only_while_new(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    bull = desk.thesis()
    for note in (TYPES, VIEWS, LATER):
        desk.process(note)
    ontology = desk.ontology_rows()
    catalyst = desk.occurred(bull)

    def on(record: str, target: str | None = catalyst) -> dict[str, Any]:
        return {"thesis_id": bull, "catalyst_id": target, "node_id": desk.node_id(record)}

    desk.link(bull, None, REPORT)
    desk.link(bull, catalyst, CHECK)
    desk.refused("evidence.confirm", **on(CHECK))  # no grade to agree with
    desk.refused("evidence.confirm", **on(REPORT, None))  # only settling takes in a thesis's evidence
    desk.claim("evidence.remove", **on(CHECK))
    assert desk.evidence(bull, catalyst) == {}
    desk.refused("evidence.remove", **on(CHECK))

    desk.grade(catalyst, "did_not_follow", E_CUT)
    desk.link(bull, catalyst, CHECK, "contradicts")
    desk.link(bull, catalyst, RUMOR, "supports")
    page = desk.page(bull)
    assert len(_forms(page, "evidence.confirm", catalyst)) == 1, "only the New link that agrees can be confirmed"
    new_tag = _evidence_tags(page, desk.node_id(CHECK))[0]
    acknowledged_tag = _evidence_tags(page, desk.node_id(E_CUT))[0]
    assert page.index(new_tag) < page.index(acknowledged_tag)
    acknowledged_item = page.split(acknowledged_tag, 1)[1].split("</li>", 1)[0]
    assert acknowledged_item.index("<strong>") < acknowledged_item.index("<time") < acknowledged_item.index("Acknowledged")
    desk.refused("evidence.confirm", **on(RUMOR))
    desk.claim("evidence.confirm", **on(CHECK))
    assert desk.evidence(bull, catalyst) == {
        E_CUT: ("contradicts", "confirmed"), CHECK: ("contradicts", "confirmed"), RUMOR: ("supports", "suggested")}
    for record in (CHECK, E_CUT):
        desk.refused("evidence.confirm", **on(record))
        desk.refused("evidence.remove", **on(record))
    desk.claim("evidence.remove", **on(RUMOR))
    desk.claim("evidence.remove", **on(REPORT, None))
    assert (set(desk.evidence(bull, catalyst)), desk.evidence(bull)) == ({E_CUT, CHECK}, {})
    assert desk.verdict(bull, catalyst) == ("occurred", "did_not_follow")
    assert desk.ontology_rows() == ontology, "removing a link keeps the node and its edges"


# --- C5: grading the prediction


def test_a_prediction_is_graded_after_its_event_with_records_or_by_hand(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    bull = desk.thesis()
    for note in (TYPES, VIEWS, LATER):
        desk.process(note)
    waiting = desk.catalyst(bull, "Outcome waiting")
    for followed in ("followed", "did_not_follow", "open"):
        desk.refused("prediction.grade", catalyst_id=waiting, followed=followed, node_ids=[])
    desk.refused("prediction.grade", catalyst_id=waiting, followed="followed", node_ids=[desk.node_id(E_GUIDE)])

    # With records: each must be eligible on the catalyst, and one that isn't stops the whole answer.
    catalyst = desk.occurred(bull, "Outcome with records")
    for bad in (OWN, NEWS, UNDATED, OTHER, RUMORED, EARLY_VIEW):
        desk.refused("prediction.grade", catalyst_id=catalyst, followed="followed",
                     node_ids=[desk.node_id(E_GUIDE), desk.node_id(bad)])
    desk.refused("prediction.grade", catalyst_id=catalyst, followed="open", node_ids=[])
    desk.refused("prediction.grade", catalyst_id=catalyst, followed="occurred", node_ids=[desk.node_id(E_GUIDE)])
    desk.link(bull, catalyst, CHECK, "supports")
    desk.link(bull, catalyst, E_CUT, "contradicts")
    desk.link(bull, catalyst, NEWS_2, "contradicts")
    desk.link(bull, None, E_CUT, "contradicts")
    desk.refused("prediction.grade", catalyst_id=catalyst, followed="followed", node_ids=[])  # a record is linked
    # A linked record, with the polarity the answer gives it, and a record not yet linked.
    desk.grade(catalyst, "followed", NEWS_2, E_GUIDE)
    assert desk.verdict(bull, catalyst) == ("occurred", "followed")
    assert desk.evidence(bull, catalyst) == {
        NEWS_2: ("supports", "confirmed"), E_GUIDE: ("supports", "confirmed"), CHECK: ("supports", "confirmed"),
        E_CUT: ("contradicts", "confirmed")}
    assert desk.evidence(bull) == {E_CUT: ("contradicts", "suggested")}, "a grade is not copied to the thesis"
    assert desk.row(bull, catalyst).by_hand is False
    desk.refused("prediction.grade", catalyst_id=catalyst, followed="did_not_follow", node_ids=[])

    # Records alone decide it did not come true; one record is enough for a person's grade.
    missed = desk.occurred(bull, "Outcome missed")
    desk.grade(missed, "did_not_follow", V_CUT)
    assert desk.verdict(bull, missed) == ("occurred", "did_not_follow")
    assert desk.evidence(bull, missed) == {V_CUT: ("contradicts", "confirmed")}

    # By hand, only while no record is linked, and labeled while no linked record agrees.
    for followed, agrees, against in (("followed", "supports", "contradicts"),
                                      ("did_not_follow", "contradicts", "supports")):
        hand = desk.occurred(bull, f"Outcome by hand {followed}")
        desk.grade(hand, followed)
        assert desk.verdict(bull, hand) == ("occurred", followed)
        assert (desk.row(bull, hand).by_hand, desk.evidence(bull, hand)) == (True, {})
        page = desk.page(bull)
        assert "data-by-hand" in _catalyst_tag(page, hand) and "data-by-hand" not in _catalyst_tag(page, catalyst)
        assert "Graded by hand, no record" in page
        desk.link(bull, hand, E_CUT, against)
        assert desk.row(bull, hand).by_hand is True
        desk.link(bull, hand, E_GUIDE, agrees)
        assert desk.row(bull, hand).by_hand is False
    detract = desk.catalyst(bull, "Outcome against", polarity="detract")
    desk.match(detract, MEETING)
    desk.grade(detract, "followed", E_CUT)
    assert desk.status(bull) == ("open", ""), "no grade moves a thesis"
    page = desk.page(bull)
    for text in ("Came true", "Did not come true", "Acknowledged", "Prediction evidence", "Thesis evidence"):
        assert text in page, text
    assert 'data-followed="did_not_follow"' in _catalyst_tag(page, missed)


@pytest.mark.parametrize(("choice", "expected"), [
    pytest.param("keep", None, id="keep"), pytest.param("change", None, id="change"),
    pytest.param("open", "open", id="back-to-waiting"),
])
@pytest.mark.parametrize(("grade", "other", "agrees", "against"), [
    pytest.param("followed", "did_not_follow", "supports", "contradicts", id="came-true"),
    pytest.param("did_not_follow", "followed", "contradicts", "supports", id="did-not-come-true"),
])
def test_a_grade_is_asked_again_only_for_a_new_event_against_it(
    tmp_path: Path, grade: str, other: str, agrees: str, against: str, choice: str, expected: str | None,
) -> None:
    desk = _Desk(tmp_path)
    bull = desk.thesis()
    for note in (TYPES, VIEWS, LATER):
        desk.process(note)
    catalyst = desk.occurred(bull)
    desk.grade(catalyst, grade, E_GUIDE)

    def refuse_all() -> None:
        for followed in (grade, other, "open"):
            desk.refused("prediction.grade", catalyst_id=catalyst, followed=followed, node_ids=[])
        assert not _forms(desk.page(bull), "prediction.grade", catalyst)

    # Nothing new, a New event that agrees, a New view against it, or an event on the thesis: not asked.
    refuse_all()
    desk.link(bull, catalyst, NEWS_2, agrees)
    desk.link(bull, catalyst, REPORT, against)
    desk.link(bull, None, E_CUT, against)
    refuse_all()

    desk.link(bull, catalyst, E_CUT, against)
    assert desk.verdict(bull, catalyst) == ("occurred", grade), "a record against a grade does not change it"
    assert _forms(desk.page(bull), "prediction.grade", catalyst)
    result = expected or {"keep": grade, "change": other}[choice]
    desk.grade(catalyst, result)
    assert desk.verdict(bull, catalyst) == ("occurred", result)
    taken_in = {E_GUIDE: (agrees, "confirmed"), NEWS_2: (agrees, "confirmed"), REPORT: (against, "confirmed"),
                E_CUT: (against, "confirmed")}
    assert desk.evidence(bull, catalyst) == taken_in
    assert desk.evidence(bull) == {E_CUT: (against, "suggested")}
    assert desk.status(bull) == ("open", "")
    if result == "open":
        desk.refused("prediction.grade", catalyst_id=catalyst, followed="open", node_ids=[])
        desk.refused("prediction.grade", catalyst_id=catalyst, followed=grade, node_ids=[])  # records are linked
        desk.grade(catalyst, grade, E_GUIDE)
        assert desk.verdict(bull, catalyst) == ("occurred", grade)
    else:
        refuse_all()


# --- C7: the thesis


@pytest.mark.parametrize("status", ["accept", "reject"])
def test_only_the_pm_settles_and_reopens_and_a_settled_thesis_refuses_every_catalyst_answer(
    tmp_path: Path, status: str,
) -> None:
    desk = _Desk(tmp_path)
    bull = desk.thesis()
    for note in (TYPES, VIEWS, LATER):
        desk.process(note)
    occurred, matched_again = desk.occurred(bull, "Outcome occurred"), desk.catalyst(bull, "Outcome waiting")
    contested = desk.occurred(bull, "Outcome contested")
    desk.grade(contested, "followed", E_GUIDE)
    desk.link(bull, contested, E_CUT, "contradicts")
    desk.link(bull, None, REPORT, "supports")
    desk.link(bull, None, E_CUT, "contradicts")
    desk.clock.to("2025-08-01")

    desk.refused("thesis.reopen", thesis_id=bull, reason="Not settled.")
    for bad in ({"status": status, "reason": "  "}, {"status": status}, {"status": "open", "reason": "Why."},
                {"status": "in", "reason": "Why."}):
        desk.refused("thesis.settle", thesis_id=bull, **bad)
    page = desk.page(bull)
    assert _forms(page, "thesis.settle") and not _forms(page, "thesis.reopen")
    desk.settle(bull, status, "Rubin is everywhere.")
    assert desk.status(bull) == (status, "Rubin is everywhere.")
    assert desk.evidence(bull) == {REPORT: ("supports", "confirmed"), E_CUT: ("contradicts", "confirmed")}
    assert desk.evidence(bull, contested)[E_CUT] == ("contradicts", "suggested"), "a thesis takes in only its own"
    assert desk.verdict(bull, contested) == ("occurred", "followed")

    # Settled: no settling over it, and no answer about its catalysts.
    for again in ("accept", "reject"):
        desk.refused("thesis.settle", thesis_id=bull, status=again, reason="Again.")
    desk.refused("event.match", catalyst_id=matched_again, event_id=desk.node_id(NEWS_2))
    desk.refused("event.did_not_occur", catalyst_id=matched_again)
    for grade in ("followed", "did_not_follow"):
        desk.refused("prediction.grade", catalyst_id=occurred, followed=grade, node_ids=[])
        desk.refused("prediction.grade", catalyst_id=occurred, followed=grade, node_ids=[desk.node_id(E_GUIDE)])
    for grade in ("followed", "did_not_follow", "open"):
        desk.refused("prediction.grade", catalyst_id=contested, followed=grade, node_ids=[])
    page = desk.page(bull)
    assert _forms(page, "thesis.reopen") and not _forms(page, "thesis.settle")
    for kind in ("event.match", "event.did_not_occur", "prediction.grade"):
        assert not _forms(page, kind), kind
    assert "Rubin is everywhere." in page and re.search(rf">\s*{status.capitalize()}\s*<", page)
    assert "New evidence for" not in page and "New evidence against" not in page

    # New evidence on a settled thesis is shown and moves nothing.
    desk.link(bull, None, NEWS_2, "supports")
    page = desk.page(bull)
    assert "New evidence for" in page and "New evidence against" not in page
    desk.link(bull, None, V_CUT, "contradicts")
    assert "New evidence against" in desk.page(bull)
    assert desk.status(bull) == (status, "Rubin is everywhere.")

    # Reopening needs a reason, answers nothing, and lets the catalysts be answered again.
    desk.refused("thesis.reopen", thesis_id=bull, reason=" ")
    desk.claim("thesis.reopen", thesis_id=bull, reason="Guidance was cut.")
    assert desk.status(bull) == ("open", "Guidance was cut.")
    assert desk.evidence(bull) == {
        REPORT: ("supports", "confirmed"), E_CUT: ("contradicts", "confirmed"),
        NEWS_2: ("supports", "suggested"), V_CUT: ("contradicts", "suggested")}
    desk.match(matched_again, NEWS_2)
    desk.grade(occurred, "followed", E_GUIDE)
    desk.grade(contested, "did_not_follow")
    assert desk.status(bull) == ("open", "Guidance was cut.")
    desk.settle(bull, "reject", "The case broke.")
    assert desk.status(bull) == ("reject", "The case broke.")
    assert {basis for _, basis in desk.evidence(bull).values()} == {"confirmed"}


def test_theses_and_catalysts_are_stored_as_the_contract_says(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    assert {kind for kind in JOB_KINDS if kind.startswith("claim.")} == CLAIM_KINDS
    assert _claim_columns(desk.settings.db_path) == {
        "claim_theses": {"id", "theme_id", "company_id", "statement", "sentiment", "status", "reason", "created_at",
                         "updated_at"},
        "claim_catalysts": {"id", "thesis_id", "event", "by_date", "polarity", "reason", "outcome", "occurred",
                            "event_id", "followed", "settle_by", "created_at", "updated_at", "metric", "period_start",
                            "period_end", "operator", "threshold", "currency"},
        "claim_evidence": {"thesis_id", "catalyst_id", "node_id", "polarity", "basis"},
    }
    bull, other = desk.thesis(), desk.thesis(statement=BEAR)
    assert desk.status(bull) == ("open", "")
    # Adding a thesis never settles it.
    ref = None
    try:
        ref = desk.jobs.submit_claim("claim.thesis.add", {
            "theme_id": desk.node_id(THEME), "company_ids": [desk.node_id(TSMC)], "statement": "CoWoS frees up.", "sentiment": "positive",
            "status": "accept", "reason": "Why."})
    except ServiceError as exc:
        assert exc.code == "invalid", exc
    if ref is not None:
        desk.drain()
    with desk.read() as db:
        assert {str(r[0]) for r in db.conn.execute("SELECT DISTINCT status FROM claim_theses")} == {"open"}

    desk.claim("thesis.reword", thesis_id=bull, statement="Rubin keeps NVIDIA ahead.")
    assert desk.context(bull)["thesis"].statement == "Rubin keeps NVIDIA ahead."
    assert desk.status(bull) == ("open", "")
    desk.refused("thesis.reword", thesis_id=bull, statement="  ")

    # Settle by is required and not before the by date; the sets are closed.
    valid = _catalyst()
    for bad in ({"settle_by": ""}, {"settle_by": "2025-04-09"}, {"settle_by": "soon"}, {"by_date": "2025-02-30"},
                {"polarity": "supports"}, {"outcome": " "}, {"event": ""}, {"thesis_id": "ths_missing"}):
        desk.refused("catalyst.add", **{"thesis_id": bull, **valid, **bad})
    desk.refused("catalyst.add", thesis_id=bull, **{k: v for k, v in valid.items() if k != "settle_by"})
    same_day = desk.catalyst(bull, "Outcome same day", settle=BY)
    assert (desk.row(bull, same_day).by_date, desk.row(bull, same_day).settle_by) == (BY, BY)
    with desk.read() as db:
        added = str(db.conn.execute("SELECT created_at FROM claim_catalysts").fetchone()[0])
    assert added[:10] == ADDED, "the day it was added is the worker's day"

    # A catalyst is removed only while Waiting, and is never edited.
    desk.process(TYPES)
    occurred, missed = desk.occurred(bull, "Outcome occurred"), desk.catalyst(bull, "Outcome missed")
    kept = desk.catalyst(other, "Outcome kept")
    desk.link(bull, occurred, NEWS_2)
    desk.link(bull, None, NEWS_2)
    desk.clock.to("2025-05-01")
    desk.claim("event.did_not_occur", catalyst_id=missed)
    page = desk.page(bull)
    assert _forms(page, "catalyst.remove", same_day)
    for catalyst in (occurred, missed):
        desk.refused("catalyst.remove", catalyst_id=catalyst)
        assert not _forms(page, "catalyst.remove", catalyst)
    for kind in ("thesis.reword", "thesis.remove", "catalyst.add", "evidence.link", "evidence.remove"):
        assert _forms(page, kind), kind
    assert not _forms(page, "event.match", occurred) and not _forms(page, "event.match", missed)
    assert _forms(page, "prediction.grade", occurred)
    assert not _forms(page, "prediction.grade", missed) and not _forms(page, "prediction.grade", same_day)
    desk.claim("catalyst.remove", catalyst_id=same_day)
    assert {c.id for c in desk.context(bull)["catalysts"]} == {occurred, missed}

    ontology = desk.ontology_rows()
    desk.claim("thesis.remove", thesis_id=bull)
    with pytest.raises(KeyError):
        desk.context(bull)
    assert {c.id for c in desk.context(other)["catalysts"]} == {kept}
    with desk.read() as db:
        assert db.conn.execute("SELECT COUNT(*) FROM claim_evidence").fetchone()[0] == 0
    assert desk.ontology_rows() == ontology


# --- Suggested evidence


def test_a_notes_dated_external_records_are_suggested_and_settle_nothing(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    bull, bear = desk.thesis(), desk.thesis(statement=BEAR)
    foundry = desk.thesis(TSMC, "CoWoS capacity frees up.")
    settled = desk.thesis(statement="Rubin carries sovereign demand.")
    desk.process(TYPES)
    occurred, waiting = desk.occurred(bull, "Revenue beats"), desk.catalyst(bull, "Margins widen")
    graded = desk.occurred(bull, "Backlog grows")
    desk.grade(graded, "followed", NEWS_2)
    desk.settle(settled)
    desk.llm.suggest_calls.clear()

    desk.llm.script = {
        REPORT: [("Revenue beats", "supports"), (BULL, "supports")],
        CHECK: [("Margins widen", "supports"), (BEAR, "contradicts"), ("Backlog grows", "supports")],
        RUMOR: [(BULL, "contradicts")],
        EARLY_VIEW: [("Revenue beats", "supports")],  # dated the day before the matched event
        OTHER_VIEW: [("CoWoS capacity frees up.", "supports")],
    }
    # The answer also names records it was not offered, and records about another company.
    desk.llm.stray = [(bull, None, OWN, "supports"), (bull, None, UNDATED_VIEW, "supports"),
                      (bear, None, OTHER_VIEW, "supports"), (foundry, None, REPORT, "supports"),
                      (bull, occurred, UNDATED_VIEW, "supports"), (bear, None, NEWS, "supports")]
    before = [desk.status(t) for t in (bull, bear, foundry, settled)]
    desk.process(VIEWS)
    (call,) = desk.llm.suggest_calls
    assert call["records"] == {REPORT, CHECK, RUMOR, EARLY_VIEW, OTHER_VIEW}, "no pm_view, consensus or undated record is offered"
    assert call["theses"] == {bull, bear, foundry}, "only Open theses are offered"
    assert {occurred, graded} <= call["catalysts"]

    assert desk.evidence(bull, occurred) == {REPORT: ("supports", "suggested")}
    assert desk.evidence(bull, waiting) == {}, "no evidence reaches a catalyst before its event"
    assert desk.evidence(bull, graded) == {
        NEWS_2: ("supports", "confirmed"), CHECK: ("supports", "suggested")}
    own = desk.evidence(bull)
    assert {r: own[r] for r in (REPORT, RUMOR)} == {REPORT: ("supports", "suggested"), RUMOR: ("contradicts", "suggested")}
    assert set(own) <= {REPORT, RUMOR, CHECK, EARLY_VIEW}
    assert desk.evidence(bear) == {CHECK: ("contradicts", "suggested")}
    assert desk.evidence(foundry) == {OTHER_VIEW: ("supports", "suggested")}

    # It also names a settled thesis, another thesis's catalyst, rows that don't exist and a Waiting catalyst.
    desk.llm.stray = [
        (settled, None, V_CUT, "supports"), (bear, occurred, V_CUT, "supports"), ("ths_missing", None, V_CUT, "supports"),
        (bear, "cat_missing", V_CUT, "supports"), (bull, waiting, V_CUT, "supports"),
    ]
    desk.llm.script = {E_CUT: [("Backlog grows", "contradicts")], E_GUIDE: [("Revenue beats", "supports")]}
    rest = {key: desk.evidence(*key) for key in ((bear,), (foundry,), (bull, waiting))}
    desk.process(LATER)
    assert len(desk.llm.suggest_calls) == 2
    assert {key: desk.evidence(*key) for key in rest} == rest
    assert desk.evidence(settled) == {}
    assert {r: e for r, e in desk.evidence(bull).items() if r != V_CUT} == own
    assert desk.evidence(bull, occurred) == {REPORT: ("supports", "suggested"), E_GUIDE: ("supports", "suggested")}

    # Nothing moved: no match, no grade, no status. The PM's own answers take the suggestions in.
    assert [desk.verdict(bull, c) for c in (occurred, waiting, graded)] == [
        ("occurred", "open"), ("open", "open"), ("occurred", "followed")]
    assert [desk.status(t) for t in (bull, bear, foundry, settled)] == before
    assert {basis for thesis in (bull, bear, foundry) for _, basis in desk.evidence(thesis).values()} == {"suggested"}
    page = desk.page(bull)
    (tag,) = _evidence_tags(page, desk.node_id(E_GUIDE))
    assert 'data-basis="suggested"' in tag
    desk.grade(graded, "did_not_follow")
    desk.grade(occurred, "followed", E_GUIDE)
    assert desk.evidence(bull, graded)[E_CUT] == ("contradicts", "confirmed")
    assert desk.evidence(bull, occurred)[REPORT] == ("supports", "confirmed")


def _times_offered(desk: _Desk, record: str) -> int:
    return sum(record in call["records"] for call in desk.llm.suggest_calls)


def _pass(desk: _Desk, path: str) -> None:
    """One worker pass on an ingestion path; a spooled `process` or `ingest` job is already queued."""
    desk.clock.advance(minutes=1)
    desk.worker().run_once(scan=path == "scan")


@pytest.mark.parametrize(("path", "die_at"), [
    pytest.param("scan", "", id="scan"),
    pytest.param("ingest", "", id="ingest"),
    pytest.param("process", "", id="process"),
    pytest.param("scan", "consensus", id="scan-dies-in-consensus"),
    pytest.param("ingest", "consensus", id="ingest-dies-in-consensus"),
    pytest.param("process", "consensus", id="process-dies-in-consensus"),
    pytest.param("scan", VIEWS, id="scan-dies-in-the-next-note"),
    pytest.param("ingest", VIEWS, id="ingest-dies-in-the-next-note"),
])
def test_a_note_first_ingested_on_any_path_gets_its_suggestions_once(tmp_path: Path, path: str, die_at: str) -> None:
    desk = _Desk(tmp_path)
    desk.process("last.md")  # logged before any thesis exists
    bull = desk.thesis()
    desk.llm.script = {E_GUIDE: [(BULL, "supports")], REPORT: [(BULL, "supports")], E_LAST: [(BULL, "supports")]}
    notes = [LATER] if path == "process" else [LATER, VIEWS]
    expected = {E_GUIDE: ("supports", "suggested")}
    if VIEWS in notes:
        expected[REPORT] = ("supports", "suggested")
    for note in notes:
        desk.write(note)
    if path == "ingest":
        desk.submit_ingest()
    elif path == "process":
        desk.jobs.request_processing(LATER)

    if die_at:
        desk.llm.die_at = die_at
        with pytest.raises(_WorkerDied):
            _pass(desk, path)
        with desk.read() as db:
            assert db.get_note_state(LATER) is not None, "the worker died after the note was logged"
        desk.clock.advance(days=1)  # its lease expires, and a new worker takes the job up
    _pass(desk, path)
    if die_at == VIEWS:
        _pass(desk, "scan")  # a retried job may leave a note it never reached to the next scan

    assert _unfinished_jobs(desk) == []
    assert desk.evidence(bull) == expected
    offered = [E_GUIDE, E_CUT, V_CUT] + ([REPORT, CHECK, RUMOR] if VIEWS in notes else [])
    assert {record: _times_offered(desk, record) for record in offered} == dict.fromkeys(offered, 1)

    # A logged note is not offered by a later scan, a forced ingest, or a reopen.
    calls = len(desk.llm.suggest_calls)
    _pass(desk, "scan")
    desk.submit_ingest(force=True)
    _pass(desk, "ingest")
    with OntologyDB(desk.settings.db_path, embedding_dim=DIM, read_only=False):
        pass
    _pass(desk, "scan")
    assert len(desk.llm.suggest_calls) == calls
    assert _times_offered(desk, E_LAST) == 0, "a note logged before the thesis is not a new one"
    assert desk.evidence(bull) == expected and desk.status(bull) == ("open", "")


@pytest.mark.parametrize("case", ["the call fails", "no open thesis", "nothing eligible"])
def test_ingestion_is_unchanged_when_suggesting_fails_or_has_nothing_to_ask(tmp_path: Path, case: str) -> None:
    desk = _Desk(tmp_path)
    bull = desk.thesis()
    note = LATER
    if case == "the call fails":
        desk.llm.fail_suggestions = True
    elif case == "no open thesis":
        desk.settle(bull)
        desk.thesis(TSMC, "CoWoS capacity frees up.")
    else:
        note = "internal.md"
    status = desk.process(note)
    with desk.read() as db:
        process = db.jobs.get(process_job_id(note, status["revision"]))
        assert process is not None and process.state == "succeeded"
        assert db.conn.execute("SELECT COUNT(*) FROM nodes WHERE summary = ?", (CONSENSUS,)).fetchone()[0] > 0
    assert desk.evidence(bull) == {}
    asked = case == "the call fails"
    assert (bool(desk.llm.suggest_calls), bool(_jobs(desk, "catalyst.suggest"))) == (asked, asked)


# --- The contract's worked traces, with its dates


CARRIER = "US carriers file holiday family-plan offers"
CHECK_T = "Retail check finds holiday traffic up"
Q1 = "Apple reports Q1 FY27 with units up 11%"
SURVEY = "CIRP survey finds daily standalone AI use"
BATTERY = "TechInsights measures 4% battery drain"
BUILD_RUMOR = "Forwarded chat says builds were cut"
Q3 = "Apple reports weak Q3 FY27"
Q4 = "Apple reports Q4 FY27 recovery doubts"
GROQ_Q4 = "Groq guides gross margin to 54%"
GROQ_LATER = "Groq withdraws a second target"
TRACE_NOTES = {
    "promo.md": [_Record(CARRIER, "news", "2026-12-12")],
    "retail.md": [_Record(CHECK_T, "meeting", "2026-12-15")],
    "survey.md": [_Record(SURVEY, "news", "2027-01-25")],
    "q1.md": [_Record(Q1, "earnings", "2027-01-28")],
    "battery.md": [_Record(BATTERY, "news", "2027-01-29")],
    "rumor.md": [_Record(BUILD_RUMOR, "rumor", "2027-01-30")],
    "q3.md": [_Record(Q3, "earnings", "2027-07-29")],
    "q4.md": [_Record(Q4, "earnings", "2027-10-28")],
    "groq.md": [_Record(GROQ_Q4, "earnings", "2027-02-01", about=TSMC)],
    "groq2.md": [_Record(GROQ_LATER, "news", "2027-02-20", about=TSMC)],
}


def test_the_contracts_worked_traces(tmp_path: Path) -> None:
    """Traces 2 to 5, with NVIDIA standing in for Apple and TSMC for Groq."""
    desk = _Desk(tmp_path)
    desk.llm.notes.update(TRACE_NOTES)
    desk.clock.to("2026-11-01")
    bull = desk.thesis(statement="Apple Bull")
    holiday = desk.catalyst(bull, "Units beat +5%", by="2026-12-31", settle="2027-01-31")
    battery = desk.catalyst(bull, "Buyers delay upgrades", polarity="detract", by="2027-01-31", settle="2027-04-30")
    groq = desk.thesis(TSMC, "Groq margins justify fab expansion")
    margin = desk.catalyst(groq, "Margin target withdrawn", polarity="detract", by="2027-02-15", settle="2027-05-31")
    desk.llm.script = {
        CHECK_T: [("Units beat +5%", "supports")], Q1: [("Units beat +5%", "supports")],
        SURVEY: [("Apple Bull", "contradicts")], BATTERY: [("Apple Bull", "supports")],
        BUILD_RUMOR: [("Apple Bull", "contradicts")],
    }
    desk.clock.to("2027-01-31")
    desk.process("promo.md")
    desk.match(holiday, CARRIER)
    for note in ("retail.md", "survey.md", "q1.md", "battery.md", "rumor.md"):
        desk.process(note)

    # Trace 2. The earnings answer grades the outcome and takes in the channel check (a meeting) beside it.
    assert desk.evidence(bull, holiday) == {CHECK_T: ("supports", "suggested"), Q1: ("supports", "suggested")}
    desk.grade(holiday, "followed", Q1)
    assert desk.verdict(bull, holiday) == ("occurred", "followed")
    assert desk.evidence(bull, holiday) == {CHECK_T: ("supports", "confirmed"), Q1: ("supports", "confirmed")}
    own = {BATTERY: ("supports", "suggested"), SURVEY: ("contradicts", "suggested"),
           BUILD_RUMOR: ("contradicts", "suggested")}
    assert desk.evidence(bull) == own
    assert desk.status(bull) == ("open", "")

    # Trace 3. The lab test is sourced data, so an event: the PM can match it to cat_battery before it is past due.
    desk.refused("event.did_not_occur", catalyst_id=battery)
    (form,) = _forms(desk.page(bull), "event.match", battery)
    assert f'value="{desk.node_id(BATTERY)}"' in form
    desk.match(battery, BATTERY)
    assert (desk.verdict(bull, battery), desk.status(bull)) == (("occurred", "open"), ("open", ""))
    desk.clock.to("2027-02-01")
    desk.refused("event.did_not_occur", catalyst_id=battery)  # matched, so never Past due
    assert _forms(desk.page(bull), "prediction.grade", battery), "the matched event asks about the prediction"
    assert desk.evidence(bull) == own, "matching moves no evidence"

    # Trace 4. The same earnings resolve the event and show the outcome; only the PM rejects Groq.
    desk.process("groq.md")
    desk.match(margin, GROQ_Q4)
    desk.link(groq, margin, GROQ_Q4, "supports")
    desk.grade(margin, "followed", GROQ_Q4)
    assert desk.verdict(groq, margin) == ("occurred", "followed")
    assert desk.evidence(groq, margin) == {GROQ_Q4: ("supports", "confirmed")}
    assert desk.status(groq) == ("open", ""), "a detracting outcome that came true moves nothing"
    desk.settle(groq, "reject", "The margin case broke.")
    asked = len(desk.llm.suggest_calls)
    desk.clock.to("2027-02-20")
    desk.process("groq2.md")
    assert len(desk.llm.suggest_calls) == asked, "a settled thesis asks nothing, whatever arrives"
    assert desk.status(groq) == ("reject", "The margin case broke.")

    # Trace 5. Weak Q3 is new evidence on the thesis: the Q1 grade stands and nothing is asked.
    desk.clock.to("2027-07-30")
    desk.process("q3.md")
    desk.link(bull, None, Q3, "contradicts")
    assert desk.evidence(bull) == {**own, Q3: ("contradicts", "suggested")}
    assert (desk.verdict(bull, holiday), desk.status(bull)) == (("occurred", "followed"), ("open", ""))
    for followed in ("followed", "did_not_follow", "open"):
        desk.refused("prediction.grade", catalyst_id=holiday, followed=followed, node_ids=[])
    # Trace 2's end: accepting takes in the thesis's own evidence. Later evidence against it only shows.
    desk.settle(bull, "accept", "The cycle is real.")
    taken_in = {name: (polarity, "confirmed") for name, (polarity, _) in {**own, Q3: ("contradicts", "")}.items()}
    assert desk.evidence(bull) == taken_in
    desk.clock.to("2027-10-29")
    desk.process("q4.md")
    desk.link(bull, None, Q4, "contradicts")
    assert "New evidence against" in desk.page(bull)
    assert desk.status(bull) == ("accept", "The cycle is real.")
    desk.claim("thesis.reopen", thesis_id=bull, reason="Two weak quarters.")
    assert desk.status(bull) == ("open", "Two weak quarters.")


# --- Guardrails: notes, merges, older databases


@pytest.mark.parametrize("change", ["edited", "deleted"])
def test_a_notes_facts_match_and_evidence_survive_its_file_changing_or_disappearing(tmp_path: Path, change: str) -> None:
    desk = _Desk(tmp_path)
    bull = desk.thesis()
    for note in (TYPES, VIEWS):
        desk.process(note)
    catalyst = desk.occurred(bull)
    desk.link(bull, catalyst, CHECK)
    desk.grade(catalyst, "followed", NEWS_2)
    desk.link(bull, None, REPORT)
    claims, ontology = _claim_dump(desk.settings.db_path), desk.ontology_rows()
    for note in (TYPES, VIEWS):
        if change == "edited":
            desk.write(note, "Rewritten.")
        else:
            (desk.settings.data_dir / note).unlink()
    for path in ("scan", "ingest", "scan"):
        if path == "ingest":
            desk.submit_ingest(force=True)
        _pass(desk, path)
    assert (_claim_dump(desk.settings.db_path), desk.ontology_rows()) == (claims, ontology)
    assert [desk.llm.extract_calls.count(note) for note in (TYPES, VIEWS)] == [1, 1]
    assert _unfinished_jobs(desk) == []

    # Later ingestion and the links themselves still work.
    desk.llm.script = {E_GUIDE: [(BULL, "supports")]}
    desk.process(LATER)
    assert desk.evidence(bull) == {REPORT: ("supports", "suggested"), E_GUIDE: ("supports", "suggested")}
    desk.settle(bull)
    assert desk.evidence(bull) == {REPORT: ("supports", "confirmed"), E_GUIDE: ("supports", "confirmed")}
    assert desk.row(bull, catalyst).event_name == MEETING


def test_a_merge_repoints_matches_and_evidence_and_a_linked_node_cannot_be_deleted(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    bull, bear = desk.thesis(), desk.thesis(statement=BEAR)
    for note in (TYPES, VIEWS, LATER):
        desk.process(note)
    loser, survivor = desk.node_id(NEWS_2), desk.node_id(E_GUIDE)
    matched = desk.occurred(bull, "Outcome matched", event=NEWS_2)
    first, second = desk.occurred(bull, "Outcome first"), desk.occurred(bull, "Outcome second")
    alone = desk.occurred(bull, "Outcome alone")
    desk.grade(first, "followed", NEWS_2)  # the loser's link is confirmed and the survivor's is New
    desk.link(bull, first, E_GUIDE, "contradicts")
    desk.grade(second, "did_not_follow", E_GUIDE)  # and the other way round
    desk.link(bull, second, NEWS_2, "supports")
    desk.link(bull, alone, NEWS_2, "contradicts")
    desk.link(bull, None, NEWS_2, "supports")
    desk.settle(bull)
    desk.link(bull, None, E_GUIDE, "contradicts")
    desk.link(bear, None, E_GUIDE, "contradicts")
    desk.link(bear, None, CHECK)

    with OntologyDB(desk.settings.db_path, embedding_dim=DIM, read_only=False) as db:
        for node_id in (loser, survivor, desk.node_id(MEETING), desk.node_id(CHECK)):
            with pytest.raises(sqlite3.IntegrityError):
                db.conn.execute("DELETE FROM nodes WHERE id = ?", (node_id,))
            db.conn.rollback()
        db.merge_node_into(loser, survivor)
        db.merge_node_into(desk.node_id(CHECK), desk.node_id(REPORT))
        assert db.conn.execute("PRAGMA foreign_key_check").fetchall() == []
    for name, (_, rows) in _claim_dump(desk.settings.db_path).items():
        assert loser not in {value for row in rows for value in row}, f"{name} still names a merged event"
    assert desk.row(bull, matched).event_id == survivor
    assert desk.evidence(bull, first) == {E_GUIDE: ("supports", "confirmed")}
    assert desk.evidence(bull, second) == {E_GUIDE: ("contradicts", "confirmed")}
    assert desk.evidence(bull, alone) == {E_GUIDE: ("contradicts", "suggested")}
    assert desk.evidence(bull) == {E_GUIDE: ("supports", "confirmed")}
    assert desk.evidence(bear) == {E_GUIDE: ("contradicts", "suggested"), REPORT: ("supports", "suggested")}


_OLD_THESES = """
CREATE TABLE claim_theses (
    id TEXT PRIMARY KEY, theme_id TEXT NOT NULL REFERENCES nodes(id),{company}
    statement TEXT NOT NULL, {status}created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
"""
_PER_COMPANY = _OLD_THESES.format(
    company=" company_id TEXT NOT NULL REFERENCES nodes(id),",
    status="status TEXT NOT NULL DEFAULT 'candidate' CHECK(status IN ('candidate', 'in', 'out')), "
    "reason TEXT NOT NULL DEFAULT '', ",
)
_OLD_DDL = {
    "phase-1": _OLD_THESES.format(company="", status="") + """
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
""",
    "main": _PER_COMPANY + """
CREATE TABLE claim_catalysts (
    id TEXT PRIMARY KEY, thesis_id TEXT NOT NULL REFERENCES claim_theses(id) ON DELETE CASCADE,
    event TEXT NOT NULL, by_date TEXT NOT NULL, polarity TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
    outcome TEXT NOT NULL, occurred TEXT NOT NULL DEFAULT 'open', event_id TEXT REFERENCES nodes(id),
    followed TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
""",
    "prediction": _PER_COMPANY + """
CREATE TABLE claim_predictions (
    id TEXT PRIMARY KEY, thesis_id TEXT NOT NULL REFERENCES claim_theses(id) ON DELETE CASCADE,
    outcome TEXT NOT NULL, by_date TEXT NOT NULL, polarity TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
    verdict TEXT NOT NULL DEFAULT 'open', event_id TEXT REFERENCES nodes(id), decided_on TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE claim_drivers (
    id TEXT PRIMARY KEY, prediction_id TEXT NOT NULL REFERENCES claim_predictions(id) ON DELETE CASCADE,
    event TEXT NOT NULL, by_date TEXT NOT NULL, effect TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
    verdict TEXT NOT NULL DEFAULT 'open', event_id TEXT REFERENCES nodes(id), created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE claim_links (
    id TEXT PRIMARY KEY, driver_id TEXT REFERENCES claim_drivers(id) ON DELETE CASCADE,
    prediction_id TEXT REFERENCES claim_predictions(id) ON DELETE CASCADE,
    event_id TEXT NOT NULL REFERENCES nodes(id), role TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'suggested',
    reason TEXT NOT NULL DEFAULT '', same_as_event_id TEXT REFERENCES nodes(id), created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE claim_history (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, thesis_id TEXT NOT NULL REFERENCES claim_theses(id) ON DELETE CASCADE,
    prediction_id TEXT, driver_id TEXT, at TEXT NOT NULL, change TEXT NOT NULL, detail TEXT NOT NULL DEFAULT ''
);
""",
}
_THESIS_ROW = ("INSERT INTO claim_theses VALUES ('old_thesis', '{theme}', '{company}', 'Old thesis.', 'candidate', '', "
               "'now', 'now')",)
_OLD_ROWS = {
    "phase-1": (
        "INSERT INTO claim_theses VALUES ('old_thesis', '{theme}', 'Old thesis.', 'now', 'now')",
        "INSERT INTO claim_memberships VALUES ('old_member', 'old_thesis', '{company}', 'in', 'Ships.', 'now', 'now')",
    ),
    "main": (*_THESIS_ROW,
             "INSERT INTO claim_catalysts VALUES ('old_catalyst', 'old_thesis', 'It ships.', '2025-04-10', 'support', "
             "'Why.', 'It sells.', 'open', NULL, 'open', 'now', 'now')"),
    "prediction": (*_THESIS_ROW,
                   "INSERT INTO claim_predictions VALUES ('old_prediction', 'old_thesis', 'It sells.', '2025-04-10', "
                   "'support', 'Why.', 'open', NULL, NULL, 'now', 'now')"),
}


def _give_old_claims(desk: _Desk, shape: str, rows: tuple[str, ...]) -> None:
    ids = {"theme": desk.node_id(THEME), "company": desk.node_id(NVDA)}
    conn = sqlite3.connect(desk.settings.db_path)
    try:
        for (name,) in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'claim_%'").fetchall():
            conn.execute(f"DROP TABLE {name}")
        conn.executescript(_OLD_DDL[shape])
        for row in rows:
            conn.execute(row.format(**ids))
        conn.commit()
    finally:
        conn.close()


@pytest.mark.parametrize("shape", list(_OLD_DDL))
def test_opening_empty_old_claim_tables_gives_the_contracts_shape_which_reopening_keeps(
    tmp_path: Path, shape: str,
) -> None:
    desk = _Desk(tmp_path)
    fresh = _claim_columns(desk.settings.db_path)
    _give_old_claims(desk, shape, ())
    bull = desk.thesis()
    assert _claim_columns(desk.settings.db_path) == fresh
    assert set(fresh) == {"claim_theses", "claim_catalysts", "claim_evidence"}
    desk.process(TYPES)
    catalyst = desk.occurred(bull)
    desk.grade(catalyst, "followed", NEWS_2)
    desk.link(bull, None, FACT)
    kept = _claim_dump(desk.settings.db_path)
    for _ in range(2):
        with OntologyDB(desk.settings.db_path, embedding_dim=DIM, read_only=False):
            pass
    assert _claim_dump(desk.settings.db_path) == kept


@pytest.mark.parametrize(("shape", "rows"), [
    *(pytest.param(shape, rows, id=shape) for shape, rows in _OLD_ROWS.items()),
    *(pytest.param(shape, _OLD_ROWS[shape][:1], id=f"{shape}-thesis-only") for shape in _OLD_ROWS),
])
def test_opening_old_claim_tables_that_hold_a_row_refuses_and_drops_nothing(
    tmp_path: Path, shape: str, rows: tuple[str, ...],
) -> None:
    desk = _Desk(tmp_path)
    _give_old_claims(desk, shape, rows)
    held = _claim_dump(desk.settings.db_path)
    with pytest.raises(LegacyClaimRowsError):
        with OntologyDB(desk.settings.db_path, embedding_dim=DIM, read_only=False):
            pass
    assert _claim_dump(desk.settings.db_path) == held


# --- The demo and test day (proposal home-page)
#
# `ONTOLOGY_TODAY` (an ISO day), read only by `Settings.from_env`, is the day pages and the Did not occur
# check use when set; unset, pages use the real day and the worker its clock, as before. Timestamps and
# leases keep the worker clock. `/api/health` reports it as `today`, null when unset.

DEMO_BY = "2999-06-30"
DEMO_DAY = "2999-07-01"


def _from_env(desk: _Desk, monkeypatch: pytest.MonkeyPatch, day: str | None) -> Settings:
    """The desk's settings as an operator's environment gives them, with `ONTOLOGY_TODAY` set to `day` or unset."""
    env_file = desk.settings.data_dir.parent / "empty.env"
    env_file.write_text("", encoding="utf-8")
    monkeypatch.setenv("EMBEDDING_DIM", str(DIM))
    if day is None:
        monkeypatch.delenv("ONTOLOGY_TODAY", raising=False)
    else:
        monkeypatch.setenv("ONTOLOGY_TODAY", day)
    return Settings.from_env(db_path=desk.settings.db_path, data_dir=desk.settings.data_dir,
                             registry_path=desk.settings.registry_path, env_file=env_file)


def _use(desk: _Desk, settings: Settings) -> None:
    desk.settings = settings
    desk.jobs = ProcessingService(settings)


def test_the_demo_day_dates_the_pages_and_the_did_not_occur_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    desk = _Desk(tmp_path)
    bull = desk.thesis()
    due = desk.catalyst(bull, "Outcome due", by=DEMO_BY, settle=FAR)

    # Unset: the by date is ahead on the page and on the worker clock, as before.
    _use(desk, _from_env(desk, monkeypatch, None))
    assert desk.row(bull, due).past_due is False
    assert not _forms(desk.page(bull), "event.did_not_occur", due)
    desk.refused("event.did_not_occur", catalyst_id=due)

    # Set to the day after the by date: the page asks, offers Did not occur, and the worker accepts it.
    _use(desk, _from_env(desk, monkeypatch, DEMO_DAY))
    page = desk.page(bull)
    assert "data-past-due" in _catalyst_tag(page, due)
    assert _forms(page, "event.did_not_occur", due)
    stamp = desk.clock.now
    desk.claim("event.did_not_occur", catalyst_id=due)
    row = desk.row(bull, due)
    assert (row.occurred, row.followed, row.event_id, row.past_due) == ("did_not_occur", "open", None, False)
    with desk.read() as db:
        (updated,) = db.conn.execute("SELECT updated_at FROM claim_catalysts WHERE id = ?", (due,)).fetchone()
    assert str(updated)[:10] == (stamp + timedelta(minutes=1)).date().isoformat(), "timestamps keep the worker clock"

    # Set to the by date itself: it hasn't passed.
    other = desk.catalyst(bull, "Outcome other", by=DEMO_BY, settle=FAR)
    _use(desk, _from_env(desk, monkeypatch, DEMO_BY))
    assert not _forms(desk.page(bull), "event.did_not_occur", other)
    desk.refused("event.did_not_occur", catalyst_id=other)


def test_the_demo_day_is_set_only_on_purpose_and_health_reports_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    desk = _Desk(tmp_path)

    for day, reported in ((None, None), (DEMO_DAY, DEMO_DAY)):
        settings = _from_env(desk, monkeypatch, day)
        health = TestClient(create_app(settings, llm=desk.llm, agent_model=FakeWebLLM().model)).get("/api/health")
        assert health.status_code == 200
        assert health.json().get("today", "missing") == reported, day

    for bad in ("tomorrow", "2999-13-01", "2999-7-1", "2999-07-01T00:00:00", "07/01/2999"):
        with pytest.raises(ValueError, match="ONTOLOGY_TODAY"):
            _from_env(desk, monkeypatch, bad)

    root = Path(__file__).resolve().parents[1]
    deploy = [root / "deploy.sh", root / ".deploy.env.example", *sorted((root / ".github" / "workflows").glob("*"))]
    for path in deploy:
        assert "ONTOLOGY_TODAY" not in path.read_text(encoding="utf-8"), path
    for line in (root / ".env.example").read_text(encoding="utf-8").splitlines():
        assert "ONTOLOGY_TODAY" not in line or line.lstrip().startswith("#"), line


def test_the_demo_day_dates_the_company_and_theme_pages(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The company and theme pages mark a Waiting catalyst past due on the demo day, as the thesis page does."""
    desk = _Desk(tmp_path)
    bull = desk.thesis()
    desk.catalyst(bull, "Outcome due", by=DEMO_BY, settle=FAR)
    pages = (f"/entity/{desk.node_id(NVDA)}", f"/theme/{desk.node_id(THEME)}")

    def past_due_marks(path: str) -> int:
        response = desk.client().get(path)
        assert response.status_code == 200, path
        page = html.unescape(response.text)
        assert "Outcome due" in page, path
        return page.count("Waiting · Past due")

    _use(desk, _from_env(desk, monkeypatch, None))
    assert [past_due_marks(path) for path in pages] == [0, 0], "unset, a by date in 2999 is ahead"
    _use(desk, _from_env(desk, monkeypatch, DEMO_DAY))
    assert [past_due_marks(path) for path in pages] == [1, 1], "the day after the by date, both pages mark it"
