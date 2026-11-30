"""Whether a note's text states an exact day, so a date a model made up is not stored as fact."""

from __future__ import annotations

import re
from datetime import date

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
