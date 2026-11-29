---
proposal_id: "catalyst-resolution"
state: REVISING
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

Candidate: `447271d @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)`, which is d8568fd plus main e54a391, merged with the requester's approval on 2026-11-29. Nothing pushed.

### Verified reality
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
- An analyst can record on a thesis a prediction with one dated outcome, supporting or detracting, and any number of drivers including none, each a dated event that makes the outcome more or less likely. After a news note is ingested, they can accept or reject suggested links from its events to a driver or the outcome, whether or not any driver happened. A teammate sees on the thesis which drivers happened, whether the outcome happened, the evidence and dates behind each, and the resulting status. Only an outcome that happened moves the status. A passed outcome date waits for the analyst's decision; a passed driver date closes that driver, and a late report can reopen it.

### Routing
- Witness: `independent`
- Why: it reshapes stored claim records, changes when ingestion replaces stored facts, and writes to existing notes' records on open.
- Human-owned irreversible action: merging into or pushing `main`, deploying, and opening the real or server `ontology.db` with this code, which rewrites its old notes' records.

### Decisive witness
- Layer: worker-backed integration with a fake LLM and read-only page contexts.
- Permanent owner: `tests/test_catalyst_resolution.py`, rewritten by Proof.
- Witness: one prediction with a more-likely and a less-likely driver, and one with none. Notes are processed; suggestions appear for a driver and for an outcome; accepting a driver link changes no status; accepting an outcome link while no driver happened grades it and moves the status with a recorded reason; one event accepted as evidence for a driver and for the outcome, and repeated coverage of it, counts once in each. A pass after the dates closes the open driver, leaves the outcome open and shown as awaiting a decision, and the analyst's decision grades it. A late link reopens the closed driver. A closed driver does not block outcome evidence. The dated history lists each step in order, and `GET /thesis/{id}` shows it all.

### Guardrail claims
- Every note with a log entry is final, old ones included. Editing or deleting one leaves its facts, its claim links and later ingestion working, and shows the note as changed or missing in the reader and the catalog. `ingest --force` skips it. New and moved notes behave as before.
- On a writable open, an old note's entity list is rebuilt from its own non-synthesized edges and held edges, and it becomes correctable without an LLM call. Reopening changes nothing, and a recorded list is never altered. A correction on a changed note says to save a new note.
- Opening a database in the Phase 1 or the one-event claim shape gives the new shape when its claim tables are empty; with a row, it refuses and drops nothing. Reopening a database in the new shape keeps its predictions, drivers and links.

### Supporting obligations
- Replace `claim_catalysts` with predictions and drivers, and point each link at exactly one driver or one prediction's outcome, with CHECKs; driver verdict open, occurred or did not occur; outcome verdict open, happened or did not happen. Roles: `occurred` for a driver, `happened` or `did_not_happen` for an outcome. Detect old shapes by column, not by table name alone. → `tests/test_db.py`, `tests/test_claims.py`.
- Claim kinds to add, edit and remove a prediction and a driver, and one to decide an outcome, which needs a reason and is refused before its date has passed; link accept and reject keep their kinds. Add and edit never set a verdict. A decision of happened moves the status as a link does. → `tests/test_ontology_mutations.py`, `tests/test_worker.py`.
- Suggestions offer every driver and outcome of the company's predictions, closed drivers included, so a late report can reopen one. A driver suggestion and an outcome suggestion on one event are separate. No call is made for a company with no prediction. → `tests/test_llm_router.py` keeps the fallback.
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
- `tests/test_catalyst_resolution.py` (blob `27cf3fac`) — today: the one-event shape; after: rewritten by Proof, keeping the immutable-note witnesses' assertions in the new shape. Its protection ended when the Proposal changed.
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

Candidate: `ee0fa8f` (tree `809ac430379cb3a12bd75f4465c575994e94fc9a`), with only `tests/test_catalyst_resolution.py` rewritten. It differs from `5670f7a` only in the ledger's "Invariants changed"; claims, scope, `src/` and `tests/` are the same. The witness did not change and still covers this Frame.

**Protected witness**

The module docstring of `tests/test_catalyst_resolution.py` fixes the interface where Frame names none: claim kinds, the LLM call and answer shape, context rows, page markers and history rows. All tests use a fake LLM.

