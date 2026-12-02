"""Unit tests for reading one Observation's number, currency and period from a note's text."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from stock_ontology.models import ExtractedObservation, Observation
from stock_ontology.observations import period_days, read_observation
from stock_ontology.registry import CompanySpec, FiscalYearEntry, MetricSpec

APPLE = CompanySpec(name="Apple", reporting_currency="USD", fiscal_year=[FiscalYearEntry(year_end_month=9)])
TSMC = CompanySpec(name="TSMC", reporting_currency="TWD", fiscal_year=[FiscalYearEntry(year_end_month=12)])
METRICS = [
    MetricSpec(name="Revenue", definition="d", unit="money"),
    MetricSpec(name="EPS", definition="d", unit="money_per_share"),
    MetricSpec(name="Gross margin", definition="d", unit="percent"),
    MetricSpec(name="Greater China revenue", definition="d", unit="money", companies=["Apple"]),
]


def _read(text: str, words: str, low: Any, high: Any = None, *, metric: str = "Revenue",
          company: CompanySpec | None = APPLE, **fields: Any) -> Observation | None:
    item = ExtractedObservation.model_validate({
        "metric": metric, "company_ref": "e1", "kind": "actual", "period": "FY2027 Q1", "low": low,
        "high": low if high is None else high, "words": words, **fields,
    })
    return read_observation(item, text=text, metrics=METRICS, company=company, id="o", company_id="c", source_doc_id="d")


@pytest.mark.parametrize(("words", "low", "high"), [
    ("$143.8B", 143.8e9, None), ("$143.8b", 143.8e9, None), ("$143.8 bn", 143.8e9, None), (r"\$76.8B", 76.8e9, None),
    ("$**143.8**B", 143.8e9, None), ("$150.4 billion", 150.4e9, None), ("$150.4-billion", 150.4e9, None),
    ("$1.2 trillion", 1.2e12, None), ("$391,035 million", 391_035e6, None), ("$12M", 12e6, None), ("$900K", 9e5, None),
    ("USD 46.2B", 46.2e9, None), ("46.2B USD", 46.2e9, None), ("46.2 billion US dollars", 46.2e9, None),
    ("46.2 billion U.S. dollars", 46.2e9, None), ("46.2 billion dollars", 46.2e9, None), ("U.S.$5B", 5e9, None),
    ("-$0.12", -0.12, None), ("$-0.12", -0.12, None), ("−$0.12", -0.12, None), ("**-$0.12**", -0.12, None),
    ("$.12", 0.12, None), ("+$0.12", 0.12, None), (">\\$330B", 330e9, None), ("$5B+", 5e9, None),
    # The two ends of a range share what is printed once.
    ("$140B–$145B", 140e9, 145e9), ("**$140B**–**$145B**", 140e9, 145e9), ("$140–145 billion", 140e9, 145e9),
    ("$140-145B", 140e9, 145e9), ("$140 to $145 billion", 140e9, 145e9), ("between $140B and $145B", 140e9, 145e9),
    ("$2.68 - $2.72", 2.68, 2.72),
])
def test_a_printed_number_is_read_exactly(words: str, low: float, high: float | None) -> None:
    found = _read(f"Apple said {words} (+9%).", words, low, high)
    assert found is not None
    assert (found.low, found.high, found.currency, found.words) == (
        low, low if high is None else high, "USD", re.sub(r"[*\\]", "", f"Apple said {words} (+9%)."),
    )


@pytest.mark.parametrize(("text", "words", "low", "high", "fields"), [
    ("Diluted EPS: GAAP **$2.70** | Non-GAAP **$2.68**", "GAAP $2.70", 2.70, None, {"metric": "EPS"}),
    ("Diluted EPS: GAAP **$2.70** | Non-GAAP **$2.68**", "Non-GAAP $2.68", 2.68, None, {"metric": "EPS"}),
    ("- **Gross Margin:** **66.4%** (-1.3 points)", "Gross Margin: 66.4%", 66.4, None, {"metric": "Gross margin"}),
    (r"**Total Revenue:** \$96.0B–\$97.1B.", "$96.0B–$97.1B", 96e9, 97.1e9, {}),
    ("* **Net Sales:** **~$14.65B**", "* Net Sales: ~$14.65B", 14.65e9, None, {}),
    ("Revenue $143.8B", "Revenue **$143.8B**", 143.8e9, None, {}),
    ("**Net Revenue:** **US$46.72B** (NT$1,494.24B)", "Net Revenue: US$46.72B (NT$1,494.24B)", 46.72e9, None,
     {"company": TSMC, "currency": "USD"}),
])
def test_words_match_whatever_markdown_either_has(
    text: str, words: str, low: float, high: float | None, fields: dict[str, Any],
) -> None:
    """A model copies words without the note's emphasis and escapes (live test, 2026-11-30)."""
    found = _read(text, words, low, high, **fields)
    assert found is not None and (found.low, found.high, found.words) == (
        low, high or low, " ".join(re.sub(r"[*\\]", "", text).split()),
    )


