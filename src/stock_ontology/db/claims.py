"""Claim graph rows: per-company theses, their catalysts, and the records linked as evidence.

The claim graph records the team's beliefs and sits outside the ontology. Claim rows point at
ontology nodes by ID (a thesis at its theme and its one company, a catalyst at the event matched to
it, evidence at its record); no ontology row points at a claim. `ClaimStore` runs on an `OntologyDB`
connection, and only the worker's claim and suggestion jobs write through it. `match_events` and
`target_records` say which records an answer may name; the job that writes the answer checks them,
and the thesis page offers them. Reads work on read-only connections and on databases created before
these tables existed.
"""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from typing import Any

# An event's `event_date` or a view's `as_of`, and whether it is a real day.
_DAY = "json_extract(n.facets_json, CASE n.node_type WHEN 'event' THEN '$.event_date' ELSE '$.as_of' END)"
_RECORD = (
    f"SELECT DISTINCT n.id, n.node_type, n.name, n.summary, {_DAY} AS date FROM nodes n "
    "JOIN edges e ON e.from_id = n.id AND e.relation = 'ABOUT' WHERE e.to_id = ? "
    f"AND date({_DAY}) = {_DAY}"
)
_OCCURRED = "n.node_type = 'event' AND json_extract(n.facets_json, '$.status') = 'occurred'"
_TRIGGER = f"{_OCCURRED} AND json_extract(n.facets_json, '$.event_type') IN ('news', 'earnings', 'meeting')"
_EXTERNAL_VIEW = (
    "n.node_type = 'view' AND json_extract(n.facets_json, '$.view_type') IN ('analyst_report', 'channel_check', 'rumor')"
)


def _missing_table(exc: sqlite3.OperationalError) -> bool:
    return "no such table" in str(exc)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


