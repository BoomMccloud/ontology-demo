# Storage

Persistence for the ontology in one SQLite file (`ontology.db`) with the
`sqlite-vec` extension for embeddings. It's a package with two layers.

## Files

- `src/stock_ontology/db/__init__.py` re-exports the public names. Import from
  `stock_ontology.db`, never from the submodules.
- `src/stock_ontology/db/schema.py` is the schema layer.
- `src/stock_ontology/db/storage.py` is the storage layer.
- `src/stock_ontology/db/jobs.py` and `src/stock_ontology/db/claims.py` hold the
  job and claim row stores that `OntologyDB` exposes as `jobs` and `claims`.

## Schema layer (`db/schema.py`)

Pure definitions. Nothing here opens a connection.

- `init_schema(conn, embedding_dim)` creates the tables and indexes:
  `nodes`, `edges`, `node_vectors` (a `vec0` virtual table, cosine distance),
  `ingestion_log`, `note_entities` (current document-to-canonical-entity
  membership), `db_metadata`, `node_lookup` (casefolded names and
  aliases, for exact-match resolution), `jobs` (kind, target and revision,
  priority, state, stage, attempts, next attempt time, claim ID, lease expiry,
  payload, the consensus revisions a job waits for, result, and a short error),
  `consensus_refresh` (one row per company: target and completed evidence
  revision and `pending`, `failed`, or `current`), and `pending_edges` (extracted edges
  whose relation the registry does not map, or whose endpoints it does not allow: from_id, to_id, the raw relation,
  facets, source_doc_id, created_at; rows cascade when an endpoint node is
  deleted; `merge_node_into` repoints them to the survivor and drops self-loops). It then adds columns that shipped
  later, listed in `_ADDED_COLUMNS`. It also creates the claim tables, which
  sit outside the ontology: `claim_theses` (a thesis statement for one company
  node under one theme node, with that company's `status` `candidate`, `in`,
  or `out` and a reason; no uniqueness rule on theme and company),
  `claim_predictions` (any number per thesis: the `outcome` to watch, its
  by-date, `polarity` `support` or `detract`, a `reason`, and a `verdict` of
  `open`, `happened` or `did_not_happen`; a CHECK keeps exactly one of
  `event_id`, the event that showed it, and `decided_on`, the analyst's
  decision date, set once it is graded), `claim_drivers` (any number per
  prediction, including none: the `event` to watch, its by-date, `effect`
  `more_likely` or `less_likely`, a `reason`, and a `verdict` of `open`,
  `occurred` or `did_not_occur`; a CHECK keeps `event_id` set exactly when it
  occurred), `claim_links` and `claim_history` (below). Claim rows point at
  `nodes` by ID and no ontology table
  refers to them. A database holding an old claim shape, recognized by a
  column only that shape has (Phase 1's memberships and shared theses, or the
  one-event `claim_catalysts`), has
  its claim tables dropped and recreated on a writable open when they are all
  empty; when any holds a row, the open raises `LegacyClaimRowsError` and drops
  nothing. Only the worker's claim jobs write
  them; ingestion and repair never read them, except that `merge_node_into`
  repoints them. A node a claim points at can't be deleted. Last, it rebuilds the
  entity list of each note logged before lists were recorded
  (`ingestion_log.entities_recorded = 0`) from the entity ends of the note's own
  non-synthesized edges and its `pending_edges`, then sets the flag, all in one
  transaction that rolls back on failure. An entity such a note named without an
  edge is not recovered; someone adds it in the reader. A recorded list, even an
  empty one, is never touched. `init_schema`
  is idempotent, so old databases upgrade on open.
- `row_to_node`, `row_to_edge`, `node_to_dict` map between SQLite rows and the
  `Node` / `Edge` models.
- `merge_edge_facets` and `reconcile_sentiment` define how two facet dicts
  combine when edges are deduplicated. Opposing sentiments become `mixed`.
- Relation groupings used by queries: `THEME_EXPOSURE_RELATIONS`.
  `SIGNAL_CATEGORY_ALIASES` is re-exported from `vocab.py`.

Change this layer when the shape of the data changes: a new column, a new
table, a new facet merge rule. A column added to an existing table goes in
`_ADDED_COLUMNS` so older databases get it too.

## Storage layer (`db/storage.py`)

`OntologyDB` owns the connection and every read and write.

- Opening: `OntologyDB(path, embedding_dim=768, read_only=False, registry=None)`.
  With `read_only=True` it sets `PRAGMA query_only = ON`, so SQLite itself
  rejects writes. Writable connections use WAL, call `init_schema`, and backfill
  `node_lookup` if any node lacks rows there. Every connection waits up to 10
  seconds for the write lock (`busy_timeout`). A write transaction on a
  connection opened before the applied registry changed raises
  `RegistryChangedError` (a `FacetSchemaError`); reopen and retry.