- Primary claim (news to thesis) — `tests/test_catalyst_resolution.py` / `test_news_links_grade_drivers_and_outcomes_and_only_an_outcome_that_happened_moves_the_thesis`
  - Defect and boundary: there are no predictions or drivers, and the outcome needs its one event first; worker to LLM to claim rows to read-only context and `GET /thesis/{id}`.
  - Assertion: a prediction with a more-likely and a less-likely driver, and one with none. Every driver and outcome of the note's company is offered, and no other company's. Driver and outcome suggestions on one event are separate. An accepted driver moves no status. An outcome accepted while no driver happened is graded and moves status with a reason, `in` for support and `out` for detract. One event counts once in a driver, in its outcome, and in a second prediction. A repeat, and a repeat of a repeat, adds nothing. The dated history is exact and ordered. Claim jobs leave the ontology tables unchanged. Proves the news-driven half of the claim; limit: no live LLM, no browser form submission, and page state is checked by markers and data text, not translated wording.
- Primary claim (dates and decisions) — same file / `test_a_passed_driver_date_closes_the_driver_and_a_passed_outcome_date_waits_for_the_analyst`
  - Defect and boundary: today's window closes the whole catalyst and blocks later evidence; worker clock and window job to claim rows to thesis page.
  - Assertion: an early decision is refused. Only overdue open drivers close. A passed outcome stays open and shows as awaiting. A closed driver is still offered and its late link sets `occurred`. The next pass does not close it again. A closed driver does not block outcome evidence. A decision needs a reason; happened moves status, did not happen does not. Proves the dates half; limit: the late event is dated inside the driver's window, the exact by-date day is not tested, and dates are in 2025 and 2999 so a page may use real today.
- Ingestion is unaffected by suggestions — same file / `test_ingestion_and_consensus_are_unchanged_when_suggesting_fails_or_has_nothing_to_ask` (2 cases)
  - Defect and boundary: a suggestion failure reaching extraction; worker job isolation.
  - Assertion: the process job and consensus succeed, and no call is made for a company with no prediction; limit: router fallback is Build's.
- Linked events survive merge and delete — same file / `test_merging_or_deleting_a_linked_event_keeps_claim_links_consistent`
  - Defect and boundary: dangling or lost links; ontology node merge and delete to claim tables.
  - Assertion: no claim table names a merged event, the accepted duplicate is kept, deletion is refused, and the foreign key check is clean; limit: one merge direction.
- Claim-shape guardrail — same file / `test_opening_empty_old_claim_tables_gives_the_new_shape_which_reopening_keeps` (2 cases), `test_opening_old_claim_tables_that_hold_a_row_refuses_and_drops_nothing` (3 cases)
  - Defect and boundary: old shape detected by name, or rows dropped on open; stored database to schema open.
  - Assertion: empty Phase 1 and one-event shapes become usable; reopening keeps rows and definitions; one row, even a thesis alone, refuses and leaves tables and rows identical; limit: only these two old shapes.
- Final-notes guardrail — same file / `test_an_ingested_note_keeps_its_facts_and_claim_links_when_its_file_changes` and `..._is_deleted` (recorded and old cases), `test_an_old_note_is_final_when_its_file_changes_or_is_deleted_and_ingest_force_skips_it`, `test_the_catalog_shows_changed_and_missing_notes`, `test_ingest_force_skips_ingested_notes_and_new_and_moved_notes_behave_as_before`
  - Defect and boundary: re-extraction or removal of an old note's facts; filesystem and ingest job to stored facts, claim links, reader and catalog.
  - Assertion: one extraction per logged note, and facts, `doc_id`, hash and links stay. Later notes ingest with no unfinished job. Reader and catalog show the state. New and moved notes are as before; limit: only the all-notes catalog view is checked, and not a data folder with no file left.
- Old-list rebuild guardrail — same file / `test_a_writable_open_rebuilds_an_old_notes_entity_list_and_makes_it_correctable`
  - Defect and boundary: an old note can't be corrected; database open to note reader and correction jobs.
  - Assertion: the list comes from its own and held edges, not synthesized ones. Recorded lists, shortened or emptied, are untouched. Reopening changes nothing in log, list, node or edge rows. Entity and relationship corrections apply with no extraction and survive the next open; limit: no mid-open failure, so one-transaction atomicity is Build's.
