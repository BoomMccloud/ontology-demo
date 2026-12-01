"""A PM marks a newer event as replacing an older one, and both events stay as their notes stated them.

Ledger: docs/proposals/replaced-events-and-dated-relationships.md. The mark is a `SUPERSEDES` edge from the
newer event to the older one, made and removed by a relationship correction in the newer event's note.
Everything here runs through the note reader's routes, the worker with a fake LLM, and rendered pages, on
temporary databases. Worker dates are in 2025.

What a page shows:
  - An older event's row says "Replaced by", and the newer event's row says "Replaces". Each is followed by a
    link whose text holds the other event's name and whose address ends in `#node-<event ID>`, on a page with
    that row.
  - A row is the event's table row on a company or theme page, its item under a theme's companies, the matched
    event of a catalyst on a thesis, theme or company page, a thesis's evidence item, and a search result.
"""

from __future__ import annotations

import re
import shutil
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from web_support import DIM, FakeWebLLM, unit_vec

from stock_ontology.audit import run_ontology_audit
from stock_ontology.config import Settings
from stock_ontology.db import OntologyDB
from stock_ontology.models import (
    ConsensusSynthesis,
    EvidenceSuggestion,
    EvidenceSuggestions,
    ExtractedEdge,
    ExtractedEntity,
    ExtractedEvent,
    ExtractedTheme,
    ExtractedView,
    ExtractionResult,
    FacetKV,
    Node,
)
from stock_ontology.registry import RelationSpec, load_registry, save_registry
from stock_ontology.services.processing import ProcessingService
from stock_ontology.web import create_app
from stock_ontology.worker import Worker, load_repair_registry, plan_rollout

SHIPPED_REGISTRY = Path(__file__).resolve().parents[1] / "ontology_registry.json"
NVDA = "NVIDIA"
THEME = "AI Data Center Power Bottleneck"
SEED = "seed.md"

SEP = "Rubin launch set for September"
NOV = "Rubin launch set for November"
EARLY = "Rubin launch window confirmed"
UNDATED = "Rubin launch timing discussed"
OPEN_DAY = "Rubin open day moved"
OPEN_DAY_2 = "Rubin open day moved again"
LATER = "Rubin samples reach customers"
MODEL_OLD = "Rubin board plan"
MODEL_NEW = "Rubin board plan update"
VIEW_OLD = "Buy into the Rubin launch"
VIEW_NEW = "Hold until the Rubin launch"
MARCH, JUNE, THIRD, UNDATED_NOTE, DAY_1, DAY_2, LATER_NOTE, MODEL_NOTE = (
    "march.md", "june.md", "third.md", "undated.md", "day_1.md", "day_2.md", "later.md", "model.md",
)

# Each note's events, as (name, date or None), and its views.
EVENTS: dict[str, list[tuple[str, str | None]]] = {
    MARCH: [(SEP, "2025-03-10")],
    JUNE: [(NOV, "2025-03-20")],
    THIRD: [(EARLY, "2025-03-02")],
    UNDATED_NOTE: [(UNDATED, None)],
    DAY_1: [(OPEN_DAY, "2025-03-11")],
    DAY_2: [(OPEN_DAY_2, "2025-03-12")],
    LATER_NOTE: [(LATER, "2025-03-25")],
    MODEL_NOTE: [(MODEL_OLD, "2025-03-13"), (MODEL_NEW, "2025-03-14")],
}
VIEWS = {MARCH: VIEW_OLD, JUNE: VIEW_NEW}

# The event that SEP is matched to, and a catalyst that stays open.
MATCHED = ("Rubin racks ship to hyperscalers", "2025-04-10", "support", "Capex guidance rises by a fifth",
           "2025-04-20", "Rubin unlocks the build-out.")
OPEN = ("Rubin gets a second source", "2025-04-12", "support", "Rubin supply doubles", "2025-04-22",
        "Supply was the limit.")
CATALYST_KEYS = ("event", "by_date", "polarity", "outcome", "settle_by", "reason")