@pytest.mark.parametrize(("text", "words", "low", "metric", "line"), [
    # Wrong answers that pass every check (live test, 2026-11-30): only the line says what the number is.
    ("| Metric | Q3 |\n|---|---|\n| **Adjusted Operating Margin** | **25.2%** | +290 bps |\n| **EPS** | **$2.21** |", "25.2%", 25.2,
     "Gross margin", "| Adjusted Operating Margin | 25.2% | +290 bps |"),
    ("* **Adjusted Operating Profit / Margin:** ~$1.1B / **25.8%** (+260 bps).", "25.8%", 25.8,
     "Gross margin", "Adjusted Operating Profit / Margin: ~$1.1B / 25.8% (+260 bps)."),
    ("- Revenue: $130B\n- **Operating Expenses:** ~\\$10.7B Non-GAAP | ~\\$11.0B GAAP.", "~$11.0B GAAP", 11e9,
     "Revenue", "- Operating Expenses: ~$10.7B Non-GAAP | ~$11.0B GAAP."),
    # Words across lines keep each line they touch, and no other.
    ("Before.\n\nThe consensus for\n  revenue was\n\n$5B in all.\nAfter.", "revenue was $5B", 5e9,
     "Revenue", "revenue was $5B in all."),
    ("Up **9%** to $5B.\r\n\r\nAfter $6B.\r\n", "$6B", 6e9, "Revenue", "After $6B."),
    # The line is where the number stands whole, not where the words cut a longer one.
    ("Cost $15 billion\nSales were 5 billion today", "5 billion", 5e9, "Revenue", "Sales were 5 billion today"),
    ("It took $5B.", "It took $5B.", 5e9, "Revenue", "It took $5B."),
])
def test_the_words_stored_are_the_whole_line_they_stand_in(
    text: str, words: str, low: float, metric: str, line: str,
) -> None:
    found = _read(text, words, low, metric=metric)
    assert found is not None and (found.low, found.words) == (low, line)


@pytest.mark.parametrize(("text", "words", "low"), [
    # Removing a `*` or `\\` between digits would make another number.
    ("sales of $5*10 billion", "$5*10 billion", 510e9),
    ("sales of $5*10 billion", "$510 billion", 510e9),
    ("sales of $5*10 billion", "$5", 5),
    ("sales of $5*10 billion", "10 billion", 10e9),
    (r"sales of $5\\*10 billion", "$5*10 billion", 510e9),
    ("sales of $5**10 billion", "$510 billion", 510e9),
    # The next list item, table row, heading or paragraph isn't part of a number.
    ("- sales $5\n* million users", "sales $5 million users", 5e6),
    ("- sales $5\n- million users", "sales $5 - million", 5e6),
    ("sales $5\r\n\r\nmillion users", "sales $5 million", 5e6),
    ("1. sales $5\n2) million users", "sales $5 2) million", 5e6),
    ("sales $5\n# Million-user club", "sales $5 # Million", 5e6),
    ("| sales | 5\n| billion | users", "sales | 5 | billion", 5e9),
])
def test_a_number_is_not_joined_to_what_is_beside_it(text: str, words: str, low: float) -> None:
    assert _read(text, words, low) is None


