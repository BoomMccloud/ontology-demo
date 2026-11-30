"""A date a note does not state is not stored (proposal claim-contract, event dates first)."""

from __future__ import annotations

import pytest

from stock_ontology.dates import published_day, states_day


@pytest.mark.parametrize(("text", "day"), [
    ("Announced November 17, 2026.", "2026-11-17"), ("Reported **Nov. 17**, 2026", "2026-11-17"),
    ("(November 11–12, 2026)", "2026-11-12"), ("(November 11–12, 2026)", "2026-11-11"),
    ("11-12 November 2026", "2026-11-11"), ("on the 2nd of June 2026", "2026-06-02"),
    ("Sept 9, 2026", "2026-09-09"), ("As of 2026. On Nov 2 it said", "2026-11-02"),
    ("2026-11-20 close", "2026-11-20"), ("2026/11/20", "2026-11-20"), ("11/20/2026", "2026-11-20"),
    ("20/11/26", "2026-11-20"), ("20.11.2026", "2026-11-20"), ("2026年11月20日", "2026-11-20"),
    ("2026년 11월 20일", "2026-11-20"), ("le 1er novembre 2026", "2026-11-01"), ("20 de noviembre de 2026", "2026-11-20"),
])
def test_a_stated_day_is_found(text: str, day: str) -> None:
    assert states_day(text, day)


@pytest.mark.parametrize(("text", "day"), [
    ("Mid-November 2026", "2026-11-15"), ("WWDC June 2026", "2026-06-02"), ("late summer 2026", "2026-08-01"),
    ("Q3 2026", "2026-09-30"), ("November 20, 2026", "2026-11-02"), ("November 2026", "2026-11-20"),
    ("November 20", "2026-11-20"), ("November 20, 2025", "2026-11-20"), ("rose in Nov 12% in 2026", "2026-11-12"),
    ("Nov 2.5x growth, 2026", "2026-11-02"), ("December 1, 2026", "2026-11-01"), ("2026", "not a date"),
])
def test_a_day_the_text_does_not_state_is_not(text: str, day: str) -> None:
    assert not states_day(text, day)


@pytest.mark.parametrize(("text", "passage", "day"), [
    ("Published: January 30, 2027\nBody", "Published: January 30, 2027", "2027-01-30"),
    ("Published:\n  January\t30, 2027", " Published: January 30,\n2027 ", "2027-01-30"),
    ("Published January 30, 2027, updated February 2, 2027", "updated February 2, 2027", "2027-02-02"),
    ("发布日期2026年11月20日发布", "2026年11月20日", "2026-11-20"), ("Dated 20/11/26", "Dated 20/11/26", "2026-11-20"),
    ("Dated 13/1/2027", "Dated 13/1/2027", "2027-01-13"), ("January 30, 2027 (Jan 30, 2027)", "January 30, 2027 (Jan 30, 2027)", "2027-01-30"),
    ("Prices as of January 30, 2027. LONDON, January 30, 2027", "January 30, 2027", "2027-01-30"),
    ("Closed as of Friday. Released January 30, 2027", "Released January 30, 2027", "2027-01-30"),
    ("Released February 29, 2028", "Released February 29, 2028", "2028-02-29"),
])
def test_a_passage_of_the_note_gives_its_one_exact_day(text: str, passage: str, day: str) -> None:
    assert published_day(text, passage) == day


@pytest.mark.parametrize(("text", "passage"), [
    ("Published: January 30, 2027", "Published: 30 January 2027"), ("Published: January 30, 2027", "published: january 30, 2027"),
    ("Published: January 30, 2027", None), ("Published: January 30, 2027", ""), ("Published: January 30, 2027", " \n"),
    ("As of January 30, 2027", "As of January 30, 2027"), ("Dated as  of January 30, 2027", "Dated as of January 30, 2027"),
    ("As of January 30, 2027", "January 30, 2027"), ("**As of:** January 30, 2027", "January 30, 2027"),
    ("Prices AS\nOF January 30, 2027", "January 30, 2027"), ("as-of January 30, 2027", "January 30, 2027"),
    ("Published November 20. Guidance for 2026.", "Published November 20"), ("Published January 2027", "Published January 2027"),
    ("Published Q1 2027", "Published Q1 2027"), ("Released in 2027", "Released in 2027"),
    ("Published February 30, 2027", "Published February 30, 2027"), ("Dated 11/12/2026", "Dated 11/12/2026"),
    ("January 30, 2027, updated February 2, 2027", "January 30, 2027, updated February 2, 2027"),
    ("January 30, 2027, updated 13/2/28", "January 30, 2027, updated 13/2/28"),
    ("November 11–12, 2026", "November 11–12, 2026"), ("January 30, 2027 or 2028", "January 30, 2027 or 2028"),
    # A passage that starts or ends inside a number or a range states a day the note doesn't.
    ("Published 21 January 2027", "1 January 2027"), ("11–12 November 2026", "12 November 2026"),
    ("Dated 12/13/2026", "2/13/2026"), ("Dated 2026-11-20", "Dated 2026-11-2"), ("Dated 13/2/2027", "Dated 13/2/20"),
    ("Dated 2026-0000", "Dated 2026-0000"), ("Dated January 1, 0000", "Dated January 1, 0000"),
])
def test_a_passage_that_does_not_give_one_exact_stated_day_gives_none(text: str, passage: str | None) -> None:
    assert published_day(text, passage) is None
