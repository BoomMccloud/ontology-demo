---
proposal_id: "catalyst-resolution"
state: FRAMED
witness: independent
candidate: "1861c9b @ .claude/worktrees/merge-catalysts"
---

# Proposal: Theme Catalysts Phase 2, Resolve Catalysts From News

## Proposal

Status: amended and approved by the requester on 2026-11-29. The amendment replaces one watched event per catalyst with predictions and drivers. Earlier approvals: 2026-11-28, and the same day after Audit R1 (note immutability).

### Intent

Make step 5 of the Apple hunch demo real: new data comes in and is mapped to what it confirms or breaks, gradually tipping the thesis one way or the other. This is Phase 2 of [Theme Catalysts](epics/theme-catalysts.md), "establish the feedback loop", in the shape the requester chose on 2026-11-29.

A thesis is the company's position: candidate, in or out. A prediction is a dated outcome that tests it. Each prediction has one outcome to watch and any number of drivers, which are events, including none.

The outcome supports or detracts from the thesis. Each driver says whether it makes the outcome more or less likely. Drivers are a flat list.

The outcome can be graded whether or not a driver happened, and only the outcome moves the thesis. When its date passes, the analyst decides. A driver whose date passes closes itself, a late report can reopen it, and a closed driver never blocks outcome evidence.

The agent suggests links from news events to a driver or an outcome, and the analyst confirms. One event counts once as evidence for each. Verdicts, links and status changes keep a dated history.

Don't let people edit the note. Every ingested note is final: if its file later changes on disk, the original facts stay, the note is flagged changed, and people are told to save the change as a new note. If its file is deleted, its facts stay and the note is flagged missing.

### Tentative primary claim

An analyst can record a prediction on a thesis with one dated outcome and several drivers, and after a news note is ingested can accept or reject links from its events to a driver or the outcome, and a teammate can see on the thesis which drivers happened, whether the outcome happened, the evidence and dates behind each, and the thesis's resulting status.

### Why now

Building the one-event shape first would mean redoing most of it. There is no real data to migrate.

### Known constraints

- The claim graph stays separate from the ontology: claims point into it by ID, and the ontology never refers to a claim.
- An outcome that happened moves the thesis's status automatically, as its support or detract sets, with the reason recorded. The analyst can still edit status directly.
- A prediction can have no drivers.
- The same event under several predictions counts once in each. One event may be evidence for both a driver and the outcome, and counts once in each.
- `ingest --force` skips notes already ingested.
- Any note with a completed log entry is final, including those ingested before entity membership was recorded.
- Correcting a changed note says to save a new note. The catalog shows changed and missing notes. `docs/architecture/storage.md` says what is now true.
- Reuse the link suggestion call, accept and reject, history and the window job pattern already on this branch. The immutable-notes work is already committed here, unaudited.

### Non-goals

