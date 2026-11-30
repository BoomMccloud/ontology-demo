"""A date a note does not state is not stored (proposal claim-contract, event dates first)."""

from __future__ import annotations

import pytest

from stock_ontology.dates import states_day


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
