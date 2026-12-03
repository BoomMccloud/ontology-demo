"""A note's publish date: the one exact day a passage of its text gives as its own, stored once on the
note and shown on its page beside when it was ingested (proposal `publish-date`)."""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

import stock_ontology.cli as cli_module
from stock_ontology.config import Settings
from stock_ontology.db import OntologyDB
from stock_ontology.i18n import translate
from stock_ontology.llm.base import BaseLLMProvider
from stock_ontology.models import ConsensusSynthesis, Node
from stock_ontology.registry import load_registry
from stock_ontology.search import search_ontology
from stock_ontology.services import ProcessingService
from stock_ontology.services.corrections import review_note_correction
from stock_ontology.web import create_app
from stock_ontology.worker import Worker, plan_rollout

DIM = 8
SHIPPED = Path(__file__).resolve().parents[1] / "ontology_registry.json"
TEXT = "# Acme check\n\nPublished: January 30, 2027\n\nOrders rose on November 20, 2026.\n"
PASSAGE = "Published: January 30, 2027"
DAY = "2027-01-30"
OTHER_TEXT = "Published: March 5, 2027\n\nOrders rose on November 20, 2026.\n"
OMITTED = object()  # an answer that leaves the field out

ENTITIES: dict[str, Any] = {
    "entities": [
        {"temp_id": "e1", "name": "Acme", "summary": "c", "entity_type": "company",
         "facets": [{"key": "sector", "value": "Tech"}]},
        {"temp_id": "e2", "name": "Jo Lee", "summary": "p", "entity_type": "person",
         "facets": [{"key": "role", "value": "Analyst"}, {"key": "organization", "value": "Acme"}]},
    ],
    "edges": [{"from_ref": "e2", "to_ref": "e1", "relation": "WORKS_AT"}],
}
EVENTS: dict[str, Any] = {
    "events": [
        {"temp_id": "ev1", "name": "Orders rose", "summary": "s", "event_type": "news", "status": "occurred",
         "event_date": "2026-11-20", "facets": [{"key": "source_date", "value": "2026-11-02"}]},
        {"temp_id": "ev2", "name": "Undated claim", "summary": "s", "event_type": "news", "status": "occurred",
         "event_date": None, "facets": []},
    ],
    "edges": [{"from_ref": "ev1", "to_ref": "{acme}", "relation": "RELATES_TO"},
              {"from_ref": "ev2", "to_ref": "{acme}", "relation": "RELATES_TO"}],
}
VIEWS: dict[str, Any] = {
    "views": [{"temp_id": "v1", "name": "Undated view", "summary": "s", "view_type": "analyst_report",
               "sentiment": "positive", "as_of": None, "facets": []}],
    "edges": [{"from_ref": "v1", "to_ref": "{acme}", "relation": "RELATES_TO"}],
}


