"""The shared types module: one Pydantic model per shared concept (docs/proposals/registry-typed-definitions.md).

A period's ends are dates at the level the note states them: `2024`, `2024-03` or `2024-03-15`. Either end
may be at any level, and the start's first day is not after the end's last day.
"""

from __future__ import annotations

import importlib
import importlib.util
from typing import Any

import pytest
from pydantic import ValidationError


def _period() -> Any:
    assert importlib.util.find_spec("stock_ontology.types") is not None, "no shared types module stock_ontology.types"
    module = importlib.import_module("stock_ontology.types")
    assert hasattr(module, "Period"), "stock_ontology.types defines no Period"
    return module.Period


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("2019", "2024-03"),  # mixed levels, the requester's example
        ("2024", "2024"),
        ("2024-03", "2024-03"),
        ("2024-03-15", "2024-03-15"),
        ("2024-03-15", "2024-03"),  # the end month's last day is not before the 15th
        ("2024-03", "2024"),  # a month inside its own year
        ("2026-07-01", "2026-09-30"),  # a whole quarter as first and last days
    ],
)
def test_period_accepts_dates_at_the_notes_level(start: str, end: str) -> None:
    period = _period().model_validate({"start": start, "end": end})
    assert period.model_dump(mode="json") == {"start": start, "end": end}


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("2024-03", "2019"),  # end before start
        ("2024-04", "2024-03-31"),
        ("2024-03-16", "2024-03-15"),
        ("2025", "2024-12"),
        ("2024-13", "2024-12"),  # no month 13
        ("2024-01", "2024-13"),
        ("2024-02-30", "2024-03"),  # no 30 February
        ("Q3 2026", "2026-09-30"),  # a label is not a date
        ("2024-3", "2024-04"),  # month written without its zero
        ("2024-03-15T00:00:00", "2024-03-31"),  # a timestamp is not a date at the note's level
    ],
)
def test_period_rejects_a_reversed_or_invalid_period(start: str, end: str) -> None:
    with pytest.raises(ValidationError):
        _period().model_validate({"start": start, "end": end})
