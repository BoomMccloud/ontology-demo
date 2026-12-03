# Data processing pipeline

Turns research notes into graph rows. The worker runs it for every job that
changes the graph.

## Files

- `src/stock_ontology/pipeline.py`
- `src/stock_ontology/observations.py` reads an Observation's number, currency and
  period from the note's words.
- `src/stock_ontology/llm/prompts.py` holds the extraction and consensus
  prompts the pipeline sends through the LLM layer.

## Flow

The reader's Process action queues a `process` job, and the worker calls
`process_note` for that source. It reuses the batch extraction transaction and
records entity membership with the note's edges and content hash. Reader
corrections are jobs too: they validate and update that note's membership or
edges through ingestion, then refresh affected consensus. A correction that only
adds, changes or removes an event replacement (an event to event `SUPERSEDES`)
affects none.

An ingested note is final. Its log entry is written in the transaction that
writes its rows, so an entry means a completed extraction, and an unfinished
one leaves none. The entry also holds the note's publish date, set once: the
one exact day given by the passage the extraction names in `published_text`
(`dates.published_day`), or empty. A refused passage is counted in
`invalid_facets_dropped` as `publish_date` and repeats nothing. A note with an entry
is never re-extracted or removed, because matched events and evidence point at
its nodes. When its file changes, `process_note` and `run` keep its facts and record
`ingestion_log.disk_state = 'changed'` with the file's size and mtime. When
its file is gone, `run` keeps its facts and log entry and records `missing`.
`services.notes.has_changes` stops reporting either, so scans don't loop, and
`repair` never treats their artifacts as orphans. A correction on a changed
note refuses with `NoteChangedError` (or, reviewed before queueing,
`service_error.note_changed`), which says to save the change as a new note.

Every transaction that changes evidence advances the affected companies'
`consensus_refresh` revisions in the same transaction (`_evidence_changed`),
so a rollback queues none, and calls `commit_check` with those revisions. The
worker sets `commit_check` to refuse a lost or expired job claim. The
transaction that logs a new note also calls `note_logged`, on every path; the
worker sets it to queue the note's evidence suggestions.

`IngestionPipeline.run(force=False, rebuild_consensus=False)` does this. A note
with a log entry is final under `force` too, so `force` reads no more than a
plain run.

1. Scan `ONTOLOGY_DATA_DIR` recursively for `.md` and `.txt` files
   (`SUPPORTED_EXTENSIONS`, defined in `config.py`), skipping hidden paths.
2. Compare against `ingestion_log`. Files whose size and mtime match are
   skipped without being read. The rest are read and hashed. A moved file
   whose hash uniquely matches a vanished one is relinked to its new path
   (`relink_document`) instead of re-extracted, and is `current` again. A
   removed or changed note keeps its rows and is
   recorded `missing` or `changed` (`files_missing`, `files_changed`).
3. For each new note, run three ordered extractions through
   `LLMClient.extract_stage`, each with a catalog of existing nodes. The catalog
   lists nodes named in the note first (`find_nodes_mentioned_in`), then
   recent ones.
   - `entities`: entities, themes, and `WORKS_AT`, `OWNS`, `BUY`, `COMPETE`
     and `EXPOSED_TO` edges. Only this run creates entities and themes.
   - `events`: events and their edges, linked to the resolved entities and themes,
     the numbers stated for the applied registry's metrics, which the catalog
     lists, and the passage that gives the note's own publish date.
   - `views`: views and their edges, linked to everything resolved so far.

   Each run's output schema only allows the node types it owns, and only the
   event run's has `observations` and `published_text`. A run's new temp IDs are namespaced so runs
   cannot collide. A refused write repeats the
   run that owns the item and every later run, up to `MAX_EXTRACTION_ATTEMPTS`
   for the note. `IngestReport.extraction_retries` counts these by run, and
   `unresolved_edge_refs` counts edges whose endpoint matched no node. A client
   without `extract_stage` makes one `extract_document` call.
4. Resolve each extracted entity or theme to an existing node only by exact
   ID, name, or alias, or by the registry mapping it to the same official
   company (ticker, name, alias) or theme; otherwise create a new node.
   Embedding similarity never merges nodes. New and changed nodes are embedded
   in one batch per note.
5. Canonicalize edges through the registry and write nodes, edges, and
   embeddings inside one transaction per document. The same transaction adds
   the note's Observations: each extracted number that
   `observations.read_observation` finds in the note's words, for a registry
   company, a listed metric and a period. It stores the whole line those words
   stand in. A refused number is counted in
   `invalid_facets_dropped` as `observations` and repeats nothing. Correcting a
   note's company moves or removes that note's Observations for it.
6. Rebuild the `consensus` view for every company the note touched, through
   `LLMClient.synthesize_consensus`. It gets no `pm_view`, no theme reached only
   through one, and no earlier consensus. Synthesis and its embedding run outside
   any write transaction. The result publishes only if the company's refresh
   revision is unchanged (otherwise `StaleConsensusError`), and the published
   revision is recorded with it. A failed refresh keeps the previous consensus
   and marks the refresh `failed`.

The evidence suggestions a logged note queues are C6 links (see
[claims.md](claims.md)). Nothing suggests C4 event matches yet, so people match
events by hand.

`watch(interval_seconds)` reruns `run` on a timer; the CLI's `watch` now runs
the worker loop instead. `reembed_all_nodes`
rebuilds every embedding, for example after switching embedding models.
`reembed_nodes(db, llm, ids)` refreshes a few, which the CLI uses after
`repair` merges duplicates. It lives here, not in governance, because
governance may not import the LLM layer.

Folder names don't decide which company a note is about. The note's relative
path is stored as provenance in `facets.source`.

## Corrections

A correction changes only what extraction wrote, never a `synthesized` edge.

- **Relationship correction**: add, change or delete an `extracted` edge. The
  endpoints and relation must be ones the registry allows, for example a
  `SUPPORTS` or `CONTRADICTS` onto a `view:rumor`, or an `EXPOSED_TO.sentiment`.
  A PM can add and remove an event `SUPERSEDES` mark, in the newer event's note.
  An event can't replace itself, and replacements can't form a loop. A PM can set
  or clear the `period` of a `BUY`, `COMPETE`, `OWNS` or `WORKS_AT` edge.
- **Person correction**: set an `entity:person`'s `accuracy` (`high`, `medium` or
  `low`), `role` and `organization`. Accuracy is never set on a source document
  or an institution.

## Depends on

[ontology.md](ontology.md) (models and registry), [storage.md](storage.md),
and [llm.md](llm.md).

## Used by

The worker (`worker.py`) for every job kind, including `reembed_nodes` after a
`repair --reembed`.

## Tests

`tests/test_pipeline.py`, with fake LLM clients.
