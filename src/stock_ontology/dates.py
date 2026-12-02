"""Which exact days a note's text states, so a date a model made up is not stored as fact."""

from __future__ import annotations

import re
from calendar import monthrange
from datetime import date
from itertools import product

# Month names and abbreviations by number: English, French, Spanish.
_MONTHS = (
    "january|jan|janvier|janv|enero|ene", "february|feb|février|févr|febrero", "march|mar|mars|marzo",
    "april|apr|avril|avr|abril|abr", "may|mai|mayo", "june|jun|juin|junio", "july|jul|juillet|juil|julio",
    "august|aug|août|agosto|ago", "september|sept|sep|septembre|septiembre", "october|oct|octobre|octubre",
    "november|nov|novembre|noviembre", "december|dec|décembre|déc|diciembre|dic",
)


def is_iso_day(value: str) -> bool:
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def is_whole_months(start: str, end: str) -> bool:
    """Whether these real days (YYYY-MM-DD) are the first and last of a run of whole months, as every stored period's are."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    return first.day == 1 and last.day == monthrange(last.year, last.month)[1] and first <= last


def states_day(text: str, iso_day: str) -> bool:
    """Whether `text` gives the month and day of `iso_day`, and its year somewhere. A month or quarter
    alone does not state a day."""
    if not is_iso_day(iso_day):
        return False
    day = date.fromisoformat(iso_day)
    y, m, d = day.year, day.month, day.day
    if not re.search(rf"(?<!\d)(?:{y}|\d{{1,2}}[/.]\d{{1,2}}[/.]{y % 100:02d})(?!\d)", text):
        return False
    month = rf"(?:{_MONTHS[m - 1]})\b\.?"
    number = rf"(?<!\d)0?{d}(?:st|nd|rd|th|er)?(?![\d%])"
    earlier = r"(?:(?<!\d)\d{1,2}(?:st|nd|rd|th)?\s*(?:[-–—,&]|and|to)\s*)?"  # "November 11–12"
    later = r"(?:\s*(?:[-–—&]|and|to)\s*\d{1,2}(?:st|nd|rd|th)?)?"  # "11–12 November"
    patterns = (
        rf"\b{month}\s+{earlier}{number}(?!\s*[.,]\d)",
        rf"{number}{later}\s+(?:of\s+|de\s+)?{month}",
        rf"(?<!\d){y}\s*[-/.年년]\s*0?{m}\s*[-/.月월]\s*0?{d}(?!\d)",
        rf"(?<!\d)0?{m}\s*[月월]\s*0?{d}\s*[日일]",
        rf"(?<!\d)0?{m}/0?{d}/(?:{y}|{y % 100:02d})(?!\d)",
        rf"(?<!\d)0?{d}[/.]0?{m}[/.](?:{y}|{y % 100:02d})(?!\d)",
    )
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns)


_AS_OF = r"(?<![^\W_])as[\s-]of(?![^\W_])"


def published_day(text: str, passage: str | None) -> str | None:
    """The one exact day `passage` gives, as an ISO date, or None unless `passage` is in `text` word for word,
    isn't and doesn't directly follow an "as of" date, and states exactly one day."""
    text, passage = " ".join(text.split()), " ".join((passage or "").split())
    if not passage or re.search(_AS_OF, passage, re.IGNORECASE):
        return None
    # A passage cut inside a number or a range states a day the note doesn't: "21 January" isn't 1 January.
    start = r"(?<!\d)(?<!\d[-–—/.])" if passage[0].isdigit() else ""
    end = r"(?!\d)" if passage[-1].isdigit() else ""
    if not any(
        re.search(_AS_OF + r"[\W_]*$", text[: found.start()], re.IGNORECASE) is None
        for found in re.finditer(start + re.escape(passage) + end, text)
    ):
        return None
    years = {int(y) for y in re.findall(r"(?<!\d)\d{4}(?!\d)", passage)}
    years |= {2000 + int(y) for y in re.findall(r"(?<!\d)\d{1,2}[/.]\d{1,2}[/.](\d{2})(?!\d)", passage)}
    # `states_day` is slow over every day of every year, so try only days whose month is named or is the number
    # beside the day's.
    numbers = [int(n) for n in re.findall(r"(?<!\d)\d{1,2}(?!\d)", passage)]
    beside = set(zip(numbers, numbers[1:], strict=False)) | set(zip(numbers[1:], numbers, strict=False))
    named = {m for m, names in enumerate(_MONTHS, 1) if any(name in passage.lower() for name in names.split("|"))}
    stated: set[str] = set()
    for year, month, day in product(sorted(years), range(1, 13), {n for n in numbers if 1 <= n <= 31}):
        iso_day = f"{year:04d}-{month:02d}-{day:02d}"
        if (month in named or (month, day) in beside) and states_day(passage, iso_day):
            stated.add(iso_day)
            if len(stated) > 1:
                return None
    return stated.pop() if stated else None