- Sector subjects, metric outcomes and market consensus. `catalyst-variables` adds them on top.
- What-if scenarios, probabilities, calibration and competing outcomes.
- Scoring whether the thesis was right against the world (the epic's "Later" phase).
- Proposed facts, and rumor corroboration. Later proposals.
- Updating the prototype.

### Open choices

None for the product. For the demo's data only, the requester accepted one Apple prediction with three drivers making it more likely and three less. Its exact measure and date are still needed from the requester.

## Frame

Candidate: `1861c9b @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)`, the first Build, which this rerun extends. The branch holds main e54a391, merged with the requester's approval on 2026-11-29. Nothing pushed. The facts below that cite 447271d or d8568fd describe the code before that Build.

### Verified reality
- `uv run pytest -q` at 1861c9b — 777 passed, `uv run ruff check` clean, and the witness blob `6cf7bfcc` passes 20 of 20; limit: no witness ingests a news note through a scan or an `ingest` job.
- `worker.py::_run_process` at 1861c9b is the only caller of `_queue_suggestions`; `_run_ingest`, which serves the worker's scan and the operator `ingest` job, never calls it, and `pipeline.run` logs each note in its own transaction — proves a scanned note gets no suggestions, and that a queue step placed after `run` would miss the notes of a run that died partway, since a logged note is never re-read.
- `worker.py::_apply_claim` at 1861c9b: `claim.thesis.edit` calls `edit_thesis` with no `record` — proves a direct status edit has no history row.
- `uv run pytest -q` — 689 passed at d8568fd; 694 passed on the merged tree `4a573eaf`, which is exactly 447271d's tree, run from an export of it; limit: the live LLM is never called.
- `pipeline.py::_process_document` is the only production caller of `upsert_ingestion_log`, inside the transaction that writes the note's rows and always with `entity_ids`; the code before `82e32c5`, which introduced the flag, logged in that same transaction — proves every log row records a completed extraction, so `entities_recorded = 0` means old, not unfinished; limit: read for those two versions only.
- `fully_ingested` (`pipeline.py:54`) run on a copy of the repo's `ontology.db` — 0 of 10 notes final, 0 `note_entities` rows; every stored `content_hash` matches its file. So editing an old note re-extracts it and deleting one removes its facts, which is the R1 failure when a claim points at them.
- Measured on that copy: edges carrying a note's `doc_id` give 7 to 28 entities per note and reach 99 of 100 entities. The other is the sector "Advanced Semiconductor Packaging Bottleneck", which has no note edge; limit: all 10 notes lack recorded membership, so an entity a note mentioned without an edge can't be detected as missing. `.demo/ontology.db` and its seed have the same 10 notes. The server database was not inspected.
- `services/corrections.py:117`, `pipeline.py::_current_note_doc`, `web/notes/views.py:439` and `:956`, and `web/ontology/views.py:338` each require the flag; person and entity corrections also require `note_entities` rows.
- `corrections.py:118` and `web/notes/routes.py:176` refuse a changed note with "Review the latest processed version"; `NoteChangedError` holds the right wording.
- `services/notes.py::scan_notes` lists only files on disk, so the catalog has no missing note. `docs/architecture/storage.md:46` still says the flag separates complete from unknown membership.
- `db/schema.py::_drop_empty_phase_1_claims` takes any `claim_predictions` table for Phase 1 and refuses to open when it holds a row; `claim_catalysts` with `thesis_id` and `claim_links` with `catalyst_id` are today's shape, kept on open. A new table of that name breaks every second open unless detection changes.
- `worker.py::_apply_link` refuses outcome evidence until the event occurred and refuses any link on a closed catalyst; `claims.company_catalysts` does not offer closed ones; the window job closes open catalysts and leaves status alone.

### Final primary claim
- An analyst can record on a thesis a prediction with one dated outcome, supporting or detracting, and any number of drivers including none, each a dated event that makes the outcome more or less likely. After a news note is ingested, whether by Process, the worker's scan or an `ingest` job, they can accept or reject suggested links from its events to a driver or the outcome, whether or not any driver happened. A teammate sees on the thesis which drivers happened, whether the outcome happened, the evidence and dates behind each, and the resulting status. Only an outcome that happened moves the status. A passed outcome date waits for the analyst's decision; a passed driver date closes that driver, and a late report can reopen it. Every status change, by an outcome or by direct edit, keeps a dated history row with its reason.

### Routing
- Witness: `independent`
- Why: it reshapes stored claim records, changes when ingestion replaces stored facts, and writes to existing notes' records on open.
- Human-owned irreversible action: merging into or pushing `main`, deploying, and opening the real or server `ontology.db` with this code, which rewrites its old notes' records.

### Decisive witness
- Layer: worker-backed integration with a fake LLM and read-only page contexts.
- Permanent owner: `tests/test_catalyst_resolution.py`, rewritten by Proof.
- Witness: one prediction with a more-likely and a less-likely driver, and one with none. Notes are processed; suggestions appear for a driver and for an outcome; accepting a driver link changes no status; accepting an outcome link while no driver happened grades it and moves the status with a recorded reason; one event accepted as evidence for a driver and for the outcome, and repeated coverage of it, counts once in each. A pass after the dates closes the open driver, leaves the outcome open and shown as awaiting a decision, and the analyst's decision grades it. A late link reopens the closed driver. A closed driver does not block outcome evidence. The dated history lists each step in order, and `GET /thesis/{id}` shows it all. A news note first ingested by a scan, and one by an `ingest` job, each gets suggestions, once, including when that job is interrupted after the note is logged and then retried. A direct status edit adds one dated history row with its reason; an edit that leaves the status alone adds none.

### Guardrail claims
- Every note with a log entry is final, old ones included. Editing or deleting one leaves its facts, its claim links and later ingestion working, and shows the note as changed or missing in the reader and the catalog. `ingest --force` skips it. New and moved notes behave as before.
- On a writable open, an old note's entity list is rebuilt from its own non-synthesized edges and held edges, and it becomes correctable without an LLM call. Reopening changes nothing, and a recorded list is never altered. A correction on a changed note says to save a new note.
- Opening a database in the Phase 1 or the one-event claim shape gives the new shape when its claim tables are empty; with a row, it refuses and drops nothing. Reopening a database in the new shape keeps its predictions, drivers and links.

### Supporting obligations
- Replace `claim_catalysts` with predictions and drivers, and point each link at exactly one driver or one prediction's outcome, with CHECKs; driver verdict open, occurred or did not occur; outcome verdict open, happened or did not happen. Roles: `occurred` for a driver, `happened` or `did_not_happen` for an outcome. Detect old shapes by column, not by table name alone. → `tests/test_db.py`, `tests/test_claims.py`.
- Claim kinds to add, edit and remove a prediction and a driver, and one to decide an outcome, which needs a reason and is refused before its date has passed; link accept and reject keep their kinds. Add and edit never set a verdict. A decision of happened moves the status as a link does. → `tests/test_ontology_mutations.py`, `tests/test_worker.py`.
- Suggestions offer every driver and outcome of the company's predictions, closed drivers included, so a late report can reopen one. A driver suggestion and an outcome suggestion on one event are separate. No call is made for a company with no prediction. → `tests/test_llm_router.py` keeps the fallback.
- Each newly ingested note is offered once on every path: the suggestion job is queued so that a run that dies after logging a note still gets it offered, with an ID of its own per note. A note already logged is not offered again by a scan, `--force`, or a reopen. A failing suggestion never fails the ingesting job. → `tests/test_worker.py`.
- `claim.thesis.edit` records a status row, naming no prediction, when the status changes. → `tests/test_worker.py`.
- The window job closes open drivers only.
- Event merge repoints links for both targets and keeps an accepted duplicate; deleting a linked event stays refused.
- The theme, company and thesis pages show predictions with their drivers, in six languages.
- `fully_ingested` means a log entry exists; the open-time rebuild sets the flag, in one transaction per open, idempotently.
- The catalog lists a missing note from the ingestion log. → `tests/test_web_notes.py`, `tests/test_i18n.py`.
- `repair` still leaves changed and missing notes' facts alone.
- Docs: README constraints, `docs/architecture/{README,pipeline,storage,web}.md`, and the Phase 2 text of `docs/proposals/epics/theme-catalysts.md`.
- New behavior gets its unit test before its code.

### Allowed scope
- Reuse: `ClaimStore` (links, history, repoint), the suggestion job, `suggest_catalyst_links` with its router fallback, `_apply_link`, the window job, `claims.js`, the note state from 4698473, `_add_missing_columns`' open-time step, and `NoteChangedError`'s wording.
- Cheaper alternative: a drivers table hung off today's `claim_catalysts`, keeping its two verdicts; rejected because `followed` requires `occurred` by CHECK and by worker rule, and the outcome must be gradable with no driver. For old notes, deleting `ontology.db` and re-ingesting was cheaper in code; the requester chose rebuilding the lists.
- Include: `db/{schema,claims,storage,jobs}.py`, `services/{processing,corrections,notes}.py`, `worker.py`, `pipeline.py`, `models.py`, `llm/{base,router,prompts}.py`, `web/research/*`, `web/notes/*`, `web/ontology/views.py`, `web/templates/{thesis,theme,catalog}.html`, `web/templates/partials/{section_theses,note_reader}.html`, `web/static/claims.js`, `locales/*`, the tests of each, and the docs above.
- Exclude/protect: sector subjects, metric outcomes and consensus; extraction prompts and consensus synthesis; the `catalyst` event type and registry; `save_pasted_note`; the prototypes; `.demo/` and every live database; merging or pushing `main`.

### Invariants changed
Authority is the approved Proposal. Entries marked (4698473) are already rewritten on this branch, unaudited.
- `README.md:194` claim reshape and `tests/test_claims.py:390`, `:406` — today: Phase 1 shape only, and no `claim_predictions` table exists after open; after: the same empty-or-refuse rule also covers the one-event shape, and the new shape may use that name.
- `tests/test_claims.py:151`, `:279`; `tests/test_db.py:1579`-`:1695` claim cases and the link, history and repoint cases; `tests/test_ontology_mutations.py:695`-`:1062` claim cases; `tests/test_worker.py:422` declared kinds and `:1187` claim cases; `tests/test_i18n.py` thesis rendering; `tests/test_llm_router.py` suggestion fallback — today: catalysts with `occurred` and `followed`; after: predictions with drivers.
- `tests/test_catalyst_resolution.py` (blob `27cf3fac`) — today: the one-event shape; after: rewritten by Proof, keeping the immutable-note witnesses' assertions in the new shape, then amended for this rerun. Its protection ended when the Proposal changed.
- `README.md:155`, `:158` and `tests/test_pipeline.py::test_a_note_whose_extraction_never_completed_still_ingests_when_its_file_changes` (4698473) — today: a log row with the flag unset is unfinished and re-extracted; after: any log row is final, and an unfinished extraction leaves no row.
- `tests/test_canonical_vocabulary.py:267`, `tests/test_official_facets.py:676`, `tests/test_db.py:956` and `tests/test_relationships.py:817` (4698473), which unset the flag to force re-extraction — today: the flag makes a note re-extractable; after: they need a setup that does not depend on it.
- `tests/test_web_notes.py::test_note_reader_and_ontology_page_judge_a_relationship_correction_alike[note-changed]` — today: a changed note is refused with `service_error.stale_source_note`; after: with a message to save a new note. `::test_note_reader_refuses_a_relationship_correction_for_an_older_revision` covers an unchanged file and stays as it is.
- `README.md:155` clear-then-write, the `doc_id` rule, and the extraction-is-current rule (4698473) — today on main: a changed note is cleared and re-extracted; after: that applies only before its first complete processing.
- `cli.py` `--force` help (4698473) — today on main: re-ingests everything; after: re-reads only notes with no log entry.
- `tests/test_db.py:956` (4698473) — today on main: `--force` re-extracts all and deletion removes; after: both keep the facts.
- `tests/test_pipeline.py:429`, `:1759`, `:2028`, `:2217`, `:2436`, `:2541`; `tests/test_relationships.py:817`; `tests/test_web_notes.py:384` (4698473) — today on main: an edit re-extracts and a delete removes; after: both keep the original facts and say so.
- `docs/architecture/storage.md:46` — today: the flag separates complete from unknown membership; after: old membership is rebuilt on open.

### Decisions required
- None. The requester settled the one decision on 2026-11-29: old notes' entity lists are rebuilt from their edges on the next writable open, with the one unreachable sector left for someone to add.

## Proof

## Build

## Audit

## Revisions

### R1 — 2026-11-28 — "the `process` job's ingestion writes" protected by Frame
- Verdict: REVISE — editing or deleting a processed note whose events carry claim links fails on the no-cascade `claim_links.event_id` foreign key; the `process` job retries forever and a deleted note blocks every later scan.
- Changed: `docs/proposals/catalyst-resolution.md` Proposal — the requester made every ingested note immutable and a deleted note keep its facts, so linked events are never removed by note changes; Frame, Proof, Build and Audit rerun from that.
- Re-audit: pending at the time of this entry; the next Audit section records it.

### R2 — 2026-11-29 — "after a news note is ingested" in the primary claim, and the Proposal's dated history of status changes
- Verdict: REVISE — suggestions follow only a `process` job, so a note ingested by the worker's scan or an `ingest` job gets none, and a direct status edit through `claim.thesis.edit` leaves no dated history row.
- Changed: `docs/proposals/catalyst-resolution.md` Frame — the claim names every ingestion path and direct status edits, as the Proposal words them; Proof, Build and Audit rerun from that. First rerun of the 2026-11-29 go-ahead.
- Re-audit: pending at the time of this entry; the next Audit section records it.
