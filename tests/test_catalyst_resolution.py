"""Ingested notes are final, and claim rows survive a note's file changing, and an older claim shape.

Ledgers: docs/proposals/catalyst-resolution.md, docs/proposals/claim-contract.md, which fixes the claim
layer in tests/test_claim_contract.py. Everything here runs through the worker with a fake LLM and reads
back through read-only contexts and `GET` pages. Worker dates are in 2025.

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
from stock_ontology.services.processing import ProcessingService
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

# A catalyst: (event, by_date, polarity, outcome, settle_by, reason), and the keys its claim takes.
SHIP = ("Rubin racks ship to hyperscalers", "2025-04-10", "support", "Hyperscaler capex guidance rises by a fifth",
        "2025-04-20", "Rubin unlocks the build-out.")
BULL = "Rubin extends NVIDIA's lead."
CATALYST_KEYS = ("event", "by_date", "polarity", "outcome", "settle_by", "reason")

# News events, by note. The fake suggests those in SCRIPT as evidence on every offered thesis.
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
    NOTE_1: [(E_SHIP, "2025-03-02"), (E_CAPEX, "2025-03-03"), (E_RIVAL, "2025-03-04"),
             (E_OFFICE, "2025-03-05"), (E_PRICE, "2025-03-06")],
    NOTE_2: [(E_SHIP_AGAIN, "2025-02-26"), (E_SHIP_THIRD, "2025-02-27")],
    NOTE_3: [(E_REVIEW, "2025-04-08"), (E_CLOUD, "2025-05-12")],
    NOTE_4: [(E_LATEST, "2025-05-13")],
}
SCRIPT = {E_CAPEX: "supports"}


def _field(item: Any, name: str) -> Any:
    return item[name] if isinstance(item, dict) else getattr(item, name)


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

    def __init__(self) -> None:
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
            edges=[ExtractedEdge(from_ref=f"ev{i}", to_ref="e_nvda", relation="RELATES_TO") for i in range(len(events))],
        )

    def synthesize_consensus(self, *, company: Node, events: list[Node], **_: Any) -> ConsensusSynthesis:
        return ConsensusSynthesis(sentiment="positive", support_strength="strong", conviction="high", summary=CONSENSUS,
                                  pillars=["Rubin ramp"], supporting_node_ids=[ev.id for ev in events])

    def suggest_evidence(self, *, theses: list[Any], records: list[Any], **_: Any) -> Any:
        from stock_ontology.models import EvidenceSuggestion, EvidenceSuggestions

        return EvidenceSuggestions(links=[
            EvidenceSuggestion(thesis_id=_field(t, "id"), node_id=_field(r, "id"), polarity=SCRIPT[_field(r, "name")])
            for t in theses for r in records if _field(r, "name") in SCRIPT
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

    def thesis(self, company: str, statement: str) -> str:
        (thesis_id,) = self.claim("claim.thesis.add", {
            "theme_id": self.node_id(THEME), "company_ids": [self.node_id(company)], "statement": statement,
            "sentiment": "positive",
        })["thesis_ids"]
        return thesis_id

    def catalyst(self, thesis_id: str, values: tuple[str, ...] = SHIP) -> str:
        return str(self.claim("claim.catalyst.add", {
            "thesis_id": thesis_id, **dict(zip(CATALYST_KEYS, values, strict=True))})["catalyst_id"])

    def occurred(self, thesis_id: str, event: str) -> str:
        """Add a catalyst and match its event."""
        catalyst_id = self.catalyst(thesis_id)
        self.claim("claim.event.match", {"catalyst_id": catalyst_id, "event_id": self.node_id(event)})
        return catalyst_id

    def grade(self, catalyst_id: str, followed: str, *events: str) -> None:
        self.claim("claim.prediction.grade", {
            "catalyst_id": catalyst_id, "followed": followed, "node_ids": [self.node_id(e) for e in events]})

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



def _evidence(ctx: dict[str, Any]) -> dict[str, tuple[str, str]]:
    """(polarity, basis) of the thesis's own evidence, by record name."""
    return {e.name: (e.polarity, e.basis) for e in ctx["evidence"]}


