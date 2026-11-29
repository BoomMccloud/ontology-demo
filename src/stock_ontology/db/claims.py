"""Claim graph rows: per-company theses, the predictions that test them, and each one's drivers.

The claim graph records the team's beliefs and sits outside the ontology. Claim rows point at
ontology nodes by ID (a thesis at its theme and its one company, a verdict at the event that set
it, a link at the event offered as evidence); no ontology row points at a claim. `ClaimStore` runs
on an `OntologyDB` connection, and only the worker's claim jobs write through it. Reads work on
read-only connections and on databases created before these tables existed.
"""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from typing import Any

from stock_ontology.db.schema import now_iso

# Every link, with the prediction it bears on: an outcome link's own, or its driver's.
_LINKS = (
    "SELECT l.*, p.id AS of_prediction_id FROM claim_links l LEFT JOIN claim_drivers d ON d.id = l.driver_id "
    "JOIN claim_predictions p ON p.id = COALESCE(l.prediction_id, d.prediction_id)"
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

    def _select(self, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        try:
            return self._conn.execute(sql, tuple(params)).fetchall()
        except sqlite3.OperationalError as exc:
            if _missing_table(exc):
                return []
            raise

    # --- reads

    def _children(self, sql: str, parent: str, ids: list[str]) -> dict[str, list[dict[str, Any]]]:
        """Rows of `sql`, whose `{ids}` takes the parent IDs, grouped by their `parent` column."""
        out: dict[str, list[dict[str, Any]]] = {}
        for r in self._select(sql.format(ids=", ".join("?" for _ in ids)), ids):
            out.setdefault(str(r[parent]), []).append(dict(r))
        return out

    def _with_drivers(self, rows: Iterable[sqlite3.Row | dict[str, Any]]) -> list[dict[str, Any]]:
        """Attach each prediction's drivers, oldest first, as `drivers`."""
        out = [dict(r) for r in rows]
        if not out:
            return out
        by_prediction = self._children(
            "SELECT * FROM claim_drivers WHERE prediction_id IN ({ids}) ORDER BY created_at, rowid",
            "prediction_id", [str(p["id"]) for p in out],
        )
        for prediction in out:
            prediction["drivers"] = by_prediction.get(str(prediction["id"]), [])
        return out

    def _with_predictions(self, rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
        """Attach each thesis's predictions and their drivers, oldest first, as `predictions`."""
        out = [dict(r) for r in rows]
        if not out:
            return out
        by_thesis = self._children(
            "SELECT * FROM claim_predictions WHERE thesis_id IN ({ids}) ORDER BY created_at, rowid",
            "thesis_id", [str(t["id"]) for t in out],
        )
        for thesis in out:
            thesis["predictions"] = self._with_drivers(by_thesis.get(str(thesis["id"]), []))
        return out

    def get_thesis(self, thesis_id: str) -> dict[str, Any] | None:
        found = self._with_predictions(self._select("SELECT * FROM claim_theses WHERE id = ?", (thesis_id,)))
        return found[0] if found else None

    def list_theses(self, theme_id: str) -> list[dict[str, Any]]:
        return self._with_predictions(self._select(
            "SELECT * FROM claim_theses WHERE theme_id = ? ORDER BY created_at, id", (theme_id,)
        ))

    def company_theses(self, company_id: str) -> list[dict[str, Any]]:
        return self._with_predictions(self._select(
            "SELECT * FROM claim_theses WHERE company_id = ? ORDER BY created_at, id", (company_id,)
        ))

    def get_prediction(self, prediction_id: str) -> dict[str, Any] | None:
        found = self._with_drivers(self._select("SELECT * FROM claim_predictions WHERE id = ?", (prediction_id,)))
        return found[0] if found else None

    def get_driver(self, driver_id: str) -> dict[str, Any] | None:
        rows = self._select("SELECT * FROM claim_drivers WHERE id = ?", (driver_id,))
        return dict(rows[0]) if rows else None

    def company_predictions(self, company_ids: Iterable[str]) -> list[dict[str, Any]]:
        """Every prediction on the theses naming these companies, whatever its verdicts, oldest
        first, each with its drivers and its thesis's `company_id`."""
        ids = sorted(set(company_ids))
        if not ids:
            return []
        placeholders = ", ".join("?" for _ in ids)
        return self._with_drivers(self._select(
            "SELECT p.*, t.company_id FROM claim_predictions p JOIN claim_theses t ON t.id = p.thesis_id "
            f"WHERE t.company_id IN ({placeholders}) ORDER BY p.created_at, p.rowid",  # noqa: S608
            ids,
        ))

    def note_event_ids(self, doc_id: str) -> list[str]:
        """The event nodes one note's latest processing wrote."""
        return [str(r[0]) for r in self._select(
            "SELECT id FROM nodes WHERE node_type = 'event' AND source_doc_id = ? ORDER BY id", (doc_id,)
        )]

    def about_pairs(self, event_ids: Iterable[str]) -> set[tuple[str, str]]:
        """(event ID, company ID) for each `ABOUT` edge from these events to a company entity."""
        ids = sorted(set(event_ids))
        if not ids:
            return set()
        placeholders = ", ".join("?" for _ in ids)
        return {(str(r[0]), str(r[1])) for r in self._select(
            "SELECT e.from_id, e.to_id FROM edges e JOIN nodes n ON n.id = e.to_id "  # noqa: S608
            f"WHERE e.relation = 'ABOUT' AND e.from_id IN ({placeholders}) AND n.node_type = 'entity' "
            "AND json_extract(n.facets_json, '$.entity_type') = 'company'",
            ids,
        )}

    def prediction_links(self, prediction_id: str) -> list[dict[str, Any]]:
        """Every link on one prediction's outcome and drivers, oldest first."""
        return [dict(r) for r in self._select(f"{_LINKS} WHERE p.id = ? ORDER BY l.created_at, l.rowid", (prediction_id,))]

    def overdue_drivers(self, before: str) -> list[dict[str, Any]]:
        """Open drivers whose by-date is before `before` (YYYY-MM-DD), each with its `thesis_id`."""
        return [dict(r) for r in self._select(
            "SELECT d.*, p.thesis_id FROM claim_drivers d JOIN claim_predictions p ON p.id = d.prediction_id "
            "WHERE d.verdict = 'open' AND d.by_date < ? ORDER BY d.by_date, d.rowid", (before,)
        )]

    def get_link(self, link_id: str) -> dict[str, Any] | None:
        rows = self._select(f"{_LINKS} WHERE l.id = ?", (link_id,))
        return dict(rows[0]) if rows else None

    def thesis_links(self, thesis_id: str) -> list[dict[str, Any]]:
        """Every link on the thesis's predictions and their drivers, oldest first."""
        return [dict(r) for r in self._select(
            f"{_LINKS} WHERE p.thesis_id = ? ORDER BY l.created_at, l.rowid", (thesis_id,)
        )]

    def event_repeats(self) -> list[tuple[str, str]]:
        """(event ID, the event it repeats) for every link that names a repeat, in any state: whether
        two reports cover one event does not depend on which link says so."""
        return [(str(r[0]), str(r[1])) for r in self._select(
            "SELECT DISTINCT event_id, same_as_event_id FROM claim_links WHERE same_as_event_id IS NOT NULL ORDER BY 1, 2"
        )]

    def thesis_history(self, thesis_id: str) -> list[dict[str, Any]]:
        """The thesis's dated history, oldest first, rows of one write in the order written."""
        return [dict(r) for r in self._select(
            "SELECT * FROM claim_history WHERE thesis_id = ? ORDER BY at, seq", (thesis_id,)
        )]

    def covered_company_ids(self, theme_id: str) -> set[str]:
        """Companies some thesis on the theme names."""
        return {str(r["company_id"]) for r in self._select(
            "SELECT DISTINCT company_id FROM claim_theses WHERE theme_id = ?", (theme_id,)
        )}

    # --- writes (worker claim jobs only)

    def add_theses(
        self, theme_id: str, company_ids: Iterable[str], statement: str, status: str, reason: str
    ) -> list[str]:
        """One thesis per company with the same wording, all in one transaction; IDs in order."""
        now = now_iso()
        ids: list[str] = []
        with self._transaction():
            for company_id in company_ids:
                thesis_id = _new_id("ths")
                self._conn.execute(
                    "INSERT INTO claim_theses (id, theme_id, company_id, statement, status, reason, created_at, "
                    "updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (thesis_id, theme_id, company_id, statement, status, reason, now, now),
                )
                ids.append(thesis_id)
        return ids

    def edit_thesis(self, thesis_id: str, statement: str, status: str, reason: str) -> bool:
        with self._transaction():
            cur = self._conn.execute(
                "UPDATE claim_theses SET statement = ?, status = ?, reason = ?, updated_at = ? WHERE id = ?",
                (statement, status, reason, now_iso(), thesis_id),
            )
        return cur.rowcount > 0

    def remove_thesis(self, thesis_id: str) -> bool:
        """Delete the thesis; its predictions, their drivers and links, and its history cascade."""
        with self._transaction():
            cur = self._conn.execute("DELETE FROM claim_theses WHERE id = ?", (thesis_id,))
        return cur.rowcount > 0

    def add_prediction(self, thesis_id: str, outcome: str, by_date: str, polarity: str, reason: str) -> str:
        """Add a prediction whose outcome is `open`."""
        prediction_id = _new_id("prd")
        now = now_iso()
        with self._transaction():
            self._conn.execute(
                "INSERT INTO claim_predictions (id, thesis_id, outcome, by_date, polarity, reason, created_at, "
                "updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (prediction_id, thesis_id, outcome, by_date, polarity, reason, now, now),
            )
        return prediction_id

    def edit_prediction(self, prediction_id: str, outcome: str, by_date: str, polarity: str, reason: str) -> bool:
        """Change what the prediction says; its verdict and its drivers stay as they are."""
        with self._transaction():
            cur = self._conn.execute(
                "UPDATE claim_predictions SET outcome = ?, by_date = ?, polarity = ?, reason = ?, updated_at = ? "
                "WHERE id = ?",
                (outcome, by_date, polarity, reason, now_iso(), prediction_id),
            )
        return cur.rowcount > 0

    def remove_prediction(self, prediction_id: str) -> bool:
        """Delete the prediction; its drivers and their links cascade."""
        with self._transaction():
            cur = self._conn.execute("DELETE FROM claim_predictions WHERE id = ?", (prediction_id,))
        return cur.rowcount > 0

    def add_driver(self, prediction_id: str, event: str, by_date: str, effect: str, reason: str) -> str:
        """Add an `open` driver."""
        driver_id = _new_id("drv")
        now = now_iso()
        with self._transaction():
            self._conn.execute(
                "INSERT INTO claim_drivers (id, prediction_id, event, by_date, effect, reason, created_at, "
                "updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (driver_id, prediction_id, event, by_date, effect, reason, now, now),
            )
        return driver_id

    def edit_driver(self, driver_id: str, event: str, by_date: str, effect: str, reason: str) -> bool:
        """Change what the driver watches for; its verdict stays as it is."""
        with self._transaction():
            cur = self._conn.execute(
                "UPDATE claim_drivers SET event = ?, by_date = ?, effect = ?, reason = ?, updated_at = ? WHERE id = ?",
                (event, by_date, effect, reason, now_iso(), driver_id),
            )
        return cur.rowcount > 0

    def remove_driver(self, driver_id: str) -> bool:
        with self._transaction():
            cur = self._conn.execute("DELETE FROM claim_drivers WHERE id = ?", (driver_id,))
        return cur.rowcount > 0

    def add_links(self, links: Iterable[dict[str, Any]], now: str) -> int:
        """Store suggested links (one of `driver_id` and `prediction_id`, then `event_id`, `role`,
        `reason`, `same_as_event_id`) inside the caller's transaction; one already stored for that
        target, event and role is kept."""
        added = 0
        for link in links:
            cur = self._conn.execute(
                "INSERT INTO claim_links (id, driver_id, prediction_id, event_id, role, reason, same_as_event_id, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (driver_id, event_id, role) DO NOTHING "
                "ON CONFLICT (prediction_id, event_id, role) DO NOTHING",
                (_new_id("lnk"), link["driver_id"], link["prediction_id"], link["event_id"], link["role"],
                 link["reason"], link.get("same_as_event_id"), now, now),
            )
            added += cur.rowcount
        return added

    def set_link_state(self, link_id: str, state: str, now: str) -> None:
        self._conn.execute("UPDATE claim_links SET state = ?, updated_at = ? WHERE id = ?", (state, now, link_id))

    def set_driver_verdict(self, driver_id: str, verdict: str, event_id: str | None, now: str) -> None:
        self._conn.execute(
            "UPDATE claim_drivers SET verdict = ?, event_id = ?, updated_at = ? WHERE id = ?",
            (verdict, event_id, now, driver_id),
        )

    def set_outcome_verdict(
        self, prediction_id: str, verdict: str, *, now: str, event_id: str | None = None, decided_on: str | None = None
    ) -> None:
        """Grade an outcome from the event that showed it, or on the date an analyst decided it."""
        self._conn.execute(
            "UPDATE claim_predictions SET verdict = ?, event_id = ?, decided_on = ?, updated_at = ? WHERE id = ?",
            (verdict, event_id, decided_on, now, prediction_id),
        )

    def move_thesis(self, thesis_id: str, status: str, reason: str, now: str) -> None:
        self._conn.execute(
            "UPDATE claim_theses SET status = ?, reason = ?, updated_at = ? WHERE id = ?",
            (status, reason, now, thesis_id),
        )

    def record(
        self, thesis_id: str, prediction_id: str | None, driver_id: str | None, change: str, detail: str, now: str
    ) -> None:
        """Append one history row inside the caller's transaction; a direct status edit names no prediction."""
        self._conn.execute(
            "INSERT INTO claim_history (thesis_id, prediction_id, driver_id, at, change, detail) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (thesis_id, prediction_id, driver_id, now, change, detail),
        )

    def repoint_node(self, loser_id: str, survivor_id: str) -> None:
        """Move claims on a merged node to its survivor, inside the caller's merge transaction.

        Every thesis on the loser keeps its predictions and moves whole; with no uniqueness rule on
        theme and company, the survivor may then hold two theses with the same wording."""
        self._conn.execute("UPDATE claim_theses SET theme_id = ? WHERE theme_id = ?", (survivor_id, loser_id))
        self._conn.execute("UPDATE claim_theses SET company_id = ? WHERE company_id = ?", (survivor_id, loser_id))
        self._conn.execute("UPDATE claim_predictions SET event_id = ? WHERE event_id = ?", (survivor_id, loser_id))
        self._conn.execute("UPDATE claim_drivers SET event_id = ? WHERE event_id = ?", (survivor_id, loser_id))
        # Where both nodes hold a link for one target and role, keep one row, an accepted one if any.
        same_target = (
            "SELECT 1 FROM claim_links k WHERE k.driver_id IS claim_links.driver_id "
            "AND k.prediction_id IS claim_links.prediction_id AND k.role = claim_links.role AND k.event_id = ?"
        )
        self._conn.execute(
            f"DELETE FROM claim_links WHERE event_id = ? AND state <> 'accepted' AND EXISTS ({same_target} "
            "AND k.state = 'accepted')",
            (survivor_id, loser_id),
        )
        self._conn.execute(
            f"DELETE FROM claim_links WHERE event_id = ? AND EXISTS ({same_target})", (loser_id, survivor_id)
        )
        self._conn.execute("UPDATE claim_links SET event_id = ? WHERE event_id = ?", (survivor_id, loser_id))
        self._conn.execute(
            "UPDATE claim_links SET same_as_event_id = ? WHERE same_as_event_id = ?", (survivor_id, loser_id)
        )
        self._conn.execute("UPDATE claim_links SET same_as_event_id = NULL WHERE same_as_event_id = event_id")
