"""Five worked traces of the claim rules, walked against the ontology apart from extraction.

The rules are in `docs/architecture/claims.md`; the demo records are in `docs/prototypes/workflow_seed.py`,
their only copy. Each trace's steps are the comments in its test. Each test seeds a
fresh database with `docs/prototypes/workflow_seed.py` (ontology records written through the registry,
claims through real worker jobs, no LLM), then acts as the PM through real worker jobs and reads back what
the thesis page offers (`build_thesis_context`) on the demo date, 1 Feb 2027.
"""

from __future__ import annotations

import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from stock_ontology.config import Settings
from stock_ontology.db import OntologyDB
from stock_ontology.models import Edge, Node
from stock_ontology.registry import load_registry
from stock_ontology.services.processing import ProcessingService
from stock_ontology.web.research import views
from stock_ontology.worker import Worker

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "docs" / "prototypes"))
import workflow_seed  # noqa: E402

DEMO = workflow_seed.DEMO


class _FrozenDatetime(datetime):
    """The thesis page reads today's date from `datetime.now`; the demo runs on 1 Feb 2027."""

    now_value = DEMO

    @classmethod
    def now(cls, tz: Any = None) -> datetime:  # type: ignore[override]
        return cls.now_value if tz is None else cls.now_value.astimezone(tz)