- Claims: `OntologyDB.claims` is a `ClaimStore` (`db/claims.py`) on the same
  connection. Writes (`add_theses`, `edit_thesis`, `remove_thesis`,
  `add_prediction`, `edit_prediction`, `remove_prediction`, `add_driver`,
  `edit_driver`, `remove_driver`, and the resolution
  writes `add_links`, `set_link_state`, `set_driver_verdict`,
  `set_outcome_verdict`,
  `move_thesis` and `record`) run only in the worker's claim, suggestion and
  window jobs. `add_theses` writes one thesis per company in one transaction.
  Verdicts are set only by accepting a suggested link (`claim.link.accept`), by
  the analyst's decision on a passed outcome (`claim.outcome.decide`), or, for a
  driver, by the window pass (`catalyst.window`); adds and edits never set them.
  `claim_links` holds each suggested event for exactly one target, a driver
  (role `occurred`) or a prediction's outcome (role `happened` or
  `did_not_happen`), by CHECK (`event_id` and
  optional `same_as_event_id` reference `nodes`;
  state `suggested`, `accepted` or `rejected`; one row per
  target, event and role). `claim_history` holds a thesis's dated changes, each
  naming its prediction (none on a direct status edit) and, when about one, its
  driver,
  stamped with the worker's clock and ordered by time, then write order.
  Removing a thesis cascades to its predictions, their drivers and links, and
  its history.
  Reads (`get_thesis`, `list_theses`, `company_theses`, each with its
  `predictions` and their `drivers`, `get_prediction`, `get_driver`,
  `covered_company_ids`, `company_predictions`,
  `overdue_drivers`, `get_link`, `thesis_links`, `prediction_links`,
  `event_repeats`,
  `thesis_history`, `note_event_ids` and `about_pairs`) work on read-only and
  older databases. `merge_node_into` calls `repoint_node`, which moves every
  thesis on a merged theme or company, with its predictions, to the survivor,
  and repoints a verdict's `event_id` and a link's `event_id` and
  `same_as_event_id` (where both nodes hold a link for one target and role,
  one row stays, an accepted one if any); the survivor may then hold two
  theses with the same wording. A linked event can't be deleted, and an
  ingested note's events are never removed.
- Jobs: `OntologyDB.jobs` is a `JobStore` (`db/jobs.py`) on the same
  connection, so job state commits with the graph writes it describes.
  `claim(now, lease_seconds)` takes the most urgent due job or reclaims one
  whose lease expired, with a new claim ID. `check_claim` inside a commit
  refuses a lost or expired claim and extends the lease. `mark_consensus_pending`,
  `complete_consensus`, and `fail_consensus` keep `consensus_refresh`. Reads work
  on read-only and older databases without these tables.
- Facet schema: `upsert_node`, `upsert_edge` (both the insert and the merge
  path), and `update_edge` pass facets through `registry.check_facets` and
  refuse a missing required facet, a wrong kind or an enum outside its
  vocabulary with `FacetSchemaError`. `upsert_node` also refuses a `name` or
  `summary` over the registry's `metadata_max_length`, and `upsert_edge` and
  `update_edge` refuse a relation the registry does not map;
  `upsert_consensus_view` writes through `upsert_node` and `upsert_edge`.
  `merge_node_into` writes no facets.
  Enforcement is on with the default registry too, so a DB opened without a
  registry enforces the shipped schema.
- Registry state: `db_metadata` records the applied registry definitions, full
  revision, and facet schema stamp. Ordinary opens select the applied registry
  when one is recorded. A fresh database can start with the supplied registry.
  An existing database with a mismatched legacy schema stamp requires explicit
  adoption. Writable opens do not migrate stored ontology rows to a new registry.
  The approved rollout validates rows before recording the revision and stamp
  in the same transaction.

- Writes: `upsert_node`, `upsert_edge` (mapped relation stored through
  `normalize_relation_name`), `insert_pending_edge` (an unmapped relation,
  stored raw in `pending_edges`), `upsert_consensus_view`,
  `delete_document_artifacts` (also clears that note's pending edges),
  `relink_document`, `replace_node_embeddings`,
  `rebuild_node_lookup`, the `ingestion_log` methods, and `set_metadata`.
- Repair writes: `update_edge` (also normalizes the relation), `merge_node_into` (also repoints claims; returns the
  self-loops it dropped), `delete_edges`, `delete_pending_edges`, plus the
  `list_artifact_doc_ids` (pending edges included) and `count_document_artifacts` lookups.
- Lookups: `get_node`, `get_nodes`, `find_by_name_or_alias`,
  `find_nodes_mentioned_in`, `list_nodes`, `list_all_nodes`,
  `get_incident_edges`, `list_edges_with_endpoints`,
  `list_pending_edges_with_endpoints` (empty on an older read-only DB without
  the table), `get_entity_consensus`.
- Search: `vector_search` (sqlite-vec) and `keyword_search`. The web search
  page and the agent's `search_nodes` tool reach them through the shared
  search in [search.md](search.md).
- Graph queries: `get_entity_overview`, `query_entity_signals`, `traverse_bfs`,
  `find_theme_companies`. These canonicalize edges through the registry, which
  is why `OntologyDB` takes one.
- Stats for the UI: `get_stats`, `get_doc_node_counts`,
  `get_entity_document_links`, `get_edge_schema_summary`,
  `get_node_edge_counts`, `get_entity_connected_nodes`, `list_recent_edges`.

Stored enum facets and relation names are canonical, so queries compare them
directly. `query_entity_signals` parses its filter input and matches items with
the shared `vocab` filter functions.

Change this layer when you need a new query or a faster one.

## Depends on

[ontology.md](ontology.md) for the models and for `OntologyRegistry` and
`CanonicalEdgeResult`.

## Used by

The pipeline, agent, services, worker, web app, governance, and CLI. Only the
worker opens it writable (and the rollout preview's disposable copy).

No other module may touch SQLite directly. `tests/test_architecture.py`
enforces that.

## Tests

`tests/test_db.py`, plus `tests/test_relationships.py` for the graph queries and
`tests/test_claims.py` for claim writes end to end.
