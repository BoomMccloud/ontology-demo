"""Observations: the actual, guidance and street-estimate numbers a note states for a listed metric, stored once
per note and shown together on the company page (proposal `observations-and-metrics`)."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from html import unescape
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from stock_ontology.agent import OntologyAgent
from stock_ontology.config import Settings
from stock_ontology.db import OntologyDB
from stock_ontology.llm.base import BaseLLMProvider
from stock_ontology.models import ConsensusSynthesis, Node
from stock_ontology.registry import load_registry
from stock_ontology.search import search_ontology
from stock_ontology.services import ProcessingService
from stock_ontology.services.corrections import review_note_correction
from stock_ontology.web import create_app
from stock_ontology.worker import Worker, plan_rollout

# --- Names this test fixes: the answer's fields, the table's columns, the registry's keys, the page's markers.

KINDS = {"actual": "Actual", "guidance": "Guidance", "street_estimate": "Street estimate"}
COLUMNS = ("metric", "kind", "period_start", "period_end", "low", "high", "currency", "words", "as_of")
METRICS_KEY, CURRENCY_KEY = "metrics", "reporting_currency"
SECTION = '<section id="sec-numbers"'
GROUP = "data-observation-group"  # one element per metric and period; its heading comes before its first value
VALUE = "data-observation-id"  # one element per value, holding the row's ID


def said(metric: str, kind: str, words: str, low: Any, high: Any = None, *, company: str = "Apple",
         period: str | None = "FY2027 Q1", currency: str | None = None, as_of: str | None = None) -> dict[str, Any]:
    """One observation as the model answers it. `period` is `FY2027`, `FY2027 Q1`, `2026-11` or `2026-10/2026-12`;
    amounts are whole units and percent points; a single number is both `low` and `high`; `currency` is the one
    the note states, as a 3-letter code, or None."""
    return {"metric": metric, "company_ref": company, "kind": kind, "period": period, "low": low,
            "high": low if high is None else high, "currency": currency, "as_of": as_of, "words": words}


# ---

DIM = 8
SHIPPED = Path(__file__).resolve().parents[1] / "ontology_registry.json"
METRICS = ("Revenue", "EPS", "Gross margin", "Greater China revenue")
Q1 = ("2026-10-01", "2026-12-31")  # Apple's FY2027 Q1

ACTUAL_WORDS = "**Total Revenue** | **$143.8B**"
ACTUAL = f"# Apple results\n\n| {ACTUAL_WORDS} | +16% YoY |\n"
GUIDE_WORDS = r"revenue of \$140.0B–\$145.0B for the December quarter"
GUIDE = f"Apple guided to {GUIDE_WORDS}.\n"
STREET_WORDS = "Consensus is revenue of $141.2 billion"
STREET = f"As of January 15, 2027:\n{STREET_WORDS}\nfor the December quarter.\n"
ACTUAL_SAID = said("Revenue", "actual", ACTUAL_WORDS, 143_800_000_000)
GUIDE_SAID = said("Revenue", "guidance", GUIDE_WORDS, 140_000_000_000, 145_000_000_000)
STREET_SAID = said("Revenue", "street_estimate", STREET_WORDS, 141_200_000_000, period="2026-10/2026-12",
                   as_of="2027-01-15")

SECTORS = {"Apple": "Technology", "Microsoft": "Technology", "NVIDIA": "Semiconductors", "TSMC": "Semiconductors",
           "Acme": "Industrials"}  # Acme isn't in the registry
ENTITIES: dict[str, Any] = {
    "entities": [
        *({"temp_id": f"e{i}", "name": name, "summary": "c", "entity_type": "company",
           "facets": [{"key": "sector", "value": sector}]} for i, (name, sector) in enumerate(SECTORS.items())),
        {"temp_id": "e9", "name": "Jo Lee", "summary": "p", "entity_type": "person",
         "facets": [{"key": "role", "value": "Analyst"}, {"key": "organization", "value": "Acme"}]},
    ],
    "edges": [{"from_ref": "e9", "to_ref": "{Acme}", "relation": "WORKS_AT"}],
}
EVENTS: dict[str, Any] = {
    "events": [{"temp_id": "ev1", "name": "Results out", "summary": "s", "event_type": "news", "status": "occurred",
                "event_date": "2026-11-20", "facets": []}],
    "edges": [{"from_ref": "ev1", "to_ref": "{Apple}", "relation": "RELATES_TO"}],
}
VIEWS: dict[str, Any] = {
    "views": [{"temp_id": "v1", "name": "Analyst view", "summary": "s", "view_type": "analyst_report",
               "sentiment": "positive", "as_of": "2026-11-20", "facets": []}],
    "edges": [{"from_ref": "v1", "to_ref": "{Apple}", "relation": "RELATES_TO"}],
}


class _LLM(BaseLLMProvider):
    """Offline model answering through the real prompts and schemas. `said` is what it answers for each file:
    a list of observations, or a function returning one."""

    name = "fake"
    chat_model = "fake"

    def __init__(self, *, staged: bool = True) -> None:
        self.said: dict[str, Any] = {}
        self.calls: list[tuple[str, str, str]] = []  # (schema name, prompt, system instruction)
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
        return sum(name == schema for name, _, _ in self.calls)

    def generate_structured(self, *, system_instruction: str, prompt: str, schema: type[Any]) -> Any:
        kind = schema.__name__
        self.calls.append((kind, prompt, system_instruction))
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

        def ref(name: str) -> str:
            """The ID the prompt lists for a company; a single call uses its own temporary one."""
            found = re.search(rf"\[([\w.]+)\] \(entity:company\) {name}\b", prompt)
            return found.group(1) if found else f"e{list(SECTORS).index(name)}" if name in SECTORS else name

        answer: dict[str, Any] = {}
        for part in parts[kind]:
            text = re.sub(r"\{(\w+)\}", lambda m: ref(m.group(1)), json.dumps(part))
            for key, items in json.loads(text).items():
                answer.setdefault(key, []).extend(items)
        if kind in ("EventStageResult", "ExtractionResult"):
            file = json.loads(prompt.split("Source file metadata: ", 1)[1].split("\n", 1)[0])["file_path"]
            found = self.said.get(file, [])
            answer["observations"] = [
                {**item, "company_ref": ref(item["company_ref"])} for item in (found() if callable(found) else found)
            ]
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


def _flat(text: str) -> str:
    """Text as a reader sees it: no markdown emphasis, escapes or line breaks."""
    return " ".join(re.sub(r"[*\\]", "", text).split())


def _text(html: str) -> str:
    return _flat(unescape(re.sub(r"<[^>]*>", " ", html)))


def _line(texts: list[str], words: str) -> str:
    """The whole lines of the first of `texts` that hold `words`, as a reader sees them: what a row keeps."""
    for text in texts:
        lines = [line for line in map(_flat, text.splitlines()) if line]
        runs = (" ".join(lines[i:i + size]) for size in range(1, len(lines) + 1) for i in range(len(lines) - size + 1))
        if found := next((run for run in runs if _flat(words) in run), None):
            return found
    raise AssertionError(words)


class _Desk:
    """One workspace: notes, a worker on a fixed clock, stored Observations and the company page."""

    def __init__(self, tmp_path: Path, *, staged: bool = True, registry: Path = SHIPPED) -> None:
        self.llm = _LLM(staged=staged)
        self.texts: dict[str, list[str]] = {}  # every text each note was given
        self.extraction = "EventStageResult" if staged else "ExtractionResult"
        self.clock = _Clock()
        data_dir = tmp_path / "data"
        data_dir.mkdir(parents=True)
        self.settings = Settings(db_path=tmp_path / "o.db", embedding_dim=DIM, data_dir=data_dir, registry_path=registry)
        self.jobs = ProcessingService(self.settings)

    def note(self, name: str, text: str, *observations: dict[str, Any]) -> None:
        self.settings.data_dir.joinpath(name).write_text(text, encoding="utf-8")
        self.llm.said[name] = list(observations)
        self.texts.setdefault(name, []).append(text)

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
        return OntologyDB(self.settings.db_path, embedding_dim=DIM, read_only=read_only,
                          registry=load_registry(self.settings.registry_path))

    def entity(self, name: str) -> Node:
        with self.open() as db:
            node = db.find_by_name_or_alias(name, node_type="entity")
        assert node is not None
        return node

    def raw(self) -> list[dict[str, Any]]:
        """Every stored Observation; none when there's no table."""
        with closing(sqlite3.connect(self.settings.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'observations'").fetchone():
                return []
            return [dict(row) for row in conn.execute("SELECT * FROM observations ORDER BY id")]

    def rows(self) -> list[tuple[Any, ...]]:
        """Each Observation as (file, company, *COLUMNS), by file and words."""
        with closing(sqlite3.connect(self.settings.db_path)) as conn:
            files = dict(conn.execute("SELECT doc_id, file_path FROM ingestion_log"))
            names = dict(conn.execute("SELECT id, name FROM nodes"))

        def value(row: dict[str, Any], column: str) -> Any:
            if column in ("low", "high"):
                return Decimal(str(row[column]))
            return row[column]

        return sorted(
            ((files[row["source_doc_id"]], names[row["company_id"]], *(value(row, column) for column in COLUMNS))
             for row in self.raw()),
            key=lambda row: (row[0], row[COLUMNS.index("words") + 2]),
        )

    def client(self) -> TestClient:
        return TestClient(create_app(self.settings, llm=self.llm))

    def page(self, company: str) -> str:
        page = self.client().get(f"/entity/{self.entity(company).id}")
        assert page.status_code == 200
        return page.text

    def groups(self, company: str) -> list[tuple[str, list[tuple[str, str]]]]:
        """The page's Numbers section: each group's heading, and its values as (row ID, HTML)."""
        page = self.page(company)
        if SECTION not in page:
            return []
        section = page.split(SECTION, 1)[1].split("</section>", 1)[0]
        found = []
        for group in section.split(GROUP)[1:]:
            heading, *values = re.split(rf'<[^<>]*\b{VALUE}="([^"]+)"', group)
            found.append((_text("<" + heading), list(zip(values[::2], ("<" + v for v in values[1::2]), strict=True))))
        return found

    def check(self, *expected: tuple[str, dict[str, Any], dict[str, Any]]) -> None:
        """Exactly these (file, answer, stored differences) are stored and shown, and still are after a second
        writable open. A value's row is the answer with its period's days, and the currency the metric's unit gives."""
        want = []
        for file, item, stored in expected:
            row = {**item, "period_start": Q1[0], "period_end": Q1[1], **stored}
            if item["metric"] != "Gross margin" and "currency" not in stored:
                row["currency"] = item["currency"] or "USD"
            row.update(low=Decimal(str(row["low"])), high=Decimal(str(row["high"])), words=_line(self.texts[file], row["words"]))
            want.append((file, item["company_ref"], *(row[column] for column in COLUMNS)))
        for _ in range(2):
            got = self.rows()
            assert got == sorted(want, key=lambda row: (row[0], row[COLUMNS.index("words") + 2]))
            for company in {row[1] for row in got}:
                self.check_page(company, got)
            with self.open(read_only=False):
                pass

    def check_page(self, company: str, rows: list[tuple[Any, ...]]) -> None:
        stored = {row["id"]: row for row in self.raw()}
        with closing(sqlite3.connect(self.settings.db_path)) as conn:
            files = dict(conn.execute("SELECT doc_id, file_path FROM ingestion_log"))
        groups = self.groups(company)
        assert sum(len(values) for _, values in groups) == sum(row[1] == company for row in rows)
        seen = []
        for heading, values in groups:
            (key,) = {(stored[i]["metric"], stored[i]["period_start"], stored[i]["period_end"]) for i, _ in values}
            seen.append(key)
            assert all(part in heading for part in key), (key, heading)
            for row_id, html in values:
                row, shown = stored[row_id], _text(html)
                assert _flat(row["words"]) in shown
                labels = [label for label in KINDS.values() if re.search(rf"\b{label}\b", shown)]
                assert labels == [KINDS[row["kind"]]], shown
                assert f'href="/catalog?file={files[row["source_doc_id"]]}' in html
        assert len(seen) == len(set(seen)), "one group per metric and period"
        for metric in METRICS:
            periods = [end for name, _, end in seen if name == metric]
            assert periods == sorted(periods, reverse=True), "newest period first"


PATHS = pytest.mark.parametrize("path", ["process", "scan", "ingest"])
STAGED = pytest.mark.parametrize("staged", [True, False], ids=["staged", "single"])


# --- The primary claim: a listed metric's numbers are stored and shown together, on every path


@PATHS
@STAGED
def test_actual_guidance_and_street_estimate_show_together(tmp_path: Path, path: str, staged: bool) -> None:
    desk = _Desk(tmp_path, staged=staged)
    desk.note("actual.md", ACTUAL, ACTUAL_SAID)
    desk.note("guide.md", GUIDE, GUIDE_SAID)
    desk.note("street.md", STREET, STREET_SAID)
    desk.note("again.md", "Repeated.\n" + ACTUAL, ACTUAL_SAID)  # a second note's equal number
    desk.note("none.md", "Apple opened a store.\n")
    desk.ingest(path, "actual.md", "guide.md", "street.md", "again.md", "none.md")
    desk.check(("actual.md", ACTUAL_SAID, {}), ("guide.md", GUIDE_SAID, {}), ("street.md", STREET_SAID, {}),
               ("again.md", ACTUAL_SAID, {}))
    ((heading, values),) = desk.groups("Apple")
    assert len(values) == 4, "one metric and period, so one group"
    assert SECTION not in desk.page("Microsoft"), "a company with no numbers has no section"
    for kind, prompt, system in desk.llm.calls:
        if kind == desk.extraction:
            assert all(metric in system + prompt for metric in METRICS), "the model is told the listed metrics"


@STAGED
def test_a_number_filed_under_the_wrong_metric_shows_the_line_that_says_what_it_is(tmp_path: Path, staged: bool) -> None:
    """The model's words are often only the number, so the page shows the note's whole line (live test, 2026-11-30)."""
    desk = _Desk(tmp_path, staged=staged)
    desk.note("a.md", "| **Adjusted Operating Margin** | **25.2%** | +290 bps YoY |\n- Q1 Operating Expenses: ~\\$10.7B Non-GAAP.\n",
              said("Gross margin", "actual", "25.2%", 25.2), said("Revenue", "guidance", "~$10.7B Non-GAAP", 10_700_000_000))
    desk.ingest("process", "a.md")
    desk.check_page("Apple", desk.rows())
    shown = {heading.split()[0]: _text(html) for heading, ((_, html),) in desk.groups("Apple")}
    assert "Adjusted Operating Margin" in shown["Gross"]
    assert "Operating Expenses" in shown["Revenue"]


@STAGED
def test_every_metric_and_the_sample_notes_number_forms_are_kept(tmp_path: Path, staged: bool) -> None:
    cases = [
        (said("EPS", "actual", r"GAAP diluted EPS \$4.92", 4.92, company="Microsoft", period="FY2026 Q2"),
         {"period_start": "2025-10-01", "period_end": "2025-12-31"}),
        (said("EPS", "actual", r"Non-GAAP diluted EPS \$4.89", 4.89, company="Microsoft", period="FY2026 Q2"),
         {"period_start": "2025-10-01", "period_end": "2025-12-31"}),
        (said("EPS", "guidance", "a loss per share of -$0.12", -0.12), {}),
        (said("EPS", "street_estimate", "$1.99\n  EPS consensus", 1.99), {}),
        (said("Gross margin", "actual", "Gross Margin: **47.9%**", 47.9), {}),
        (said("Gross margin", "guidance", "~48% underlying", 48), {}),
        (said("Gross margin", "guidance", "Guided **45%–46%**", 45, 46, period="FY2027 Q2"),
         {"period_start": "2027-01-01", "period_end": "2027-03-31"}),
        (said("Greater China revenue", "actual", "Greater China Revenue | **$17.54B**", 17_540_000_000), {}),
        (said("Revenue", "actual", "Net sales $391,035 million", 391_035_000_000, period="FY2026"),
         {"period_start": "2025-10-01", "period_end": "2026-09-30"}),
        (said("Revenue", "actual", "sales were 12 billion in November", 12_000_000_000, period="2026-11"),
         {"period_start": "2026-11-01", "period_end": "2026-11-30"}),
        (said("Revenue", "actual", "Q3 revenue **$115.8B**", 115_800_000_000, company="NVIDIA", period="FY2027 Q3"),
         {"period_start": "2026-08-01", "period_end": "2026-10-31"}),
        (said("Revenue", "guidance", "Q4 guidance hit $130B", 130_000_000_000, company="NVIDIA", period="FY2027 Q4"),
         {"period_start": "2026-11-01", "period_end": "2027-01-31"}),
        (said("Revenue", "street_estimate", "FY28 consensus $500B", 500_000_000_000, company="NVIDIA", period="FY2028"),
         {"period_start": "2027-02-01", "period_end": "2028-01-31"}),
        (said("Revenue", "street_estimate", "a February estimate of $40B", 40_000_000_000, company="NVIDIA", period="2028-02"),
         {"period_start": "2028-02-01", "period_end": "2028-02-29"}),
    ]
    desk = _Desk(tmp_path, staged=staged)
    desk.note("a.md", "".join(f"- {item['words']}.\n" for item, _ in cases), *(item for item, _ in cases))
    desk.ingest("process", "a.md")
    desk.check(*(("a.md", item, stored) for item, stored in cases))


@STAGED
def test_a_number_takes_the_notes_currency_or_else_the_companys(tmp_path: Path, staged: bool) -> None:
    q3 = {"period_start": "2026-07-01", "period_end": "2026-09-30"}

    def tsmc(words: str, low: Any, high: Any = None, *, kind: str = "actual", currency: str | None = None) -> dict[str, Any]:
        metric = "EPS" if "EPS" in words else "Revenue"
        return said(metric, kind, words, low, high, company="TSMC", period="FY2026 Q3", currency=currency)

    kept = [
        (said("Revenue", "actual", "Apple took $143.8B", 143_800_000_000), {"currency": "USD"}),
        (said("Revenue", "actual", "Apple took 144 billion", 144_000_000_000), {"currency": "USD"}),
        (said("Revenue", "actual", "Apple took NT$4.6 trillion", 4_600_000_000_000, currency="TWD"), {"currency": "TWD"}),
        (tsmc("Net Revenue: **US$46.72B**", 46_720_000_000, currency="USD"), {"currency": "USD", **q3}),
        (tsmc("**US$4.60 EPS per ADR**", 4.6, currency="USD"), {"currency": "USD", **q3}),
        (tsmc("Diluted EPS: NT$29.43", 29.43, currency="TWD"), {"currency": "TWD", **q3}),
        (tsmc("booked 1,494.24 billion", 1_494_240_000_000), {"currency": "TWD", **q3}),
        (tsmc("**US$52.3B–$54.3B**", 52_300_000_000, 54_300_000_000, kind="guidance", currency="USD"),
         {"currency": "USD", **q3}),
    ]
    # A plain `$` isn't TWD, whatever the model calls it.
    refused = [tsmc("TSMC took $46.1B", 46_100_000_000, currency=named) for named in (None, "USD", "TWD")]
    desk = _Desk(tmp_path, staged=staged)
    lines = dict.fromkeys(item["words"] for item in [*(item for item, _ in kept), *refused])
    desk.note("a.md", "".join(f"- {words}.\n" for words in lines), *refused, *(item for item, _ in kept))
    desk.ingest("process", "a.md")
    desk.check(*(("a.md", item, stored) for item, stored in kept))


@pytest.mark.parametrize("words", ["TSMC took US$46.2B", "TSMC took US$46.2B (NT$1,481B)"], ids=["one", "beside-another"])
@pytest.mark.parametrize("named", [None, "TWD"])
def test_a_stated_currency_is_never_stored_as_another(tmp_path: Path, named: str | None, words: str) -> None:
    """Refused or stored as USD, but never as TSMC's TWD."""
    desk = _Desk(tmp_path)
    desk.note("a.md", f"{words}.\n" + ACTUAL, ACTUAL_SAID,
              said("Revenue", "actual", words, 46_200_000_000, company="TSMC", period="FY2026 Q3", currency=named))
    desk.ingest("process", "a.md")
    currency = COLUMNS.index("currency") + 2
    assert {(row[1], row[currency]) for row in desk.rows()} - {("TSMC", "USD")} == {("Apple", "USD")}


def test_a_day_is_kept_only_when_the_note_states_it(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    desk.note("stated.md", STREET, STREET_SAID)
    unstated = {**STREET_SAID, "as_of": "2027-01-16"}
    desk.note("unstated.md", STREET + "Other.\n", unstated)
    desk.ingest("process", "stated.md", "unstated.md")
    desk.check(("stated.md", STREET_SAID, {}), ("unstated.md", unstated, {"as_of": None}))


@STAGED
@pytest.mark.parametrize("failure", ["later run refused", "naming run refused", "job retried"])
def test_a_retried_run_stores_the_kept_extractions_numbers_once(tmp_path: Path, failure: str, staged: bool) -> None:
    desk = _Desk(tmp_path, staged=staged)
    desk.note("a.md", ACTUAL + GUIDE)
    answers = [[ACTUAL_SAID]]
    desk.llm.said["a.md"] = lambda: answers.pop(0) if len(answers) > 1 else answers[0]
    later = "ViewStageResult" if staged else "ExtractionResult"
    if failure == "later run refused":
        desk.llm.spoil = [later]
    elif failure == "naming run refused":
        desk.llm.spoil = [desk.extraction]
        answers.insert(0, [GUIDE_SAID])  # the refused answer's number
    else:
        desk.llm.fail_next = [later]
    ref = desk.jobs.request_processing("a.md")
    desk.work()
    desk.work()
    assert desk.jobs.get_status(ref.job_id)["state"] == "succeeded"
    assert desk.llm.count(later) == 2, "the failure did not happen"
    desk.check(("a.md", ACTUAL_SAID, {}))


# --- Every other number isn't stored

_LINE = "Apple's December quarter brought in $150.4 billion"
_BAD = said("Revenue", "actual", _LINE, 150_400_000_000)


@STAGED
@pytest.mark.parametrize("change", [
    {"metric": "iPhone unit growth"},
    {"metric": ""},
    {"company_ref": "Acme"},
    {"company_ref": "nobody"},
    {"metric": "Greater China revenue", "company_ref": "Microsoft"},
    {"kind": "estimate"},
    {"kind": "pm_estimate"},
    {"kind": None},
    {"words": "Apple's December quarter brought in about $150.4 billion"},
    {"words": ""},
    {"words": "Apple's December quarter brought in $150", "low": 150, "high": 150},
    {"words": "50.4 billion", "low": 50_400_000_000, "high": 50_400_000_000},
    {"low": 151_400_000_000, "high": 151_400_000_000},
    {"low": 50_400_000_000, "high": 50_400_000_000},
    {"low": 150_400_000, "high": 150_400_000},
    {"low": 150.4, "high": 150.4},
    {"low": -150_400_000_000, "high": -150_400_000_000},
    {"high": 160_000_000_000},
    {"low": None, "high": None},
    {"period": None},
    {"period": ""},
    {"period": "FY2027 Q5"},
    {"period": "2026-13"},
    {"period": "recently"},
], ids=["metric-off-list", "no-metric", "company-outside-registry", "no-such-company", "greater-china-elsewhere",
        "kind-outside", "kind-pm", "no-kind", "words-not-in-note", "no-words", "words-cut-after-digits",
        "words-cut-before-digits", "number-not-in-words", "part-of-a-number", "wrong-scale", "no-scale", "sign-added",
        "high-not-in-words", "no-number", "no-period", "blank-period", "no-such-quarter", "no-such-month",
        "unreadable-period"])
def test_a_number_that_breaks_a_rule_is_dropped_alone(tmp_path: Path, change: dict[str, Any], staged: bool) -> None:
    """Answered beside a good number in the same note, so storing nothing can't pass. It repeats no call."""
    desk = _Desk(tmp_path, staged=staged)
    desk.note("a.md", ACTUAL + _LINE + " (+9%).\n", {**_BAD, **change}, ACTUAL_SAID)
    desk.ingest("process", "a.md")
    assert desk.llm.count(desk.extraction) == 1, "a refused number costs no rerun"
    desk.check(("a.md", ACTUAL_SAID, {}))


def test_the_same_number_is_kept_when_it_breaks_no_rule(tmp_path: Path) -> None:
    """The control for the test above: each of its cases changes only this."""
    desk = _Desk(tmp_path)
    desk.note("a.md", ACTUAL + _LINE + " (+9%).\n", _BAD, ACTUAL_SAID)
    desk.ingest("process", "a.md")
    desk.check(("a.md", _BAD, {}), ("a.md", ACTUAL_SAID, {}))


# --- Guardrail: a stored Observation isn't edited or replaced


def _scan(desk: _Desk) -> None:
    desk.ingest("scan")


def _revised(desk: _Desk) -> None:
    """A later note revises the number: it adds one."""
    revised = said("Revenue", "actual", "Revenue was revised to $144.0B", 144_000_000_000)
    desk.note("later.md", "Revenue was revised to $144.0B.\n", revised)
    _scan(desk)
    assert [row[0] for row in desk.rows()] == ["a.md", "a.md", "b.md", "later.md"]


def _moved(desk: _Desk) -> None:
    desk.settings.data_dir.joinpath("a.md").rename(desk.settings.data_dir / "moved.md")
    _scan(desk)


def _changed(desk: _Desk) -> None:
    desk.note("a.md", GUIDE, GUIDE_SAID)
    _scan(desk)
    desk.ingest("process", "a.md")


def _missing(desk: _Desk) -> None:
    desk.settings.data_dir.joinpath("a.md").unlink()
    _scan(desk)


def _reprocessed(desk: _Desk) -> None:
    desk.ingest("process", "a.md")


def _forced(desk: _Desk) -> None:
    desk.ingest("ingest", force=True)


def _person_corrected(desk: _Desk) -> None:
    with desk.open() as db:
        reviewed = review_note_correction(
            db, desk.settings.data_dir / "a.md", desk.settings.data_dir, kind="person",
            changes={"role": "Strategist"}, record=desk.entity("Jo Lee").id)
    desk.done(desk.jobs.submit_correction("note.ontology.correction", "a.md", reviewed))
    _remove(desk, "a.md", "Jo Lee")
    _remove(desk, "a.md", "NVIDIA")  # a company none of these numbers is for


def _repaired(desk: _Desk) -> None:
    with desk.open(read_only=False) as db:
        db.upsert_node(Node(id="evt_orphan", node_type="event", name="Orphan", summary="s", source_doc_id="doc_gone",
                            facets={"event_type": "news", "status": "occurred", "sentiment": "neutral"}))
    plan = plan_rollout(desk.settings, load_registry(SHIPPED), adoption=False)
    desk.done(desk.jobs.submit_operator("repair", plan.job_payload(desk.settings, adoption=False)))
    with desk.open() as db:
        assert db.get_node("evt_orphan") is None, "the repair did not run"


def _stored(tmp_path: Path) -> _Desk:
    """Two notes: a.md with an Apple and a Microsoft number, b.md with an Apple one."""
    desk = _Desk(tmp_path)
    desk.note("a.md", ACTUAL + "Microsoft took $92.3B.\n", ACTUAL_SAID,
              said("Revenue", "actual", "Microsoft took $92.3B", 92_300_000_000, company="Microsoft", period="FY2027 Q1"))
    desk.note("b.md", GUIDE, GUIDE_SAID)
    desk.ingest("scan")  # so a later Process is a new job and reaches the note
    assert [row[:2] for row in desk.rows()] == [("a.md", "Microsoft"), ("a.md", "Apple"), ("b.md", "Apple")]
    return desk


@pytest.mark.parametrize("happens", [
    _scan, _revised, _moved, _changed, _missing, _reprocessed, _forced, _person_corrected, _repaired,
], ids=lambda f: f.__name__.strip("_"))
def test_a_stored_number_outlives_what_happens_to_its_note(tmp_path: Path, happens: Callable[[_Desk], None]) -> None:
    desk = _stored(tmp_path)
    before = desk.raw()
    assert len(before) == 3
    # From here the model would answer differently about both notes.
    desk.llm.said.update({"a.md": [GUIDE_SAID], "moved.md": [GUIDE_SAID], "b.md": []})
    happens(desk)
    for _ in range(2):
        after = {row["id"]: row for row in desk.raw()}
        assert [after.get(row["id"]) for row in before] == before
        assert len(after) == (4 if happens is _revised else 3)
        assert sum(len(values) for _, values in desk.groups("Apple")) == len(after) - 1
        with desk.open(read_only=False):
            pass


def _remove(desk: _Desk, file: str, name: str) -> None:
    desk.done(desk.jobs.submit_correction("note.entity.delete", file, {"entity_id": desk.entity(name).id}))


def test_a_number_goes_with_its_notes_artifacts(tmp_path: Path) -> None:
    desk = _stored(tmp_path)
    with desk.open(read_only=False) as db:
        state = db.get_note_state("a.md")
        assert state is not None
        db.delete_document_artifacts(state["doc_id"])
    assert [row[:2] for row in desk.rows()] == [("b.md", "Apple")]
    desk.check_page("Apple", desk.rows())


def test_repair_removes_a_number_whose_note_is_gone(tmp_path: Path) -> None:
    """With no other record left of that note."""
    desk = _stored(tmp_path)
    with closing(sqlite3.connect(desk.settings.db_path)) as conn, conn:
        conn.execute("UPDATE observations SET source_doc_id = 'doc_gone' WHERE company_id = ?",
                     (desk.entity("Microsoft").id,))
    plan = plan_rollout(desk.settings, load_registry(SHIPPED), adoption=False)
    desk.done(desk.jobs.submit_operator("repair", plan.job_payload(desk.settings, adoption=False)))
    assert [row[:2] for row in desk.rows()] == [("a.md", "Apple"), ("b.md", "Apple")]


def test_removing_a_company_from_a_note_removes_only_that_notes_numbers_for_it(tmp_path: Path) -> None:
    desk = _stored(tmp_path)
    _remove(desk, "a.md", "Apple")
    assert [row[:2] for row in desk.rows()] == [("a.md", "Microsoft"), ("b.md", "Apple")]
    desk.check_page("Apple", desk.rows())
    desk.check_page("Microsoft", desk.rows())


def test_relinking_a_notes_company_moves_only_that_notes_numbers_for_it(tmp_path: Path) -> None:
    desk = _stored(tmp_path)
    before = {row["id"]: row for row in desk.raw()}
    desk.done(desk.jobs.submit_correction("note.relink", "a.md", {
        "entity_id": desk.entity("Apple").id, "replacement_id": desk.entity("NVIDIA").id}))
    assert [row[:2] for row in desk.rows()] == [("a.md", "Microsoft"), ("a.md", "NVIDIA"), ("b.md", "Apple")]
    for row in desk.raw():
        assert {**row, "company_id": ""} == {**before[row["id"]], "company_id": ""}, "only the company moves"
    for company in ("Apple", "NVIDIA", "Microsoft"):
        desk.check_page(company, desk.rows())


def test_a_merged_companys_numbers_follow_it(tmp_path: Path) -> None:
    desk = _stored(tmp_path)
    before = {row["id"]: row for row in desk.raw()}
    apple = desk.entity("Apple")
    with desk.open(read_only=False) as db:
        db.upsert_node(Node(id="ent_kept", node_type="entity", name="Apple Holdings", summary="c", facets=apple.facets))
        db.merge_node_into(apple.id, "ent_kept")
    for row in desk.raw():
        old = before[row["id"]]
        assert row == {**old, "company_id": "ent_kept" if old["company_id"] == apple.id else old["company_id"]}
    assert len(desk.raw()) == 3
    desk.check_page("Apple Holdings", desk.rows())


# --- Guardrail: an older database, and an applied registry without the lists


def _legacy(tmp_path: Path) -> tuple[Path, dict[str, Any]]:
    """The registry as it was before the lists: its file, and its definitions as they were stored and hashed."""
    definitions = load_registry(SHIPPED).official_definitions()
    definitions.pop(METRICS_KEY, None)
    for company in definitions["companies"]:
        company.pop(CURRENCY_KEY, None)
    path = tmp_path / "registry" / "ontology_registry.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(definitions), encoding="utf-8")
    return path, definitions


def _metadata(desk: _Desk) -> dict[str, str]:
    with closing(sqlite3.connect(desk.settings.db_path)) as conn:
        return dict(conn.execute("SELECT key, value FROM db_metadata WHERE key LIKE '%registry%'"))


def _drop_table(desk: _Desk) -> None:
    with closing(sqlite3.connect(desk.settings.db_path)) as conn, conn:
        conn.execute("DROP TABLE IF EXISTS observations")


def test_an_older_database_gains_the_table_and_its_notes_stay_without_numbers(tmp_path: Path) -> None:
    registry, _ = _legacy(tmp_path)
    desk = _Desk(tmp_path, registry=registry)
    desk.note("old.md", ACTUAL, ACTUAL_SAID)
    desk.ingest("scan")
    assert desk.raw() == []
    _drop_table(desk)
    before = _metadata(desk)
    desk.settings = desk.settings.model_copy(update={"registry_path": SHIPPED})
    desk.jobs = ProcessingService(desk.settings)
    for _ in range(2):
        with desk.open(read_only=False) as db:
            assert "old.md" in db.get_ingestion_log()
        with closing(sqlite3.connect(desk.settings.db_path)) as conn:
            assert conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'observations'").fetchone()
        assert desk.raw() == [] and _metadata(desk) == before

    desk.ingest("process", "old.md")
    desk.ingest("ingest", force=True)
    desk.note("new.md", GUIDE, GUIDE_SAID)
    desk.ingest("process", "new.md")
    desk.check(("new.md", GUIDE_SAID, {}))


def test_an_older_database_opened_read_only_still_serves_its_pages(tmp_path: Path) -> None:
    desk = _stored(tmp_path)
    assert SECTION in desk.page("Apple")
    _drop_table(desk)
    before = _metadata(desk)
    assert SECTION not in desk.page("Apple")
    client = desk.client()
    assert all(client.get(url).status_code == 200 for url in ("/", "/catalog?file=a.md", "/search?q=Apple", "/companies"))
    assert desk.raw() == [] and _metadata(desk) == before


def test_an_applied_registry_without_the_lists_works_as_before_until_they_are_applied(tmp_path: Path) -> None:
    registry, definitions = _legacy(tmp_path)
    desk = _Desk(tmp_path, registry=registry)
    desk.note("seed.md", "Seed.\n")
    desk.ingest("process", "seed.md")
    # Adopted before the lists existed: the stored text and the hash of it that every write checks.
    revision = "sha256:" + hashlib.sha256(
        json.dumps(definitions, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    applied = {"applied_registry": json.dumps(definitions, ensure_ascii=False), "applied_registry_revision": revision}
    with closing(sqlite3.connect(desk.settings.db_path)) as conn, conn:
        conn.executemany("INSERT OR REPLACE INTO db_metadata (key, value) VALUES (?, ?)", list(applied.items()))
    before = _metadata(desk)

    # A margin has no currency, so only the missing metric list can keep it out.
    margin = said("Gross margin", "actual", "Gross margin was 47.9%", 47.9)
    text = ACTUAL + "Gross margin was 47.9%.\n"
    desk.note("a.md", text, ACTUAL_SAID, margin)
    desk.ingest("process", "a.md")
    assert desk.raw() == [] and _metadata(desk) == before
    assert load_registry(registry).revision() == revision
    assert SECTION not in desk.page("Apple")
    assert all(desk.client().get(url).status_code == 200 for url in ("/", "/catalog?file=a.md", "/search?q=Apple"))

    proposed = {**json.loads(SHIPPED.read_text(encoding="utf-8")), "version": definitions["version"] + 1}
    proposal = tmp_path / "proposal.json"
    proposal.write_text(json.dumps(proposed), encoding="utf-8")
    desk.done(desk.jobs.submit_operator("registry.publish", {
        "proposal_path": str(proposal), "proposed_revision": load_registry(proposal).revision(),
        "current_revision": revision, "registry_path": str(registry)}))
    desk.note("published.md", "Published only.\n" + text, ACTUAL_SAID, margin)
    desk.ingest("process", "published.md")
    assert desk.raw() == [] and _metadata(desk) == before, "publishing alone changes nothing"
    plan = plan_rollout(desk.settings, load_registry(registry), adoption=True)
    desk.done(desk.jobs.submit_operator("registry.apply", plan.job_payload(desk.settings, adoption=True)))
    desk.note("applied.md", "Applied.\n" + text, ACTUAL_SAID, margin)
    desk.ingest("scan")
    desk.check(("applied.md", ACTUAL_SAID, {}), ("applied.md", margin, {}))


# --- Guardrail: an Observation is only shown

_IDS = re.compile(r"\b(?:ent|evt|vw|vw_cons|thm|edge|pedge|doc|ths|cat|r\d)[_.][0-9a-zA-Z_]+")
_TIMES = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d[0-9:.+Z]*")


def _plain(value: Any) -> list[str]:
    """`value` as sorted JSON lines without generated IDs and timestamps."""
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True, indent=1, default=str)
    return sorted(_TIMES.sub("T", _IDS.sub("ID", text)).splitlines())


def _answer(desk: _Desk, db: OntologyDB) -> list[str]:
    """What the agent's model is given by every tool when asked about Apple's revenue."""
    apple = db.find_by_name_or_alias("Apple", node_type="entity")
    assert apple is not None
    calls = [
        ("search_nodes", {"query": "Apple revenue guidance"}), ("search_notes", {"query": "revenue"}),
        ("get_entity_overview", {"entity_name_or_id": "Apple"}), ("query_entity_signals", {"entity_name_or_id": "Apple"}),
        ("find_theme_companies", {"theme_query": "Desk"}), ("get_node_details", {"node_id": apple.id}),
        ("traverse_graph", {"start_node_id": apple.id}), ("list_catalog", {}),
    ]

    def respond(messages: list[Any], _info: Any) -> ModelResponse:
        returns = [part for part in messages[-1].parts if isinstance(part, ToolReturnPart)]
        if not returns:
            return ModelResponse([ToolCallPart(name, args) for name, args in calls])
        return ModelResponse([TextPart(json.dumps([part.content for part in returns], indent=1, sort_keys=True, default=str))])

    agent = OntologyAgent(db, desk.llm, model=FunctionModel(respond, model_name="scripted"), data_dir=desk.settings.data_dir)
    turn = agent.chat("What is Apple's revenue?")
    assert len(turn.tools_used) == len(calls) and "143.8B" in turn.reply, "the note's text is searched"
    return _plain(turn.reply)


def _outside(desk: _Desk, thesis_id: str) -> dict[str, Any]:
    """Everything an Observation must not reach: stored rows, eligibility, questions, model input, search, answers."""
    with desk.open() as db:
        nodes = {node.id: node for node in db.list_all_nodes()}
        (thesis,) = db.claims.list_theses("thm_desk")
        catalyst, occurred = thesis["catalysts"]
        graph = {
            "nodes": sorted(json.dumps(_plain({"type": n.node_type, "name": n.name, "summary": n.summary,
                                               "aliases": n.aliases, "facets": n.facets})) for n in nodes.values()),
            "edges": sorted(json.dumps(_plain({"from": nodes[r["from_id"]].name, "to": nodes[r["to_id"]].name,
                                               "relation": r["relation"], "facets": json.loads(r["facets_json"])}))
                            for r in db.conn.execute("SELECT * FROM edges")),
            "match": sorted(r["name"] for r in db.claims.match_events(thesis, catalyst)),
            "evidence": sorted(r["name"] for r in db.claims.target_records(thesis)),
            "outcome evidence": sorted(r["name"] for r in db.claims.target_records(thesis, occurred)),
            "links": sorted((r["polarity"], r["basis"]) for r in db.conn.execute("SELECT * FROM claim_evidence")),
            "search": {
                query: sorted((hit.node.name, hit.match_reason, round(hit.score, 6))
                              for group in (found.signals, found.entities) for hit in group)
                for query in ("Apple", "revenue", "Revenue guidance", "143.8", "2026-12", "Street estimate")
                for found in [search_ontology(db, None, query, data_dir=None, today=date(2026, 12, 1))]
            },
            "answer": _answer(desk, db),
        }
    # What each model call was given, so consensus input and suggestion offers too.
    graph["model input"] = sorted(json.dumps([kind, _plain(prompt), system]) for kind, prompt, system in desk.llm.calls)
    client = desk.client()
    for url in ("/", "/companies", f"/thesis/{thesis_id}", "/theme/thm_desk", "/search?q=Apple", "/catalog?file=a.md"):
        page = client.get(url, follow_redirects=True)
        assert page.status_code == 200, url
        graph[url.replace(thesis_id, "")] = _plain(page.text)
    graph["company sections"] = [
        _plain(section) for section in re.findall(r'<section id="(?!sec-numbers).*?</section>', desk.page("Apple"), re.DOTALL)
    ]
    return graph


def _watched(tmp_path: Path, *observations: dict[str, Any]) -> tuple[_Desk, dict[str, Any]]:
    """A desk with an open thesis on Apple before a note whose numbers the model names, or doesn't."""
    desk = _Desk(tmp_path)
    desk.note("seed.md", "Seed: results out on November 20, 2026.\n")
    desk.ingest("process", "seed.md")
    now = "2026-11-01T00:00:00+00:00"
    with desk.open(read_only=False) as db:
        db.upsert_node(Node(id="thm_desk", node_type="theme", name="Desk", summary="s", facets={"stage": "emerging"}))
        (thesis,) = db.claims.add_theses("thm_desk", [desk.entity("Apple").id], "Watched", "positive", now)
        for _ in range(2):
            last = db.claims.add_catalyst(thesis, event="E", by_date="2027-03-31", polarity="support", outcome="O",
                                          settle_by="2027-06-30", reason="R", now=now)
        event = next(n for n in db.list_nodes(node_type="event") if n.name == "Results out")
        with db.transaction():
            db.claims.set_occurred(last, "occurred", event.id, now)
    desk.note("a.md", ACTUAL + GUIDE + "Results out on November 20, 2026.\n", *observations)
    desk.ingest("process", "a.md")
    desk.note("b.md", "Results out on November 20, 2026, said a second note.\n")
    desk.ingest("process", "b.md")  # so what a later note's run and consensus read is compared too
    return desk, _outside(desk, thesis)


def test_numbers_reach_nothing_but_their_section(tmp_path: Path) -> None:
    desk, with_numbers = _watched(tmp_path / "with", ACTUAL_SAID, GUIDE_SAID)
    bare, without = _watched(tmp_path / "without")
    assert len(desk.raw()) == 2 and bare.raw() == []
    for key, value in without.items():
        assert with_numbers[key] == value, key
    assert with_numbers.keys() == without.keys()
    assert with_numbers["match"] == ["Results out"] * 3, "records are still offered"
    assert with_numbers["evidence"] == with_numbers["outcome evidence"] == ["Analyst view"] * 3 + ["Results out"] * 3
    assert desk.llm.count("EvidenceAnswer") == 2 and desk.llm.count("ConsensusSynthesis") >= 1

    # The words are in no other column of any ordinary table.
    with closing(sqlite3.connect(desk.settings.db_path)) as conn:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND sql NOT LIKE '%VIRTUAL%'")]
        holding = {table for table in tables for row in conn.execute(f"SELECT * FROM {table}")  # noqa: S608
                   if any(_flat(ACTUAL_WORDS) in value for value in row if isinstance(value, str))}
    assert holding == {"observations"}
    desk.check_page("Apple", desk.rows())
