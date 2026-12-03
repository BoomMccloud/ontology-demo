"""A prediction's measurable test, and the actual numbers notes state for it, on the thesis page (proposal
`measurable-predictions`). Everything runs through the worker with a fake LLM on temporary databases."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from html import unescape
from pathlib import Path
from typing import Any, NamedTuple

import pytest
from fastapi.testclient import TestClient
from web_support import DIM, FakeWebLLM, seed_web_db, unit_vec

from stock_ontology.config import Settings
from stock_ontology.db import OntologyDB
from stock_ontology.models import (
    ConsensusSynthesis,
    EvidenceSuggestion,
    EvidenceSuggestions,
    ExtractedEdge,
    ExtractedEntity,
    ExtractedEvent,
    ExtractedObservation,
    ExtractedTheme,
    ExtractionResult,
    FacetKV,
    Node,
)
from stock_ontology.registry import load_registry
from stock_ontology.services import ProcessingService, ServiceError
from stock_ontology.web import create_app
from stock_ontology.worker import Worker

# --- Names this test fixes: the job's params, which are also the form's fields and the columns on
# `claim_catalysts`; the stored operators and their labels; and the page's markers.

PARTS = ("metric", "period_start", "period_end", "operator", "threshold", "currency")
OPERATORS = {"above": "Above", "at_least": "At least", "below": "Below", "at_most": "At most"}
TEST = "data-prediction-test"  # one element in its catalyst's row, holding the test and all its actuals
ACTUAL = "data-observation-id"  # one element per actual, holding the Observation's ID
ADD_FIELDS = {"thesis_id", "event", "by_date", "outcome", "settle_by", "polarity", "reason"}

# ---

SHIPPED = Path(__file__).resolve().parents[1] / "ontology_registry.json"
THEME = "AI Data Center Power Bottleneck"
COMPANIES = ("NVIDIA", "TSMC", "Apple", "Acme")  # Acme isn't in the registry
START, END = "2025-02-01", "2025-04-30"  # NVIDIA's FY2026 Q1
QUARTER = "2025-02/2025-04"
BY = "2025-04-10"
REVENUE = {"metric": "Revenue", "period_start": START, "period_end": END, "operator": "at_least",
           "threshold": "138000000000", "currency": "USD"}
EPS = {**REVENUE, "metric": "EPS", "threshold": "4.85"}
MARGIN = {**REVENUE, "metric": "Gross margin", "threshold": "46", "currency": ""}
NO_TEST = dict.fromkeys(PARTS, "")


def said(metric: str, words: str, low: float, high: float | None = None, *, kind: str = "actual",
         company: str = "NVIDIA", period: str = QUARTER, currency: str | None = None) -> ExtractedObservation:
    return ExtractedObservation(metric=metric, company_ref=f"e_{company}", kind=kind, period=period, words=words,
                                low=low, high=low if high is None else high, currency=currency)


class _LLM:
    """Offline fake: scripted events and numbers per note, and a log of what every model call is given."""

    model_name = "fake"

    def __init__(self) -> None:
        self.events: dict[str, dict[str, str]] = {}  # note -> {event name: day}
        self.said: dict[str, list[ExtractedObservation]] = {}
        self.against: set[str] = set()  # events suggested against every target offered
        self.calls: list[str] = []

    def format_chain_summary(self) -> str:
        return "fake"

    def close(self) -> None:
        return None

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [unit_vec(0) for _ in texts]

    def extract_document(self, *, source_meta: dict[str, Any], **given: Any) -> ExtractionResult:
        name = Path(str(source_meta["file_path"])).name
        self.calls.append(f"extract {name} {given!r}")
        return ExtractionResult(
            entities=[ExtractedEntity(temp_id=f"e_{c}", name=c, summary="A company.", entity_type="company",
                                      facets=[FacetKV(key="sector", value="Semiconductors")]) for c in COMPANIES],
            themes=[ExtractedTheme(temp_id="t", name=THEME, summary="Power limits.", stage="accelerating")],
            events=[ExtractedEvent(temp_id=f"ev{i}", name=event, summary=f"{event}.", event_type="news",
                                   event_date=day, status="occurred")
                    for i, (event, day) in enumerate(self.events[name].items())],
            edges=[*(ExtractedEdge(from_ref=f"e_{c}", to_ref="t", relation="EXPOSED_TO",
                                   facets=[FacetKV(key="sentiment", value="positive")]) for c in COMPANIES),
                   *(ExtractedEdge(from_ref=f"ev{i}", to_ref="e_NVIDIA", relation="RELATES_TO")
                     for i in range(len(self.events[name])))],
            observations=self.said[name],
        )

    def synthesize_consensus(self, **given: Any) -> ConsensusSynthesis:
        self.calls.append(f"consensus {given!r}")
        return ConsensusSynthesis(sentiment="positive", support_strength="strong", conviction="high", summary="s", pillars=["p"])

    def suggest_evidence(self, *, theses: list[Any], records: list[Any], **more: Any) -> EvidenceSuggestions:
        self.calls.append(f"suggest {theses!r} {records!r} {more!r}")
        return EvidenceSuggestions(links=[
            EvidenceSuggestion(thesis_id=thesis["id"], catalyst_id=target, node_id=record["id"], polarity="contradicts")
            for record in records if record["name"] in self.against
            for thesis in theses for target in (None, *(c["id"] for c in thesis["catalysts"]))
        ])


class _Clock:
    def __init__(self) -> None:
        self.now = datetime(2025, 3, 1, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


def _printed(number: Any) -> str:
    return f"{Decimal(str(number)).normalize():,f}"


def _element(page: str, marker: str) -> tuple[int, int]:
    """Where the first element whose opening tag has `marker` starts and ends."""
    tag = re.search(rf"<(\w+)\b[^<>]*\s{marker}(?=[\s>=])[^<>]*>", page)
    assert tag, f"nothing has {marker}"
    depth = 0
    for match in re.finditer(rf"<(/?){tag[1]}\b[^<>]*>", page[tag.start():]):
        depth += -1 if match[1] else 1
        if not depth:
            return tag.start(), tag.start() + match.end()
    raise AssertionError(f"{marker} isn't closed")


def _text(markup: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def _same(text: str) -> str:
    """Text with each generated ID, timestamp and run of spaces written one way."""
    ids: dict[str, str] = {}
    text = re.sub(r"\b[a-z]+_(?:\w+_)?[0-9a-f]{6,}\b", lambda m: ids.setdefault(m[0], f"id{len(ids)}"), text)
    return " ".join(re.sub(r"datetime\.datetime\([^()]*\)|\d{4}-\d\d-\d\d[T ]\d\d:\d\d[\d:.+Z]*", "TIME", text).split())


class _Desk:
    """One workspace: a notes folder, a worker on a fixed clock, and one thesis on NVIDIA."""

    def __init__(self, tmp_path: Path) -> None:
        notes = tmp_path / "notes"
        notes.mkdir(parents=True)
        self.settings = Settings(db_path=tmp_path / "o.db", embedding_dim=DIM, data_dir=notes,
                                 registry_path=tmp_path / "registry.json")
        shutil.copy(SHIPPED, self.settings.registry_path)
        self.llm, self.clock = _LLM(), _Clock()
        self.jobs = ProcessingService(self.settings)
        self.adopt(json.loads(SHIPPED.read_text(encoding="utf-8")))
        self.note("seed.md", "Seed.\n")
        self.thesis = self.add_thesis()

    def adopt(self, definitions: dict[str, Any]) -> None:
        """Make these definitions the database's applied registry, leaving the published file alone."""
        path = self.settings.registry_path.with_name("applied.json")
        path.write_text(json.dumps(definitions), encoding="utf-8")
        registry = load_registry(path)
        with OntologyDB(self.settings.db_path, embedding_dim=DIM, registry=registry) as db:
            db.record_registry_adoption(registry, from_revision=None, plan="fixture")

    def finish(self, job_id: str) -> dict[str, Any]:
        self.clock.now += timedelta(minutes=1)
        Worker(self.settings, llm_factory=lambda _s: self.llm, clock=self.clock).run_once(scan=False)
        return self.jobs.get_status(job_id)

    def note(self, name: str, text: str, *observations: ExtractedObservation, **events: str) -> None:
        self.settings.data_dir.joinpath(name).write_text(f"# {name}\n\n{text}\n{' '.join(events.values())}\n",
                                                         encoding="utf-8")
        self.llm.said[name], self.llm.events[name] = list(observations), events
        status = self.finish(self.jobs.request_processing(name).job_id)
        assert status["state"] == "succeeded", status

    def numbers(self, name: str, *observations: ExtractedObservation) -> None:
        """A note that states these numbers, each on its own line."""
        self.note(name, "".join(f"- {o.words}.\n" for o in observations), *observations)

    def claim(self, kind: str, **params: Any) -> dict[str, Any]:
        """Send one claim write as a page's form does."""
        response = self.client().post("/api/claims", json={"kind": f"claim.{kind}", "params": params})
        assert response.status_code == 202, response.text
        status = self.finish(response.json()["job_id"])
        assert status["state"] == "succeeded", (kind, params, status)
        return status["result"]

    def add_thesis(self, company: str = "NVIDIA") -> str:
        (thesis,) = self.claim("thesis.add", theme_id=self.node(THEME), company_ids=[self.node(company)],
                               statement="Rubin extends the lead.", sentiment="positive")["thesis_ids"]
        return str(thesis)

    def params(self, test: dict[str, Any], thesis: str = "", settle: str = "2025-06-30") -> dict[str, Any]:
        return {"thesis_id": thesis or self.thesis, "event": "Rubin ships", "by_date": BY, "polarity": "support",
                "outcome": "It sells", "settle_by": settle, "reason": "Why", **test}

    def add(self, test: dict[str, Any], thesis: str = "", **dates: str) -> str:
        return str(self.claim("catalyst.add", **self.params(test, thesis, **dates))["catalyst_id"])

    def refused(self, test: dict[str, Any], thesis: str = "") -> None:
        before = self.claim_rows()
        try:
            ref = self.jobs.submit_claim("claim.catalyst.add", self.params(test, thesis))
        except ServiceError as exc:
            assert exc.code == "invalid", exc
        else:
            status = self.finish(ref.job_id)
            assert (status["state"], status["error_code"]) == ("failed", "invalid"), status
        assert self.claim_rows() == before

    # --- reads

    def query(self, sql: str, *params: Any) -> list[dict[str, Any]]:
        with closing(sqlite3.connect(self.settings.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(row) for row in conn.execute(sql, params)]

    def write(self, *statements: str) -> None:
        with closing(sqlite3.connect(self.settings.db_path)) as conn, conn:
            for statement in statements:
                conn.execute(statement)

    def reopen(self) -> None:
        with OntologyDB(self.settings.db_path, embedding_dim=DIM):
            pass

    def claim_rows(self, columns: str = "*") -> dict[str, list[dict[str, Any]]]:
        return {table: self.query(f"SELECT {columns if table == 'claim_catalysts' else '*'} FROM {table} ORDER BY rowid")
                for table in ("claim_theses", "claim_catalysts", "claim_evidence")}

    def stored(self, catalyst: str) -> dict[str, Any]:
        """The stored test; empty when its catalyst has none."""
        (row,) = self.query("SELECT * FROM claim_catalysts WHERE id = ?", catalyst)
        return {part: row[part] for part in PARTS if row.get(part) is not None}

    def node(self, name: str) -> str:
        ((found),) = self.query("SELECT id FROM nodes WHERE name = ?", name)
        return str(found["id"])

    def client(self) -> TestClient:
        return TestClient(create_app(self.settings, llm=self.llm, agent_model=FakeWebLLM().model, note_actions=True))

    def get(self, url: str) -> str:
        response = self.client().get(url)
        assert response.status_code == 200, (url, response.status_code)
        return response.text

    def page(self, thesis: str = "") -> str:
        return self.get(f"/thesis/{thesis or self.thesis}")

    def row(self, catalyst: str) -> tuple[str, str]:
        """A catalyst's row on the thesis page, as (its test's element or "", everything else)."""
        page = self.page()
        start, end = _element(page, f'data-catalyst-id="{catalyst}"')
        row = page[start:end]
        if TEST not in row:
            assert ACTUAL not in row
            return "", row
        start, end = _element(row, TEST)
        assert ACTUAL not in row[:start] + row[end:] and TEST not in row[:start] + row[end:]
        return row[start:end], row[:start] + row[end:]

    def check(self, catalyst: str, test: dict[str, Any], *expected: tuple[str, ExtractedObservation, str]) -> str:
        """The row shows this test, and exactly these (file, number, value as printed). Returns the rest of the row."""
        currency = test["currency"] or None
        assert self.stored(catalyst) == {
            **{part: test[part] for part in PARTS if part not in ("threshold", "currency")},
            "threshold": float(test["threshold"]), **({"currency": currency} if currency else {}),
        }
        shown, rest = self.row(catalyst)
        assert shown, "the row shows no test"
        head, *found = re.split(rf'<[^<>]*\b{ACTUAL}="([^"]+)"', shown)
        threshold = _printed(test["threshold"])
        value = f"{currency} {threshold}" if currency else f"{threshold}%"
        said_test = _text(head)
        for part in (test["metric"], test["period_start"], test["period_end"], value):
            assert part in said_test, (part, said_test)
        assert [label for label in OPERATORS.values() if label in said_test] == [OPERATORS[test["operator"]]]

        files = {row["doc_id"]: row["file_path"] for row in self.query("SELECT doc_id, file_path FROM ingestion_log")}
        rows = {row["id"]: row for row in self.query("SELECT * FROM observations")}
        for row in rows.values():  # each keeps its whole line: "- " and "." around the words (`numbers`, above)
            row["said"] = row["words"].removeprefix("- ").removesuffix(".")
        want = sorted((file, item.words) for file, item, _ in expected)
        assert sorted((files[rows[i]["source_doc_id"]], rows[i]["said"]) for i in found[::2]) == want
        printed = {(file, item.words): value for file, item, value in expected}
        for row_id, markup in zip(found[::2], found[1::2], strict=True):
            file, row = files[rows[row_id]["source_doc_id"]], rows[row_id]
            assert row["words"] in _text("<" + markup) and printed[file, row["said"]] in _text("<" + markup)
            assert f'href="/catalog?file={file}' in markup
        if not expected:
            assert not re.search(r"(?i)\b(actuals?|source|none)\b", _text(shown)), "an empty part is left out"
        return rest


# --- The primary claim


class _Case(NamedTuple):
    test: dict[str, Any]
    one: ExtractedObservation
    one_value: str
    two: ExtractedObservation
    two_value: str
    noise: list[ExtractedObservation]


def _money(metric: str, test: dict[str, Any], unit: Callable[[float], str], scale: float) -> _Case:
    def item(words: str, low: float, high: float | None = None, **more: Any) -> ExtractedObservation:
        return said(metric, words, low * scale, None if high is None else high * scale, **more)

    def shown(*ends: float) -> str:
        return "USD " + "–".join(_printed(end * scale) for end in ends)

    other = "EPS" if metric == "Revenue" else "Revenue"
    return _Case(
        test, item(f"{metric} came in at {unit(4.7)}–{unit(4.8)}", 4.7, 4.8), shown(4.7, 4.8),
        item(f"booked {metric} of {unit(4.9)}", 4.9), shown(4.9),
        [
            item(f"guided {metric} to {unit(5.1)}", 5.1, kind="guidance"),
            item(f"analysts see {metric} of {unit(5.2)}", 5.2, kind="street_estimate"),
            item(f"a different line of {unit(5.3)}", 5.3).model_copy(update={"metric": other}),
            item(f"TSMC posted {metric} of US{unit(5.4)}", 5.4, company="TSMC", currency="USD"),
            item(f"{metric} from March was {unit(5.5)}", 5.5, period="2025-03/2025-04"),
            item(f"{metric} to March was {unit(5.6)}", 5.6, period="2025-02/2025-03"),
            item(f"{metric} to May was {unit(5.9)}", 5.9, period="2025-02/2025-05"),
            item(f"{metric} a year before was {unit(5.7)}", 5.7, period="2024-02/2024-04"),
            item(f"in euros {metric} was {unit(5.8).replace('$', '€')}", 5.8, currency="EUR"),
        ],
    )


CASES = {
    "money": _money("Revenue", REVENUE, lambda n: f"${n}B", 1_000_000_000),
    "per-share": _money("EPS", EPS, lambda n: f"${n}", 1),
    "percent": _Case(
        MARGIN, said("Gross margin", "Gross margin was 45%–46%", 45, 46), "45%–46%",
        said("Gross margin", "gross margin of 47.5%", 47.5), "47.5%",
        [
            said("Gross margin", "guided gross margin to 48%", 48, kind="guidance"),
            said("Gross margin", "analysts see gross margin of 49%", 49, kind="street_estimate"),
            said("Revenue", "a different line of $5.3B", 5_300_000_000),
            said("Gross margin", "TSMC posted gross margin of 59%", 59, company="TSMC"),
            said("Gross margin", "gross margin from March was 51%", 51, period="2025-03/2025-04"),
            said("Gross margin", "gross margin to March was 52%", 52, period="2025-02/2025-03"),
            said("Gross margin", "gross margin to May was 53%", 53, period="2025-02/2025-05"),
        ],
    ),
}


@pytest.mark.parametrize("case", CASES.values(), ids=CASES)
def test_the_actuals_show_beside_the_prediction_they_measure_and_the_pm_grades_it(tmp_path: Path, case: _Case) -> None:
    desk = _Desk(tmp_path)
    right, wrong, plain = desk.add(case.test), desk.add(case.test), desk.add(NO_TEST)
    desk.check(right, case.test)  # no note states a number yet: the test stays
    assert desk.row(plain)[0] == "" and desk.stored(plain) == {}

    desk.numbers("one.md", case.one)
    desk.numbers("two.md", case.two)
    desk.numbers("again.md", case.one)  # a second note's equal number
    desk.numbers("noise.md", *case.noise)
    stored = desk.query("SELECT words FROM observations")
    assert len(stored) == 3 + len(case.noise), "every number above is stored"
    shown = [("one.md", case.one, case.one_value), ("two.md", case.two, case.two_value),
             ("again.md", case.one, case.one_value)]

    desk.note("event.md", "Rubin ships.\n", **{"Rubin ships to three customers": "2025-03-20"})
    for grade in ("", "followed", "did_not_follow"):
        for catalyst in (right, wrong, plain):
            if not grade:
                desk.claim("event.match", catalyst_id=catalyst, event_id=desk.node("Rubin ships to three customers"))
        desk.reopen()
        # Nothing about the prediction but its test differs from one with no test, graded alike.
        rests = {c: _same(desk.check(c, case.test, *shown)) for c in (right, wrong)}
        rest_of_plain = _same(desk.row(plain)[1])
        if not grade:
            assert rests[right] == rests[wrong] == rest_of_plain
            desk.claim("prediction.grade", catalyst_id=right, followed="followed")
            desk.claim("prediction.grade", catalyst_id=wrong, followed="did_not_follow")
            desk.claim("prediction.grade", catalyst_id=plain, followed="followed")
        elif grade == "followed":
            assert rests[right] == rest_of_plain
            assert "Came true" in rests[right]
        else:
            assert "Did not come true" in rests[wrong]
    assert {r["id"]: r["followed"] for r in desk.query("SELECT id, followed FROM claim_catalysts")} == {
        right: "followed", wrong: "did_not_follow", plain: "followed"}


def test_the_add_form_offers_a_test_made_of_fixed_choices(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    page = desk.page()
    start, end = _element(page, 'data-claim-kind="claim.catalyst.add"')
    tags = {re.search(r'\bname="(\w+)"', tag)[1]: tag  # type: ignore[index]
            for tag in re.findall(r"<(?:input|select|textarea)\b[^<>]*>", page[start:end])}
    assert set(tags) == ADD_FIELDS | set(PARTS), "a test, and nothing else such as a likelihood"
    assert not [part for part in PARTS if re.search(r"\brequired\b", tags[part])], "the test is optional"
    assert all('type="date"' in tags[part] for part in ("period_start", "period_end"))
    options = _options(page)
    assert options["metric"] == ["", "Revenue", "EPS", "Gross margin"], "not Greater China revenue, which is Apple's"
    assert options["operator"] == ["", *OPERATORS]
    assert options["currency"][0] == "" and {"USD", "TWD", "EUR"} <= set(options["currency"])
    choices = page[start:end]
    assert not re.search(r"<option\b[^<>]*\bselected\b", choices), "nothing is chosen for the PM"
    for code, label in OPERATORS.items():
        assert re.search(rf'<option[^<>]*value="{code}"[^<>]*>\s*{label}\s*<', choices), label


def _options(page: str) -> dict[str, list[str]]:
    """Each test select's values, in the add form; empty when it offers no test."""
    start, end = _element(page, 'data-claim-kind="claim.catalyst.add"')
    found = re.findall(r'<select\b[^<>]*\bname="(\w+)"[^<>]*>(.*?)</select>', page[start:end], re.DOTALL)
    return {name: re.findall(r'<option\b[^<>]*\bvalue="([^"]*)"', body) for name, body in found if name in PARTS}


_REFUSED: dict[str, dict[str, Any]] = {
    **{f"no {part}": {**REVENUE, part: ""} for part in PARTS},
    **{f"only {part}": {part: REVENUE[part]} for part in PARTS},
    "absent threshold": {part: REVENUE[part] for part in PARTS if part != "threshold"},
    "metric off the list": {**REVENUE, "metric": "iPhone unit growth"},
    "another company's metric": {**REVENUE, "metric": "Greater China revenue"},
    **{f"operator {op}": {**REVENUE, "operator": op} for op in ("greater_than", ">=", "equal", "between")},
    **{f"threshold {value!r}": {**REVENUE, "threshold": value} for value in (
        "46%", "$138B", "138B", "nan", "inf", "-Infinity", "1e999", "137-139", "1 2", "1_000", "high", True, False,
        float("nan"), float("inf"), [138], {"low": 1})},
    "percent threshold": {**MARGIN, "threshold": "46%"},
    **{f"period {start} {end}": {**REVENUE, "period_start": start, "period_end": end} for start, end in (
        ("2025-02-30", END), (START, "2025-04-31"), ("soon", END), ("20250201", "20250430"), ("2025-05-01", END),
        ("2025-02-02", END), (START, "2025-04-29"), ("2028-02-01", "2028-02-28"), ("2025-09-27", "2025-12-26"))},
    **{f"currency {code}": {**REVENUE, "currency": code} for code in ("XYZ", "$", "dollars", "%")},
    "per-share no currency": {**EPS, "currency": ""},
    "per-share bad currency": {**EPS, "currency": "XYZ"},
    "percent with a currency": {**MARGIN, "currency": "USD"},
}


@pytest.mark.parametrize("test", _REFUSED.values(), ids=_REFUSED)
def test_a_test_that_is_not_whole_and_typed_is_refused(tmp_path: Path, test: dict[str, Any]) -> None:
    _Desk(tmp_path).refused(test)


def test_a_typed_test_is_accepted_at_its_edges(tmp_path: Path) -> None:
    """The control for the test above: each field's other allowed values."""
    desk = _Desk(tmp_path)
    for change in (
        *({"operator": operator} for operator in OPERATORS), {"threshold": "-0.12"}, {"threshold": "0"},
        {"threshold": 4.85}, {"currency": "TWD"}, {"period_start": "2028-02-01", "period_end": "2028-02-29"},
        {"period_start": "2025-01-01", "period_end": "2025-12-31"},
    ):
        test = {**EPS, **change}
        desk.check(desk.add(test), test)


# --- What a test may name comes from the applied registry, in the form and in the job alike


def test_a_test_may_name_the_applied_registrys_metrics_for_its_company(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    apple, acme = desk.add_thesis("Apple"), desk.add_thesis("Acme")
    china = {**REVENUE, "metric": "Greater China revenue"}
    assert _options(desk.page(apple)).get("metric") == ["", "Revenue", "EPS", "Gross margin", "Greater China revenue"]
    assert desk.stored(desk.add(china, apple))["metric"] == "Greater China revenue"
    assert _options(desk.page(acme)).get("metric") == ["", "Revenue", "EPS", "Gross margin"]
    assert desk.stored(desk.add(REVENUE, acme))["metric"] == "Revenue"
    desk.refused(china, acme)

    # A published registry that isn't applied changes neither.
    published = json.loads(SHIPPED.read_text(encoding="utf-8"))
    published["metrics"][0]["name"] = "Backlog"
    desk.settings.registry_path.write_text(json.dumps(published), encoding="utf-8")
    assert _options(desk.page()).get("metric") == ["", "Revenue", "EPS", "Gross margin"]
    desk.add(REVENUE)
    desk.refused({**REVENUE, "metric": "Backlog"})

    # An applied registry without metrics offers no test, and works as before.
    for company in published["companies"]:
        company.pop("reporting_currency", None)
    del published["metrics"]
    desk.adopt(published)
    assert _options(desk.page()) == {}
    page = desk.page()
    start, end = _element(page, 'data-claim-kind="claim.catalyst.add"')
    assert set(re.findall(r'\bname="(\w+)"', page[start:end])) == ADD_FIELDS
    desk.refused(REVENUE)
    assert desk.stored(desk.add({})) == {}


def test_a_database_that_never_adopted_a_registry_takes_what_its_page_offers(tmp_path: Path) -> None:
    desk = _Desk.__new__(_Desk)
    desk.settings = Settings(db_path=tmp_path / "o.db", embedding_dim=DIM, data_dir=tmp_path, registry_path=SHIPPED)
    desk.llm, desk.clock, desk.jobs = _LLM(), _Clock(), ProcessingService(desk.settings)
    seed_web_db(desk.settings.db_path)
    desk.thesis = desk.add_thesis()
    assert _options(desk.page()).get("metric") == ["", "Revenue", "EPS", "Gross margin"]
    desk.check(desk.add(REVENUE), REVENUE)
    desk.refused({**REVENUE, "metric": "Backlog"})


# --- Guardrail: a test and a number only inform


def _worked(root: Path, test: dict[str, Any]) -> _Desk:
    """The same claims and notes, with every prediction's test set to `test`."""
    desk = _Desk(root)
    _, asked, graded = (desk.add(test) for _ in range(3))
    desk.numbers("one.md", CASES["money"].one)
    desk.note("event.md", "It ships.\n", **{"Rubin ships": "2025-03-20", "Rubin ships again": "2025-03-21"})
    for catalyst in (asked, graded):
        desk.claim("event.match", catalyst_id=catalyst, event_id=desk.node("Rubin ships"))
    desk.claim("prediction.grade", catalyst_id=graded, followed="followed", node_ids=[desk.node("Rubin ships again")])
    # A later note's event is suggested against the graded prediction, which asks, and its number is for the test.
    desk.llm.against = {"Rubin slips"}
    later = said("Revenue", "revenue was revised to $1.0B", 1_000_000_000)
    desk.note("later.md", f"{later.words}.\n", later, **{"Rubin slips": "2025-03-25"})
    return desk


def test_a_test_and_its_numbers_change_no_question_choice_suggestion_or_model_call(tmp_path: Path) -> None:
    tested, plain = _worked(tmp_path / "tested", REVENUE), _worked(tmp_path / "plain", NO_TEST)
    page = tested.page()
    catalysts = [row["id"] for row in tested.query("SELECT id FROM claim_catalysts ORDER BY rowid")]
    for catalyst in catalysts:
        assert tested.stored(catalyst).get("threshold") == 138_000_000_000
        start, _ = _element(page, f'data-catalyst-id="{catalyst}"')
        test_start, test_end = _element(page[start:], TEST)
        assert page[start + test_start:start + test_end].count(ACTUAL) == 2
        page = page[:start + test_start] + page[start + test_end:]
    assert "Change the grade?" in page and "Past settle by" in page and "Past due" in page
    assert _same(page) == _same(plain.page()), "the thesis page differs only by the tests"
    for url in (f"/theme/{{{THEME}}}", "/entity/{NVIDIA}"):
        shown = [_same(desk.get(re.sub(r"\{(.*)\}", lambda m, d=desk: d.node(m[1]), url))) for desk in (tested, plain)]
        assert shown[0] == shown[1], url
    assert any(call.startswith("suggest") for call in tested.llm.calls)
    assert [_same(call) for call in tested.llm.calls] == [_same(call) for call in plain.llm.calls]
    same = "SELECT occurred, followed FROM claim_catalysts ORDER BY rowid", "SELECT kind, state FROM jobs ORDER BY rowid"
    evidence = ("SELECT n.name, e.polarity, e.basis, e.catalyst_id IS NULL AS own FROM claim_evidence e "
                "JOIN nodes n ON n.id = e.node_id ORDER BY e.rowid")
    for sql in (*same, evidence):
        assert tested.query(sql) == plain.query(sql), sql


def test_the_page_says_nothing_about_whether_a_test_is_met(tmp_path: Path) -> None:
    """Every operator, with a threshold below and one above the actuals: only the operator and threshold differ."""
    desk = _Desk(tmp_path)
    desk.numbers("one.md", CASES["money"].one)
    desk.numbers("two.md", CASES["money"].two)
    desk.note("event.md", "It ships.\n", **{"Rubin ships": "2025-03-20"})
    seen = set()
    for code, label in OPERATORS.items():
        for threshold, printed in (("3000000000", "3,000,000,000"), ("7000000000", "7,000,000,000")):
            test = {**REVENUE, "operator": code, "threshold": threshold}
            catalyst = desk.add(test)
            desk.claim("event.match", catalyst_id=catalyst, event_id=desk.node("Rubin ships"))
            desk.check(catalyst, test, ("one.md", CASES["money"].one, CASES["money"].one_value),
                       ("two.md", CASES["money"].two, CASES["money"].two_value))
            row = "".join(desk.row(catalyst)).replace(label, "OPERATOR").replace(printed, "THRESHOLD")
            row = re.sub(rf'="{code}"', '="OPERATOR"', row)
            seen.add(re.sub(rf'="{threshold}(\.0)?"', '="THRESHOLD"', row).replace(catalyst, "ID"))
    assert len(seen) == 1, seen


# --- Guardrail: existing claims survive

_OLD_CATALYSTS = """CREATE TABLE claim_catalysts (
    id TEXT PRIMARY KEY,
    thesis_id TEXT NOT NULL REFERENCES claim_theses(id) ON DELETE CASCADE,
    event TEXT NOT NULL,
    by_date TEXT NOT NULL,
    polarity TEXT NOT NULL CHECK(polarity IN ('support', 'detract')),
    reason TEXT NOT NULL DEFAULT '',
    outcome TEXT NOT NULL CHECK(outcome <> ''),
    settle_by TEXT NOT NULL,
    occurred TEXT NOT NULL DEFAULT 'open' CHECK(occurred IN ('open', 'occurred', 'did_not_occur')),
    event_id TEXT REFERENCES nodes(id),
    followed TEXT NOT NULL DEFAULT 'open' CHECK(followed IN ('open', 'followed', 'did_not_follow')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (settle_by >= by_date),
    CHECK ((occurred = 'occurred') = (event_id IS NOT NULL)),
    CHECK (followed = 'open' OR occurred = 'occurred'),
    UNIQUE (id, thesis_id)
)"""
_OLD_COLUMNS = ("id, thesis_id, event, by_date, polarity, reason, outcome, settle_by, occurred, event_id, followed, "
                "created_at, updated_at")


def test_older_claims_gain_the_columns_and_keep_every_value(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    waiting, graded = desk.add({}), desk.add({})
    desk.note("event.md", "It ships.\n", **{"Rubin ships": "2025-03-20", "Rubin ships again": "2025-03-21"})
    desk.claim("event.match", catalyst_id=graded, event_id=desk.node("Rubin ships"))
    desk.claim("prediction.grade", catalyst_id=graded, followed="followed", node_ids=[desk.node("Rubin ships again")])
    desk.claim("thesis.settle", thesis_id=desk.thesis, status="accept", reason="The case is made.")
    desk.numbers("one.md", CASES["money"].one)
    before = desk.claim_rows(_OLD_COLUMNS)
    assert len(before["claim_catalysts"]) == 2 and before["claim_evidence"]
    desk.write(f"CREATE TABLE kept AS SELECT {_OLD_COLUMNS} FROM claim_catalysts ORDER BY rowid",
               "DROP TABLE claim_catalysts", _OLD_CATALYSTS, "INSERT INTO claim_catalysts SELECT * FROM kept", "DROP TABLE kept",
               "CREATE INDEX idx_claim_catalysts_thesis ON claim_catalysts(thesis_id)")
    pages = [f"/thesis/{desk.thesis}", f"/theme/{desk.node(THEME)}", f"/entity/{desk.node('NVIDIA')}"]

    def columns() -> set[str]:
        return {str(row["name"]) for row in desk.query("PRAGMA table_info(claim_catalysts)")}

    old = columns()
    assert desk.claim_rows() == before
    assert "It sells" in desk.page() and all(map(desk.get, pages))
    assert columns() == old, "reading a page adds nothing"
    for _ in range(2):
        desk.reopen()
        assert columns() == old | set(PARTS)
        assert desk.claim_rows(_OLD_COLUMNS) == before
        assert desk.stored(waiting) == desk.stored(graded) == {}
    assert desk.row(waiting)[0] == desk.row(graded)[0] == ""
    desk.claim("thesis.reopen", thesis_id=desk.thesis, reason="More to come.")
    measured = desk.add(REVENUE)
    desk.check(measured, REVENUE, ("one.md", CASES["money"].one, CASES["money"].one_value))

    # A read-only database from before numbers were stored shows the test alone.
    desk.write("DROP TABLE observations")
    assert all(map(desk.get, pages))
    shown, _ = desk.row(measured)
    assert "Revenue" in shown and ACTUAL not in shown


# --- Guardrail: a saved test doesn't change


def test_a_saved_test_outlives_every_later_write(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    one, two = CASES["money"].one, CASES["money"].two
    catalyst, waiting = desk.add(REVENUE), desk.add(EPS)
    other = desk.add_thesis()
    gone = desk.add(MARGIN, other)
    desk.numbers("one.md", one)
    shown = [("one.md", one, CASES["money"].one_value)]
    desk.note("event.md", "It ships.\n", **{"Rubin ships": "2025-03-20", "Rubin ships again": "2025-03-21"})

    def unchanged() -> None:
        desk.reopen()
        desk.check(catalyst, REVENUE, *shown)
        if desk.query("SELECT 1 FROM claim_catalysts WHERE id = ?", waiting):
            desk.check(waiting, EPS)

    unchanged()
    desk.claim("event.match", catalyst_id=catalyst, event_id=desk.node("Rubin ships"))
    unchanged()
    desk.claim("prediction.grade", catalyst_id=catalyst, followed="did_not_follow")
    desk.claim("evidence.link", thesis_id=desk.thesis, catalyst_id=catalyst, node_id=desk.node("Rubin ships again"),
               polarity="supports")
    unchanged()
    desk.claim("prediction.grade", catalyst_id=catalyst, followed="followed")
    unchanged()
    desk.claim("thesis.reword", thesis_id=desk.thesis, statement="Rubin still leads.")
    desk.claim("thesis.settle", thesis_id=desk.thesis, status="reject", reason="It broke.")
    unchanged()
    desk.claim("thesis.reopen", thesis_id=desk.thesis, reason="It mended.")
    unchanged()
    desk.numbers("two.md", two)
    shown.append(("two.md", two, CASES["money"].two_value))
    unchanged()
    definitions = json.loads(SHIPPED.read_text(encoding="utf-8"))
    definitions["metrics"] = [m for m in definitions["metrics"] if m["name"] == "Gross margin"]
    desk.adopt(definitions)
    unchanged()
    nvidia = desk.node("NVIDIA")
    with OntologyDB(desk.settings.db_path, embedding_dim=DIM) as db:
        node = db.get_node(nvidia)
        assert node is not None
        db.upsert_node(Node(id="ent_kept", node_type="entity", name="NVIDIA Holdings", summary="c", facets=node.facets))
        db.merge_node_into(nvidia, "ent_kept")
    assert {row["company_id"] for row in desk.query("SELECT company_id FROM claim_theses")} == {"ent_kept"}
    unchanged()
    desk.claim("catalyst.remove", catalyst_id=waiting)
    desk.claim("thesis.remove", thesis_id=other)
    assert [row["id"] for row in desk.query("SELECT id FROM claim_catalysts")] == [catalyst]
    assert gone not in desk.page()
    unchanged()
