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
    _drop_empty_old_claims(conn)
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

            -- The actual, guidance and street-estimate numbers notes state for a listed metric. They sit outside
            -- the ontology: ingestion adds them with their note. Only the company page reads them, and the thesis
            -- page, which shows a prediction's measurable test its actuals. `currency` is NULL for a percent. A company
            -- can't be deleted while one points at it; `merge_node_into` repoints it to the survivor first.
            CREATE TABLE IF NOT EXISTS observations (
                id TEXT PRIMARY KEY,
                company_id TEXT NOT NULL REFERENCES nodes(id),
                source_doc_id TEXT NOT NULL,
                metric TEXT NOT NULL,
                kind TEXT NOT NULL CHECK(kind IN ('actual', 'guidance', 'street_estimate')),
                period_start TEXT NOT NULL,
                period_end TEXT NOT NULL,
                low REAL NOT NULL,
                high REAL NOT NULL,
                currency TEXT,
                words TEXT NOT NULL CHECK(words <> ''),
                as_of TEXT,
                CHECK (period_start <= period_end),
                CHECK (low <= high)
            );
            CREATE INDEX IF NOT EXISTS idx_observations_company ON observations(company_id);
            CREATE INDEX IF NOT EXISTS idx_observations_doc ON observations(source_doc_id);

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

            -- The claim graph: the team's per-company theses, their catalysts, and the records linked as
            -- evidence. These rows sit outside the ontology. They point into it by node ID, and no
            -- ontology table refers to them. Only claim and suggestion jobs write them, and the job checks
            -- the rules a table can't. A referenced node can't be deleted while a claim points at it;
            -- `merge_node_into` repoints claims to the survivor first.
            -- One company per thesis. Only a person settles it (`accept`, `reject`) or reopens it. A company
            -- may hold several theses under one theme, so there is no uniqueness rule on theme and company.
            CREATE TABLE IF NOT EXISTS claim_theses (
                id TEXT PRIMARY KEY,
                theme_id TEXT NOT NULL REFERENCES nodes(id),
                company_id TEXT NOT NULL REFERENCES nodes(id),
                statement TEXT NOT NULL,
                sentiment TEXT NOT NULL CHECK(sentiment IN ('positive', 'negative')),
                status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'accept', 'reject')),
                reason TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                CHECK (status = 'open' OR trim(reason) <> '')
            );
            CREATE INDEX IF NOT EXISTS idx_claim_theses_theme ON claim_theses(theme_id);
            CREATE INDEX IF NOT EXISTS idx_claim_theses_company ON claim_theses(company_id);

            -- An event to watch on one thesis, the outcome we predict from it, whether that outcome
            -- supports or detracts from the thesis, and why. It is graded twice: did the event occur
            -- (`event_id` names the ingested event exactly when it did), and did the outcome follow (only
            -- once it occurred). Both verdicts start `open`. Its optional measurable test is in `_ADDED_COLUMNS`.
            CREATE TABLE IF NOT EXISTS claim_catalysts (
                id TEXT PRIMARY KEY,
                thesis_id TEXT NOT NULL REFERENCES claim_theses(id) ON DELETE CASCADE,
                event TEXT NOT NULL,
                by_date TEXT NOT NULL,
                polarity TEXT NOT NULL CHECK(polarity IN ('support', 'detract')),
                reason TEXT NOT NULL DEFAULT '',
                outcome TEXT NOT NULL CHECK(outcome <> ''),
                settle_by TEXT NOT NULL,
                occurred TEXT NOT NULL DEFAULT 'open' CHECK(occurred IN ('open', 'occurred', 'did_not_occur')),
                event_id TEXT REFERENCES nodes(id),
                followed TEXT NOT NULL DEFAULT 'open' CHECK(followed IN ('open', 'followed', 'did_not_follow')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                CHECK (settle_by >= by_date),
                CHECK ((occurred = 'occurred') = (event_id IS NOT NULL)),
                CHECK (followed = 'open' OR occurred = 'occurred'),
                UNIQUE (id, thesis_id)
            );
            CREATE INDEX IF NOT EXISTS idx_claim_catalysts_thesis ON claim_catalysts(thesis_id);

            -- A record linked to a thesis (`catalyst_id` NULL) or to one of its own catalysts, and what it
            -- says about it. `suggested` until an answer takes it in. One row per target and node: NULL is
            -- distinct to a plain UNIQUE, so the index is on the target with '' in place of NULL.
            CREATE TABLE IF NOT EXISTS claim_evidence (
                thesis_id TEXT NOT NULL REFERENCES claim_theses(id) ON DELETE CASCADE,
                catalyst_id TEXT,
                node_id TEXT NOT NULL REFERENCES nodes(id),
                polarity TEXT NOT NULL CHECK(polarity IN ('supports', 'contradicts')),
                basis TEXT NOT NULL CHECK(basis IN ('suggested', 'confirmed')),
                FOREIGN KEY (catalyst_id, thesis_id) REFERENCES claim_catalysts(id, thesis_id) ON DELETE CASCADE
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_claim_evidence_target
                ON claim_evidence(thesis_id, COALESCE(catalyst_id, ''), node_id);
            CREATE INDEX IF NOT EXISTS idx_claim_evidence_catalyst ON claim_evidence(catalyst_id, thesis_id);
            CREATE INDEX IF NOT EXISTS idx_claim_evidence_node ON claim_evidence(node_id);
            """
        )
        _add_missing_columns(conn)
    _rebuild_old_entity_lists(conn)


class LegacyClaimRowsError(RuntimeError):
    """The database holds claim rows in an old shape that the current claim tables can't keep."""


# Every claim table any shape had, children first.
_CLAIM_TABLES = (
    "claim_evidence", "claim_history", "claim_links", "claim_drivers", "claim_predictions", "claim_catalysts",
    "claim_memberships", "claim_theses",
)
# A column only an old shape's table has: Phase 1 (theme-catalysts-phase-1) hung memberships off shared
# theses, and the prediction shape (catalyst-resolution) hung drivers off predictions.
_OLD_CLAIM_COLUMNS = (
    ("claim_memberships", "thesis_id"), ("claim_catalysts", "membership_id"), ("claim_predictions", "catalyst_id"),
    ("claim_predictions", "thesis_id"), ("claim_drivers", "prediction_id"), ("claim_links", "event_id"),
    ("claim_history", "thesis_id"),
)
# A column an old shape's table lacks: every thesis before `sentiment`, and the one-event catalysts (catalyst-demo).
_NEW_CLAIM_COLUMNS = (("claim_theses", "sentiment"), ("claim_catalysts", "settle_by"))


def _drop_empty_old_claims(conn: sqlite3.Connection) -> None:
    """Drop claim tables of an old shape so `init_schema` creates the current ones.

    Refuses, dropping nothing, when any claim table holds a row: an old claim can't be reshaped
    without a human deciding what it claims."""
    tables = {str(r[0]) for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    columns = {table: {str(r[1]) for r in conn.execute(f"PRAGMA table_info({table})")}
               for table in _CLAIM_TABLES if table in tables}
    old = any(column in columns.get(table, ()) for table, column in _OLD_CLAIM_COLUMNS) or any(
        table in columns and column not in columns[table] for table, column in _NEW_CLAIM_COLUMNS
    )
    if not old:
        return
    held = [table for table in columns if conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()]  # noqa: S608
    if held:
        raise LegacyClaimRowsError(
            f"This database holds claim rows of an older shape ({', '.join(held)}) that the current claim "
            "tables can't keep. Export and delete them, then reopen it."
        )
    with conn:
        for table in columns:
            conn.execute(f"DROP TABLE {table}")


def _rebuild_old_entity_lists(conn: sqlite3.Connection) -> None:
    """Record the entity list of each note ingested before lists were recorded, from the entity ends
    of its own non-synthesized edges and its held edges. One transaction, so a failure leaves every
    such note as it was; a recorded list is never touched."""
    if conn.execute("SELECT 1 FROM ingestion_log WHERE entities_recorded = 0 LIMIT 1").fetchone() is None:
        return
    conn.execute("BEGIN IMMEDIATE")
    with conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO note_entities (doc_id, entity_id)
            SELECT l.doc_id, n.id FROM ingestion_log l
            JOIN (
                SELECT source_doc_id, from_id, to_id FROM edges
                WHERE json_extract(facets_json, '$.basis') IS NOT 'synthesized'
                UNION ALL SELECT source_doc_id, from_id, to_id FROM pending_edges
            ) e ON e.source_doc_id = l.doc_id
            JOIN nodes n ON n.id IN (e.from_id, e.to_id) AND n.node_type = 'entity'
            WHERE l.entities_recorded = 0
            """
        )
        conn.execute("UPDATE ingestion_log SET entities_recorded = 1 WHERE entities_recorded = 0")


# Columns added after a table first shipped: (table, column, SQL type).
_ADDED_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("ingestion_log", "size", "INTEGER"),
    ("ingestion_log", "mtime_ns", "INTEGER"),
    ("ingestion_log", "entities_recorded", "INTEGER NOT NULL DEFAULT 0"),
    # An ingested note is final: `changed` when its file's content no longer matches the recorded
    # extraction, `missing` when its file is gone. The recorded facts stay either way.
    ("ingestion_log", "disk_state", "TEXT NOT NULL DEFAULT 'current'"),
    # The one exact day the note's text gives as its own, set when it is first logged. Earlier notes have none.
    ("ingestion_log", "publish_date", "TEXT"),
    # A prediction's measurable test, set when the catalyst is added. Its first five parts are stored together or
    # not at all, and a currency, NULL for a percent, only with them.
    ("claim_catalysts", "metric", "TEXT"),
    ("claim_catalysts", "period_start", "TEXT"),
    ("claim_catalysts", "period_end", "TEXT"),
    ("claim_catalysts", "operator", "TEXT CHECK(operator IN ('above', 'at_least', 'below', 'at_most'))"),
    ("claim_catalysts", "threshold", "REAL CHECK((metric IS NULL) + (period_start IS NULL) + (period_end IS NULL) "
     "+ (operator IS NULL) + (threshold IS NULL) IN (0, 5))"),
    ("claim_catalysts", "currency", "TEXT CHECK(currency IS NULL OR metric IS NOT NULL)"),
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