class _Clock:
    def __init__(self) -> None:
        self.now = datetime(2025, 3, 1, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


class _LLM:
    """Offline fake: scripted extraction per note, a fixed consensus, and every event suggested. It keeps
    what each call was given."""

    model_name = "fake-replaced-events"

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.older_id = ""  # an existing event the model claims MODEL_NEW supersedes

    def format_chain_summary(self) -> str:
        return "fake"

    def close(self) -> None:
        return None

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(("embed", {"texts": list(texts)}))
        return [unit_vec(0) for _ in texts]

    def extract_document(self, *, source_meta: dict[str, Any], **inputs: Any) -> ExtractionResult:
        self.calls.append(("extract", inputs))
        name = Path(str(source_meta["file_path"])).name
        company = ExtractedEntity(temp_id="e_nvda", name=NVDA, summary="GPU maker.", aliases=["NVDA"],
                                  entity_type="company", facets=[FacetKV(key="sector", value="Semiconductors")])
        theme = ExtractedTheme(temp_id="t_power", name=THEME, summary="Power limits.", stage="accelerating")
        if name == SEED:
            return ExtractionResult(entities=[company], themes=[theme], edges=[
                ExtractedEdge(from_ref="e_nvda", to_ref="t_power", relation="EXPOSED_TO",
                              facets=[FacetKV(key="sentiment", value="positive")]),
            ])
        events = [ExtractedEvent(temp_id=f"ev{i}", name=event, summary=f"{event}, the note says.",
                                 event_type="news", event_date=day) for i, (event, day) in enumerate(EVENTS[name])]
        views = [ExtractedView(temp_id="v0", name=VIEWS[name], summary=f"{VIEWS[name]}.",
                               view_type="analyst_report", as_of="2025-03-01")] if name in VIEWS else []
        refs = [event.temp_id for event in events] + [view.temp_id for view in views]
        edges = [ExtractedEdge(from_ref=ref, to_ref=to, relation=relation)
                 for ref in refs for to, relation in (("e_nvda", "ABOUT"), ("t_power", "RELATES_TO"))]
        if name == MODEL_NOTE:
            edges += [ExtractedEdge(from_ref="ev1", to_ref=to, relation="SUPERSEDES") for to in ("ev0", self.older_id)]
        return ExtractionResult(entities=[company], themes=[theme], events=events, views=views, edges=edges)

    def synthesize_consensus(self, **inputs: Any) -> ConsensusSynthesis:
        self.calls.append(("consensus", inputs))
        return ConsensusSynthesis(stance="buy", support_strength="strong", conviction="high",
                                  summary="Rubin demand is broadening.", pillars=["Rubin ramp"],
                                  supporting_node_ids=[event.id for event in inputs["events"]])

    def suggest_evidence(self, **inputs: Any) -> EvidenceSuggestions:
        self.calls.append(("suggest", inputs))
        return EvidenceSuggestions(links=[
            EvidenceSuggestion(thesis_id=thesis["id"], node_id=record["id"], polarity="supports")
            for thesis in inputs["theses"] for record in inputs["records"]
        ])


class _Desk:
    """One workspace: the shipped registry, adopted, a notes folder, a worker clock and the fake LLM."""

    def __init__(self, root: Path, *, new: bool = True) -> None:
        self.root = root
        self.settings = Settings(db_path=root / "ontology.db", embedding_dim=DIM, data_dir=root / "notes",
                                 registry_path=root / "registry.json")
        self.llm = _LLM()
        self.clock = _Clock()
        self.jobs = ProcessingService(self.settings)
        if new:
            self.settings.data_dir.mkdir(parents=True)
            shutil.copy(SHIPPED_REGISTRY, self.settings.registry_path)
            registry = load_registry(self.settings.registry_path)
            with OntologyDB(self.settings.db_path, embedding_dim=DIM, registry=registry) as db:
                db.record_registry_adoption(registry, from_revision=None, plan="fixture")
        self.client = TestClient(create_app(self.settings, llm=self.llm, agent_model=FakeWebLLM().model,
                                            note_actions=True))

    def copy(self, root: Path) -> _Desk:
        shutil.copytree(self.root, root)
        twin = _Desk(root, new=False)
        twin.clock.now = self.clock.now
        return twin

    def drain(self) -> None:
        self.clock.now += timedelta(minutes=1)
        Worker(self.settings, llm_factory=lambda _settings: self.llm, clock=self.clock).run_once(scan=False)

    def run_ok(self, job_id: str) -> dict[str, Any]:
        self.drain()
        status = self.jobs.get_status(job_id)
        assert status["state"] == "succeeded", status
        return status["result"] or {}

    def process(self, *names: str) -> None:
        for name in names:
            days = " ".join(day for _, day in EVENTS.get(name, []) if day)
            (self.settings.data_dir / name).write_text(f"# {name}\n\nRubin news. {days} 2025-03-01\n", encoding="utf-8")
            self.run_ok(self.jobs.request_processing(name).job_id)

    def ingest(self, *, rebuild_consensus: bool = False) -> None:
        self.run_ok(self.jobs.submit_operator("ingest", {
            "force": True, "rebuild_consensus": rebuild_consensus, "data_dir": str(self.settings.data_dir),
            "registry_path": str(self.settings.registry_path),
        }).job_id)

    def claim(self, kind: str, **params: Any) -> dict[str, Any]:
        return self.run_ok(self.jobs.submit_claim(kind, params).job_id)

    def thesis(self) -> str:
        """An Undecided thesis with SEP and NOV as evidence, a catalyst matched to SEP, and an open one."""
        (thesis_id,) = self.claim("claim.thesis.add", theme_id=self.node_id(THEME), company_ids=[self.node_id(NVDA)],
                                  statement="Rubin extends the lead.", sentiment="positive")["thesis_ids"]
        matched, _ = (self.claim("claim.catalyst.add", thesis_id=thesis_id,
                                 **dict(zip(CATALYST_KEYS, values, strict=True)))["catalyst_id"]
                      for values in (MATCHED, OPEN))
        self.claim("claim.event.match", catalyst_id=matched, event_id=self.node_id(SEP))
        for name in (SEP, NOV):
            self.claim("claim.evidence.link", thesis_id=thesis_id, node_id=self.node_id(name), polarity="supports")
        return str(thesis_id)

    def correct(self, action: str, file: str, **payload: Any) -> Any:
        return self.client.post(f"/api/notes/relationship{action}", json={"file": file, **payload})

    def mark(self, file: str, newer: str, older: str, relation: str = "SUPERSEDES") -> Any:
        return self.correct("/add", file, changes={
            "from_id": self.node_id(newer), "relation": relation, "to_id": self.node_id(older)})

    def accepted(self, response: Any) -> dict[str, Any]:
        assert response.status_code == 202, response.text
        return self.run_ok(response.json()["job_id"])

    def refused(self, response: Any) -> bool:
        """Whether the correction was refused, when it was posted or when the worker ran it."""
        if response.status_code != 202:
            assert 400 <= response.status_code < 500, response.text
            return True
        self.drain()
        status = self.jobs.get_status(response.json()["job_id"])
        assert status["state"] in {"succeeded", "failed"}, status
        return status["state"] == "failed" and status["error_code"] in {"invalid", "conflict", "not_found"}

    def read(self) -> OntologyDB:
        return OntologyDB(self.settings.db_path, embedding_dim=DIM, read_only=True)

    def node_id(self, name: str) -> str:
        with self.read() as db:
            (found,) = [r[0] for r in db.conn.execute("SELECT id FROM nodes WHERE name = ?", (name,))]
        return str(found)

    def rows(self, *tables: str) -> dict[str, list[tuple[Any, ...]]]:
        with self.read() as db:
            return {table: sorted(map(tuple, db.conn.execute(f"SELECT * FROM {table}")), key=repr)  # noqa: S608
                    for table in tables}

    def graph(self) -> dict[str, list[tuple[Any, ...]]]:
        return self.rows("nodes", "edges", "pending_edges", "note_entities")

    def claims(self) -> dict[str, list[tuple[Any, ...]]]:
        return self.rows("claim_theses", "claim_catalysts", "claim_evidence")

    def edge_ids(self, file: str, relation: str) -> list[str]:
        with self.read() as db:
            return [row["edge_id"] for row in db.list_note_edges(self.doc_id(file)) if row["relation"] == relation]

    def doc_id(self, file: str) -> str:
        with self.read() as db:
            return str(db.get_ingestion_log()[file]["doc_id"])

    def marks(self, table: str = "edges") -> list[tuple[str, str, str | None]]:
        """Every stored event-to-event `SUPERSEDES`, as (from name, to name, source doc ID)."""
        with self.read() as db:
            return sorted(tuple(row) for row in db.conn.execute(
                f"SELECT f.name, t.name, e.source_doc_id FROM {table} e JOIN nodes f ON f.id = e.from_id "  # noqa: S608
                "JOIN nodes t ON t.id = e.to_id WHERE e.relation = 'SUPERSEDES' "
                "AND f.node_type = 'event' AND t.node_type = 'event'"))

    def page(self, url: str) -> _El:
        response = self.client.get(url)
        assert response.status_code == 200, (url, response.text)
        return _parse(response.text)


class _El:
    """A parsed HTML element."""

    def __init__(self, tag: str, attrs: dict[str, str], parent: _El | None) -> None:
        self.tag, self.attrs, self.parent = tag, attrs, parent
        self.children: list[_El | str] = []

    def text(self) -> str:
        return " ".join(" ".join(c if isinstance(c, str) else c.text() for c in self.children).split())

    def all(self, tag: str) -> list[_El]:
        found = []
        for child in self.children:
            if isinstance(child, _El):
                found += ([child] if child.tag == tag else []) + child.all(tag)
        return found


class _Parser(HTMLParser):
    VOID = {"meta", "link", "input", "br", "hr", "img", "wbr", "col", "source", "path", "circle", "rect", "line"}

    def __init__(self) -> None:
        super().__init__()
        self.root = self.at = _El("", {}, None)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        element = _El(tag, {key: value or "" for key, value in attrs}, self.at)
        self.at.children.append(element)
        if tag not in self.VOID:
            self.at = element

    def handle_endtag(self, tag: str) -> None:
        element: _El | None = self.at
        while element is not None and element.tag != tag:
            element = element.parent
        if element is not None and element.parent is not None:
            self.at = element.parent

    def handle_data(self, data: str) -> None:
        self.at.children.append(data)


def _parse(html: str) -> _El:
    parser = _Parser()
    parser.feed(html)
    return parser.root


def _order(page: _El) -> list[str]:
    """The records a page lists, in order."""
    return [value for tag in ("tr", "li") for el in page.all(tag)
            for key in ("id", "data-result-id", "data-evidence-node") if (value := el.attrs.get(key))]


def _pages(desk: _Desk, thesis_id: str) -> dict[str, _El]:
    return {
        "company": desk.page(f"/entity/{desk.node_id(NVDA)}"), "theme": desk.page(f"/theme/{desk.node_id(THEME)}"),
        "thesis": desk.page(f"/thesis/{thesis_id}"), "search": desk.page("/search?q=Rubin"),
    }


def _event_rows(pages: dict[str, _El], event_id: str, *, matched: bool) -> dict[str, list[_El]]:
    """Every row that lists the event, by place. `matched`: a catalyst is matched to it."""

    def having(page: str, tag: str, key: str, value: str) -> list[_El]:
        return [el for el in pages[page].all(tag) if el.attrs.get(key) == value]

    found = {
        "company events": having("company", "tr", "id", f"node-{event_id}"),
        "theme events": having("theme", "tr", "id", f"node-{event_id}"),
        "theme company evidence": [li for li in pages["theme"].all("li")
                                   if li.all("a") and li.all("a")[0].attrs.get("href") == f"#node-{event_id}"],
        "thesis evidence": having("thesis", "li", "data-evidence-node", event_id),
        "search": having("search", "li", "data-result-id", event_id),
    }
    if matched:
        found["thesis catalyst"] = [tr for tr in pages["thesis"].all("tr")
                                    if "data-catalyst-id" in tr.attrs and MATCHED[0] in tr.text()]
        for page in ("theme", "company"):
            found[f"{page} catalyst"] = [li for li in pages[page].all("li") if MATCHED[0] in li.text()]
    return found


def _assert_marks(desk: _Desk, thesis_id: str, *, marked: bool) -> None:
    """Every place lists both events, each with its mark and a link that leads to the other, or none has one."""
    pages = _pages(desk, thesis_id)
    for name, other, label, not_label in ((SEP, NOV, "Replaced by", "Replaces"), (NOV, SEP, "Replaces", "Replaced by")):
        other_id = desk.node_id(other)
        for place, rows in _event_rows(pages, desk.node_id(name), matched=name == SEP).items():
            assert rows, f"{place} doesn't list {name!r}"
            for row in rows:
                text = row.text()
                assert name in text and not_label not in text, (place, text)
                if not marked:
                    assert label not in text, (place, text)
                    continue
                assert label in text, (place, f"no {label!r}", text)
                links = [a for a in row.all("a")
                         if a.attrs.get("href", "").endswith(f"#node-{other_id}") and other in a.text()]
                assert links, (place, f"no link to {other!r}", text)
                for link in links:
                    address = link.attrs["href"].partition("#")[0]
                    target = desk.page(address) if address else pages[place.split()[0]]
                    assert f"node-{other_id}" in _order(target), (place, link.attrs["href"])


def test_a_pm_marks_a_replaced_event_and_removes_the_mark_and_both_events_stay_as_stated(tmp_path: Path) -> None:
    desk = _Desk(tmp_path / "desk")
    desk.process(SEED, MARCH, JUNE)
    thesis_id = desk.thesis()
    _assert_marks(desk, thesis_id, marked=False)
    events = [row for row in desk.rows("nodes")["nodes"] if row[0] in {desk.node_id(SEP), desk.node_id(NOV)}]
    order = {name: _order(page) for name, page in _pages(desk, thesis_id).items()}

    def unchanged() -> None:
        ids = {desk.node_id(SEP), desk.node_id(NOV)}
        assert [row for row in desk.rows("nodes")["nodes"] if row[0] in ids] == events
        assert {name: _order(page) for name, page in _pages(desk, thesis_id).items()} == order

    desk.accepted(desk.mark(JUNE, NOV, SEP))
    assert desk.marks() == [(NOV, SEP, desk.doc_id(JUNE))]
    _assert_marks(desk, thesis_id, marked=True)
    unchanged()

    # A second scan and a fresh writable open keep it.
    desk.ingest()
    with OntologyDB(desk.settings.db_path, embedding_dim=DIM):
        pass
    assert desk.marks() == [(NOV, SEP, desk.doc_id(JUNE))]
    _assert_marks(desk, thesis_id, marked=True)
    unchanged()

    (edge_id,) = desk.edge_ids(JUNE, "SUPERSEDES")
    desk.accepted(desk.correct("/delete", JUNE, edge_id=edge_id))
    assert desk.marks() == []
    _assert_marks(desk, thesis_id, marked=False)
    unchanged()


def test_a_mark_that_isnt_a_plain_replacement_is_refused_and_nothing_is_written(tmp_path: Path) -> None:
    desk = _Desk(tmp_path / "desk")
    desk.process(SEED, MARCH, JUNE, THIRD, UNDATED_NOTE, DAY_1, DAY_2)

    # View to view works as today: from any note, in both directions, and consensus is refreshed.
    for newer, older in ((VIEW_NEW, VIEW_OLD), (VIEW_OLD, VIEW_NEW)):
        assert desk.accepted(desk.mark(THIRD, newer, older))["consensus_updated_for"] == [NVDA]

    # The PM decides which event is newer: EARLY has the earlier date, and UNDATED has none.
    desk.accepted(desk.mark(JUNE, NOV, SEP))
    desk.accepted(desk.mark(THIRD, EARLY, NOV))
    desk.accepted(desk.mark(UNDATED_NOTE, UNDATED, EARLY))
    chain = sorted([(NOV, SEP, desk.doc_id(JUNE)), (EARLY, NOV, desk.doc_id(THIRD)),
                    (UNDATED, EARLY, desk.doc_id(UNDATED_NOTE))])
    assert desk.marks() == chain

    (early_mark,) = [edge for edge in desk.edge_ids(THIRD, "SUPERSEDES") if edge in _event_marks(desk)]
    view_about = desk.edge_ids(JUNE, "ABOUT")
    before = desk.graph()
    adds = {
        "itself": (MARCH, SEP, SEP),
        "a loop of two": (MARCH, SEP, NOV),
        "a loop of three": (MARCH, SEP, EARLY),
        "a loop of four": (MARCH, SEP, UNDATED),
        "a loop, spelled in lower case": (JUNE, NOV, EARLY, "supersedes"),
        "view to event": (JUNE, VIEW_NEW, SEP),
        "event to view": (JUNE, NOV, VIEW_OLD),
        "the older event's note": (MARCH, EARLY, SEP),
        "a third note": (JUNE, UNDATED, SEP),
        "a second copy": (JUNE, NOV, SEP),
        "a second copy under another note": (MARCH, NOV, SEP),
    }
    for why, args in adds.items():
        assert desk.refused(desk.mark(*args)), why
        assert desk.graph() == before, why
    changes = {
        "a change into a loop": (THIRD, early_mark, {"to_id": desk.node_id(UNDATED)}),
        "a change to another note's event": (THIRD, early_mark, {"from_id": desk.node_id(UNDATED)}),
        "a change into a mixed pair": (THIRD, early_mark, {"to_id": desk.node_id(VIEW_OLD)}),
        **{f"a relation changed into a loop or a mixed pair {i}":
           (JUNE, edge, {"relation": "SUPERSEDES", "to_id": desk.node_id(UNDATED)})
           for i, edge in enumerate(view_about)},
    }
    for why, (file, edge_id, change) in changes.items():
        assert desk.refused(desk.correct("", file, edge_id=edge_id, changes=change)), why
        assert desk.graph() == before, why

    # Two opposite marks, both reviewed before either ran: one is written.
    posted = [desk.mark(DAY_2, OPEN_DAY_2, OPEN_DAY), desk.mark(DAY_1, OPEN_DAY, OPEN_DAY_2)]
    assert [response.status_code for response in posted] == [202, 202]
    desk.drain()
    states = sorted(desk.jobs.get_status(response.json()["job_id"])["state"] for response in posted)
    assert states == ["failed", "succeeded"]
    assert len(desk.marks()) == len(chain) + 1


def _event_marks(desk: _Desk) -> set[str]:
    with desk.read() as db:
        return {row[0] for row in db.conn.execute(
            "SELECT e.id FROM edges e JOIN nodes f ON f.id = e.from_id "
            "WHERE e.relation = 'SUPERSEDES' AND f.node_type = 'event'")}


def test_only_a_pms_correction_makes_a_mark_and_repair_and_registry_apply_keep_it(tmp_path: Path) -> None:
    desk = _Desk(tmp_path / "desk")
    desk.process(SEED, MARCH, JUNE)
    desk.llm.older_id = desk.node_id(SEP)
    desk.process(MODEL_NOTE)
    held = sorted([(MODEL_NEW, MODEL_OLD, desk.doc_id(MODEL_NOTE)), (MODEL_NEW, SEP, desk.doc_id(MODEL_NOTE))])
    assert (desk.marks(), desk.marks("pending_edges")) == ([], held)

    desk.accepted(desk.mark(JUNE, NOV, SEP))
    mark = [(NOV, SEP, desk.doc_id(JUNE))]

    def sound() -> None:
        assert (desk.marks(), desk.marks("pending_edges")) == (mark, held)
        with desk.read() as db:
            report = run_ontology_audit(db, db.registry)
        assert report.direction_issues == [] and report.unmapped_relations == []

    sound()
    desk.process(LATER_NOTE)
    catalogs = [inputs["existing_catalog"] for kind, inputs in desk.llm.calls if kind == "extract"]
    assert {line for text in catalogs for line in text.splitlines() if "SUPERSEDES" in line or "event" in line} == {
        "- SUPERSEDES (view -> view)", "- ABOUT (event|view -> entity|theme)",
        "- AUTHORED_BY (event|view -> entity:person|entity:institution)",
        "- SUPPORTS (event|view|theme -> view|theme)", "- CONTRADICTS (event|view|theme -> view|theme)",
        "- RELATES_TO (event|view -> theme)",
    }

    plan = plan_rollout(desk.settings, load_repair_registry(desk.settings.registry_path), adoption=False)
    desk.run_ok(desk.jobs.submit_operator("repair", plan.job_payload(desk.settings, adoption=False)).job_id)
    sound()

    current = load_registry(desk.settings.registry_path)
    proposal = current.model_copy(update={"version": current.version + 1, "relations": [*current.relations, RelationSpec(
        name="PARTNERS_WITH", description="A partnership.", from_types=["entity:company"], to_types=["entity:company"],
        traversal_group="core")]})
    path = desk.root / "proposal.json"
    save_registry(proposal, path)
    desk.run_ok(desk.jobs.submit_operator("registry.publish", {
        "registry_path": str(desk.settings.registry_path), "proposal_path": str(path),
        "proposed_revision": load_registry(path).revision(), "current_revision": current.revision(),
    }).job_id)
    plan = plan_rollout(desk.settings, load_registry(desk.settings.registry_path), adoption=True)
    desk.run_ok(desk.jobs.submit_operator("registry.apply", plan.job_payload(desk.settings, adoption=True)).job_id)
    with desk.read() as db:
        assert db.registry.version == proposal.version
    sound()


def test_a_mark_changes_no_consensus_suggestion_question_choice_grade_or_search_hit(tmp_path: Path) -> None:
    plain = _Desk(tmp_path / "plain")
    plain.process(SEED, MARCH, JUNE, THIRD)
    thesis_id = plain.thesis()
    marked = plain.copy(tmp_path / "marked")

    def edges_but_marks(desk: _Desk) -> list[tuple[Any, ...]]:
        return [row for row in desk.rows("edges")["edges"] if row[0] not in _event_marks(desk)]

    def quiet(response: Any) -> None:
        """The correction queues no consensus refresh, calls no model, and writes no other row."""
        before = (marked.rows("nodes"), edges_but_marks(marked), marked.claims())
        assert marked.accepted(response)["consensus_updated_for"] == []
        marked.drain()
        assert marked.llm.calls == []
        assert (marked.rows("nodes"), edges_but_marks(marked), marked.claims()) == before

    quiet(marked.mark(JUNE, NOV, SEP))
    (edge_id,) = marked.edge_ids(JUNE, "SUPERSEDES")
    quiet(marked.correct("/delete", JUNE, edge_id=edge_id))
    quiet(marked.mark(JUNE, NOV, SEP))

    def choices(desk: _Desk) -> dict[str, Any]:
        """What the thesis page asks and offers, the matches and grades, and the unfiltered search hits."""
        thesis = desk.page(f"/thesis/{thesis_id}")
        return {
            "offered": [(form.attrs["data-claim-kind"], [(o.attrs.get("value"), o.text()) for o in form.all("option")])
                        for form in thesis.all("form") if "data-claim-kind" in form.attrs],
            "catalysts": [tr.attrs for tr in thesis.all("tr") if "data-catalyst-id" in tr.attrs],
            "evidence": [li.attrs for li in thesis.all("li") if "data-evidence-node" in li.attrs],
            "theses": [span.text() for el in ("company", "theme") for span in _pages(desk, thesis_id)[el].all("span")
                       if "badge-warn" in span.attrs.get("class", "") and "Replace" not in span.text()],
            "hits": [el.attrs["data-result-id"] for q in ("Rubin", "September", "NVIDIA")
                     for el in desk.page(f"/search?q={q}").all("li") if "data-result-id" in el.attrs],
        }

    offered = choices(plain)
    assert choices(marked) == offered
    matches = dict(offered["offered"])["claim.event.match"]
    assert {plain.node_id(SEP), plain.node_id(NOV)} <= {value for value, _ in matches}

    # A new note's extraction and suggestions, and a full consensus rebuild, are given the same.
    marked.clock.now = plain.clock.now
    inputs = []
    for desk in (plain, marked):
        desk.llm.calls.clear()
        desk.process(LATER_NOTE)
        desk.ingest(rebuild_consensus=True)
        inputs.append(_by_name(desk))
    assert {"extract", "suggest", "consensus"} <= {kind for kind, _ in inputs[0]}
    assert inputs[1] == inputs[0]


def _by_name(desk: _Desk) -> list[tuple[str, str]]:
    """What each model call was given, with record IDs as names and without write times."""

    def plain(value: Any) -> Any:
        if isinstance(value, Node):
            return plain(value.model_dump(mode="json", exclude={"created_at", "updated_at", "source_doc_id"}))
        if isinstance(value, dict):
            return {key: plain(item) for key, item in value.items()}
        return [plain(item) for item in value] if isinstance(value, (list, tuple)) else value

    with desk.read() as db:
        names = {node.id: node.name for node in db.list_all_nodes()}
        names |= {entry["doc_id"]: file for file, entry in db.get_ingestion_log().items()}
    out = []
    for kind, inputs in desk.llm.calls:
        text = repr(plain(inputs))
        for node_id, name in names.items():
            text = text.replace(node_id, name)
        text = re.sub(r"\d{4}-\d\d-\d\dT[\d:.+]+", "<written>", text)
        out.append((kind, text))
    return out