class ClaimStore:
    """Reads and writes the `claim_*` tables on one connection."""

    def __init__(
        self, conn: sqlite3.Connection, transaction: Callable[..., AbstractContextManager[None]]
    ) -> None:
        self._conn = conn
        self._transaction = transaction

    def _select(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        try:
            return [dict(r) for r in self._conn.execute(sql, tuple(params)).fetchall()]
        except sqlite3.OperationalError as exc:
            if _missing_table(exc):
                return []
            raise

    # --- reads

    def _whole(self, theses: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Attach each thesis's `catalysts`, oldest first, and, to each thesis and catalyst, its own
        `evidence` in the order linked."""
        if not theses:
            return theses
        ids = [t["id"] for t in theses]
        marks = ", ".join("?" for _ in ids)
        evidence: dict[tuple[str, str | None], list[dict[str, Any]]] = {}
        for row in self._select(f"SELECT * FROM claim_evidence WHERE thesis_id IN ({marks}) ORDER BY rowid", ids):  # noqa: S608
            evidence.setdefault((row["thesis_id"], row["catalyst_id"]), []).append(row)
        catalysts: dict[str, list[dict[str, Any]]] = {}
        for row in self._select(
            f"SELECT * FROM claim_catalysts WHERE thesis_id IN ({marks}) ORDER BY created_at, rowid", ids  # noqa: S608
        ):
            row["evidence"] = evidence.get((row["thesis_id"], row["id"]), [])
            catalysts.setdefault(row["thesis_id"], []).append(row)
        for thesis in theses:
            thesis["catalysts"] = catalysts.get(thesis["id"], [])
            thesis["evidence"] = evidence.get((thesis["id"], None), [])
        return theses

    def get_thesis(self, thesis_id: str) -> dict[str, Any] | None:
        found = self._whole(self._select("SELECT * FROM claim_theses WHERE id = ?", (thesis_id,)))
        return found[0] if found else None

    def list_theses(self, theme_id: str) -> list[dict[str, Any]]:
        return self._whole(self._select(
            "SELECT * FROM claim_theses WHERE theme_id = ? ORDER BY created_at, id", (theme_id,)
        ))

    def company_theses(self, company_id: str) -> list[dict[str, Any]]:
        return self._whole(self._select(
            "SELECT * FROM claim_theses WHERE company_id = ? ORDER BY created_at, id", (company_id,)
        ))

    def open_theses(self, company_ids: Iterable[str]) -> list[dict[str, Any]]:
        """Every Undecided thesis naming one of these companies, oldest first."""
        ids = sorted(set(company_ids))
        marks = ", ".join("?" for _ in ids)
        return self._whole(self._select(
            f"SELECT * FROM claim_theses WHERE status = 'open' AND company_id IN ({marks}) ORDER BY created_at, id",  # noqa: S608
            ids,
        ))

    def get_catalyst(self, catalyst_id: str) -> dict[str, Any] | None:
        rows = self._select("SELECT * FROM claim_catalysts WHERE id = ?", (catalyst_id,))
        return rows[0] if rows else None

    def get_evidence(self, thesis_id: str, catalyst_id: str | None, node_id: str) -> dict[str, Any] | None:
        rows = self._select(
            "SELECT * FROM claim_evidence WHERE thesis_id = ? AND catalyst_id IS ? AND node_id = ?",
            (thesis_id, catalyst_id, node_id),
        )
        return rows[0] if rows else None

    def trigger_events(self, company_id: str, first: str, last: str) -> list[dict[str, Any]]:
        """The events that can be matched to a catalyst on this company dated from `first` to `last`
        (YYYY-MM-DD): news, earnings or a meeting that occurred. Newest first, each with its `date`."""
        return self._select(
            f"{_RECORD} AND {_TRIGGER} AND {_DAY} BETWEEN ? AND ? ORDER BY date DESC, n.id", (company_id, first, last)
        )

    def evidence_records(self, company_id: str, since: str | None = None) -> list[dict[str, Any]]:
        """The records that can be evidence about this company: a dated event that occurred, or a dated
        external view; `since` keeps those dated on or after it. Newest first, each with its `date`."""
        return self._select(
            f"{_RECORD} AND (({_OCCURRED}) OR ({_EXTERNAL_VIEW})) AND {_DAY} >= ? ORDER BY date DESC, n.id",
            (company_id, since or ""),
        )

    def match_events(self, thesis: dict[str, Any], catalyst: dict[str, Any]) -> list[dict[str, Any]]:
        """The events that can be matched to this catalyst: dated from the day it was added to its by date."""
        return self.trigger_events(thesis["company_id"], catalyst["created_at"][:10], catalyst["by_date"])

    def target_records(self, thesis: dict[str, Any], catalyst: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """The records that can be evidence on this thesis, or on this catalyst of it: none until its event
        occurred, then those dated on or after that event."""
        if catalyst is None:
            return self.evidence_records(thesis["company_id"])
        event = self._select(f"SELECT {_DAY} AS date FROM nodes n WHERE n.id = ?", (catalyst["event_id"],))  # noqa: S608
        if not event or not event[0]["date"]:
            return []
        return self.evidence_records(thesis["company_id"], since=event[0]["date"])

    def note_record_ids(self, doc_id: str) -> list[str]:
        """The event and view nodes one note's processing wrote."""
        return [r["id"] for r in self._select(
            "SELECT id FROM nodes WHERE node_type IN ('event', 'view') AND source_doc_id = ? ORDER BY id", (doc_id,)
        )]

    def about_pairs(self, node_ids: Iterable[str]) -> set[tuple[str, str]]:
        """(node ID, company ID) for each `ABOUT` edge from these nodes to a company entity."""
        ids = sorted(set(node_ids))
        marks = ", ".join("?" for _ in ids)
        return {(r["from_id"], r["to_id"]) for r in self._select(
            "SELECT e.from_id, e.to_id FROM edges e JOIN nodes n ON n.id = e.to_id "  # noqa: S608
            f"WHERE e.relation = 'ABOUT' AND e.from_id IN ({marks}) AND n.node_type = 'entity' "
            "AND json_extract(n.facets_json, '$.entity_type') = 'company'",
            ids,
        )}

    def covered_company_ids(self, theme_id: str) -> set[str]:
        """Companies some thesis on the theme names."""
        return {r["company_id"] for r in self._select(
            "SELECT DISTINCT company_id FROM claim_theses WHERE theme_id = ?", (theme_id,)
        )}

    # --- writes (worker claim and suggestion jobs only); `now` is the worker clock's timestamp

    def add_theses(
        self, theme_id: str, company_ids: Iterable[str], statement: str, sentiment: str, now: str
    ) -> list[str]:
        """One open thesis per company with the same wording, all in one transaction; IDs in order."""
        ids: list[str] = []
        with self._transaction():
            for company_id in company_ids:
                thesis_id = _new_id("ths")
                self._conn.execute(
                    "INSERT INTO claim_theses (id, theme_id, company_id, statement, sentiment, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (thesis_id, theme_id, company_id, statement, sentiment, now, now),
                )
                ids.append(thesis_id)
        return ids

    def reword_thesis(self, thesis_id: str, statement: str, now: str) -> None:
        with self._transaction():
            self._conn.execute(
                "UPDATE claim_theses SET statement = ?, updated_at = ? WHERE id = ?", (statement, now, thesis_id)
            )

    def set_thesis_status(self, thesis_id: str, status: str, reason: str, now: str) -> None:
        self._conn.execute(
            "UPDATE claim_theses SET status = ?, reason = ?, updated_at = ? WHERE id = ?",
            (status, reason, now, thesis_id),
        )

    def remove_thesis(self, thesis_id: str) -> bool:
        """Delete the thesis; its catalysts and evidence cascade."""
        with self._transaction():
            cur = self._conn.execute("DELETE FROM claim_theses WHERE id = ?", (thesis_id,))
        return cur.rowcount > 0

    def add_catalyst(
        self, thesis_id: str, *, event: str, by_date: str, polarity: str, outcome: str, settle_by: str, reason: str, now: str,
        metric: str | None = None, period_start: str | None = None, period_end: str | None = None,
        operator: str | None = None, threshold: float | None = None, currency: str | None = None,
    ) -> str:
        """Add a catalyst whose event and prediction are Waiting, with its measurable test if it has one."""
        catalyst_id = _new_id("cat")
        with self._transaction():
            self._conn.execute(
                "INSERT INTO claim_catalysts (id, thesis_id, event, by_date, polarity, outcome, settle_by, reason, "
                "created_at, updated_at, metric, period_start, period_end, operator, threshold, currency) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (catalyst_id, thesis_id, event, by_date, polarity, outcome, settle_by, reason, now, now,
                 metric, period_start, period_end, operator, threshold, currency),
            )
        return catalyst_id

    def remove_catalyst(self, catalyst_id: str) -> bool:
        with self._transaction():
            cur = self._conn.execute("DELETE FROM claim_catalysts WHERE id = ?", (catalyst_id,))
        return cur.rowcount > 0

    def set_occurred(self, catalyst_id: str, occurred: str, event_id: str | None, now: str) -> None:
        self._conn.execute(
            "UPDATE claim_catalysts SET occurred = ?, event_id = ?, updated_at = ? WHERE id = ?",
            (occurred, event_id, now, catalyst_id),
        )

    def set_followed(self, catalyst_id: str, followed: str, now: str) -> None:
        self._conn.execute(
            "UPDATE claim_catalysts SET followed = ?, updated_at = ? WHERE id = ?", (followed, now, catalyst_id)
        )

    def add_evidence(self, links: Iterable[tuple[str, str | None, str, str]], basis: str) -> int:
        """Store (thesis ID, catalyst ID or None, node ID, polarity) links inside the caller's
        transaction; a record already linked to that target keeps its row. Returns how many were added."""
        return sum(
            self._conn.execute(
                "INSERT INTO claim_evidence (thesis_id, catalyst_id, node_id, polarity, basis) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT (thesis_id, COALESCE(catalyst_id, ''), node_id) DO NOTHING",
                (*link, basis),
            ).rowcount
            for link in links
        )

    def record_evidence(self, thesis_id: str, catalyst_id: str | None, node_id: str, polarity: str) -> None:
        """Store a confirmed link, or confirm the stored one with this polarity."""
        self._conn.execute(
            "INSERT INTO claim_evidence (thesis_id, catalyst_id, node_id, polarity, basis) VALUES (?, ?, ?, ?, 'confirmed') "
            "ON CONFLICT (thesis_id, COALESCE(catalyst_id, ''), node_id) "
            "DO UPDATE SET polarity = excluded.polarity, basis = excluded.basis",
            (thesis_id, catalyst_id, node_id, polarity),
        )

    def confirm_evidence(self, thesis_id: str, catalyst_id: str | None, node_id: str | None = None) -> None:
        """Take in one target's evidence, or only the record `node_id`."""
        self._conn.execute(
            "UPDATE claim_evidence SET basis = 'confirmed' WHERE thesis_id = ? AND catalyst_id IS ? "
            "AND node_id = COALESCE(?, node_id)",
            (thesis_id, catalyst_id, node_id),
        )

    def remove_evidence(self, thesis_id: str, catalyst_id: str | None, node_id: str) -> None:
        self._conn.execute(
            "DELETE FROM claim_evidence WHERE thesis_id = ? AND catalyst_id IS ? AND node_id = ?",
            (thesis_id, catalyst_id, node_id),
        )

    def repoint_node(self, loser_id: str, survivor_id: str) -> None:
        """Move claims on a merged node to its survivor, inside the caller's merge transaction.

        Every thesis on the loser keeps its catalysts and moves whole; with no uniqueness rule on
        theme and company, the survivor may then hold two theses with the same wording."""
        self._conn.execute("UPDATE claim_theses SET theme_id = ? WHERE theme_id = ?", (survivor_id, loser_id))
        self._conn.execute("UPDATE claim_theses SET company_id = ? WHERE company_id = ?", (survivor_id, loser_id))
        self._conn.execute("UPDATE claim_catalysts SET event_id = ? WHERE event_id = ?", (survivor_id, loser_id))
        # Where both nodes are linked to one target, keep one row: a confirmed one if any, else the survivor's.
        same_target = (
            "SELECT 1 FROM claim_evidence k WHERE k.thesis_id = claim_evidence.thesis_id "
            "AND k.catalyst_id IS claim_evidence.catalyst_id AND k.node_id = ?"
        )
        self._conn.execute(
            f"DELETE FROM claim_evidence WHERE node_id = ? AND basis <> 'confirmed' AND EXISTS ({same_target} "
            "AND k.basis = 'confirmed')",
            (survivor_id, loser_id),
        )
        self._conn.execute(
            f"DELETE FROM claim_evidence WHERE node_id = ? AND EXISTS ({same_target})", (loser_id, survivor_id)
        )
        self._conn.execute("UPDATE claim_evidence SET node_id = ? WHERE node_id = ?", (survivor_id, loser_id))