@pytest.mark.parametrize(("text", "words", "low", "high", "line"), [
    ("- sales $5\n* million users", "$5", 5, None, "- sales $5"),
    ("- sales $5B\n- US dollars rose", "$5B", 5e9, None, "- sales $5B"),
    ("sales of $5\nbillion this year", "$5 billion", 5e9, None, "sales of $5 billion this year"),
    ("guided to $140B\n  to $145B", "$140B to $145B", 140e9, 145e9, "guided to $140B to $145B"),
])
def test_a_number_ends_with_its_paragraph_and_not_with_its_line(
    text: str, words: str, low: float, high: float | None, line: str,
) -> None:
    found = _read(text, words, low, high)
    assert found is not None and (found.low, found.high, found.words) == (low, high or low, line)


def test_a_number_elsewhere_in_the_line_is_not_one_the_words_state() -> None:
    """The line is only kept to be read. The number still has to be in the model's own words."""
    text = "Diluted EPS: GAAP $2.70 | Non-GAAP $2.68"
    assert _read(text, "GAAP $2.70", 2.68, metric="EPS") is None


@pytest.mark.parametrize(("text", "words", "low"), [
    ("took $143.8 **billion** now", "$143.8", 143.8),
    ("took **$1**43.8B now", "$1", 1),
    ("took **$143.8B** now", "**", 143.8e9),
    ("took **$143.8B** now", "\\", 143.8e9),
    ("took **$143.8B** now", "took about $143.8B", 143.8e9),
])
def test_words_without_markdown_still_cant_cut_a_number_or_be_made_up(text: str, words: str, low: float) -> None:
    assert _read(text, words, low) is None


@pytest.mark.parametrize(("words", "low", "high"), [
    ("47.9%", 47.9, None), ("**47.9**%", 47.9, None), ("48 percent", 48, None), ("48 per cent", 48, None),
    ("45%–46%", 45, 46), ("45–46%", 45, 46), ("45 to 46 percent", 45, 46), ("~48%", 48, None), ("-3%", -3, None),
])
def test_a_percent_has_no_currency(words: str, low: float, high: float | None) -> None:
    found = _read(f"Margin: {words}.", words, low, high, metric="Gross margin", currency="USD")
    assert found is not None and (found.low, found.high, found.currency) == (low, high or low, None)


@pytest.mark.parametrize(("text", "words", "low", "high"), [
    # Not the note's words, or cut inside a number, its sign, currency, scale or range.
    ("took $143.8B", "took $143.8 B", 143.8e9, None), ("took $150.4 billion", "took $150.4", 150.4, None),
    ("took $143.8B", "took $143.8", 143.8, None), ("took $150.4 billion", "took $150", 150, None),
    ("took $150.4 billion", "50.4 billion", 50.4e9, None), ("took US$46.2B", "46.2B", 46.2e9, None),
    ("took 46.2 billion US dollars", "took 46.2 billion", 46.2e9, None), ("loss of -$0.12", "$0.12", 0.12, None),
    ("guided $140–145 billion", "guided $140", 140, None), ("guided $140–145 billion", "guided $140", 140e9, None),
    ("guided US$52.3B–$54.3B", "$54.3B", 54.3e9, None), ("took 1,494.24 billion", "494.24 billion", 494.24e9, None),
    # Not the number the words state.
    ("took $143.8B", "took $143.8B", 143.8, None), ("took $143.8B", "took $143.8B", 143.8e6, None),
    ("took $143.8B", "took $143.8B", -143.8e9, None), ("guided $140–145 billion", "guided $140–145 billion", 140, 145e9),
    ("took $143.8B", "took $143.8B", 143.8e9, 150e9), ("took $145B, not $140B", "took $145B, not $140B", 145e9, 140e9),
    ("a loss of ($0.12)", "a loss of ($0.12)", -0.12, None), ("grew 16%", "grew 16%", 16, None),
    ("Q3 was fine", "Q3 was fine", 3, None), ("a 5x gain", "a 5x gain", 5, None), ("took 1.494,24", "took 1.494,24", 1.494, None),
    ("took 1494亿", "took 1494亿", 1494, None), ("took $143.8B", "took $143.8B", float("nan"), None),
    ("took $143.8B", "took $143.8B", float("inf"), None),
    # A currency nobody can read.
    ("took ¥5B", "took ¥5B", 5e9, None), ("took A$5B", "took A$5B", 5e9, None),
])
def test_a_number_the_words_do_not_state_is_refused(text: str, words: str, low: float, high: float | None) -> None:
    assert _read(text, words, low, high) is None