def _verdicts(ctx: dict[str, Any]) -> dict[str, tuple[str, str]]:
    return {c.id: (c.occurred, c.followed) for c in ctx["catalysts"]}


def _unfinished_jobs(desk: _Desk) -> list[tuple[str, str, str]]:
    with desk.read() as db:
        return [(str(r[0]), str(r[1]), str(r[2] or "")) for r in db.conn.execute(
            "SELECT kind, state, error FROM jobs WHERE state != 'succeeded'")]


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
    bull = desk.thesis(NVDA, BULL)
    assert desk.process(NOTE_1)["state"] == "succeeded"
    catalyst = desk.occurred(bull, E_SHIP)
    desk.grade(catalyst, "followed", E_CAPEX)

    kept = _claim_dump(desk.settings.db_path)
    assert set(kept) == {"claim_theses", "claim_catalysts", "claim_evidence"}
    assert all(rows for _, rows in kept.values())
    for _ in range(2):
        with OntologyDB(desk.settings.db_path, embedding_dim=DIM, read_only=False):
            pass
    assert _claim_dump(desk.settings.db_path) == kept, "reopening the new shape changes no claim"
    assert _verdicts(desk.context(bull)) == {catalyst: ("occurred", "followed")}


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
    return _verdicts(ctx), _evidence(ctx), _claim_dump(desk.settings.db_path)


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
    _Desk, str, dict[str, list[str]], tuple[Any, ...], dict[str, Any], TestClient,
]:
    """A processed NOTE_1 with a matched event, a graded record and a New suggestion on its events."""
    desk = _Desk(tmp_path, _NewsLLM())
    bull = desk.thesis(NVDA, BULL)
    first = desk.process(NOTE_1)
    assert first["state"] == "succeeded", first
    desk.grade(desk.occurred(bull, E_SHIP), "did_not_follow", E_RIVAL)
    assert _evidence(desk.context(bull)) == {E_CAPEX: ("supports", "suggested")}, "a suggestion stays New"
    if old:
        _make_old(desk, SEED, NOTE_1)
    events = _note_events(desk, NOTE_1)
    assert all(len(ids) == 1 for ids in events.values()), events
    claims = _claim_state(desk, bull)
    return desk, bull, events, claims, _note_state(desk, NOTE_1), desk.client()


@AGES
def test_an_ingested_note_keeps_its_facts_and_claim_links_when_its_file_changes(tmp_path: Path, old: bool) -> None:
    desk, bull, events, claims, recorded, client = _linked_note(tmp_path, old)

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
    assert _claim_state(desk, bull) == claims, "matches, evidence and verdicts survive the edit"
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
    desk, bull, events, claims, recorded, client = _linked_note(tmp_path, old)

    # The file is deleted: its facts stay, the note is recorded missing, and later notes ingest.
    (desk.settings.data_dir / NOTE_1).unlink()
    desk.clock.advance(minutes=1)
    desk.worker().run_once()
    assert _unfinished_jobs(desk) == [], "a deleted linked note fails no job and blocks no scan"
    assert _note_events(desk, NOTE_1) == events
    assert _claim_state(desk, bull) == claims, "matches, evidence and verdicts survive the delete"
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

    # The New suggestion on the deleted note's event is still usable.
    desk.claim("claim.thesis.settle", {"thesis_id": bull, "status": "accept", "reason": "The raise is here."})
    assert _evidence(desk.context(bull)) == {E_CAPEX: ("supports", "confirmed")}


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
        conn.execute("INSERT INTO edges VALUES ('synth', ?, ?, 'RELATES_TO', '{\"basis\": \"synthesized\"}', ?, "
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
