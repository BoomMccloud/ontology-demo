"""Which numbers a note's text states for a listed metric, so a number a model misread isn't stored as fact.

The model only points: the words must be in the note, and the number, its scale and its currency are read from
them. Anything this module can't read exactly is refused.
"""

from __future__ import annotations

import re
from calendar import monthrange
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from typing import Any

from stock_ontology.dates import is_iso_day, states_day
from stock_ontology.models import ExtractedObservation, Node, Observation
from stock_ontology.registry import CompanySpec, MetricSpec, OntologyRegistry

_SCALES = {
    "k": 10**3, "thousand": 10**3, "m": 10**6, "mn": 10**6, "mm": 10**6, "million": 10**6, "b": 10**9, "bn": 10**9,
    "billion": 10**9, "t": 10**12, "tn": 10**12, "trn": 10**12, "trillion": 10**12,
}
# The currencies an Observation's words, or a prediction's measurable test, may name.
CURRENCIES = tuple(
    "USD TWD EUR GBP JPY CNY KRW HKD SGD AUD NZD CAD CHF INR BRL MXN SEK NOK DKK ILS THB MYR IDR VND PHP ZAR".split()
)
# The currency each mark means. A plain `$` or "dollars" states none, and a mark not here is one nobody can read.
_PLAIN = "$"
_CURRENCIES = {code: code for code in CURRENCIES} | {
    "$": _PLAIN, "US$": "USD", "NT$": "TWD", "NTD": "TWD", "HK$": "HKD", "€": "EUR", "£": "GBP", "₩": "KRW", "RMB": "CNY",
}
_MARK = (
    r"(?:(?:(?<![A-Za-z])(?:U\.S\.\s?|[A-Z]{2}\s|[A-Z]{1,3}))?[$¢-¥₠-⃏]"
    rf"|(?<![A-Za-z])(?:{'|'.join(CURRENCIES)}|NTD|RMB)(?![A-Za-z])(?:\s?\$)?)"
)
_WORD = (
    r"\b(?i:dollars?|euros?|pounds?|sterling|francs?|rupees?|rupiah|pesos?|yen|yuan|renminbi|won|cents?|kron\w+|reais|rand"
    r"|ringgit|baht|dong|shekels?|liras?|rubles?|zloty|dirhams?|riyals?|rs|rp)\b"
)
_WORDED = rf"(?:\b[A-Za-z.]{{1,12}}[\s-]){{0,2}}(?<!per\s){_WORD}"
# One number as printed. A digit beside a letter ("Q3", "5x", "FY27") or cut from a longer number isn't one.
# `unread` is a scale after it that isn't attached to it.
_NUMBER = re.compile(
    r"(?<![A-Za-z0-9_*$¢-¥₠-⃏])"
    rf"(?P<sign>[-−–]|\+)?(?P<before>(?:{_MARK}|{_WORD}\s)\s?)?(?P<minus>[-−])?"
    r"(?<![0-9][.,])(?P<digits>(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?|\.[0-9]+)"
    r"(?:(?:[\s-]?(?P<word>(?i:thousand|million|billion|trillion))s?|\s?(?P<letter>(?i:bn|mn|mm|tn|trn|[kmbt])))(?![\w&]))?"
    r"(?P<percent>\s?(?:%|(?i:percent|per\scent|pct)(?![A-Za-z])))?"
    r"(?P<unread>[\s(‑-]{0,2}(?:US\s)?(?i:hundred|thousand|lakh|crore|(?:mil|mln|mrd|bil|bln|tril|trn)\w*|mn|bn|tn|[kmbt])\b)?"
    rf"(?:[\s(-]{{0,2}}(?:in\s)?(?P<after>{_MARK}|{_WORDED})(?!\s?[0-9]))?"
    r"(?![\w*])(?![.,][0-9])"
)
# The line that starts another list item, table row, quote or heading.
_BLOCK = re.compile(r"\s*(?:[*+-]\s|[0-9]+[.)]\s|[|#>]|$)")
_RANGE = re.compile(r"\s?[-–—]\s?|\s(?:to|and)\s")


@dataclass
class _Number:
    start: int
    end: int
    amount: Decimal | None  # None for one that can't be read
    scale: int | None
    percent: bool
    currency: str | None  # a code, `_PLAIN`, None when none is stated, or "?" for one nobody can read


def _plain(text: str) -> str:
    """`text` on one line, without markdown emphasis and escapes. What stands between digits is kept as one `*`, which
    no number touches: without it "$5*10 billion" would be $510 billion."""
    text = re.sub(r"(?<=[0-9])[*\\]+(?=[0-9])", "\0", text)
    return " ".join(re.sub(r"[*\\]", "", text).replace("\0", "*").split())