@pytest.mark.parametrize(("text", "words"), [
    ("margin was 47.9", "margin was 47.9"), ("margin was $47.9", "margin was $47.9"), ("rose 47.9 bps", "rose 47.9 bps"),
    ("moved 47.9 percentage points", "moved 47.9 percentage points"), ("margin 47.9%–49%", "margin 47.9"),
])
def test_a_percent_metric_needs_a_percent(text: str, words: str) -> None:
    assert _read(text, words, 47.9, metric="Gross margin") is None


@pytest.mark.parametrize(("words", "named", "currency"), [
    ("took 46.2 billion", None, "TWD"), ("took 46.2 billion", "TWD", "TWD"), ("took 46.2 billion", "USD", None),
    ("took $46.2 billion", None, None), ("took $46.2 billion", "USD", None), ("took $46.2 billion", "TWD", None),
    ("took 46.2 billion dollars", None, None), ("took US$46.2 billion", None, "USD"), ("took US$46.2 billion", "usd", "USD"),
    ("took US$46.2 billion", "TWD", None), ("took NT$46.2 billion", "TWD", "TWD"), ("took NT$ 46.2 billion", None, "TWD"),
    ("took CAD 46.2 billion", None, "CAD"), ("took €46.2 billion", None, "EUR"),
    ("took 46.2 billion New Taiwan dollars", None, None), ("took 46.2 billion Canadian dollars", None, None),
    # An unmarked number beside another currency's is untold.
    ("took 46.2 billion (US$1.4B)", None, None), ("in US dollars, 46.2 billion", None, None),
    ("took US$**46.2 billion**", None, "USD"),
    # The same number in two currencies is told by the one the model names.
    ("took US$46.2 billion (NT$46.2 billion)", None, None), ("took US$46.2 billion (NT$46.2 billion)", "USD", "USD"),
])
def test_the_currency_is_the_one_stated_or_else_the_companys(words: str, named: str | None, currency: str | None) -> None:
    found = _read(f"TSMC {words}.", words, 46.2e9, company=TSMC, currency=named)
    assert (found.currency if found else None) == currency


def test_a_company_without_a_reporting_currency_keeps_only_a_stated_one() -> None:
    bare = APPLE.model_copy(update={"reporting_currency": None})
    assert _read("took $5B", "took $5B", 5e9, company=bare) is None
    assert _read("took 5 billion", "took 5 billion", 5e9, company=bare) is None
    found = _read("took US$5B", "took US$5B", 5e9, company=bare)
    assert found is not None and found.currency == "USD"


def test_words_are_stored_with_their_whitespace_collapsed() -> None:
    found = _read("EPS was\n  $1.99\tagain", "EPS was $1.99", 1.99, metric="EPS")
    assert found is not None and found.words == "EPS was $1.99 again"


@pytest.mark.parametrize(("as_of", "stored"), [
    ("2027-01-15", "2027-01-15"), ("20270115", "2027-01-15"), ("2027-01-16", None), ("January", None), (None, None),
])
def test_a_day_the_note_does_not_state_is_left_empty(as_of: str | None, stored: str | None) -> None:
    found = _read("As of January 15, 2027: $5B", "$5B", 5e9, as_of=as_of)
    assert found is not None and found.as_of == stored


@pytest.mark.parametrize(("fields", "company"), [
    ({"metric": "Units"}, APPLE), ({"metric": "revenue"}, APPLE), ({"metric": None}, APPLE), ({}, None),
    ({"metric": "Greater China revenue"}, TSMC), ({"kind": "estimate"}, APPLE), ({"kind": ["actual"]}, APPLE),
    ({"period": None}, APPLE), ({"words": None}, APPLE), ({"words": 5}, APPLE), ({"low": None}, APPLE),
    ({"high": "lots"}, APPLE),
])
def test_an_item_that_breaks_a_rule_is_refused_and_still_validates(fields: dict[str, Any], company: CompanySpec | None) -> None:
    assert _read("took US$5B", "took US$5B", 5e9) is not None
    item = {"metric": "Revenue", "low": 5e9, "words": "took US$5B", **fields}
    assert _read("took US$5B", company=company, **item) is None


