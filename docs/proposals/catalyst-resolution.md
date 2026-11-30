---
proposal_id: "catalyst-resolution"
state: ACCEPTED
witness: independent
candidate: "6c9af90 @ .claude/worktrees/merge-catalysts"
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

Candidate: `bc1dc02` (tree `541b1afed6671ffbc2bd40bed56321ab409592ee`; code tree equals the first Build, `1861c9b`), with only `tests/test_catalyst_resolution.py` amended.

**Protected witness**

The module docstring of `tests/test_catalyst_resolution.py` fixes the interface where Frame names none. All tests use a fake LLM. Against blob `6cf7bfcc` this rerun adds two tests, their helpers and a fake worker death, and updates the docstring. No existing assertion changed. One existing fixture line changed: the fake now tolerates a repeat whose earlier event it has not seen, so the order of suggestion jobs is not dictated.

New in this rerun:

- Primary claim (every ingestion path) — `tests/test_catalyst_resolution.py` / `test_a_note_first_ingested_on_any_path_gets_its_suggestions_once` (7 cases)
  - Defect and boundary: only a `process` job leads to suggestions, so a scanned or `ingest`ed note gets none; notes folder and worker scan or operator job to LLM to claim rows to the thesis page.
  - Assertion: a note first ingested by a scan, and by an `ingest` job, gets exactly its scripted suggestions on its drivers and outcomes, shown on the thesis page. Each event is offered in exactly one call. The same holds when the worker dies after the note is logged, during consensus or during the next note's extraction, and a later worker retries. A later scan, `--force` ingest, reopen and scan make no further call. A note logged before any prediction existed is never offered. An accepted suggestion grades its outcome and moves the status. Proves the ingestion half of the claim; limit: the death is a `BaseException` from the fake LLM, not a killed process; a lost lease and a death inside the suggestion job are not tested. A note the interrupted job never reached may wait for the next scan, which the case runs.
  - The `process-dies-in-consensus` case passes today. It is a regression guard.
- Primary claim (status changes) — same file / `test_a_direct_status_edit_adds_one_dated_history_row_and_other_edits_add_none`
  - Defect and boundary: `claim.thesis.edit` overwrites status and reason with no history; claim job to history rows to the thesis page.
  - Assertion: after an outcome moved the status, three direct edits (`out`, `candidate`, `in`) each add exactly one status row that names no prediction or driver, with the edit's reason in its detail and the worker clock's time. Wording, reason and whole-form edits with the status unchanged add none. The page shows every edit's reason. Proves the direct-edit half; limit: an edit without its own reason is not tested.

Unchanged:

- Primary claim (news to thesis) — same file / `test_news_links_grade_drivers_and_outcomes_and_only_an_outcome_that_happened_moves_the_thesis`
  - Defect and boundary: there were no predictions or drivers, and the outcome needed its one event first; worker to LLM to claim rows to read-only context and `GET /thesis/{id}`.
  - Assertion: every driver and outcome of the note's company is offered and no other's; driver and outcome links on one event are separate; a driver moves no status; an outcome is graded while no driver happened and moves status with a reason, `in` for support and `out` for detract; one event counts once in a driver, its outcome and a second prediction with no driver; repeats, and repeats of repeats, add nothing; the history is exact and ordered; claim jobs leave the ontology unchanged. Limit: no live LLM or browser, and page state is checked by markers and data text, not translated wording.
- Primary claim (dates and decisions) — same file / `test_a_passed_driver_date_closes_the_driver_and_a_passed_outcome_date_waits_for_the_analyst`
  - Defect and boundary: the window closed the whole catalyst and blocked later evidence; worker clock and window job to claim rows to thesis page.
  - Assertion: an early decision is refused; only overdue open drivers close; a passed outcome waits; a closed driver is still offered, and its late link sets `occurred`; a closed driver does not block outcome evidence; a decision needs a reason, and only happened moves status. Limit: the late event is dated inside the driver's window, and the exact by-date day is not tested.