class _LLM(BaseLLMProvider):
    """Offline model answering through the real prompts and schemas. `passages` is what it names as each
    file's publish date: text, None, OMITTED, or a function of the prompt."""

    name = "fake"
    chat_model = "fake"

    def __init__(self, *, staged: bool = True, **passages: Any) -> None:
        self.passages = {key.replace("_md", ".md"): value for key, value in passages.items()}
        self.calls: list[tuple[str, str]] = []  # (schema name, prompt)
        self.fail_next: list[str] = []  # schema names that fail once, as a provider outage
        self.spoil: list[str] = []  # schema names whose next answer the registry refuses
        if not staged:
            self.extract_stage = None  # type: ignore[assignment]  # one extraction call

    def is_configured(self) -> bool:
        return True

    def format_chain_summary(self) -> str:
        return "fake"

    def generate_agent_reply(self, **_: Any) -> Any:
        raise NotImplementedError

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[1.0] + [0.0] * (DIM - 1) for _ in texts]

    def count(self, schema: str) -> int:
        return sum(name == schema for name, _ in self.calls)

    def generate_structured(self, *, system_instruction: str, prompt: str, schema: type[Any]) -> Any:
        kind = schema.__name__
        self.calls.append((kind, prompt))
        if kind in self.fail_next:
            self.fail_next.remove(kind)
            raise RuntimeError("provider down")  # noqa: TRY003
        if schema is ConsensusSynthesis:
            return ConsensusSynthesis(sentiment="positive", support_strength="moderate", conviction="medium",
                                      summary="s", pillars=["p"])
        parts = {"EntityStageResult": [ENTITIES], "EventStageResult": [EVENTS], "ViewStageResult": [VIEWS],
                 "ExtractionResult": [ENTITIES, EVENTS, VIEWS]}
        if kind not in parts:
            return schema.model_validate({name: [] for name in schema.model_fields})
        # Earlier runs' IDs, and stored records, are listed in the prompt; a single call uses its own.
        found = re.search(r"\[([\w.]+)\] \(entity:company\) Acme", prompt)
        acme = found.group(1) if found else "e1"
        answer: dict[str, Any] = {}
        for part in parts[kind]:
            for key, items in json.loads(json.dumps(part).replace("{acme}", acme)).items():
                answer.setdefault(key, []).extend(items)
        file = json.loads(prompt.split("Source file metadata: ", 1)[1].split("\n", 1)[0])["file_path"]
        if kind in ("EventStageResult", "ExtractionResult"):
            named = self.passages.get(file, OMITTED)
            if callable(named):
                named = named(prompt)
            if named is not OMITTED:
                answer["published_text"] = named
        if kind in self.spoil:
            self.spoil.remove(kind)
            if "views" in answer:
                answer["views"][0]["facets"].append({"key": "target_price", "value": "$650"})
            else:
                answer["events"][0]["name"] = "x" * 201
        return schema.model_validate(answer)


class _Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 11, 24, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