@pytest.mark.parametrize(("period", "days"), [
    ("FY2027", ("2026-10-01", "2027-09-30")), ("FY2027 Q1", ("2026-10-01", "2026-12-31")),
    ("FY2027 Q2", ("2027-01-01", "2027-03-31")), ("FY2027 Q4", ("2027-07-01", "2027-09-30")),
    ("2028-02", ("2028-02-01", "2028-02-29")), ("2026-10/2026-12", ("2026-10-01", "2026-12-31")),
    ("2026-11/2027-01", ("2026-11-01", "2027-01-31")), ("9999-12", ("9999-12-01", "9999-12-31")),
    ("2026-12/2026-10", None), ("FY27", None), ("FY2027 Q0", None), ("FY2027 Q5", None), ("FY2027Q1", None),
    ("Q1 FY2027", None), ("2026-00", None), ("0000-01", None), ("2026", None), ("", None), (None, None),
])
def test_a_period_is_whole_months(period: str | None, days: tuple[str, str] | None) -> None:
    assert period_days(period, APPLE) == days


def test_a_fiscal_year_takes_the_year_end_in_effect_when_it_ended() -> None:
    switched = CompanySpec(name="Switcher", fiscal_year=[
        FiscalYearEntry(year_end_month=6), FiscalYearEntry(year_end_month=12, effective_from=date(2024, 1, 1)),
    ])
    assert period_days("FY2023", switched) == ("2022-07-01", "2023-06-30")
    assert period_days("FY2024 Q1", switched) == ("2024-01-01", "2024-03-31")
    assert period_days("FY2024", CompanySpec(name="None")) is None
    twice = CompanySpec(name="Twice", fiscal_year=[
        FiscalYearEntry(year_end_month=6), FiscalYearEntry(year_end_month=12, effective_from=date(2024, 7, 1)),
    ])
    assert period_days("FY2024", twice) is None, "two fiscal years ended that year"


@pytest.mark.parametrize(("words", "low", "high", "metric"), [
    ("$140 - $145 billion", 140e9, 145e9, "Revenue"), ("$140 – $145 billion", 140e9, 145e9, "Revenue"),
    ("**$140** – **$145** billion", 140e9, 145e9, "Revenue"), ("$140 to $145 **billion**", 140e9, 145e9, "Revenue"),
    ("between $140 and $145 billion", 140e9, 145e9, "Revenue"), ("between $140 billion and 145 billion", 140e9, 145e9, "Revenue"),
    ("45 - 46%", 45, 46, "Gross margin"), ("45 – 46%", 45, 46, "Gross margin"),
    ("between 45 and 46 percent", 45, 46, "Gross margin"), ("between 45% and 46%", 45, 46, "Gross margin"),
])
def test_a_spaced_range_is_kept_whole_or_not_at_all(words: str, low: float, high: float, metric: str) -> None:
    text = f"Apple guided {words} for it."
    found = _read(text, words, low, high, metric=metric)
    assert found is not None and (found.low, found.high) == (low, high)
    if words.count("billion") < 2 and words.count("%") < 2:
        plain = low / 1e9 if metric == "Revenue" else low
        assert _read(text, words, plain, high, metric=metric) is None or metric == "Gross margin"
        first, second = (re.split(r" (?:[-–]|to|and) ", words.removeprefix("between ")))
        for end in (first, second, f"guided {words.split(first)[0]}{first}"):
            for value in {plain, low, high}:
                assert _read(text, end, value, metric=metric) is None, (end, value)


@pytest.mark.parametrize(("text", "words", "value", "metric"), [
    ("Nov 5, 2026 – $143.8B revenue", "$143.8B", 143.8e9, "Revenue"), ("Q3 2026 – 47.9% margin", "47.9%", 47.9, "Gross margin"),
    ("took $143.8B - 16% more", "$143.8B", 143.8e9, "Revenue"), ("$143.8B and 5 billion more", "$143.8B", 143.8e9, "Revenue"),
    ("record revenue ($143.8B)", "record revenue ($143.8B)", 143.8e9, "Revenue"), ("EPS $1.99 consensus", "EPS $1.99", 1.99, "EPS"),
    ("took $143.8 **billion**", "took $143.8 **billion**", 143.8e9, "Revenue"),
])
def test_a_number_beside_another_is_not_a_range(text: str, words: str, value: float, metric: str) -> None:
    found = _read(text, words, value, metric=metric)
    assert found is not None and found.low == value


