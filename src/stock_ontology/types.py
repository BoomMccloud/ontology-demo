"""Shared types: one Pydantic model per concept that more than one place stores, checks, extracts or shows.

Every other module imports a concept from here rather than restating it. `tests/test_vocab.py` fails when a
registry facet kind has no type here, or when a model elsewhere declares a period as its own two fields.
"""

from __future__ import annotations

import re
from calendar import monthrange
from datetime import date

from pydantic import BaseModel, ConfigDict, RootModel, field_validator, model_validator

_PARTIAL_DATE = re.compile(r"([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2}))?)?")


class PartialDate(RootModel[str]):
    """A date at the level a note states it: a year `2024`, a month `2024-03` or a day `2024-03-15`."""

    @field_validator("root")
    @classmethod
    def _real_date(cls, value: str) -> str:
        match = _PARTIAL_DATE.fullmatch(value)
        if match is None:
            raise ValueError(f"expected YYYY, YYYY-MM or YYYY-MM-DD, got {value!r}")
        year, month, day = (int(part) if part else None for part in match.groups())
        assert year is not None
        try:
            date(year, month or 1, day or 1)
        except ValueError as exc:
            raise ValueError(f"{value!r} is not a real date") from exc
        return value

    def first_day(self) -> date:
        """The first day this date covers."""
        year, month, day = (int(part) if part else None for part in _parts(self.root))
        return date(year or 1, month or 1, day or 1)

    def last_day(self) -> date:
        """The last day this date covers."""
        year, month, day = (int(part) if part else None for part in _parts(self.root))
        year = year or 1
        month = month or 12
        return date(year, month, day or monthrange(year, month)[1])


def _parts(value: str) -> tuple[str | None, str | None, str | None]:
    match = _PARTIAL_DATE.fullmatch(value)
    assert match is not None
    year, month, day = match.groups()
    return year, month, day


class Period(BaseModel):
    """A span between two dates at the note's level. Either end may be at any level; the start's first day is
    not after the end's last day. A use that needs more, such as whole months, checks that on a `Period`."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    start: PartialDate
    end: PartialDate

    @model_validator(mode="after")
    def _in_order(self) -> Period:
        if self.start.first_day() > self.end.last_day():
            raise ValueError(f"period ends ({self.end.root}) before it starts ({self.start.root})")
        return self