- Ingestion is unaffected by suggestions — same file / `test_ingestion_and_consensus_are_unchanged_when_suggesting_fails_or_has_nothing_to_ask` (2 cases)
  - Defect and boundary: a suggestion failure reaching extraction; worker job isolation.
  - Assertion: the process job and consensus succeed, and no call is made for a company with no prediction; limit: `process` path only, and router fallback is Build's.
- Linked events survive merge and delete — same file / `test_merging_or_deleting_a_linked_event_keeps_claim_links_consistent`
  - Defect and boundary: dangling or lost links; ontology node merge and delete to claim tables.
  - Assertion: no claim table names a merged event, the accepted duplicate is kept, deletion is refused and foreign keys are clean; limit: one merge direction.
- Claim-shape guardrail — same file / `test_opening_empty_old_claim_tables_gives_the_new_shape_which_reopening_keeps` (2 cases), `test_opening_old_claim_tables_that_hold_a_row_refuses_and_drops_nothing` (3 cases)
  - Defect and boundary: old shape detected by name, or rows dropped; stored database to schema open.
  - Assertion: empty Phase 1 and one-event shapes become usable and survive reopening; one row, even a thesis alone, refuses and changes nothing; limit: only these two old shapes.
- Final-notes guardrail — same file / `test_an_ingested_note_keeps_its_facts_and_claim_links_when_its_file_changes` and `..._is_deleted` (recorded and old cases), `test_an_old_note_is_final_when_its_file_changes_or_is_deleted_and_ingest_force_skips_it`, `test_the_catalog_shows_changed_and_missing_notes`, `test_ingest_force_skips_ingested_notes_and_new_and_moved_notes_behave_as_before`
  - Defect and boundary: re-extraction or removal of an old note's facts; filesystem and ingest job to facts, links, reader and catalog.
  - Assertion: one extraction per logged note; facts, `doc_id`, hash and links stay; later notes ingest; reader and catalog show the state; limit: the all-notes catalog view only, and not an empty folder.
- Old-list rebuild guardrail — same file / `test_a_writable_open_rebuilds_an_old_notes_entity_list_and_makes_it_correctable`
  - Defect and boundary: an old note can't be corrected; database open to note reader and correction jobs.
  - Assertion: the list comes from own and held edges, not synthesized ones; recorded lists are untouched; reopening changes nothing; corrections apply with no extraction and survive; limit: atomicity is Build's.
- Changed-note wording guardrail — same file / `test_a_correction_on_a_changed_note_says_to_save_a_new_note` (recorded and old cases)
  - Defect and boundary: the user is told to review a version that can't exist; reader API and worker to user message.
  - Assertion: the shared review, the three relationship routes (409) and the entity job all say "new note"; limit: English only.
- Protected paths: `tests/test_catalyst_resolution.py`.
- Protected revision: git blob `cdef371f6500db40a36137646d0d709db80feb36` (written to the object store; retrieve with `git cat-file -p cdef371f`). Uncommitted.

**Red evidence**

- `cd /Users/jasonbxu/Documents/GitHub/stock_ontology/.claude/worktrees/merge-catalysts && uv run pytest tests/test_catalyst_resolution.py -q -rA`, at `bc1dc02` → 7 failed, 21 passed, no collection or import error; log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-TX8l3G/9b2e811a-8690-4aa2-9e0d-12d04beaa69e/scratchpad/red-bc1dc02.log`.
  - 6 ingestion cases (`scan`, `ingest`, `scan-dies-in-consensus`, `ingest-dies-in-consensus`, `scan-dies-in-the-next-note`, `ingest-dies-in-the-next-note`) fail at line 750: the thesis's suggestions are `set()` instead of the scripted ones. The extraction-count and no-unfinished-job assertions before it pass.
  - The direct-edit test fails at line 798: the history ends at the outcome's move and lacks the three `(None, None, 'status')` rows.
  - All 20 earlier cases pass, as does the new `process-dies-in-consensus` guard.
- Earlier RED for the unchanged cases, at `ee0fa8f` with blob `6cf7bfcc`: 18 failed, 2 passed; log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-TX8l3G/9b2e811a-8690-4aa2-9e0d-12d04beaa69e/scratchpad/red-ee0fa8f.log`. 11 failed on `Unknown claim write: claim.prediction.add`, 2 on an old shape not refused, 1 on an old note re-extracted, 1 on catalog states, 1 on the list rebuild and 2 on the correction wording. The 2 that passed are guards, not proof: Phase 1 rows refused, and force, new and moved notes.
- Satisfiability check on a scratchpad copy of `bc1dc02`: a throwaway implementation passed all 28. Seven defective variants each failed at least one new case: queue only after the whole run, offer every logged note after a run, repeated job IDs, a row on every edit, a row without the reason, a row on the real clock, and no row. It is evidence about the witness only. Build must not use it.