@pytest.mark.parametrize("company", [APPLE, TSMC], ids=["USD", "TWD"])
@pytest.mark.parametrize("named", [None, "USD", "TWD", "EUR"])
@pytest.mark.parametrize("words", [
    "5 billion Euro", "5 billion euro", "5 billion euros", "5 billion pounds", "5 billion won", "5 billion Korean won",
    "5 billion francs", "5 billion rupees", "Rs 5 billion", "Rp5B", "5 billion pesos", "5 billion cents", "5 billion kronor",
    "5 billion taiwan dollars", "5 billion Canadian dollars", "5 billion-euro", "euros of 5 billion", "Canadian dollars: $5B",
    "5 billion (pounds)", "5 billion in US$", "5 billion (USD)", "¥5B", "CN¥5B", "₹5B", "5B¢", "A$5B", "CA $5B", "NT $5B", "HK $5B", "5 billion U.S. dollar",
    "US dollar revenue 5 billion", "5 billion new Taiwan dollars",
])
def test_a_stated_currency_is_never_read_as_another(words: str, named: str | None, company: CompanySpec) -> None:
    text = f"It took {words} then."
    own = "TWD" if "NT" in words else "HKD" if "HK" in words else "USD" if "US" in words or "U.S." in words else None
    for quoted in {words, "5 billion", "$5B", "5B", "$5"}:
        for value in (5e9, 5):
            found = _read(text, quoted, value, company=company, currency=named)
            # Words that leave out a currency they don't touch can't be told; every other reading is the stated one.
            apart = quoted == "5 billion" and words.startswith(("euros of", "US dollar revenue"))
            apart = apart or (quoted == "$5B" and words.startswith("Canadian"))
            assert found is None or found.currency == own or apart, (quoted, found)


@pytest.mark.parametrize(("text", "words"), [
    ("EPS ($0.12)", "EPS ($0.12)"), ("EPS ($0.12)", "$0.12"), ("EPS $(0.12)", "EPS $(0.12)"), ("EPS $(0.12)", "0.12"),
    ("EPS (**$0.12**)", "$0.12"), ("EPS (0.12)", "EPS (0.12)"), ("EPS ($0.12) to ($0.12)", "EPS ($0.12)"),
    ("EPS ($0.12–$0.12)", "EPS ($0.12–$0.12)"), ("EPS ($0.12 - $0.12)", "EPS ($0.12 - $0.12)"),
])
def test_a_number_in_parentheses_is_not_stored_as_a_positive(text: str, words: str) -> None:
    assert _read(text, words, 0.12, metric="EPS") is None


@pytest.mark.parametrize("scale", [
    " **billion**", " mln", " mln.", " Bln", " bil", "-B", " (billion)", " hundred million", " US billion", "‑billion",
    " milliards", " lakh crore", " thousand million", "** billion", " *billion*",
])
def test_words_that_stop_before_a_scale_are_refused(scale: str) -> None:
    text = f"It took **$143.8{scale} then."
    for words in ("$143.8", "took **$143.8"):
        assert _read(text, words, 143.8) is None


_ROW = {"id": "o", "company_id": "c", "source_doc_id": "d", "metric": "Revenue", "kind": "actual", "low": 1.0,
        "high": 1.0, "currency": "USD", "words": "$1", "as_of": None}


def test_an_observation_period_is_the_shared_period_in_whole_months() -> None:
    from stock_ontology.types import Period

    stored = Observation.model_validate({**_ROW, "period_start": "2026-10-01", "period_end": "2026-12-31"})
    assert isinstance(stored.period, Period)
    assert stored.row() == {**_ROW, "period_start": "2026-10-01", "period_end": "2026-12-31"}
    for start, end in (("2026-10-02", "2026-12-31"), ("2026-10-01", "2026-12-30"), ("2027-01-01", "2026-12-31"),
                       ("2026-10", "2026-12"), ("2026-10-01", None)):
        with pytest.raises(ValidationError):
            Observation.model_validate({**_ROW, "period_start": start, "period_end": end})