class Demo:
    """A seeded database, the PM's actions as worker jobs, and the thesis page as it reads."""

    def __init__(self, path: Path, ids: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
        self.path, self.ids = path, ids
        self.clock = {"now": DEMO}
        self._empty = tempfile.TemporaryDirectory()
        settings = Settings.from_env(db_path=path, data_dir=self._empty.name)
        self.service = ProcessingService(settings)
        self.worker = Worker(settings, llm_factory=workflow_seed.no_llm, clock=lambda: self.clock["now"])
        monkeypatch.setattr(views, "datetime", _FrozenDatetime)

    def at(self, when: datetime) -> None:
        self.clock["now"] = when
        _FrozenDatetime.now_value = when

    def run(self, kind: str, **params: Any) -> dict[str, Any]:
        ref = self.service.submit_claim(kind, params)
        self.worker.run_once(scan=False)
        status = self.service.get_status(ref.job_id)
        assert status["state"] == "succeeded", f"{kind} {params}: {status.get('error')}"
        return status["result"]

    def page(self, thesis: str) -> dict[str, Any]:
        db = OntologyDB(self.path, read_only=True, registry=load_registry(workflow_seed.REGISTRY))
        try:
            return views.build_thesis_context(db, self.ids[thesis])
        finally:
            db.close()

    def catalyst(self, thesis: str, catalyst: str) -> views.CatalystRow:
        (row,) = [row for row in self.page(thesis)["catalysts"] if row.id == self.ids[catalyst]]
        return row

    def add_event(self, node_id: str, name: str, day: str, about: list[str], sentiment: str) -> None:
        """A later note's event, written as the seed writes ontology records."""
        db = OntologyDB(self.path, registry=load_registry(workflow_seed.REGISTRY))
        try:
            db.upsert_node(Node(id=node_id, node_type="event", name=name, summary=f"Mock record: {name}.",
                                facets={"event_type": "earnings", "status": "occurred", "event_date": day,
                                        "sentiment": sentiment}, source_doc_id="mock/later"))
            for n, target in enumerate(about):
                db.upsert_edge(Edge(id=f"edge_{node_id}_{n}", from_id=node_id, to_id=target, relation="RELATES_TO",
                                    facets={"basis": "extracted"}, source_doc_id="mock/later"))
        finally:
            db.close()


@pytest.fixture
def demo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Demo:
    path = tmp_path / "workflow.db"
    _, ids = workflow_seed.seed(path)
    return Demo(path, ids, monkeypatch)


def _ids(options: tuple[Any, ...]) -> set[str]:
    return {option.id for option in options}


def _evidence(rows: tuple[Any, ...]) -> dict[str, tuple[str, str]]:
    return {row.node_id: (row.polarity, row.basis) for row in rows}


def test_the_seed_starts_at_the_demo_state(demo: Demo) -> None:
    rows = {row.id: row for t in ("Apple Bull", "Apple Bear", "Samsung", "TSMC", "Groq") for row in demo.page(t)["catalysts"]}
    state = {key: (rows[demo.ids[key]].occurred, rows[demo.ids[key]].followed, rows[demo.ids[key]].event_id)
             for key in ("cat_gate", "cat_holiday", "cat_delay", "cat_battery", "cat_bull_ios", "cat_bear_ios",
                         "cat_samsung", "cat_tsmc", "cat_groq_gm")}
    assert state == {
        "cat_gate": ("occurred", "followed", "ev_siri_gate"),
        "cat_holiday": ("occurred", "open", "ev_carrier_promo"),
        "cat_delay": ("occurred", "open", "ev_eu_delay"),
        "cat_battery": ("open", "open", None),
        "cat_bull_ios": ("open", "open", None),
        "cat_bear_ios": ("open", "open", None),
        "cat_samsung": ("open", "open", None),
        "cat_tsmc": ("open", "open", None),
        "cat_groq_gm": ("open", "open", None),
    }
    # Needs review opens with Past due on cat_battery and the prediction question on cat_holiday.
    assert rows[demo.ids["cat_battery"]].past_due
    assert rows[demo.ids["cat_holiday"]].grades
    assert all(demo.page(t)["thesis"].status == "open" for t in ("Apple Bull", "Apple Bear", "Samsung", "TSMC", "Groq"))


def test_trace_1_one_event_two_theses(demo: Demo) -> None:
    # 1. The iOS 20.3 news is eligible for both iOS catalysts.
    assert "ev_ios203_default" in _ids(demo.catalyst("Apple Bull", "cat_bull_ios").matches)
    assert "ev_ios203_default" in _ids(demo.catalyst("Apple Bear", "cat_bear_ios").matches)
    # 3. Yes on cat_bull_ios stores occurred and event_id; cat_bear_ios stays Waiting and is still asked.
    demo.run("claim.event.match", catalyst_id=demo.ids["cat_bull_ios"], event_id="ev_ios203_default")
    bull = demo.catalyst("Apple Bull", "cat_bull_ios")
    assert (bull.occurred, bull.event_id) == ("occurred", "ev_ios203_default")
    bear = demo.catalyst("Apple Bear", "cat_bear_ios")
    assert (bear.occurred, bear.event_id) == ("open", None)
    assert "ev_ios203_default" in _ids(bear.matches)


def test_trace_2_an_outcome_and_the_thesis_beside_it(demo: Demo) -> None:
    # 1. cat_holiday occurred; the retail check and Q1 earnings are New evidence; it asks the prediction question.
    holiday = demo.catalyst("Apple Bull", "cat_holiday")
    assert _evidence(holiday.evidence) == {
        "ev_retail_check": ("supports", "suggested"), "ev_q1_earnings": ("supports", "suggested"),
    }
    assert {"ev_retail_check", "ev_q1_earnings"} <= _ids(holiday.grades)
    # 2. Yes, it came true: followed is stored, both links are confirmed, and nothing asks again.
    demo.run("claim.prediction.grade", catalyst_id=demo.ids["cat_holiday"], followed="followed",
             node_ids=["ev_retail_check", "ev_q1_earnings"])
    holiday = demo.catalyst("Apple Bull", "cat_holiday")
    assert holiday.followed == "followed"
    assert _evidence(holiday.evidence) == {
        "ev_retail_check": ("supports", "confirmed"), "ev_q1_earnings": ("supports", "confirmed"),
    }
    assert not holiday.grades and not holiday.grade_again
    # 3. Nothing asks about Apple Bull; its own evidence is the lab test (supports), the survey and the rumor.
    page = demo.page("Apple Bull")
    assert page["thesis"].status == "open"
    assert _evidence(page["evidence"]) == {
        "ev_battery_test": ("supports", "suggested"), "ev_cirp_survey": ("contradicts", "suggested"),
        "vw_build_rumor": ("contradicts", "suggested"),
    }
    # 4. Accepting it with a reason confirms those three links.
    demo.run("claim.thesis.settle", thesis_id=demo.ids["Apple Bull"], status="accept", reason="Upgrade cycle is visible")
    page = demo.page("Apple Bull")
    assert page["thesis"].status == "accept"
    assert {basis for _, basis in _evidence(page["evidence"]).values()} == {"confirmed"}


def test_trace_3_past_due_and_a_lab_test_that_can_resolve_it(demo: Demo) -> None:
    # 1-2. cat_battery is Past due on 1 Feb 2027 and offers Did not occur and the lab test as its event.
    battery = demo.catalyst("Apple Bull", "cat_battery")
    assert battery.past_due and battery.did_not_occur
    eligible = _ids(battery.matches)
    assert "ev_battery_test" in eligible
    # Eight Apple events fall in its window, 1 Nov 2026 to 31 Jan 2027; three are already matched elsewhere.
    assert eligible == {"ev_siri_gate", "ev_carrier_promo", "ev_eu_delay", "ev_retail_check", "ev_q1_earnings",
                        "ev_ios203_default", "ev_cirp_survey", "ev_battery_test"}
    # Matching the lab test stores occurred and event_id, ends Past due and raises the prediction question.
    demo.run("claim.event.match", catalyst_id=demo.ids["cat_battery"], event_id="ev_battery_test")
    battery = demo.catalyst("Apple Bull", "cat_battery")
    assert (battery.occurred, battery.event_id) == ("occurred", "ev_battery_test")
    assert not battery.past_due and not battery.did_not_occur
    assert battery.grades or battery.grade_by_hand
    assert demo.page("Apple Bull")["thesis"].status == "open"


def test_trace_3_did_not_occur_leaves_the_outcome_ungraded(demo: Demo) -> None:
    demo.run("claim.event.did_not_occur", catalyst_id=demo.ids["cat_battery"])
    battery = demo.catalyst("Apple Bull", "cat_battery")
    assert battery.occurred == "did_not_occur"
    assert battery.followed == "open" and not battery.grades and not battery.grade_by_hand
    assert demo.page("Apple Bull")["thesis"].status == "open"


def test_trace_4_rejected_then_quiet(demo: Demo) -> None:
    # 1. Groq's Q4 earnings are eligible for cat_groq_gm; the PM matches them, links them, and grades Came true.
    assert "ev_groq_q4_earnings" in _ids(demo.catalyst("Groq", "cat_groq_gm").matches)
    demo.run("claim.event.match", catalyst_id=demo.ids["cat_groq_gm"], event_id="ev_groq_q4_earnings")
    demo.run("claim.evidence.link", thesis_id=demo.ids["Groq"], catalyst_id=demo.ids["cat_groq_gm"],
             node_id="ev_groq_q4_earnings", polarity="supports")
    assert "ev_groq_q4_earnings" in _ids(demo.catalyst("Groq", "cat_groq_gm").grades)
    demo.run("claim.prediction.grade", catalyst_id=demo.ids["cat_groq_gm"], followed="followed",
             node_ids=["ev_groq_q4_earnings"])
    # 2. A detracting prediction came true; nothing asks about the thesis.
    assert demo.catalyst("Groq", "cat_groq_gm").followed == "followed"
    assert demo.page("Groq")["thesis"].status == "open"
    # 3. Reject with a reason; Groq asks nothing more, whatever arrives.
    demo.run("claim.thesis.settle", thesis_id=demo.ids["Groq"], status="reject", reason="Margins broke")
    demo.run("claim.evidence.link", thesis_id=demo.ids["Groq"], catalyst_id=None, node_id="vw_groq_initiation",
             polarity="supports")
    page = demo.page("Groq")
    assert page["thesis"].status == "reject"
    for row in page["catalysts"]:
        assert not (row.matches or row.did_not_occur or row.grades or row.grade_by_hand or row.grade_again), row.id


def test_trace_5_q1_great_q3_not_selling(demo: Demo) -> None:
    # 1. Q1 is graded Came true on a supporting catalyst (cat_gate); the thesis stays Undecided.
    assert demo.catalyst("Apple Bull", "cat_gate").followed == "followed"
    assert demo.page("Apple Bull")["thesis"].status == "open"
    # 2. Weak Q3 earnings are linked to the thesis as Contradicts: New evidence, no question, Q1's grade stands.
    demo.at(datetime(2027, 8, 1, 9, 0, tzinfo=UTC))
    demo.add_event("ev_q3_earnings", "Apple Q3 FY27 earnings: iPhone units -4%", "2027-07-30",
                   ["ent_apple", "thm_edge_ai"], "negative")
    demo.run("claim.evidence.link", thesis_id=demo.ids["Apple Bull"], catalyst_id=None, node_id="ev_q3_earnings",
             polarity="contradicts")
    page = demo.page("Apple Bull")
    assert _evidence(page["evidence"])["ev_q3_earnings"] == ("contradicts", "suggested")
    gate = demo.catalyst("Apple Bull", "cat_gate")
    assert gate.followed == "followed" and not gate.grade_again
    assert page["thesis"].status == "open" and page["thesis"].new_evidence == ()


def test_trace_5_after_accepting_new_evidence_against_shows_without_reopening(demo: Demo) -> None:
    # 3. Had the PM accepted after Q1, the thesis shows New evidence against; only the PM reopens it.
    demo.run("claim.thesis.settle", thesis_id=demo.ids["Apple Bull"], status="accept", reason="Q1 confirmed it")
    demo.at(datetime(2027, 8, 1, 9, 0, tzinfo=UTC))
    demo.add_event("ev_q3_earnings", "Apple Q3 FY27 earnings: iPhone units -4%", "2027-07-30",
                   ["ent_apple", "thm_edge_ai"], "negative")
    demo.run("claim.evidence.link", thesis_id=demo.ids["Apple Bull"], catalyst_id=None, node_id="ev_q3_earnings",
             polarity="contradicts")
    page = demo.page("Apple Bull")
    assert page["thesis"].status == "accept"
    assert page["thesis"].new_evidence == ("contradicts",)
    demo.run("claim.thesis.reopen", thesis_id=demo.ids["Apple Bull"], reason="Q3 says otherwise")
    assert demo.page("Apple Bull")["thesis"].status == "open"