**Supporting test plan**

- A failing suggestion never fails a scan or `ingest` job, the per-note job ID, and no job for a company with no prediction on those paths → Build: `tests/test_worker.py`; catches suggestions leaking into ingestion.
- `claim.thesis.edit` writes its status row and the edit in one transaction, and an invalid edit writes neither → Build: `tests/test_worker.py`; catches a half-recorded change.
- The first Build's obligations (schema CHECKs, kinds, suggestion checks, rebuild atomicity, pages, languages, repair) → Build: keep their tests in the owners Frame names.

**Frame gaps for Build (none blocks proof)**

- Today, an `ingest` job interrupted after logging one note retries in the consensus stage and does not read the notes it never reached. They wait for the next scan. This predates the proposal and the witness allows it, so it needs no change here.
- "Not offered again by a scan, `--force`, or a reopen" does not name an API or CLI `process` of a note already scanned. The witness does not test it. "Each newly ingested note is offered once on every path", with an ID per note, implies no second offer.
- The witness reads "newly ingested" as excluding notes logged before this change or before a prediction existed. They stay unoffered.
- Frame does not say what reason a direct edit records when it changes status without sending one. Today's rule keeps the thesis's current reason, so that is the one to record.
- Still unstated, so not asserted: changing an outcome already graded, a late report dated after the driver's by-date, and a link contradicting a verdict. Build keeps today's rule: the first outcome verdict stands.

## Build

Candidate: `6c9af90 @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)`: the first Build `1861c9b`, the Audit R2 delta `d111975`, called uncommitted below, and the Audit R3 delta. `tests/test_catalyst_resolution.py` still hashes to `cdef371f6500db40a36137646d0d709db80feb36`. The R3 delta was built by the orchestrator, which also wrote Frame.

Logs are under `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-TX8l3G/9b2e811a-8690-4aa2-9e0d-12d04beaa69e/scratchpad/build/`, written `build/` below. No prover scratch code was opened. `build/mut.py`, `build/mut2.py` and `build/mut3.py` are Build's own.

### Files changed

R3 delta:

- `src/stock_ontology/db/jobs.py`, `src/stock_ontology/services/processing.py` — `latest_for_note` reads past `catalyst.suggest`, so the reader shows the job that ingests the note.
- `tests/test_worker.py` — `test_a_notes_latest_job_is_never_its_suggestion_job`.
- `docs/architecture/web.md` — the job-state line says so.

R2 delta (uncommitted):