def _blocks(text: str) -> list[str]:
    """Each paragraph, list item and table row of `text`, plain. Joined by spaces they are `_plain(text)`."""
    blocks: list[list[str]] = [[]]
    for line in text.splitlines():
        if _BLOCK.match(line):
            blocks.append([])
        blocks[-1].append(line)
    return [plain for block in blocks if (plain := _plain("\n".join(block)))]


def _currency(mark: str) -> str:
    *_, qualifier, last = ["", *re.split(r"[\s-]+", mark.strip())]
    if re.fullmatch(_WORD, last):  # "US dollars"; any other currency in words is one nobody can read
        qualifier = qualifier.replace(".", "").upper()
        if not last.lower().startswith("dollar"):
            return "?"
        return "USD" if qualifier == "US" else _PLAIN if qualifier.lower() in ("", *_SCALES) else "?"
    key = re.sub(r"[\s.]", "", mark)
    return _CURRENCIES.get(key) or _CURRENCIES.get(key.removesuffix("$"), "?")  # "USD $5"


def _numbers(text: str) -> list[_Number]:
    """The numbers of one block."""
    found: list[_Number] = []
    for match in _NUMBER.finditer(text):
        start, before, signed = match.start(), text[max(match.start() - 2, 0) : match.start()], match["sign"]
        if signed and (before[-1:].isalnum() or before[-1:] in ("%", ")")):  # the dash of "45%–46%" isn't a minus
            start, signed = start + len(signed), None
        negative = (signed or "+") != "+" or match["minus"] is not None
        scale = match["word"] or match["letter"]
        marks = {_currency(mark) for mark in (match["before"], match["after"]) if mark}
        stated = marks - {_PLAIN} or marks
        number = _Number(
            start, match.end(), Decimal(match["digits"].replace(",", "")) * (-1 if negative else 1),
            _SCALES[scale.lower()] if scale else None, match["percent"] is not None,
            (stated.pop() if len(stated) == 1 else "?") if stated else None,
        )
        closed = text[match.end() : match.end() + 2].lstrip()[:1] == ")"
        # "($0.12)" may be a negative, and "($114.5B)" an aside.
        if match["unread"] or (before.endswith("(") and (before == "$(" or (closed and not number.scale))):
            number.amount = None
        if found:
            _join(found[-1], number, text, marked=match["before"] is not None, closed=closed)
        found.append(number)
    return found


def _join(first: _Number, second: _Number, text: str, *, marked: bool, closed: bool) -> None:
    """Let the two ends of a range share what is printed once, as in "US$52.3–54.3B": a currency from the first, a
    scale or percent sign from the second. Ends that share can't be taken one without the other."""
    gap = text[first.end : second.start]
    if not _RANGE.fullmatch(gap) or (gap == " and " and text[: first.start][-8:].lower() != "between "):
        return
    if (marked and first.currency is None) or (
        second.percent and not first.percent and (first.currency or first.scale or (first.amount or 0) > 100)
    ):
        return  # "Nov 5, 2026 – $143.8B" and "$143.8B – 16% more" aren't ranges
    if closed and text[: first.start].endswith("(") and not second.scale:
        first.amount = second.amount = None
    shared = False
    if second.currency is None or (second.currency == _PLAIN and first.currency == "USD"):
        second.currency, shared = first.currency, first.currency is not None
    if first.scale is None and not first.percent and (second.scale or second.percent):
        first.scale, first.percent, shared = second.scale, second.percent, True
    if shared:
        first.end, second.start = second.end, first.start


def _lines(text: str, start: int, end: int) -> str:
    """The whole lines of `text`, plain, that hold `start` to `end` of `_plain(text)`."""
    held, at = [], 0
    for line in filter(None, map(_plain, text.splitlines())):
        if start < at + len(line) and at < end:
            held.append(line)
        at += len(line) + 1
    return " ".join(held)


def _stated_numbers(text: str, words: str) -> tuple[list[_Number], str]:
    """The numbers `words` states where it stands in `text`, and the line it stands in; none if it isn't there or
    only inside a number. Markdown in either is ignored, because a model copies words without it."""
    note, words = text, _plain(words)
    if not words:
        return [], ""
    numbers: list[_Number] = []
    text = ""
    for block in _blocks(note):  # a number never runs into the next one
        text += " " if text else ""
        numbers += [replace(n, start=n.start + len(text), end=n.end + len(text)) for n in _numbers(block)]
        text += block
    for match in re.finditer(re.escape(words), text):
        start, end = match.span()
        if not any(n.start < cut < n.end for n in numbers for cut in (start, end)):
            stated = [n for n in numbers if start <= n.start and n.end <= end and n.amount is not None]
            return stated, _lines(note, start, end)
    return [], ""


