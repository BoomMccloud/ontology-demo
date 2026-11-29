"""Schema layer: SQLite table definitions, row mapping, and facet merge rules.

Nothing here opens a connection or runs a query on its own. `init_schema` takes
a connection from the storage layer, and the rest are pure functions.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from typing import Any

from stock_ontology.models import Edge, Node, Sentiment, normalize_sentiment
from stock_ontology.vocab import SIGNAL_CATEGORY_ALIASES  # noqa: F401  (re-exported by stock_ontology.db)

THEME_EXPOSURE_RELATIONS = {
    "EXPOSED_TO",
}


def init_schema(conn: sqlite3.Connection, embedding_dim: int) -> None:
    """Create tables and indexes if they do not exist, then add any missing columns. Idempotent."""
    _drop_empty_phase_1_claims(conn)
    with conn:
        conn.executescript(
            f"""
            CREATE TABLE IF NOT EXISTS nodes (
                id TEXT PRIMARY KEY,
                node_type TEXT NOT NULL CHECK(node_type IN ('entity', 'event', 'view', 'theme')),
                name TEXT NOT NULL,
                summary TEXT NOT NULL,
                aliases_json TEXT NOT NULL DEFAULT '[]',
                facets_json TEXT NOT NULL DEFAULT '{{}}',
                source_doc_id TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS edges (
                id TEXT PRIMARY KEY,
                from_id TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
                to_id TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
                relation TEXT NOT NULL,
                facets_json TEXT NOT NULL DEFAULT '{{}}',
                source_doc_id TEXT,
                created_at TEXT NOT NULL
            );

            -- Extracted edges whose relation the registry does not map: held out of `edges`
            -- until `repair` promotes them, and read by `audit` for relation suggestions.
            CREATE TABLE IF NOT EXISTS pending_edges (
                id TEXT PRIMARY KEY,
                from_id TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
                to_id TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
                relation TEXT NOT NULL,
                facets_json TEXT NOT NULL DEFAULT '{{}}',
                source_doc_id TEXT,
                created_at TEXT NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS node_vectors USING vec0(
                node_id TEXT PRIMARY KEY,
                embedding float[{embedding_dim}] distance_metric=cosine
            );

            CREATE TABLE IF NOT EXISTS ingestion_log (
                file_path TEXT PRIMARY KEY,
                doc_id TEXT NOT NULL UNIQUE,
                content_hash TEXT NOT NULL,
                ingested_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS note_entities (
                doc_id TEXT NOT NULL REFERENCES ingestion_log(doc_id) ON DELETE CASCADE,
                entity_id TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
                PRIMARY KEY (doc_id, entity_id)
            );
            CREATE INDEX IF NOT EXISTS idx_note_entities_entity ON note_entities(entity_id);

            CREATE TABLE IF NOT EXISTS db_metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            -- Background work. Only the worker writes these rows: callers submit jobs as files
            -- in the command spool next to the database, and the worker inserts them here.
            CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                target TEXT NOT NULL DEFAULT '',
                revision TEXT NOT NULL DEFAULT '',
                priority INTEGER NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('queued', 'running', 'succeeded', 'failed', 'superseded')),
                stage TEXT NOT NULL DEFAULT 'write',
                attempts INTEGER NOT NULL DEFAULT 0,
                next_attempt_at TEXT NOT NULL,
                claim_id TEXT,
                lease_expires_at TEXT,
                payload_json TEXT NOT NULL DEFAULT '{{}}',
                companies_json TEXT NOT NULL DEFAULT '{{}}',
                result_json TEXT,
                error_code TEXT,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_jobs_due ON jobs(state, priority, created_at);
            CREATE INDEX IF NOT EXISTS idx_jobs_target ON jobs(target, created_at);

            -- One row per company: evidence changes advance `target_revision`, and a published
            -- consensus records the revision it read as `completed_revision`.
            CREATE TABLE IF NOT EXISTS consensus_refresh (
                company_id TEXT PRIMARY KEY,
                target_revision INTEGER NOT NULL DEFAULT 0,
                completed_revision INTEGER NOT NULL DEFAULT 0,
                state TEXT NOT NULL CHECK(state IN ('pending', 'failed', 'current')),
                error TEXT,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_nodes_type ON nodes(node_type);
            CREATE INDEX IF NOT EXISTS idx_nodes_doc ON nodes(source_doc_id);
            CREATE INDEX IF NOT EXISTS idx_edges_from ON edges(from_id);
            CREATE INDEX IF NOT EXISTS idx_edges_to ON edges(to_id);
            CREATE INDEX IF NOT EXISTS idx_edges_relation ON edges(relation);
            CREATE INDEX IF NOT EXISTS idx_edges_doc ON edges(source_doc_id);
            CREATE INDEX IF NOT EXISTS idx_pending_edges_from ON pending_edges(from_id);
            CREATE INDEX IF NOT EXISTS idx_pending_edges_to ON pending_edges(to_id);
            CREATE INDEX IF NOT EXISTS idx_pending_edges_doc ON pending_edges(source_doc_id);

            CREATE TABLE IF NOT EXISTS node_lookup (
                key TEXT NOT NULL,
                node_id TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
                node_type TEXT NOT NULL,
                PRIMARY KEY (key, node_id)
            );
            CREATE INDEX IF NOT EXISTS idx_node_lookup_key_type ON node_lookup(key, node_type);
            CREATE INDEX IF NOT EXISTS idx_node_lookup_node ON node_lookup(node_id);

            -- The claim graph: the team's per-company theses and their catalysts. These rows sit
            -- outside the ontology. They point into it by node ID, and no ontology table refers to
            -- them. Only claim jobs write them. A referenced node can't be deleted while a claim
            -- points at it; `merge_node_into` repoints claims to the survivor first.
            -- One company per thesis; `status` is that company's standing on it. A company may hold
            -- several theses under one theme, so there is no uniqueness rule on theme and company.
            CREATE TABLE IF NOT EXISTS claim_theses (
                id TEXT PRIMARY KEY,
                theme_id TEXT NOT NULL REFERENCES nodes(id),
                company_id TEXT NOT NULL REFERENCES nodes(id),
                statement TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'candidate' CHECK(status IN ('candidate', 'in', 'out')),
                reason TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_claim_theses_theme ON claim_theses(theme_id);
            CREATE INDEX IF NOT EXISTS idx_claim_theses_company ON claim_theses(company_id);

            -- An event to watch on one thesis, whether it supports or detracts from it, the
            -- expected outcome, and why. It is graded twice: did the event occur (`event_id` names
            -- the ingested event exactly when it did), and did the outcome follow (only once it
            -- occurred). Both verdicts start `open`.
            CREATE TABLE IF NOT EXISTS claim_catalysts (
                id TEXT PRIMARY KEY,
                thesis_id TEXT NOT NULL REFERENCES claim_theses(id) ON DELETE CASCADE,
                event TEXT NOT NULL,
                by_date TEXT NOT NULL,
                polarity TEXT NOT NULL CHECK(polarity IN ('support', 'detract')),
                reason TEXT NOT NULL DEFAULT '',
                outcome TEXT NOT NULL CHECK(outcome <> ''),
                occurred TEXT NOT NULL DEFAULT 'open' CHECK(occurred IN ('open', 'occurred', 'did_not_occur')),
                event_id TEXT REFERENCES nodes(id),
                followed TEXT NOT NULL DEFAULT 'open' CHECK(followed IN ('open', 'followed', 'did_not_follow')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                CHECK ((occurred = 'occurred') = (event_id IS NOT NULL)),
                CHECK (followed = 'open' OR occurred = 'occurred')
            );
            CREATE INDEX IF NOT EXISTS idx_claim_catalysts_thesis ON claim_catalysts(thesis_id);

            -- An ingested event offered as evidence for one catalyst: that it occurred, that its
            -- outcome followed, or that it did not follow. The worker suggests links; only an
            -- analyst's accept applies one. `same_as_event_id` names an earlier event this one
            -- repeats, so repeated coverage of one underlying event counts once.
            CREATE TABLE IF NOT EXISTS claim_links (
                id TEXT PRIMARY KEY,
                catalyst_id TEXT NOT NULL REFERENCES claim_catalysts(id) ON DELETE CASCADE,
                event_id TEXT NOT NULL REFERENCES nodes(id),
                role TEXT NOT NULL CHECK(role IN ('occurred', 'followed', 'did_not_follow')),
                state TEXT NOT NULL DEFAULT 'suggested' CHECK(state IN ('suggested', 'accepted', 'rejected')),
                reason TEXT NOT NULL DEFAULT '',
                same_as_event_id TEXT REFERENCES nodes(id),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE (catalyst_id, event_id, role)
            );
            CREATE INDEX IF NOT EXISTS idx_claim_links_catalyst ON claim_links(catalyst_id);
            CREATE INDEX IF NOT EXISTS idx_claim_links_event ON claim_links(event_id);

            -- A thesis's dated history: links accepted or rejected, verdicts set, and status moves.
            -- `seq` keeps the order rows were written within one timestamp.
            CREATE TABLE IF NOT EXISTS claim_history (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                thesis_id TEXT NOT NULL REFERENCES claim_theses(id) ON DELETE CASCADE,
                catalyst_id TEXT,
                at TEXT NOT NULL,
                change TEXT NOT NULL CHECK(change IN ('link_accepted', 'link_rejected', 'occurred',
                    'did_not_occur', 'followed', 'did_not_follow', 'status')),
                detail TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_claim_history_thesis ON claim_history(thesis_id);
            """
        )
        _add_missing_columns(conn)


class LegacyClaimRowsError(RuntimeError):
    """The database holds Phase 1 claim rows that the per-company claim shape can't keep."""


# Tables and columns only the Phase 1 claim graph (theme-catalysts-phase-1) had.
_PHASE_1_CLAIM_TABLES = ("claim_predictions", "claim_catalysts", "claim_memberships", "claim_theses")


def _drop_empty_phase_1_claims(conn: sqlite3.Connection) -> None:
    """Drop the Phase 1 claim tables so `init_schema` recreates them per company.

    Refuses, dropping nothing, when any of them holds a row: those claims can't be reshaped
    without a human deciding which company each thesis is about."""
    tables = {str(r[0]) for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if "claim_memberships" not in tables and "claim_predictions" not in tables and not (
        "claim_theses" in tables and "company_id" not in {r[1] for r in conn.execute("PRAGMA table_info(claim_theses)")}
    ) and not (
        "claim_catalysts" in tables and "thesis_id" not in {r[1] for r in conn.execute("PRAGMA table_info(claim_catalysts)")}
    ):
        return
    present = [table for table in _PHASE_1_CLAIM_TABLES if table in tables]
    held = [table for table in present if conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()]  # noqa: S608
    if held:
        raise LegacyClaimRowsError(
            f"This database holds Phase 1 claim rows ({', '.join(held)}) that the per-company claim "
            "shape can't keep. Export and delete them, then reopen it."
        )
    with conn:
        for table in present:
            conn.execute(f"DROP TABLE {table}")


# Columns added after a table first shipped: (table, column, SQL type).
_ADDED_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("ingestion_log", "size", "INTEGER"),
    ("ingestion_log", "mtime_ns", "INTEGER"),
    ("ingestion_log", "entities_recorded", "INTEGER NOT NULL DEFAULT 0"),
    # An ingested note is final: `changed` when its file's content no longer matches the recorded
    # extraction, `missing` when its file is gone. The recorded facts stay either way.
    ("ingestion_log", "disk_state", "TEXT NOT NULL DEFAULT 'current'"),
)


def _add_missing_columns(conn: sqlite3.Connection) -> None:
    """Bring tables from older databases up to date with additive ALTERs."""
    with conn:
        for table, column, sql_type in _ADDED_COLUMNS:
            existing = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
            if column not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}")


def row_to_node(row: sqlite3.Row) -> Node:
    return Node(
        id=row["id"],
        node_type=row["node_type"],
        name=row["name"],
        summary=row["summary"],
        aliases=json.loads(row["aliases_json"]),
        facets=json.loads(row["facets_json"]),
        source_doc_id=row["source_doc_id"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def row_to_edge(row: sqlite3.Row) -> Edge:
    return Edge(
        id=row["id"],
        from_id=row["from_id"],
        to_id=row["to_id"],
        relation=row["relation"],
        facets=json.loads(row["facets_json"]),
        source_doc_id=row["source_doc_id"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def node_to_dict(node: Node) -> dict[str, Any]:
    return {
        "id": node.id,
        "node_type": node.node_type,
        "name": node.name,
        "summary": node.summary,
        "aliases": node.aliases,
        "facets": node.facets,
        "source_doc_id": node.source_doc_id,
        "created_at": node.created_at.isoformat(),
        "updated_at": node.updated_at.isoformat(),
    }


def node_meta(node: Node | dict[str, Any]) -> tuple[str, str, str | None]:
    """Return (id, node_type, entity_type) for a node or node dict."""
    if isinstance(node, Node):
        et = node.facets.get("entity_type")
        return node.id, node.node_type, str(et) if et else None
    et = node["facets"].get("entity_type")
    return str(node["id"]), str(node["node_type"]), str(et) if et else None


def sql_casefold(value: Any) -> str | None:
    """SQL helper matching Python `str.strip().casefold()` for name/alias lookups."""
    return value.strip().casefold() if isinstance(value, str) else None


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def reconcile_sentiment(existing: Any, incoming: Any) -> Sentiment | None:
    """Combine two optional sentiment polarities without losing opposing signals."""
    s1 = normalize_sentiment(existing)
    s2 = normalize_sentiment(incoming)
    if s1 is None:
        return s2
    if s2 is None:
        return s1
    if s1 == s2:
        return s1
    if s1 == "neutral":
        return s2
    if s2 == "neutral":
        return s1
    return "mixed"


def merge_edge_facets(
    existing: dict[str, Any] | None,
    incoming: dict[str, Any] | None,
) -> dict[str, Any]:
    """Merge two edge facet dicts, preserving non-empty keys and reconciling sentiment."""
    merged: dict[str, Any] = dict(existing or {})
    for k, v in (incoming or {}).items():
        if k == "sentiment":
            combined = reconcile_sentiment(merged.get("sentiment"), v)
            if combined is not None:
                merged["sentiment"] = combined
            continue
        if k not in merged or merged[k] in (None, "", []):
            merged[k] = v
    return merged