- `src/stock_ontology/pipeline.py` — `note_logged`, a hook that runs once per new note inside the transaction that logs it, whatever path ingests it, for the primary claim's every ingestion path.
- `src/stock_ontology/worker.py` — every pipeline the worker builds sets that hook to queue the note's one `catalyst.suggest` job, `job_suggest_<doc_id>`, in the note's own commit; the queue step after a `process` job is gone. `claim.thesis.edit` records one status row, naming no prediction, when the status changes, with the edit's reason or the thesis's current one.
- `src/stock_ontology/db/claims.py` — `record` accepts a row that names no prediction.
- `src/stock_ontology/services/processing.py` — comment only.
- `tests/test_worker.py`, `tests/test_pipeline.py` — unit tests for the delta. `tests/test_worker.py::test_an_outcome_that_happened_moves_the_thesis_once_and_a_link_is_judged_once`, written by the first Build, starts with a direct edit; its exact history now begins with that edit's row.
- `README.md` — one constraint added under Ingestion Constraints: queue what a new note triggers inside the transaction that logs it. The skill's test for a durable constraint is met, since queuing after the job is the obvious thing and R2 paid for it. The `theme` paragraph is corrected.
- `docs/architecture/{README,pipeline,storage,web}.md`, `docs/proposals/epics/theme-catalysts.md` (Phase 2 section) — every ingestion path, one offer per note, and direct status edits in the history.

First Build (`1861c9b`):

- `src/stock_ontology/db/schema.py` — `claim_predictions` and `claim_drivers` replace `claim_catalysts`; links name exactly one target by CHECK. Old claim shapes are detected by column, and any row in any claim table refuses the open. `_rebuild_old_entity_lists` runs in one `BEGIN IMMEDIATE` transaction per open, for the primary claim and the claim-shape and old-list guardrails.
- `src/stock_ontology/db/claims.py` — prediction and driver rows, both verdict setters, links and repoint for both targets, `event_repeats`, for the primary claim.
- `src/stock_ontology/db/storage.py` — `list_note_entities` reads a database from before entity lists; the unused `delete_ingestion_log` is removed, for the final-notes guardrail.
- `src/stock_ontology/services/processing.py` — `claim.prediction.*`, `claim.driver.*`, `claim.outcome.decide` and their checks; adds and edits never set a verdict.
- `src/stock_ontology/worker.py` — every driver and outcome is offered; an accept marks or reopens a driver, or grades an open outcome (the first outcome verdict stands); a decision is refused until its date has passed; an outcome that happened moves the status; the window job closes drivers only.
- `src/stock_ontology/models.py`, `src/stock_ontology/llm/{base,prompts,router}.py` — the suggestion call takes `predictions`; each link names a driver or an outcome.
- `src/stock_ontology/pipeline.py` — any log row is final, so the re-extract and delete paths are gone. `fully_ingested` is removed, since its new meaning is "an entry exists". `files_deleted` stays, always 0, because the CLI table and listed tests read it.
- `src/stock_ontology/services/corrections.py` — a changed note is refused with `service_error.note_changed`. `stale_source_note` stays for an unchanged file with an older rendered hash.
- `src/stock_ontology/services/notes.py` — `scan_notes` adds logged notes whose file is gone.
- `src/stock_ontology/web/notes/views.py`, `src/stock_ontology/web/ontology/views.py`, `src/stock_ontology/web/templates/catalog.html` — changed and missing marks in every catalog list, including with no file or folder left; old notes are shown as final.
- `src/stock_ontology/web/research/{views,routes}.py`, `src/stock_ontology/web/templates/{thesis,theme}.html`, `src/stock_ontology/web/templates/partials/section_theses.html`, `src/stock_ontology/web/static/claims.js` (comment only) — predictions with drivers, the decision form, and evidence counted by underlying event. The section order and the four-column table are kept.
- `src/stock_ontology/locales/{en,zh,ko,ja,es,fr}.json` — new wording; obsolete catalyst keys removed.
- `tests/test_db.py`, `tests/test_claims.py`, `tests/test_worker.py`, `tests/test_ontology_mutations.py`, `tests/test_llm_router.py`, `tests/test_i18n.py`, `tests/test_pipeline.py`, `tests/test_web_notes.py`, `tests/test_canonical_vocabulary.py`, `tests/test_official_facets.py`, `tests/test_relationships.py` — the rules stated under `Invariants changed`, plus new unit tests.
- `README.md` — stale wording cleared, and one constraint added under Ingestion Constraints (count evidence by underlying event). A script, rerun on this candidate, found every `::test_` name cited in the README and `docs/architecture/` in its file.
- `docs/architecture/{README,pipeline,storage,web}.md`, `docs/proposals/epics/theme-catalysts.md` (Phase 2 section and its two journey steps) — what is now true.