def _stated_currency(number: _Number, words: str, company: CompanySpec) -> str | None:
    """The currency stated for `number`, else the company's reporting currency; None when it can't be told."""
    if number.currency not in (None, _PLAIN):
        return number.currency if number.currency != "?" else None
    # A plain `$` is the reporting currency only where that is USD, and words with another currency leave the
    # number untold.
    marks = {_currency(mark) for mark in re.findall(rf"{_MARK}|{_WORDED}", _plain(words))}
    reporting = company.reporting_currency
    return reporting if {"USD" if mark == _PLAIN else mark for mark in marks} <= {reporting} else None


def period_days(period: str | None, company: CompanySpec) -> tuple[str, str] | None:
    """The first and last day of a company's fiscal year or quarter (`FY2027`, `FY2027 Q1`), or of a month or a
    range of months (`2026-11`, `2026-10/2026-12`), in whole months."""
    if fiscal := re.fullmatch(r"FY([1-9][0-9]{3})(?: Q([1-4]))?", period or ""):
        year = int(fiscal[1])
        ends = {
            month for month in {entry.year_end_month for entry in company.fiscal_year}
            if company.fiscal_year_end_month(date(year, month, monthrange(year, month)[1])) == month
        }
        if len(ends) != 1:
            return None
        first = year * 12 + ends.pop() - 12 + 3 * (int(fiscal[2] or 1) - 1)
        last = first + (2 if fiscal[2] else 11)
    elif months := re.fullmatch(r"([1-9][0-9]{3})-(0[1-9]|1[0-2])(?:/([1-9][0-9]{3})-(0[1-9]|1[0-2]))?", period or ""):
        first = int(months[1]) * 12 + int(months[2]) - 1
        last = int(months[3]) * 12 + int(months[4]) - 1 if months[3] else first
    else:
        return None
    if last < first:
        return None
    end_year, end_month = last // 12, last % 12 + 1
    return (
        date(first // 12, first % 12 + 1, 1).isoformat(),
        date(end_year, end_month, monthrange(end_year, end_month)[1]).isoformat(),
    )


def is_whole_months(start: str, end: str) -> bool:
    """Whether these real days (YYYY-MM-DD) are the first and last of a run of whole months, as every stored period's are."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    return first.day == 1 and last.day == monthrange(last.year, last.month)[1] and first <= last


def measurable(registry: OntologyRegistry, company: Node | None) -> tuple[list[MetricSpec], tuple[str, ...]]:
    """The metrics a measurable test on this company may name, and the currencies one for money may be in."""
    spec = None
    if company is not None:
        ticker = company.facets.get("ticker")
        match = registry.resolve_company(company.name, ticker=str(ticker) if ticker else None, aliases=company.aliases)
        spec = match.spec if match is not None else None
    metrics = [m for m in registry.metrics if not m.companies or (spec is not None and spec.name in m.companies)]
    reporting = spec.reporting_currency if spec is not None else None
    return metrics, CURRENCIES if reporting is None or reporting in CURRENCIES else (reporting, *CURRENCIES)


def read_observation(
    item: ExtractedObservation, *, text: str, metrics: Iterable[MetricSpec], company: CompanySpec | None, **ids: Any,
) -> Observation | None:
    """The Observation `item` names in a note's `text`, or None when it breaks a rule. `ids` are the row's own.

    It keeps the whole line the model's words stand in, because code can't tell which metric a number is for and
    the line shows a reader when the model got it wrong."""
    metric = next((spec for spec in metrics if spec.name == item.metric), None)
    if metric is None or company is None or (metric.companies and company.name not in metric.companies):
        return None
    period = period_days(item.period, company)
    words = " ".join((item.words or "").split())
    if item.kind is None or period is None or not words or item.low is None or item.high is None:
        return None
    percent = metric.unit == "percent"
    stated, line = _stated_numbers(text, words)
    numbers = [n for n in stated if n.percent == percent]
    # Both ends must be stated, in one currency that the model's doesn't contradict. A percent has none.
    low, high = (
        {"%" if percent else _stated_currency(n, words, company) for n in numbers
         if n.amount * (n.scale or 1) == Decimal(str(end))}
        for end in (item.low, item.high)
    )
    currencies = (low & high) - {None}
    if item.currency and not percent:
        currencies &= {item.currency.strip().upper()}
    if len(currencies) != 1 or item.low > item.high:
        return None
    as_of = item.as_of if item.as_of and is_iso_day(item.as_of) and states_day(text, item.as_of) else None
    return Observation(
        **ids, metric=metric.name, kind=item.kind, period_start=period[0], period_end=period[1],
        low=item.low, high=item.high, currency=None if percent else currencies.pop(), words=line,
        as_of=date.fromisoformat(as_of).isoformat() if as_of else None,
    )
