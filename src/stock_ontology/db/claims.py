"""Claim graph rows: per-company theses and the catalysts on each.

The claim graph records the team's beliefs and sits outside the ontology. Claim rows point at
ontology nodes by ID (a thesis at its theme and its one company, a catalyst at the event that
resolved it, a link at the event offered as evidence); no ontology row points at a claim.
`ClaimStore` runs on an `OntologyDB` connection, and only the worker's claim jobs write through it. Reads work on read-only connections and on
databases created before these tables existed.
"""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from typing import Any

from stock_ontology.db.schema import now_iso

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

    def _with_catalysts(self, rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
        """Attach each thesis's catalysts, oldest first, as `catalysts`."""
        out = [dict(r) for r in rows]
        if not out:
            return out
        placeholders = ", ".join("?" for _ in out)
        by_thesis: dict[str, list[dict[str, Any]]] = {}
        for r in self._select(
            f"SELECT * FROM claim_catalysts WHERE thesis_id IN ({placeholders}) "  # noqa: S608
            "ORDER BY created_at, id",
            [t["id"] for t in out],
        ):
            by_thesis.setdefault(str(r["thesis_id"]), []).append(dict(r))
        for thesis in out:
            thesis["catalysts"] = by_thesis.get(str(thesis["id"]), [])
        return out

    def get_thesis(self, thesis_id: str) -> dict[str, Any] | None:
        found = self._with_catalysts(self._select("SELECT * FROM claim_theses WHERE id = ?", (thesis_id,)))
        return found[0] if found else None

    def list_theses(self, theme_id: str) -> list[dict[str, Any]]:
        return self._with_catalysts(self._select(
            "SELECT * FROM claim_theses WHERE theme_id = ? ORDER BY created_at, id", (theme_id,)
        ))

    def company_theses(self, company_id: str) -> list[dict[str, Any]]:
        return self._with_catalysts(self._select(
            "SELECT * FROM claim_theses WHERE company_id = ? ORDER BY created_at, id", (company_id,)
        ))

    def get_catalyst(self, catalyst_id: str) -> dict[str, Any] | None:
        rows = self._select("SELECT * FROM claim_catalysts WHERE id = ?", (catalyst_id,))
        return dict(rows[0]) if rows else None

    def company_catalysts(self, company_ids: Iterable[str]) -> list[dict[str, Any]]:
        """Catalysts that still take evidence (not closed as did not occur) on the theses naming
        these companies, oldest first, each with its thesis's `company_id`."""
        ids = sorted(set(company_ids))
        if not ids:
            return []
        placeholders = ", ".join("?" for _ in ids)
        return [dict(r) for r in self._select(
            "SELECT c.*, t.company_id FROM claim_catalysts c JOIN claim_theses t ON t.id = c.thesis_id "
            f"WHERE t.company_id IN ({placeholders}) AND c.occurred <> 'did_not_occur' "  # noqa: S608
            "ORDER BY c.created_at, c.id",
            ids,
        )]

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

    def catalyst_links(self, catalyst_id: str) -> list[dict[str, Any]]:
        """Every link on one catalyst, oldest first."""
        return [dict(r) for r in self._select(
            "SELECT * FROM claim_links WHERE catalyst_id = ? ORDER BY created_at, id", (catalyst_id,)
        )]

    def overdue_catalysts(self, before: str) -> list[dict[str, Any]]:
        """Open catalysts whose by-date is before `before` (YYYY-MM-DD)."""
        return [dict(r) for r in self._select(
            "SELECT * FROM claim_catalysts WHERE occurred = 'open' AND by_date < ? ORDER BY by_date, id", (before,)
        )]

    def get_link(self, link_id: str) -> dict[str, Any] | None:
        rows = self._select("SELECT * FROM claim_links WHERE id = ?", (link_id,))
        return dict(rows[0]) if rows else None

    def thesis_links(self, thesis_id: str) -> list[dict[str, Any]]:
        """Every link on the thesis's catalysts, oldest first."""
        return [dict(r) for r in self._select(
            "SELECT l.* FROM claim_links l JOIN claim_catalysts c ON c.id = l.catalyst_id "
            "WHERE c.thesis_id = ? ORDER BY l.created_at, l.id",
            (thesis_id,),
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
        """Delete the thesis; its catalysts cascade."""
        with self._transaction():
            cur = self._conn.execute("DELETE FROM claim_theses WHERE id = ?", (thesis_id,))
        return cur.rowcount > 0

    def add_catalyst(
        self, thesis_id: str, event: str, by_date: str, polarity: str, outcome: str, reason: str
    ) -> str:
        """Add a catalyst with both verdicts `open`."""
        catalyst_id = _new_id("cat")
        now = now_iso()
        with self._transaction():
            self._conn.execute(
                "INSERT INTO claim_catalysts (id, thesis_id, event, by_date, polarity, outcome, reason, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (catalyst_id, thesis_id, event, by_date, polarity, outcome, reason, now, now),
            )
        return catalyst_id

    def edit_catalyst(
        self, catalyst_id: str, event: str, by_date: str, polarity: str, outcome: str, reason: str
    ) -> bool:
        """Change what the catalyst watches for; its verdicts stay as they are."""
        with self._transaction():
            cur = self._conn.execute(
                "UPDATE claim_catalysts SET event = ?, by_date = ?, polarity = ?, outcome = ?, reason = ?, "
                "updated_at = ? WHERE id = ?",
                (event, by_date, polarity, outcome, reason, now_iso(), catalyst_id),
            )
        return cur.rowcount > 0

    def remove_catalyst(self, catalyst_id: str) -> bool:
        with self._transaction():
            cur = self._conn.execute("DELETE FROM claim_catalysts WHERE id = ?", (catalyst_id,))
        return cur.rowcount > 0

    def add_links(self, links: Iterable[dict[str, Any]], now: str) -> int:
        """Store suggested links (`catalyst_id`, `event_id`, `role`, `reason`, `same_as_event_id`)
        inside the caller's transaction; one already stored for that catalyst, event and role is kept."""
        added = 0
        for link in links:
            cur = self._conn.execute(
                "INSERT INTO claim_links (id, catalyst_id, event_id, role, reason, same_as_event_id, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (catalyst_id, event_id, role) DO NOTHING",
                (_new_id("lnk"), link["catalyst_id"], link["event_id"], link["role"], link["reason"],
                 link.get("same_as_event_id"), now, now),
            )
            added += cur.rowcount
        return added

    def set_link_state(self, link_id: str, state: str, now: str) -> None:
        self._conn.execute("UPDATE claim_links SET state = ?, updated_at = ? WHERE id = ?", (state, now, link_id))

    def set_occurred(self, catalyst_id: str, occurred: str, event_id: str | None, now: str) -> None:
        self._conn.execute(
            "UPDATE claim_catalysts SET occurred = ?, event_id = ?, updated_at = ? WHERE id = ?",
            (occurred, event_id, now, catalyst_id),
        )

    def set_followed(self, catalyst_id: str, followed: str, now: str) -> None:
        self._conn.execute(
            "UPDATE claim_catalysts SET followed = ?, updated_at = ? WHERE id = ?", (followed, now, catalyst_id)
        )

    def move_thesis(self, thesis_id: str, status: str, reason: str, now: str) -> None:
        self._conn.execute(
            "UPDATE claim_theses SET status = ?, reason = ?, updated_at = ? WHERE id = ?",
            (status, reason, now, thesis_id),
        )

    def record(self, thesis_id: str, catalyst_id: str | None, change: str, detail: str, now: str) -> None:
        """Append one history row inside the caller's transaction."""
        self._conn.execute(
            "INSERT INTO claim_history (thesis_id, catalyst_id, at, change, detail) VALUES (?, ?, ?, ?, ?)",
            (thesis_id, catalyst_id, now, change, detail),
        )

    def repoint_node(self, loser_id: str, survivor_id: str) -> None:
        """Move claims on a merged node to its survivor, inside the caller's merge transaction.

        Every thesis on the loser keeps its catalysts and moves whole; with no uniqueness rule on
        theme and company, the survivor may then hold two theses with the same wording."""
        self._conn.execute("UPDATE claim_theses SET theme_id = ? WHERE theme_id = ?", (survivor_id, loser_id))
        self._conn.execute("UPDATE claim_theses SET company_id = ? WHERE company_id = ?", (survivor_id, loser_id))
        self._conn.execute("UPDATE claim_catalysts SET event_id = ? WHERE event_id = ?", (survivor_id, loser_id))
        # Where both nodes hold a link for one catalyst and role, keep one row, an accepted one if any.
        self._conn.execute(
            "DELETE FROM claim_links WHERE event_id = ? AND state <> 'accepted' AND EXISTS (SELECT 1 FROM "
            "claim_links k WHERE k.catalyst_id = claim_links.catalyst_id AND k.role = claim_links.role "
            "AND k.event_id = ? AND k.state = 'accepted')",
            (survivor_id, loser_id),
        )
        self._conn.execute(
            "DELETE FROM claim_links WHERE event_id = ? AND EXISTS (SELECT 1 FROM claim_links k "
            "WHERE k.catalyst_id = claim_links.catalyst_id AND k.role = claim_links.role AND k.event_id = ?)",
            (loser_id, survivor_id),
        )
        self._conn.execute("UPDATE claim_links SET event_id = ? WHERE event_id = ?", (survivor_id, loser_id))
        self._conn.execute(
            "UPDATE claim_links SET same_as_event_id = ? WHERE same_as_event_id = ?", (survivor_id, loser_id)
        )
        self._conn.execute("UPDATE claim_links SET same_as_event_id = NULL WHERE same_as_event_id = event_id")