### Unit evidence

Each batch was written and run before its code.

- Builder-owned decisive witness: None (`independent` route).
- R3 delta: `uv run pytest tests/test_worker.py -q -k latest_job_is_never` — RED at `d111975`: the lookup returned the succeeded suggestion job in place of the failed `process` job; log: `build/red-f-latest.log`. An earlier run, before the test's clock was corrected, failed on the scanned-note assertion, where the lookup returned the suggestion job in place of none. GREEN: 1 passed; log: `build/green-f-latest.log`.
- R2 delta: `uv run pytest tests/test_worker.py tests/test_pipeline.py tests/test_catalyst_resolution.py -q -k "direct_status_edit or written_together or suggestion_job or failing_suggestion or no_suggestion or never_commits or logged_hook or first_ingested"` — RED: 20 failed, 10 passed (no suggestion job on scan or `ingest`, an ID per process job rather than per note, no `note_logged` hook, no status row); log: `build/red-e-delta.log`. Seven of the 20 are protected-witness cases and 13 are unit cases. The 10 that passed are guards: 7 of them are edits that keep the status, no prediction, and the `process` path; the other 3 are the witness's `process` case and two `process` unit cases.
- Same command — GREEN: 30 passed; log: `build/green-e-delta.log`. They cover one job per note, named by `doc_id`, on `process`, scan and `ingest`; no second offer by a later scan, `--force` ingest, or `process` of a moved or changed note; a failing suggestion leaving the ingesting job and consensus succeeded; no job for a company with no prediction; a lost lease leaving neither note nor job; and the status row written with its edit or not at all.
- The first full run on the delta had 1 failure, the first-Build unit test named above. Repair: `uv run pytest tests/test_worker.py -q` — GREEN: 78 passed; log: `build/green-e-worker-repair.log`.
- Six single-line defects injected into a scratch copy of the delta, after that repair: `uv run python build/mut3.py build` — all killed; log: `build/mutants3.log`.
- First Build, schema, claim rows, links, merges, old shapes, entity-list rebuild: `uv run pytest tests/test_db.py tests/test_claims.py -q -k "claim or thesis or verdict or driver or link or prediction or merge_node_into or opening or entity_list or force"` — RED: 38 failed, 8 passed; log: `build/red-a-schema.log`.
- The same selection in `tests/test_db.py` without `force` — GREEN: 37 passed; log: `build/green-a-schema.log`. The `tests/test_claims.py` and `force` cases go green in the pages and notes batches.
- First Build, claim kinds, suggestion checks, links, decisions, window, job-kind cases, router: `uv run pytest tests/test_worker.py tests/test_ontology_mutations.py tests/test_llm_router.py -q -k "claim or kind or catalyst or prediction or suggested or outcome or driver or by_date or late_link"` — RED: 30 failed, 29 errors, 7 passed; log: `build/red-b-worker.log`.
- Same command — GREEN: 66 passed; log: `build/green-b-worker.log`. After the code, two test errors of mine were fixed: a missing `basis` facet on a fixture edge, and one expected status reason.
- First Build, final notes, catalog, wording: `uv run pytest tests/test_web_notes.py tests/test_pipeline.py tests/test_i18n.py tests/test_canonical_vocabulary.py tests/test_official_facets.py tests/test_relationships.py tests/test_db.py -q -k "catalog or older_note or alike or never_completed or changed_and_missing or retired_consensus or pending_edges_are_cleared or test_read_side or moves_handle or consolidation"` — RED: 8 failed, 24 passed; log: `build/red-d-notes.log`.
- Same command — GREEN: 32 passed; log: `build/green-d-notes.log`.
- First Build, pages, evidence counts, six languages: `uv run pytest tests/test_claims.py tests/test_i18n.py -q` — RED: 18 failed, 10 passed; log: `build/red-c-pages.log`.
- Same command — GREEN: 28 passed; log: `build/green-c-pages.log`. After the code, two i18n assertions were changed to unescape HTML apostrophes.
- First Build, 23 single-line defects injected into a scratch copy, because most RED runs stopped at the first missing kind or column: `uv run python build/mut.py build` — 21 killed, 2 survived; log: `build/mutants.log`. The survivors were closed by `tests/test_db.py::test_merge_node_into_keeps_the_links_of_two_drivers_and_two_outcomes_apart` and a no-basis edge in the rebuild fixture, both written after their code. Rerun with 4 defects: all killed; log: `build/mutants2.log`.
- Evidence from inspection, not a test: in the first Build the thesis page was opened once in a browser from a throwaway seeded database on a temporary local port, since stopped. No browser form was submitted. The delta was not opened in a browser and changes no template.

