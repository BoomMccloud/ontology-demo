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
  `ingestion_log` (one row per note, with its publish date, set when the row is
  first written and empty for notes logged before it), `note_entities` (current document-to-canonical-entity
  membership), `observations` (the actual, guidance and street-estimate numbers
  notes state for a listed metric, each with its company, note, period, currency
  and words; outside the ontology, so no edge, search or agent query
  reads it, and no claim points at it: the company page shows them, and the thesis
  page shows a prediction's measurable test its actuals; removed with its note's artifacts, or when its company is removed from
  the note, and repointed by a merge or a note's relink), `db_metadata`, `node_lookup` (casefolded names and
  aliases, for exact-match resolution), `jobs` (kind, target and revision,
  priority, state, stage, attempts, next attempt time, claim ID, lease expiry,
  payload, the consensus revisions a job waits for, result, and a short error),
  `consensus_refresh` (one row per company: target and completed evidence
  revision and `pending`, `failed`, or `current`), and `pending_edges` (extracted edges
  whose relation the registry does not map, or whose endpoints it does not allow: from_id, to_id, the raw relation,
  facets, source_doc_id, created_at; rows cascade when an endpoint node is
  deleted; `merge_node_into` repoints them to the survivor and drops self-loops). It then adds columns that shipped
  later, listed in `_ADDED_COLUMNS`. It also creates the claim tables, which
  sit outside the ontology (their rules are in [claims.md](claims.md)): `claim_theses` (a thesis statement for one company
  node under one theme node, with the `sentiment` the PM gave it, `positive` or
  `negative`, its `status` `open`, `accept` or `reject` and a
  `reason`, required by CHECK once settled; no uniqueness rule on theme and
  company), `claim_catalysts` (any number per thesis: the `event` to watch and its
  `by_date`, the `outcome` we predict and its `settle_by`, not before `by_date`,
  `polarity` `support` or `detract`, a `reason`, an optional measurable test
  (`metric`, `period_start`, `period_end`, `operator` and `threshold`, all or none
  by CHECK, with a `currency` for money; added columns that old rows leave NULL and
  nothing updates), and two verdicts, `occurred` and
  `followed`; CHECKs keep `event_id` set exactly when it occurred and `followed`
  `open` until then), and `claim_evidence` (a record linked to a thesis or to one
  of its own catalysts, with a `polarity` and a `basis`; below). Claim rows point
  at `nodes` by ID and no ontology table refers to them. A database holding an old
  claim shape, recognized by a column only that shape has or lacks (Phase 1's
  memberships and shared theses, the one-event catalysts without `settle_by`, or
  predictions with drivers), has
  its claim tables dropped and recreated on a writable open when they are all
  empty; when any holds a row, the open raises `LegacyClaimRowsError` and drops
  nothing. Only the worker's claim and suggestion
  jobs write them; ingestion and repair never read them, except that `merge_node_into`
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
  connection. Writes (`add_theses`, `reword_thesis`, `set_thesis_status`,
  `remove_thesis`, `add_catalyst`, `remove_catalyst`, `set_occurred`,
  `set_followed`, `add_evidence`, `record_evidence`, `confirm_evidence` and
  `remove_evidence`) run only in the worker's claim and suggestion jobs and take
  its clock's timestamp. `add_theses` writes one thesis per company in one
  transaction. `claim_evidence` (thesis_id, catalyst_id or NULL for the thesis
  itself, node_id, `polarity` `supports` or `contradicts`, `basis` `suggested` or
  `confirmed`) has no ID: a unique index on the thesis, `COALESCE(catalyst_id,
  '')` and the node keeps one row per target and node, and a composite foreign
  key keeps a catalyst's evidence under that catalyst's thesis. Removing a thesis
  or a catalyst cascades to its evidence. `trigger_events` and `evidence_records`
  hold the two rules for which records can be chosen; `match_events` and
  `target_records` apply them to one catalyst or target, for the job that checks
  an answer and the thesis page that offers it. Reads (`get_thesis`, `list_theses`,
  `company_theses` and `open_theses`, each thesis with its `catalysts` and
  `evidence`, `get_catalyst`, `get_evidence`, `covered_company_ids`,
  `note_record_ids` and `about_pairs`) work on read-only and older databases.
  `merge_node_into` calls `repoint_node`, which moves every thesis on a merged
  theme or company, with its catalysts, to the survivor, and repoints matched
  events and evidence (where both nodes are linked to one target, one row stays, a
  confirmed one if any); the survivor may then hold two theses with the same
  wording. A linked node can't be deleted, and an ingested note's records are
  never removed.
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
  `delete_document_artifacts` (also clears that note's pending edges and
  Observations), `insert_observation`, `relink_document`, `replace_node_embeddings`,
  `rebuild_node_lookup`, the `ingestion_log` methods, and `set_metadata`.
- Repair writes: `update_edge` (also normalizes the relation), `merge_node_into` (also repoints claims and Observations; returns the
  self-loops it dropped), `delete_edges`, `delete_pending_edges`, plus the
  `list_artifact_doc_ids` (pending edges and Observations included) and `count_document_artifacts` lookups.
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