class _Desk:
    """One workspace: notes, a worker on a fixed clock, and the note page."""

    def __init__(self, tmp_path: Path, llm: _LLM) -> None:
        self.llm = llm
        self.clock = _Clock()
        data_dir = tmp_path / "data"
        data_dir.mkdir(parents=True)
        self.settings = Settings(db_path=tmp_path / "o.db", embedding_dim=DIM, data_dir=data_dir, registry_path=SHIPPED)
        self.jobs = ProcessingService(self.settings)

    def note(self, name: str, text: str) -> Path:
        path = self.settings.data_dir / name
        path.write_text(text, encoding="utf-8")
        return path

    def work(self, *, scan: bool = False) -> None:
        self.clock.now += timedelta(minutes=10)  # past any retry's wait
        Worker(self.settings, llm_factory=lambda _s: self.llm, clock=self.clock).run_once(scan=scan)

    def done(self, ref: Any) -> None:
        self.work()
        status = self.jobs.get_status(ref.job_id)
        assert status["state"] == "succeeded", status["error"]

    def ingest(self, path: str, *files: str, force: bool = False) -> None:
        """Ingest by one of the three paths a note can take."""
        if path == "scan":
            self.work(scan=True)
        elif path == "ingest":
            self.done(self.jobs.submit_operator("ingest", {"force": force, "data_dir": str(self.settings.data_dir)}))
        else:
            for file in files:
                self.done(self.jobs.request_processing(file))

    def open(self, *, read_only: bool = True) -> OntologyDB:
        return OntologyDB(self.settings.db_path, embedding_dim=DIM, read_only=read_only, registry=load_registry(SHIPPED))

    def rows(self) -> dict[str, dict[str, Any]]:
        with closing(sqlite3.connect(self.settings.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            return {row["file_path"]: dict(row) for row in conn.execute("SELECT * FROM ingestion_log")}

    def client(self) -> TestClient:
        return TestClient(create_app(self.settings, llm=self.llm))

    def reader(self, file: str, fmt: str = "rendered") -> str:
        """The note page's own words about the note, without the note's text."""
        page = self.client().get("/catalog", params={"file": file, "format": fmt})
        assert page.status_code == 200
        start, end = page.text.index("data-note-reader"), page.text.index(f"<h2>{translate('note_reader.original', lang='en')}")
        return " ".join(unescape(re.sub(r"<[^>]*>", " ", "<" + page.text[start:end])).split())

    def check(self, file: str, day: str | None) -> None:
        """The note's row, its state and its page agree on `day`, and the page says when it was ingested."""
        row = self.rows()[file]
        with self.open() as db:
            state = db.get_note_state(file)
        assert state is not None
        assert (row.get("publish_date"), state.get("publish_date")) == (day, day)
        shown = self.reader(file)
        ingested = datetime.fromisoformat(row["ingested_at"]).strftime("%Y-%m-%d %H:%M UTC")
        assert re.search(rf"\bIngested\W+{ingested}", shown), shown
        if day is None:
            assert "Published" not in shown
        else:
            assert re.search(rf"\bPublished\W+{day}\b", shown), shown

    def log_checks(self, **days: str | None) -> None:
        """Check every named note, then again after a second writable open."""
        for _ in range(2):
            for key, day in days.items():
                self.check(key.replace("_md", ".md"), day)
            with self.open(read_only=False):
                pass


PATHS = pytest.mark.parametrize("path", ["process", "scan", "ingest"])
STAGED = pytest.mark.parametrize("staged", [True, False], ids=["staged", "single"])


# --- The primary claim: a stated day is stored and shown, on every path


@PATHS
@STAGED
def test_the_day_a_passage_gives_is_stored_and_shown(tmp_path: Path, path: str, staged: bool) -> None:
    desk = _Desk(tmp_path, _LLM(staged=staged, a_md=PASSAGE, b_md="Published: March 5, 2027", c_md=None))
    desk.note("a.md", TEXT)
    desk.note("b.md", OTHER_TEXT)
    desk.note("c.md", TEXT + "Third.\n")
    desk.ingest(path, "a.md", "b.md", "c.md")
    desk.log_checks(a_md=DAY, b_md="2027-03-05", c_md=None)
    raw = desk.reader("a.md", fmt="raw")
    assert re.search(rf"\bPublished\W+{DAY}\b", raw), "the raw view shows it too"


@pytest.mark.parametrize(("text", "passage", "day"), [
    ("Published: 30 January 2027\n", "Published: 30 January 2027", "2027-01-30"),
    ("# Acme\n\nLONDON, January 30, 2027\n", "LONDON, January 30, 2027", "2027-01-30"),
    ("# Acme\n\n**Date:** 2027-01-30  \nBody 2026-11-20\n", "**Date:** 2027-01-30", "2027-01-30"),
    ("Published:\n  January   30, 2027\n", "Published: January 30, 2027", "2027-01-30"),
    ("发布日期：2026年11月20日\n", "发布日期：2026年11月20日", "2026-11-20"),
    ("Publié le 1er novembre 2026\n", "Publié le 1er novembre 2026", "2026-11-01"),
    ("게시일: 2027년 1월 30일\n", "게시일: 2027년 1월 30일", "2027-01-30"),
    ("Published January 30, 2027, updated February 2, 2027\n", "updated February 2, 2027", "2027-02-02"),
    ("Published: December 31, 2099\n", "Published: December 31, 2099", "2099-12-31"),
    ("Released January 30, 2027. Prices as of January 28, 2027.\n", "Released January 30, 2027", "2027-01-30"),
], ids=["labelled", "dateline", "header", "reflowed", "zh", "fr", "ko", "updated", "after-ingestion", "own-not-as-of"])
def test_each_kind_of_stated_day_is_read_from_its_passage(tmp_path: Path, text: str, passage: str, day: str) -> None:
    desk = _Desk(tmp_path, _LLM(a_md=passage))
    desk.note("a.md", text + "Orders rose on November 20, 2026.\n")
    desk.ingest("process", "a.md")
    desk.log_checks(a_md=day)


@STAGED
@pytest.mark.parametrize("failure", ["later run refused", "naming run refused", "job retried"])
def test_a_retried_run_stores_the_day_of_the_extraction_that_was_kept(
    tmp_path: Path, failure: str, staged: bool
) -> None:
    answers = [PASSAGE]
    llm = _LLM(staged=staged, a_md=lambda _prompt: answers.pop(0) if len(answers) > 1 else answers[0])
    naming = "EventStageResult" if staged else "ExtractionResult"
    later = "ViewStageResult" if staged else "ExtractionResult"
    if failure == "later run refused":
        llm.spoil = [later]
    elif failure == "naming run refused":
        llm.spoil = [naming]
        answers.insert(0, "Orders rose on November 20, 2026")  # the refused answer's passage
    else:
        llm.fail_next = [later]
    desk = _Desk(tmp_path, llm)
    desk.note("a.md", TEXT)
    ref = desk.jobs.request_processing("a.md")
    desk.work()
    desk.work()
    assert desk.jobs.get_status(ref.job_id)["state"] == "succeeded"
    assert llm.count(later) == 2, "the failure did not happen"
    desk.log_checks(a_md=DAY)


# --- Every other note has none


@STAGED
@pytest.mark.parametrize(("text", "passage"), [
    ("Acme note.\n", "2027-01-30"),
    ("Acme note.\n", lambda prompt: json.loads(prompt.split("Source file metadata: ", 1)[1].split("\n", 1)[0])["ingested_at"][:10]),
    (TEXT, "Published: 30 January 2027"),
    ("Published November 20. Revenue guidance for 2026.\n", "Published November 20"),
    ("Published January 2027\n", "Published January 2027"),
    ("Published in Q1 2027\n", "Published in Q1 2027"),
    ("Published February 30, 2027\n", "Published February 30, 2027"),
    ("Published January 30, 2027, updated February 2, 2027\n", "Published January 30, 2027, updated February 2, 2027"),
    ("Published November 11–12, 2026\n", "Published November 11–12, 2026"),
    ("Dated 11/12/2026\n", "Dated 11/12/2026"),
    ("As of January 30, 2027\n", "As of January 30, 2027"),
    ("Dated as of 30 January 2027\n", "Dated as of 30 January 2027"),
    ("As of January 30, 2027\n", "January 30, 2027"),
    ("As of: January 30, 2027\n", "January 30, 2027"),
    ("Prices as\nof January 30, 2027\n", "January 30, 2027"),
    (TEXT, None),
    (TEXT, OMITTED),
    (TEXT, ""),
], ids=["only-in-path", "ingestion-day", "not-verbatim", "no-year", "month", "quarter", "no-such-day", "two-days",
        "day-range", "ambiguous", "as-of", "dated-as-of", "follows-as-of", "follows-as-of-colon", "follows-split-as-of",
        "named-none", "omitted", "blank-passage"])
def test_no_day_is_stored_without_one_exact_stated_day(
    tmp_path: Path, text: str, passage: Any, staged: bool
) -> None:
    """Read beside a note that has one, so an empty date can't pass by storing nothing at all."""
    file = "2027-01-30_note.md"
    desk = _Desk(tmp_path, _LLM(staged=staged, control_md=PASSAGE, **{file.replace(".md", "_md"): passage}))
    desk.note("control.md", TEXT + "Control.\n")
    desk.note(file, text)
    desk.ingest("process", "control.md", file)
    assert desk.llm.count("EventStageResult" if staged else "ExtractionResult") == 2, "a refused passage costs no rerun"
    desk.log_checks(control_md=DAY, **{file.replace(".md", "_md"): None})


@PATHS
def test_a_blank_note_has_no_publish_date(tmp_path: Path, path: str) -> None:
    desk = _Desk(tmp_path, _LLM(a_md=PASSAGE, blank_md=PASSAGE))
    desk.note("a.md", TEXT)
    desk.note("blank.md", "\n \n")
    desk.ingest(path, "a.md", "blank.md")
    assert desk.llm.count("EventStageResult") == 1
    desk.log_checks(a_md=DAY, blank_md=None)


def test_a_note_that_is_not_ingested_shows_neither_date(tmp_path: Path) -> None:
    desk = _Desk(tmp_path, _LLM(a_md=PASSAGE))
    desk.note("a.md", TEXT)
    desk.ingest("process", "a.md")
    desk.note("new.md", TEXT + "New.\n")
    shown = desk.reader("new.md")
    assert "Published" not in shown and "Ingested" not in shown
    desk.check("a.md", DAY)


# --- Guardrail: a logged note's publish date never changes


def _scan(desk: _Desk) -> str:
    desk.ingest("scan")
    return "a.md"


def _moved(desk: _Desk) -> str:
    desk.settings.data_dir.joinpath("a.md").rename(desk.settings.data_dir / "moved.md")
    desk.llm.passages["moved.md"] = "Orders rose on November 20, 2026"
    _scan(desk)
    return "moved.md"


def _changed(desk: _Desk) -> str:
    desk.note("a.md", OTHER_TEXT)
    desk.llm.passages["a.md"] = "Published: March 5, 2027"
    _scan(desk)
    desk.ingest("process", "a.md")
    assert 'data-note-state="changed"' in desk.client().get("/catalog", params={"file": "a.md"}).text
    return "a.md"


def _missing(desk: _Desk) -> str:
    desk.settings.data_dir.joinpath("a.md").unlink()
    _scan(desk)
    assert 'data-note-state="missing"' in desk.client().get("/catalog", params={"file": "a.md"}).text
    return "a.md"


def _restored(desk: _Desk) -> str:
    _missing(desk)
    desk.note("a.md", TEXT)
    return _scan(desk)


def _reprocessed(desk: _Desk) -> str:
    desk.ingest("process", "a.md")
    return "a.md"


def _forced(desk: _Desk) -> str:
    desk.ingest("ingest", force=True)
    return "a.md"


def _entity(desk: _Desk, name: str) -> Node:
    with desk.open() as db:
        node = db.find_by_name_or_alias(name, node_type="entity")
    assert node is not None
    return node


def _corrected(desk: _Desk) -> str:
    path = desk.settings.data_dir / "a.md"
    with desk.open() as db:
        reviewed = review_note_correction(
            db, path, desk.settings.data_dir, kind="person", changes={"role": "Strategist"}, record=_entity(desk, "Jo Lee").id)
    desk.done(desk.jobs.submit_correction("note.ontology.correction", "a.md", reviewed))
    desk.done(desk.jobs.submit_correction("note.entity.delete", "a.md", {
        "entity_id": _entity(desk, "Jo Lee").id, "expected_hash": reviewed["expected_hash"]}))
    return "a.md"


def _merged(desk: _Desk) -> str:
    acme = _entity(desk, "Acme")
    with desk.open(read_only=False) as db:
        db.upsert_node(Node(id="ent_kept", node_type="entity", name="Acme Holdings", summary="c", facets=acme.facets))
        db.merge_node_into(acme.id, "ent_kept")
    return "a.md"


def _repaired(desk: _Desk) -> str:
    with desk.open(read_only=False) as db:
        db.upsert_node(Node(id="evt_orphan", node_type="event", name="Orphan", summary="s", source_doc_id="doc_gone",
                            facets={"event_type": "news", "status": "occurred", "sentiment": "neutral"}))
    plan = plan_rollout(desk.settings, load_registry(SHIPPED), adoption=False)
    desk.done(desk.jobs.submit_operator("repair", plan.job_payload(desk.settings, adoption=False)))
    with desk.open() as db:
        assert db.get_node("evt_orphan") is None, "the repair did not run"
    return "a.md"


def _artifacts_removed(desk: _Desk) -> str:
    with desk.open(read_only=False) as db:
        state = db.get_note_state("a.md")
        assert state is not None
        db.delete_document_artifacts(state["doc_id"])
    return "a.md"


def _logged_again(desk: _Desk) -> str:
    row = desk.rows()["a.md"]
    with desk.open(read_only=False) as db:
        db.upsert_ingestion_log("a.md", row["doc_id"], row["content_hash"], size=1, mtime_ns=1)
    return "a.md"


@pytest.mark.parametrize("happens", [
    _scan, _moved, _changed, _missing, _restored, _reprocessed, _forced, _corrected, _merged, _repaired,
    _artifacts_removed, _logged_again,
], ids=lambda f: f.__name__.strip("_"))
def test_a_logged_publish_date_outlives_what_happens_to_its_note(tmp_path: Path, happens: Callable[[_Desk], str]) -> None:
    desk = _Desk(tmp_path, _LLM(a_md=PASSAGE, b_md=None))
    desk.note("a.md", TEXT)
    desk.note("b.md", TEXT + "None named.\n")
    desk.ingest("scan")  # so a later Process is a new job and reaches the note
    desk.check("a.md", DAY)
    # From here the model would answer differently about both notes.
    desk.llm.passages.update({"a.md": "Orders rose on November 20, 2026", "b.md": PASSAGE})
    extracted = desk.llm.count("EventStageResult")
    file = happens(desk)
    assert desk.llm.count("EventStageResult") == extracted, "a logged note is final"
    for _ in range(2):
        desk.check(file, DAY)
        assert desk.rows()["b.md"].get("publish_date") is None
        with desk.open(read_only=False):
            pass


# --- Guardrail: databases and notes from before


def _older(tmp_path: Path) -> _Desk:
    """A workspace whose notes were logged before the column existed."""
    desk = _Desk(tmp_path, _LLM(a_md=PASSAGE, b_md=PASSAGE))
    desk.note("a.md", TEXT)
    desk.note("b.md", TEXT + "B.\n")
    desk.ingest("scan")
    with closing(sqlite3.connect(desk.settings.db_path)) as conn, conn:
        if "publish_date" in {row[1] for row in conn.execute("PRAGMA table_info(ingestion_log)")}:
            conn.execute("ALTER TABLE ingestion_log DROP COLUMN publish_date")
    return desk


def test_an_older_database_gains_the_column_once_and_its_notes_stay_empty(tmp_path: Path) -> None:
    desk = _older(tmp_path)
    before = desk.rows()
    assert "publish_date" not in before["a.md"]
    for _ in range(2):
        with desk.open(read_only=False) as db:
            assert {"a.md", "b.md"} == set(db.get_ingestion_log())
        assert desk.rows() == {file: {**row, "publish_date": None} for file, row in before.items()}

    # Nothing done to an earlier note gives it a date, while a new note gets one.
    desk.ingest("process", "a.md")
    desk.ingest("ingest", force=True)
    desk.settings.data_dir.joinpath("b.md").rename(desk.settings.data_dir / "moved.md")
    desk.llm.passages.update({"moved.md": PASSAGE, "new.md": "Published: March 5, 2027"})
    desk.note("new.md", OTHER_TEXT)
    desk.ingest("scan")
    desk.log_checks(a_md=None, moved_md=None, new_md="2027-03-05")


def test_an_older_database_opened_read_only_still_serves_the_note_page(tmp_path: Path) -> None:
    desk = _older(tmp_path)
    before = desk.rows()
    desk.settings.data_dir.joinpath("b.md").unlink()
    with desk.open() as db:
        assert db.get_note_state("a.md") is not None
    for file in ("a.md", "b.md"):  # b.md is missing
        desk.check(file, None)
    client = desk.client()
    assert all(client.get(url).status_code == 200 for url in ("/", "/catalog", "/search?q=Acme"))
    assert desk.rows() == before, "a read-only database is not changed"


# --- Guardrail: the date is on the note and nowhere else

_IDS = re.compile(r"\b(?:ent|evt|vw|vw_cons|thm|edge|pedge|doc|ths|cat)_[0-9a-zA-Z_]+")
_TIMES = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d[0-9:.+Z]*")


def _plain(value: Any) -> list[str]:
    """`value` as sorted JSON lines without generated IDs and timestamps."""
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True, indent=1, default=str)
    return sorted(_TIMES.sub("T", _IDS.sub("ID", text)).splitlines())


def _graph(desk: _Desk) -> dict[str, Any]:
    """Everything the date must not reach: stored rows, eligibility, model input, and search results."""
    with desk.open() as db:
        nodes = {node.id: node for node in db.list_all_nodes()}
        records = [n for n in nodes.values() if n.node_type in ("event", "view")]
        theses = {t["statement"]: t for t in db.claims.list_theses("thm_desk")}
        thesis = theses["Watched"]
        catalyst = thesis["catalysts"][0]
        occurred = thesis["catalysts"][1]
        return {
            "nodes": sorted(json.dumps(_plain({"type": n.node_type, "name": n.name, "summary": n.summary,
                                               "aliases": n.aliases, "facets": n.facets})) for n in nodes.values()),
            "edges": sorted(json.dumps(_plain({"from": nodes[r["from_id"]].name, "to": nodes[r["to_id"]].name,
                                               "relation": r["relation"], "facets": json.loads(r["facets_json"])}))
                            for r in db.conn.execute("SELECT * FROM edges")),
            "source_dates": {n.name: n.facets["source"].get("date") for n in records if "source" in n.facets},
            "match": sorted(r["name"] for r in db.claims.match_events(thesis, catalyst)),
            "evidence": sorted(r["name"] for r in db.claims.target_records(thesis)),
            "outcome evidence": sorted(r["name"] for r in db.claims.target_records(thesis, occurred)),
            "search": {
                query: sorted((hit.node.name, hit.match_reason, round(hit.score, 6))
                              for group in (found.signals, found.entities) for hit in group)
                for query in ("Acme", "Undated", "January 2027", "2027", "Orders", "2026-11")
                for found in [search_ontology(db, None, query, data_dir=None, today=datetime(2026, 12, 1, tzinfo=UTC).date())]
            },
            "links": sorted((r["polarity"], r["basis"]) for r in db.conn.execute("SELECT * FROM claim_evidence")),
            "model input": sorted(json.dumps(_plain(prompt)) for kind, prompt in desk.llm.calls),
        }


def _watched(tmp_path: Path, passage: Any) -> _Desk:
    """A desk with an open thesis on Acme before a note whose passage the model names, or doesn't."""
    desk = _Desk(tmp_path, _LLM(seed_md=None, a_md=passage))
    desk.note("seed.md", "Seed: orders rose on November 20, 2026.\n")
    desk.ingest("process", "seed.md")
    acme = _entity(desk, "Acme").id
    now = "2026-11-01T00:00:00+00:00"
    with desk.open(read_only=False) as db:
        db.upsert_node(Node(id="thm_desk", node_type="theme", name="Desk", summary="s", facets={"stage": "emerging"}))
        (thesis,) = db.claims.add_theses("thm_desk", [acme], "Watched", "positive", now)
        for _ in range(2):
            last = db.claims.add_catalyst(thesis, event="E", by_date="2027-03-31", polarity="support", outcome="O",
                                          settle_by="2027-06-30", reason="R", now=now)
        event = next(n for n in db.list_nodes(node_type="event") if n.name == "Orders rose")
        with db.transaction():
            db.claims.set_occurred(last, "occurred", event.id, now)
    desk.note("a.md", TEXT)
    desk.ingest("process", "a.md")
    return desk


def test_the_date_reaches_nothing_but_its_note(tmp_path: Path) -> None:
    dated, undated = _watched(tmp_path / "dated", PASSAGE), _watched(tmp_path / "undated", None)
    with_date, without = _graph(dated), _graph(undated)
    assert with_date == without
    assert with_date["match"] == with_date["evidence"] == with_date["outcome evidence"] == ["Orders rose"] * 2, "an undated record still can't be"
    assert with_date["source_dates"] == {"Orders rose": "2026-11-02", "Undated claim": None, "Undated view": None}
    assert dated.llm.count("EvidenceAnswer") == 1 and dated.llm.count("ConsensusSynthesis") >= 1

    # The stored day is written in no other column of any table, and no answer about another thing has it.
    with closing(sqlite3.connect(dated.settings.db_path)) as conn:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND sql NOT LIKE '%VIRTUAL%'")]
        holding = {table for table in tables for row in conn.execute(f"SELECT * FROM {table}")  # noqa: S608
                   if any(DAY in value for value in row if isinstance(value, str))}
    assert holding == {"ingestion_log"}
    assert not any(DAY in prompt for _, prompt in dated.llm.calls)
    client = dated.client()
    pages = ("/", "/catalog", "/catalog?view=author", f"/entity/{_entity(dated, 'Acme').id}", "/entity/thm_desk", "/search?q=Acme")
    for url in pages:
        page = client.get(url)
        assert DAY not in page.text, url
    dated.check("a.md", DAY)


def test_lists_do_not_gain_the_date(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    desk = _Desk(tmp_path, _LLM(a_md=PASSAGE))
    desk.note("a.md", TEXT)
    desk.ingest("process", "a.md")
    desk.check("a.md", DAY)
    with desk.open() as db:
        assert DAY not in json.dumps(db.get_ingestion_log())
    monkeypatch.setattr(cli_module, "_load_settings", lambda *_a, **_k: desk.settings)
    listed = CliRunner().invoke(cli_module.app, ["note", "list", "--json"])
    assert listed.exit_code == 0, listed.output
    assert DAY not in listed.stdout and "a.md" in listed.stdout