- Changed-note wording guardrail — same file / `test_a_correction_on_a_changed_note_says_to_save_a_new_note` (recorded and old cases)
  - Defect and boundary: the user is told to review a version that can't exist; reader API and worker to user message.
  - Assertion: the shared review, the three relationship routes (409) and the entity job all say "new note"; limit: English only.
- Protected paths: `tests/test_catalyst_resolution.py`. This protection covers only that file.
- Protected revision: git blob `6cf7bfccb29fdcf1fd3fa4fecea5ce046c2b4456` (written to the object store; retrieve with `git cat-file -p 6cf7bfcc`). Uncommitted.

**Red evidence**

- `cd /Users/jasonbxu/Documents/GitHub/stock_ontology/.claude/worktrees/merge-catalysts && uv run pytest tests/test_catalyst_resolution.py -q`, rerun at `ee0fa8f` → 18 failed, 2 passed, no collection or import error; log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-TX8l3G/9b2e811a-8690-4aa2-9e0d-12d04beaa69e/scratchpad/red-ee0fa8f.log`.
  - 11 fail on `Unknown claim write: claim.prediction.add`: both primary tests, the 2 suggestion-failure cases, merge and delete, the 2 empty-old-shape cases, and the 4 edit and delete cases with claim links. Their later assertions can't be reached without the prediction kinds.
  - 2 fail on `DID NOT RAISE`: one-event shape holding a row, and holding a thesis alone.
  - 1 fails on extraction counts `[2, 2, 1, 2] == [1, 1, 1, 1]`: an old note is re-extracted.
  - 1 fails on `['', '', 'not listed'] == ['', 'changed', 'missing']`: the catalog shows neither state.
  - 1 fails on `[] == ['NVIDIA', 'TSMC']`: no rebuild on open.
  - 2 fail on `Review the latest processed version of this source note.`: wrong wording.
  - 2 pass, so they are regression guards and not proof: Phase 1 rows refused, and force, new and moved notes.
- Satisfiability check, run earlier on the same blob against a throwaway implementation over `5670f7a` in the scratchpad: all 20 passed, and each of 16 single-line defects injected into it failed at least one test. It was not rerun, because code and tests are unchanged. It is evidence about the witness only. Build must not use it.

**Supporting test plan**

- Schema CHECKs, closed sets, and a link naming exactly one target → Build: `tests/test_db.py`, `tests/test_claims.py`; catches inconsistent rows.
- Prediction, driver and decision kinds: validation, not found, edits never setting a verdict, removal cascades, by-date boundary → Build: `tests/test_ontology_mutations.py`, `tests/test_worker.py`; catches bad claim writes.
- Suggestion checks (other company's target, wrong role for a target, unknown repeat) and router fallback → Build: `tests/test_worker.py`, `tests/test_llm_router.py`; catches a stored link the model should not have made.
- Rebuild in one transaction per open, rolling back on failure → Build: `tests/test_db.py`; catches a half-rebuilt list marked recorded.
- Theme and company pages, six languages, catalog groups and an empty data folder → Build: `tests/test_claims.py`, `tests/test_i18n.py`, `tests/test_web_notes.py`; catches missing display.
- `repair` leaves changed and missing notes' facts alone → Build: `tests/test_repair.py`; catches fact loss.

**Frame gaps for Build (none blocks proof)**

- "Verified reality" says `web/notes/routes.py:176` refuses a changed note, but a changed note is refused earlier, by the shared review. Line 176 only answers an unchanged file with an older rendered hash, so it keeps `service_error.stale_source_note`, as the corrected Frame's test entry says. The changed-note message needs its own key or text.
- Today's evidence count misses a repeat of a repeat, and counts two repeats of an unaccepted event as two. The witness covers the first case; "counts once" requires both.
- Unstated, so not asserted: whether a late link or decision can change an outcome already graded, whether a late report dated after the driver's by-date may reopen it (the analyst's accept decides today), and what an outcome link does to a verdict it contradicts. Build should keep today's rule: the first outcome verdict stands.

## Build

Candidate: `1861c9b @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)`, the commit of the reported uncommitted tree, unchanged. `tests/test_catalyst_resolution.py` still hashes to `6cf7bfccb29fdcf1fd3fa4fecea5ce046c2b4456`, and the ledger was not edited.

Logs are under `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-TX8l3G/9b2e811a-8690-4aa2-9e0d-12d04beaa69e/scratchpad/build/`, written `build/` below. The prover's `proto/`, `proto.py`, `w.py`, `mut.py` and `frame.md` were not opened. `build/mut.py` is Build's own.

### Files changed

- `src/stock_ontology/db/schema.py` — `claim_predictions` and `claim_drivers` replace `claim_catalysts`; links name exactly one target by CHECK. Old claim shapes are detected by column, and any row in any claim table refuses the open. `_rebuild_old_entity_lists` runs in one `BEGIN IMMEDIATE` transaction per open, for primary claim, claim-shape and old-list guardrails.
- `src/stock_ontology/db/claims.py` — prediction and driver rows, both verdict setters, links and repoint for both targets, `event_repeats`, for primary claim.
- `src/stock_ontology/db/storage.py` — `list_note_entities` reads a database from before entity lists; the unused `delete_ingestion_log` is removed, for final-notes guardrail.
- `src/stock_ontology/services/processing.py` — `claim.prediction.*`, `claim.driver.*`, `claim.outcome.decide` and their checks; adds and edits never set a verdict.
- `src/stock_ontology/worker.py` — every driver and outcome is offered; an accept marks or reopens a driver, or grades an open outcome (the first outcome verdict stands); a decision is refused until its date has passed; only an outcome that happened moves status; the window job closes drivers only.
- `src/stock_ontology/models.py`, `src/stock_ontology/llm/{base,prompts,router}.py` — the suggestion call takes `predictions`; each link names a driver or an outcome.
- `src/stock_ontology/pipeline.py` — any log row is final, so the re-extract and delete paths are gone. `fully_ingested` is removed, since its new meaning is "an entry exists". `files_deleted` stays, always 0, because the CLI table and listed tests read it.
- `src/stock_ontology/services/corrections.py` — a changed note is refused with `service_error.note_changed`. `stale_source_note` stays for an unchanged file with an older rendered hash.
- `src/stock_ontology/services/notes.py` — `scan_notes` adds logged notes whose file is gone.
- `src/stock_ontology/web/notes/views.py`, `src/stock_ontology/web/ontology/views.py`, `src/stock_ontology/web/templates/catalog.html` — changed and missing marks in every catalog list, including with no file or folder left; old notes are shown as final.
- `src/stock_ontology/web/research/{views,routes}.py`, `src/stock_ontology/web/templates/{thesis,theme}.html`, `src/stock_ontology/web/templates/partials/section_theses.html`, `src/stock_ontology/web/static/claims.js` (comment only) — predictions with drivers, the decision form, and evidence counted by underlying event. The section order and the four-column table are kept.
- `src/stock_ontology/locales/{en,zh,ko,ja,es,fr}.json` — new wording; obsolete catalyst keys removed.
- `tests/test_db.py`, `tests/test_claims.py`, `tests/test_worker.py`, `tests/test_ontology_mutations.py`, `tests/test_llm_router.py`, `tests/test_i18n.py`, `tests/test_pipeline.py`, `tests/test_web_notes.py`, `tests/test_canonical_vocabulary.py`, `tests/test_official_facets.py`, `tests/test_relationships.py` — the rules stated under `Invariants changed`, plus new unit tests.
- `README.md` — stale wording cleared. One constraint added under Ingestion Constraints (count evidence by underlying event), guarded by `tests/test_claims.py::test_evidence_counts_each_underlying_event_once_per_target`. A script found every `::test_` name cited in the README and `docs/architecture/` in its file.
- `docs/architecture/{README,pipeline,storage,web}.md`, `docs/proposals/epics/theme-catalysts.md` (Phase 2 section and its two journey steps) — what is now true.

### Unit evidence

Each batch was written and run before its code.

- Builder-owned decisive witness: None (`independent` route).
- Schema, claim rows, links, merges, old shapes, entity-list rebuild: `uv run pytest tests/test_db.py tests/test_claims.py -q -k "claim or thesis or verdict or driver or link or prediction or merge_node_into or opening or entity_list or force"` — RED: 38 failed, 8 passed (no prediction or driver tables or methods, no rebuild, unlogged flag still re-extracts); log: `build/red-a-schema.log`.
- The same selection in `tests/test_db.py` without `force` — GREEN: 37 passed; log: `build/green-a-schema.log`. The `tests/test_claims.py` and `force` cases go green in the pages and notes batches.
- Claim kinds, suggestion checks, links, decisions, window, job-kind cases, router: `uv run pytest tests/test_worker.py tests/test_ontology_mutations.py tests/test_llm_router.py -q -k "claim or kind or catalyst or prediction or suggested or outcome or driver or by_date or late_link"` — RED: 30 failed, 29 errors, 7 passed (unknown kinds, unknown `predictions` argument); log: `build/red-b-worker.log`.
- Same command — GREEN: 66 passed; log: `build/green-b-worker.log`. After the code, two test errors of mine were fixed: a missing `basis` facet on a fixture edge, and one expected status reason.
- Final notes, catalog, wording: `uv run pytest tests/test_web_notes.py tests/test_pipeline.py tests/test_i18n.py tests/test_canonical_vocabulary.py tests/test_official_facets.py tests/test_relationships.py tests/test_db.py -q -k "catalog or older_note or alike or never_completed or changed_and_missing or retired_consensus or pending_edges_are_cleared or test_read_side or moves_handle or consolidation"` — RED: 8 failed, 24 passed (old message, unlisted notes, old note re-extracted); log: `build/red-d-notes.log`.
- Same command — GREEN: 32 passed; log: `build/green-d-notes.log`.
- Pages, evidence counts, six languages: `uv run pytest tests/test_claims.py tests/test_i18n.py -q` — RED: 18 failed, 10 passed (`KeyError: 'catalysts'`, missing pages); log: `build/red-c-pages.log`.
- Same command — GREEN: 28 passed; log: `build/green-c-pages.log`. After the code, two i18n assertions were changed to unescape HTML apostrophes.
- Because most RED runs stop at the first missing kind or column, 23 single-line defects were then injected into a scratch copy: `uv run python build/mut.py build` — 21 killed, 2 survived; log: `build/mutants.log`. The survivors were closed by `tests/test_db.py::test_merge_node_into_keeps_the_links_of_two_drivers_and_two_outcomes_apart` and a no-basis edge in the rebuild fixture, both written after their code. Rerun with 4 defects: all killed; log: `build/mutants2.log`.
- Evidence from inspection, not a test: the thesis page was opened once in a browser from a throwaway seeded database on a temporary local port, since stopped. No browser form was submitted.

### Green evidence

- Decisive witness: `uv run pytest tests/test_catalyst_resolution.py -q` — pass, 20 passed; log: `build/witness.log`.
- Gate: `uv run pytest -q` — pass, 777 passed; log: `build/gate-pytest.log`.
- Gate: `uv run ruff check` — pass; log: `build/gate-ruff.log`.
- Type checker: the repository configures none.

For Audit:
- `tests/test_ontology_mutations.py` case `note.ontology.correction` / `note-changed-after-review` asserts `latest processed version` and is not a listed claim case, so it was left unchanged. The review's English job error holds both that phrase and "save the change as a new note". The localized message does not use the phrase.
- A repeat is an event fact here. `event_repeats` reads every link's `same_as_event_id`, on any thesis and in any state, so a repeat through a pending, rejected or other-target link still counts once.

### Intervention record

- None. The repository has no intervention ledger, and the change is a local candidate with no live user outcome to measure.

### Deviations

- None.

## Audit

Candidate: `1861c9b @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)`, tree `baa3b79bf2e5440f42e798c695b60dfab842d1a5`. `c70f1e6` changes only the ledger (`git diff 1861c9b --name-only`). The worktree was clean before and after the audit.

Independence: fresh-context. The auditing context saw only the ledger, `.codex/skills/proposal-audit/`, the repository with its history (including R1's Audit at `e6937a9`), and its own runs on exports. It did not build or prove the candidate, and it did not open the Build or prover scratch work. Own work is under `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-TX8l3G/9b2e811a-8690-4aa2-9e0d-12d04beaa69e/scratchpad/audit/`, written `audit/` below.

Primary-claim verdict: UNPROVED. Evidence: the claim says suggestions follow "after a news note is ingested", and two of the three ingestion paths produce none.
- `uv run pytest -s audit/probes/test_probe.py`, run from `audit/src` with `PYTHONPATH=tests:audit/probes`:
  - `test_scan_ingested_note_gets_suggestions` fails. A new note about a company with a prediction, picked up by the worker's scan (`run_once()`, what `watch` runs), is extracted with 0 suggestion calls. The reader then shows no Process button, so an analyst has no page control to get them. Only a later `process` submission (API or CLI) asked for links.
  - `test_cli_ingest_gets_suggestions` fails. An `ingest` operator job also makes 0 calls.
- `_queue_suggestions` is called only from `worker.py::_run_process`, and `_run_ingest` never calls it. README and AGENTS.md describe the folder scan as normal ingestion.
- R1's Audit accepted this as a residual risk when the claim said "processed". The current claim says "ingested", and an edit can no longer re-offer the note. The decisive witness drives only `process` jobs, so it can't show the claim as worded.
- The rest of the claim is shown. `tests/test_catalyst_resolution.py` is blob `6cf7bfccb29fdcf1fd3fa4fecea5ce046c2b4456` at `3e571ec`, `1861c9b` and `HEAD`, unchanged from Proof. I reran RED at `3e571ec`: 18 failed, 2 passed, the same tests Proof lists. At the candidate, 20 pass. My own mutants of status on `did_not_happen`, driver-before-outcome, driver reopen, detract direction and link repoint were all killed. The diff of `worker.py`, `db/claims.py` and `web/research/views.py` matches the witnessed behavior.
- Every form on the thesis page was submitted through `POST /api/claims` with its own field names and succeeded (`test_every_form_posts`).

Limit: fake LLM only. Forms were posted by a test client, not a browser.

Guardrail verdicts:
- Every logged note is final, with changed and missing shown and `--force` skipping it: PROVED. Evidence: the recorded and old edit and delete cases, the old-note case, the catalog case and the force and move case pass, and 4 of them were RED at `3e571ec` beyond the missing claim kinds' cases. My probe `test_restore_and_revert_and_move_after_missing` passes (a missing note found at a new path is relinked, and a reverted edit is current again). My mutant that drops missing notes from the scan was killed. My mutant restoring the `entities_recorded` gate survives, because every writable open now sets the flag, so behavior is the same. `pipeline.py`, `services/notes.py` and `tests/test_repair.py` were inspected. Limit: force, new and moved notes are regression guards that were never RED, as Proof says.
- Old entity lists are rebuilt on a writable open and become correctable, and a changed note's correction says to save a new note: PROVED. Evidence: the rebuild witness and both wording cases were RED and pass. The mutant including synthesized edges was killed. `tests/test_db.py::test_a_failed_entity_list_rebuild_rolls_back_and_the_next_open_finishes_it` covers the one transaction. Limit: no real old database was opened, and wording is checked in English.
- Old claim shapes give the new shape when empty, refuse with a row, and the new shape survives reopening: PROVED. Evidence: the 5 shape cases pass, and all but Phase 1 rows were RED. The mutant that drops tables with rows was killed. Beyond the witness DDL, databases created by the real code at `e54a391` and `4698473` gave the new shape when empty and raised `LegacyClaimRowsError` with one thesis (`test_real_old_db`, 4 cases pass). Limit: the Phase 1 shape is tested only from witness DDL. Dropping the `claim_catalysts.thesis_id` check survives the witness, but that shape is covered by `tests/test_claims.py::test_opening_a_one_event_database_without_links_gives_the_new_shape_or_refuses` and my probe.

Scope and duty verdict: scope HELD; duties VIOLATED.
- Scope evidence: every changed file in `git diff e54a391 1861c9b --stat` is in Frame's Include or `Invariants changed`. I compared changed tests by function. Every changed or removed existing test, and every changed README invariant, matches a listed entry. The unlisted `note-changed-after-review` case still passes unchanged. The reuse Frame named was extended, and the one rejected cheaper design was not built. Removing `delete_ingestion_log` and `fully_ingested` follows from final notes.
- Constraint capture evidence: the final-note, claim-reshape, `ON CONFLICT` and evidence-count entries each have a Why and a Guarded by. A script found all 95 tests cited in README and `docs/architecture/` in their files.
- Duty violated: the approved Proposal says "Verdicts, links and status changes keep a dated history." A direct status edit keeps none. `test_direct_status_edit_history` moves a thesis to `in` by a link, then edits it to `out` through `claim.thesis.edit`. The thesis is `out`, the history ends at the move to `in`, and the earlier reason is overwritten with no dated record. `worker.py::_apply_claim` calls `edit_thesis` without `record`, and nothing in `Invariants changed`, Frame or Build's "Deviations: None" narrows the sentence. The direct edit matters because the first outcome verdict stands, so it is how an analyst corrects a wrong move. The epic's "Built by" text says the history retains status changes, which is not true for these, against Frame's docs obligation.
- R1 is answered: editing or deleting a linked note no longer fails a job or blocks a scan, shown by the edit and delete witnesses and the changed paths in `pipeline.py`.

Limit: behavior was judged on exports at fixed revisions. Frame's own claims never mention a direct edit's history, so this duty rests on the Proposal and the epic text.

Test homes:
- `tests/test_catalyst_resolution.py`: the Proof-authored decisive witness in its Frame-named owner, unchanged by Build.
- `tests/test_db.py`: schema CHECKs, links, merges, old shapes and the rebuild, owned by the store tests.
- `tests/test_claims.py`: claim pages, evidence counts and old claim shapes, owned by the claim tests.
- `tests/test_worker.py` and `tests/test_ontology_mutations.py`: job kinds, refusals, suggestion checks, decisions and the window, owned by the worker and kind inventories.
- `tests/test_llm_router.py`: fallback for the suggestion call. `tests/test_i18n.py`: six languages. `tests/test_web_notes.py`: catalog and reader state. `tests/test_repair.py`: repair leaves facts alone.
- `tests/test_pipeline.py`, `tests/test_relationships.py`, `tests/test_canonical_vocabulary.py`, `tests/test_official_facets.py`: amended in place under `Invariants changed`.

Full gates: FAIL. Commands, run by me on an export of `1861c9b`:
- `uv run pytest -q`: 777 passed.
- `uv run ruff check`: all checks passed.
- `uv run pytest tests/test_catalyst_resolution.py -q`: 20 passed.

Every command passes. The verdict is FAIL because the required decisive witness does not prove the primary claim as worded. Limit: offline only. No type checker is configured.

Residual risks:
- A database whose claim tables hold even one old-shape thesis refuses the worker's writable open. The Proposal says there is no real data, but the server database was not inspected.
- A same-event mark from a pending or rejected suggestion still reduces evidence counts, on any thesis. Build states this choice. A wrong mark the analyst rejected keeps counting two reports as one.
- The thesis edit form posts its whole prefilled status. A page opened before an automatic move, then saved for a wording change, undoes the move, and leaves no dated record.
- Prompt quality, live providers and a browser are unproven.

Recommendation: REVISE
Packet: The requester or Frame first settles two sentences.
1. Ingestion path. Either suggestions follow every ingestion (the smallest change is in `worker.py`, with a decision on notes a scan has already ingested), or the final primary claim, Proposal sentence and docs say "processed" and say how an analyst gets suggestions for a scanned note. If suggestions follow every ingestion, Proof adds a scan case and an operator `ingest` case to the primary witness in `tests/test_catalyst_resolution.py`, observed RED at `1861c9b`.
2. Direct status edits. Either `claim.thesis.edit` records a dated status row when the status changes (`worker.py`, `db/claims.py`, a test in `tests/test_worker.py` seen RED first), or the requester agrees that direct edits have no dated history, and `docs/proposals/epics/theme-catalysts.md` says so.

Re-audit needs: the settled text, the amended witness blob with RED and GREEN output if code changes, the other witnesses unchanged, and `uv run pytest -q` and `uv run ruff check` passing.

## Revisions

### R1 — 2026-11-28 — "the `process` job's ingestion writes" protected by Frame
- Verdict: REVISE — editing or deleting a processed note whose events carry claim links fails on the no-cascade `claim_links.event_id` foreign key; the `process` job retries forever and a deleted note blocks every later scan.
- Changed: `docs/proposals/catalyst-resolution.md` Proposal — the requester made every ingested note immutable and a deleted note keep its facts, so linked events are never removed by note changes; Frame, Proof, Build and Audit rerun from that.
- Re-audit: pending at the time of this entry; the next Audit section records it.