### Green evidence

- Decisive witness: `uv run pytest tests/test_catalyst_resolution.py -q` — pass, 28 passed on the R3 delta, and the full run below includes it; log for the R2 delta: `build/witness-2.log`.
- Gate: `uv run pytest -q` — pass, 808 passed; log: `build/gate-pytest-3.log`.
- Gate: `uv run ruff check` — pass; log: `build/gate-ruff-3.log`.
- Type checker: the repository configures none.

For Audit:
- `tests/test_ontology_mutations.py` case `note.ontology.correction` / `note-changed-after-review` asserts `latest processed version` and is not a listed claim case, so it was left unchanged. The review's English job error holds both that phrase and "save the change as a new note". The localized message does not use the phrase.
- A repeat is an event fact here. `event_repeats` reads every link's `same_as_event_id`, on any thesis and in any state, so a repeat through a pending, rejected or other-target link still counts once.
- A direct edit to `candidate` that sends an empty reason records only the move (`in to candidate`), because the edit itself clears the thesis's reason.
- A suggestion job that fails all its attempts stays a failed job and is not queued again, as before.

### Intervention record

- None. The repository has no intervention ledger, and the change is a local candidate with no live user outcome to measure.

### Deviations

- None.

## Audit

Candidate: `6c9af90 @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)`, tree `228d98b01c1816db38b56e656a64cc8edd93adab`. `06d167b` differs from it only in the ledger (`git diff 6c9af90 HEAD --stat`). The worktree was clean before and after the audit.

Independence: fresh-context, with one limit. The context built and proved nothing, but it wrote the Audit of `d111975` that R3 supersedes, and its own residual risk led to this delta. It saw the ledger, `.codex/skills/proposal-audit/` and `.codex/skills/proposal-pipeline/`, the repository and history, and its own runs on exports. It opened no Build or prover scratch files. Its work is under `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-TX8l3G/9b2e811a-8690-4aa2-9e0d-12d04beaa69e/scratchpad/audit2/`, written `audit2/` below. "Carried" means shown at `d111975`, where the code involved is unchanged (`git diff d111975 6c9af90 --stat` touches only `db/jobs.py`, `services/processing.py`, `tests/test_worker.py`, `docs/architecture/web.md` and the ledger).

Primary-claim verdict: PROVED — evidence:
- `tests/test_catalyst_resolution.py` is blob `cdef371f6500db40a36137646d0d709db80feb36` at `8b53390`, `d111975`, `6c9af90` and `HEAD`. Against `6cf7bfcc` it changes no existing assertion. Rerun at `6c9af90`: 28 passed.
- RED, run by me earlier on exports: 7 failed and 21 passed at `8b53390`; 18 failed and 2 passed at `3e571ec` with blob `6cf7bfcc`. Both match Proof.
- R2 stays answered. `worker.py::_pipeline` is the only construction of `IngestionPipeline` in `src`, and both log writes call `note_logged` inside the note's transaction. `edit_thesis` and `move_thesis` are the only status writers, and both callers record a row (carried).
- My probes pass again at `6c9af90` (`audit2/probes/test_probe2.py`, 14 passed): CLI-style `ingest`, a real `SIGKILL` in consensus and in the suggestion call on all three paths, a note that goes missing and returns, a new note at a vacated path, and direct-edit history in six languages.
- Carried: 12 of my mutants were killed by the witness (`audit2/mut.py`, `audit2/mut3.py`).

Limit: fake LLM only, and no browser. The mutant that calls the hook just after the note's commit passes the witness. `tests/test_pipeline.py::test_a_notes_rows_and_the_logged_hook_commit_or_roll_back_together` kills it, and inspection confirms the hook is in the transaction.

Guardrail verdicts:
- Every logged note is final, with changed and missing shown and `--force` skipping it: PROVED — evidence: the recorded and old edit and delete cases, the old-note case and the catalog case were RED at `3e571ec` and pass at `6c9af90`; the code is carried. Limit: the force, new and moved case was never RED, as Proof says.
- Old entity lists are rebuilt on a writable open and become correctable, and a changed note's correction says to save a new note: PROVED — evidence: the rebuild witness and both wording cases were RED at `3e571ec` and pass at `6c9af90`; `db/schema.py` and `services/corrections.py` are unchanged since `1861c9b`. Limit: no real old database was opened, and wording is checked in English.
- Old claim shapes give the new shape when empty, refuse with a row, and the new shape survives reopening: PROVED — evidence: 5 shape cases pass at `6c9af90`, and 4 were RED at `3e571ec`; `db/schema.py` is unchanged since `1861c9b`. Limit: Audit R2's probes with databases made by real older code were not repeated.

Scope and duty verdict: scope HELD; duties HELD — evidence:
- R3 delta: `latest_for_note` now passes `skip_kind=SUGGEST_KIND` to `JobStore.latest`, whose only caller it is. `db/jobs.py`, `services/processing.py` and the docs are in Frame's Include. It restores behavior the R2 delta changed and adds nothing else. No existing test or README invariant changed, and `web.md` states the new rule. No README constraint is needed: the rule sits in the function's docstring, and its named test guards it.
- New test, RED: `tests/test_worker.py -k latest_job_is_never` with the two source files taken from `d111975` fails at line 1708, returning the succeeded `catalyst.suggest` job in place of the failed `process` job. GREEN at `6c9af90`: 1 passed. Disabling the SQL filter in a copy makes it fail.
- My reader probe on both revisions (`audit2/probes/test_probe4.py`, run from `audit2/src` and `audit2/c3`): with consensus failing, the `process` note's reader shows `succeeded` at `d111975` and `failed` at `6c9af90`. A retry then shows `queued`, then `succeeded`. With only the suggestion failing, it shows `failed` at `d111975` and `succeeded` at `6c9af90`. A scanned note shows the suggestion's state at `d111975` and no state at `6c9af90`, in all three scan cases.
- Reopening: sound. The skill's rerun table allows a Build rerun that clears Audit, and Proposal, Frame and Proof are unchanged. The `ACCEPT` is kept at `a4540f6`, only this branch contains it, and R3 discloses the reopening and what changed. It does conflict with the skill's "Never edit" an `ACCEPTED` ledger. I treat that as a disclosed process exception and not a deviation in the candidate, since nothing was merged and the change is contained in the reopened run.
- R1 and R2 stay answered. The first-Build and R2 scope and duty checks are carried.

Limit: the first Build's test-by-test comparison with `Invariants changed` rests on Audit R2. The requester's choice to fix this first is known only from R3 and the coordinator. The orchestrator built the R3 delta, which the skill allows.

Test homes:
- `tests/test_worker.py` — the new latest-job test, plus per-note suggestion jobs, failure isolation, lost lease and status rows; owned by the worker and job-status tests.
- `tests/test_catalyst_resolution.py` — the Proof-authored decisive witness in its Frame-named owner, unchanged by Build.
- `tests/test_pipeline.py` — the hook's transaction, owned by the pipeline tests.
- `tests/test_db.py`, `tests/test_claims.py`, `tests/test_ontology_mutations.py`, `tests/test_llm_router.py`, `tests/test_i18n.py`, `tests/test_web_notes.py`, `tests/test_repair.py`, `tests/test_relationships.py`, `tests/test_canonical_vocabulary.py`, `tests/test_official_facets.py` — first-Build tests in their owners, unchanged since.

Full gates: PASS — run by me on an export of `6c9af90` (`audit2/c3`). `uv run pytest -q`: 808 passed (`audit2/gate3.log`). `uv run ruff check`: all checks passed. `uv run pytest tests/test_catalyst_resolution.py -q`: 28 passed; limit: offline only, and no type checker is configured.

Residual risks:
- A failed suggestion job no longer shows in the reader. It is visible only through its job record, stays failed after three attempts, and is not queued again, so that note's events get no links unless someone retries it.
- A scanned note whose consensus failed shows no job state in the reader, as at `1861c9b`.
- `process` of a moved note before a scan relinks it extracts it as a new note, as on `e54a391`, so its news is offered again. Read from the code, not run.
- A note logged by older code whose `process` job is still in consensus at upgrade is never offered, since the old queue step is gone.
- A direct edit to `candidate` with an empty reason records only the move. A stale form can still undo an automatic move, but the history shows it.
- A same-event mark from a pending or rejected suggestion still reduces evidence counts.
- A database with any old-shape claim row refuses the writable open. The server database was not inspected.
- Prompt quality, live providers and a browser are unproven.

Recommendation: ACCEPT
Packet: No change is needed. The next step is the requester's decision to merge `proposal/catalyst-resolution`. Any later code or test change needs a refreshed candidate, the witness blob unchanged, and `uv run pytest -q` and `uv run ruff check` passing. Merging or pushing `main`, deploying, and opening the real or server `ontology.db` with this code stay human-owned and are not authorized here.

## Revisions

### R1 — 2026-11-28 — "the `process` job's ingestion writes" protected by Frame
- Verdict: REVISE — editing or deleting a processed note whose events carry claim links fails on the no-cascade `claim_links.event_id` foreign key; the `process` job retries forever and a deleted note blocks every later scan.
- Changed: `docs/proposals/catalyst-resolution.md` Proposal — the requester made every ingested note immutable and a deleted note keep its facts, so linked events are never removed by note changes; Frame, Proof, Build and Audit rerun from that.
- Re-audit: pending at the time of this entry; the next Audit section records it.

### R2 — 2026-11-29 — "after a news note is ingested" in the primary claim, and the Proposal's dated history of status changes
- Verdict: REVISE — suggestions follow only a `process` job, so a note ingested by the worker's scan or an `ingest` job gets none, and a direct status edit through `claim.thesis.edit` leaves no dated history row.
- Changed: `docs/proposals/catalyst-resolution.md` Frame — the claim names every ingestion path and direct status edits, as the Proposal words them; Proof, Build and Audit rerun from that. First rerun of the 2026-11-29 go-ahead.
- Re-audit: pending at the time of this entry; the next Audit section records it.

### R3 — 2026-11-29 — the note reader's job state, named in the residual risks of an accepting Audit
- Verdict: ACCEPT — at `d111975`; its residual risks record that the R2 delta lets a note's suggestion job hide a failed `process` job in the reader. The requester chose to fix that before merging, so this ledger was reopened from ACCEPTED, unmerged. The full verdict is at `git show a4540f6:docs/proposals/catalyst-resolution.md`.
- Changed: `src/stock_ontology/db/jobs.py`, `src/stock_ontology/services/processing.py`, `tests/test_worker.py`, `docs/architecture/web.md` — the note lookup reads past the suggestion job. Frame and Proof are unchanged.
- Re-audit: pending at the time of this entry; the next Audit section records it.
