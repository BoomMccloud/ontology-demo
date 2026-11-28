---
proposal_id: "catalyst-resolution"
state: PROVED
witness: independent
candidate: "a1d6065 @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)"
---

# Proposal: Theme Catalysts Phase 2, Resolve Catalysts From News

## Proposal

Status: approved by the requester on 2026-11-28, and amended by the requester the same day after Audit R1 (note immutability).

### Intent

Make step 5 of the Apple hunch demo real: new data comes in, validating catalysts. As new headlines arrive, each piece of news is mapped directly to the underlying driver it confirms or breaks, gradually tipping the thesis one way or the other.

This is Phase 2 of [Theme Catalysts](epics/theme-catalysts.md), "establish the feedback loop":

- Link ontology events to the catalyst they resolve, and as evidence for its outcome.
- Mark whether the catalyst occurred and, separately, whether its outcome followed. Each can have a different date. Keep an item open when the evidence is insufficient.
- When a catalyst's window passes without the event, record it as did not occur and leave the thesis's status unchanged.
- When a catalyst's outcome follows, move the thesis's status as its polarity sets, and record the reasoning.
- Retain the original expectation and a dated history of evidence, decisions, and status changes.
- When the evidence warrants a new fact, record it as a proposed fact and review it before applying it through the existing write workflow.
- Count repeated coverage of the same underlying event as one piece of evidence, and corroborate material changes prompted by rumors.

Don't let people edit the note. Every ingested note is final: if its file later changes on disk, the worker keeps the original facts, flags the note as changed, and says to save the change as a new note. If a processed note's file is deleted, its facts stay in the ontology and the note shows as missing on disk. This keeps the events that catalysts and suggestions point at from ever disappearing.

For the demo, `.demo/simulate_news.py` feeds headlines through real ingestion today; after this change the same run should show catalysts resolving on Apple's thesis.

### Tentative primary claim

When a news note is ingested, the events it produces can be linked to the catalysts they resolve or bear on, and a teammate can see on the thesis each catalyst's occurred and followed verdicts change, with the linked evidence, the dates, and the thesis's resulting status.

### Why now

The claim graph and its verdict fields are merged on main (2026-11-28), but nothing can set them yet, so the demo's step 5 cannot run on the real app.

### Known constraints

- The claim graph stays separate from the ontology: claims point into it by ID, and the ontology never refers to a claim.
- Occurred and followed are separate verdicts, and followed is graded only after the catalyst occurred.
- Every ingested note is immutable: a changed file keeps its original facts and is flagged; a deleted file keeps its facts and is flagged missing.
- A proposed fact is reviewed before it is applied through the existing write workflow.

### Non-goals

- What-if scenarios, probabilities, and calibration.
- Scoring whether the thesis was right against the world (the epic's "Later" phase).
- Updating the prototype.
- Proposed facts: a resolved catalyst proposing an ontology change for review. A later proposal.

### Open choices

None. The requester settled them on 2026-11-28:

1. Mapping: the agent suggests links from ingested events to catalysts, each with a short reason, and the analyst confirms or rejects each one.
2. A catalyst whose outcome is marked followed moves the thesis's status automatically, as its polarity sets, with the reason recorded. The analyst can still edit status directly.
3. A catalyst whose window passes without its event is marked did not occur automatically, and the thesis's status is unchanged.
4. Sequence: this proposal ships linking, the two verdicts, the automatic moves above, the dated history, and counting repeated coverage of one underlying event as one piece of evidence. Proposed facts come later.
5. Notes (2026-11-28, after Audit R1): every ingested note is immutable, and a deleted note keeps its facts, flagged missing.

## Frame

Candidate: `8ecb255 @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)`; code tree identical to the Build commit `00e955e`, which this rerun extends rather than discards.

### Verified reality
- `uv run pytest -q` at the candidate — 682 passed, including the Build's protected witness `tests/test_catalyst_resolution.py` (blob `07949916f70798ed6398969b5d17af92f0712381`), 4 passed; limit: no test changes or removes a note whose events carry claim links.
- Audit R1 probe `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-Srd2IS/99adb73d-1ffb-4b88-ba3f-13a991992434/scratchpad/probe/test_probe_reprocess.py` — proves an edited linked note's `process` job retries forever on "FOREIGN KEY constraint failed" and a deleted one blocks every later scan.
- `src/stock_ontology/pipeline.py` — a note's events are deleted in exactly three paths: `_clear_prior_artifacts` (`:511`) before re-extracting a changed note, from `process_note` (`:829`, which re-extracts when the hash differs or `entities_recorded` is unset) and `run` (`:1021`, step 4, when the hash differs or `force`); the step-3 removal loop (`:1075`) for files gone from disk; and `repair.py:119` orphan cleanup for artifacts with no ingestion log entry. Corrections (`_correct_note`) never delete events.
- `pipeline.py::_current_note_doc` — corrections already refuse with `NoteConflictError` when the file's hash no longer matches the recorded one; limit: that refusal is silent about why.
- `services/notes.py::save_pasted_note` — the app already never overwrites a note; edits happen to files on disk.
- `services/notes.py::has_changes` and `scan_notes` — the scan treats a changed or missing file as work to do, so it would keep queueing scans for an immutable changed note unless told otherwise.
- `src/stock_ontology/cli.py:157` `ingest --force` — "Re-ingest all files even if unchanged", which replaces every note's events.

### Final primary claim
- The catalyst-resolution claim as built (suggest, accept, verdicts, status move, window pass, dated history, evidence counted once), plus: once a note is processed, its facts are final. If its file changes on disk, the worker keeps the original events, views and edges, records the note as changed, and does not re-extract it; if its file is deleted, its facts stay and the note is recorded as missing. Neither case fails a job, blocks a later scan, or breaks a claim link, and the note reader says the note changed or is missing and that a change should be saved as a new note.

### Routing
- Witness: `independent`
- Why: it changes when ingestion replaces stored facts, the core note lifecycle, and protects claim records that point at them.
- Human-owned irreversible action: pushing `main` and deploying.

### Decisive witness
- Layer: worker-backed integration with a fake LLM, as the existing witness does.
- Permanent owner: `tests/test_catalyst_resolution.py` (Proof amends it), with ingestion rules in `tests/test_pipeline.py`.
- Witness: with a pending suggestion and an accepted link on a note's events, editing the note's file and running `process` and a scan leaves its events, links and verdicts unchanged, records the note as changed, and lets a new unrelated note ingest; deleting the file leaves them unchanged, records it missing, and lets later notes ingest; the note reader page shows each state.

### Guardrail claims
- A new note, and a note whose earlier processing never completed (`entities_recorded` unset or no log entry), still ingests normally.
- A moved note (same content, new path) is still relinked, not treated as changed or missing.
- The existing catalyst-resolution witnesses stay green unchanged, including the refused raw delete of a linked event.

### Supporting obligations
- An ingestion-log state for changed and missing notes, set by `process_note` and `run`, which skip re-extraction and removal for them; `has_changes` stops reporting them so scans don't loop.
- The note reader and catalog show the state, with locale keys in six languages.
- Corrections on a changed note keep refusing, now with the changed-note message.
- `ingest --force` skips fully ingested notes; its CLI help says so.
- `repair` orphan cleanup is unaffected: changed and missing notes keep their log entries, so their artifacts are not orphans.
- Docs: README ingestion constraints, `docs/architecture/pipeline.md`.

### Allowed scope
- Reuse: the ingestion log (`get_note_state`, `update_ingestion_stat`), `process_note`, `run`, `has_changes`, the note reader's `NoteDetail`, and the Build already on the branch.
- Cheaper alternative: drop pending suggestions and snapshot accepted links when events are replaced; rejected because the requester chose immutable notes instead.
- Include: the pipeline, notes service, note reader view and template, locales, tests and docs above, on top of the existing Build.
- Exclude/protect: the claim graph behavior already built and witnessed; extraction prompts and consensus synthesis; `save_pasted_note`; the prototype and `.demo/`.

### Invariants changed
- `README.md` "Write every note's rows inside one `OntologyDB.transaction()` that first clears that note's prior artifacts" and "Take a note's `doc_id` from its ingestion log entry" — today: a changed note's artifacts are cleared and rewritten; after: an ingested note is never re-extracted; the clear-then-write rule applies only to its first complete processing.
- `README.md` "Treat an extraction as current only when its source hash matches" — today: a hash mismatch means the extraction is stale and Process re-extracts; after: a hash mismatch marks the note changed, and its recorded extraction stays the current one.
- `src/stock_ontology/cli.py:157` `--force` help — today: "Re-ingest all files even if unchanged."; after: force re-reads only notes not yet fully ingested.
- `tests/test_pipeline.py` tests that re-extract an edited note or remove a deleted note's artifacts (to be listed by Proof) — today: edits re-extract and deletions remove; after: both keep the original facts.

### Decisions required
- None. The requester settled the one decision on 2026-11-28: `ingest --force` skips notes already ingested, so it only re-reads files the log has not fully ingested, and extraction fixes apply to new notes only.

## Proof

Candidate: `f960761 @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)`. Its code tree equals the Build commit `00e955e`. The amended witness `tests/test_catalyst_resolution.py` is uncommitted (` M`). No `src/` or ledger change.

**Protected witness**
- Catalyst-resolution claim as built (suggest, accept, verdicts, status move, window pass, dated history, evidence counted once) — `tests/test_catalyst_resolution.py` / `test_news_suggests_catalyst_links_and_accepted_ones_set_verdicts_move_status_and_keep_a_history`, `test_ingestion_and_consensus_are_unchanged_when_suggesting_fails_or_has_nothing_to_ask[suggestion call fails|no open catalyst]`, `test_merging_or_deleting_a_linked_event_keeps_claim_links_consistent`
  - Defect and boundary: these were proven RED before the first Build on blob `07949916f70798ed6398969b5d17af92f0712381`. The boundary is the worker, the LLM, the `claim_*` rows, the thesis context, and `GET /thesis/{id}`.
  - Assertion: unchanged. All four keep every original assertion. The only edits to shared helpers are additive: `_NewsLLM.extract_calls`, and the `NOTE_3` and `NOTE_4` scripts. Proves the guardrail "the existing catalyst-resolution witnesses stay green unchanged", including the refused raw delete of a linked event. Limit: as recorded in the first Proof.
- Edited note keeps its facts — `tests/test_catalyst_resolution.py` / `test_an_ingested_note_keeps_its_facts_and_claim_links_when_its_file_changes`
  - Defect and boundary: processing a changed note clears and re-extracts its events, which `claim_links.event_id` points at. The `process` job then retries forever on a foreign-key failure. The boundary is the note file on disk, the worker's `process` job and scan, the ingestion log, the claim rows, and the note reader.
  - Assertion: the setup is one accepted link and one pending suggestion on the note's events. After the file is edited, the new `process` job succeeds and a scan runs. The note is extracted only once. Its event IDs, every `claim_links` row, the pending suggestions, the verdicts, and the catalyst `event_id`s are all unchanged. `get_note_state` shows `disk_state == "changed"` with the original `content_hash` and `doc_id`. `has_changes` is False, and no job is left unfinished. `GET /catalog?file=nvda_1.md` returns 200 with `data-note-state="changed"` and the entity. A new unrelated note then ingests with `disk_state == "current"`, and its reader page shows neither marker. Proves the edit half of the primary claim and the new-note guardrail. Limit: it does not check the reader's wording, the locales, the catalog list view, or the correction refusal message.
- Deleted note keeps its facts — `tests/test_catalyst_resolution.py` / `test_an_ingested_note_keeps_its_facts_and_claim_links_when_its_file_is_deleted`
  - Defect and boundary: the scan's removal step deletes a vanished note's events, fails on the claim foreign key, and blocks every later scan. The boundary is the file system, the scan `ingest` job, the ingestion log, the claim rows, and the note reader.
  - Assertion: after the file is deleted, the scan leaves no unfinished job. Events, links, suggestions and verdicts are unchanged. The log keeps `doc_id` with `disk_state == "missing"`, and `has_changes` is False. The reader returns 200 with `data-note-state="missing"`. A later note ingests through a scan. The pending suggestion on the deleted note's event can still be accepted and grades the catalyst `followed`. Proves the delete half of the primary claim. Limit: same as the edit test.
- `ingest --force` and moved notes — `tests/test_catalyst_resolution.py` / `test_ingest_force_skips_ingested_notes_and_new_and_moved_notes_behave_as_before`
  - Defect and boundary: `ingest --force` re-extracts every ingested note. The boundary is the operator `ingest` job, the pipeline `run`, and the ingestion log.
  - Assertion: an `ingest` operator job with `force: True` succeeds. `seed.md` and the processed note are each extracted only once, while a not-yet-ingested note is extracted once. The processed note's event IDs are unchanged. A moved note (same content, new path) is relinked: the old path has no log entry, the new path keeps its `doc_id` with `disk_state == "current"`, there is no re-extraction, `has_changes` is False, and no job is left unfinished. Proves the `--force` decision and the moved-note guardrail. Limit: it does not check the CLI help text, and it does not cover a note whose earlier processing never completed.
- Interface fixed in the module docstring:
  - `get_note_state(file)` and each `get_ingestion_log()` row carry `"disk_state"`: `"current"`, `"changed"` or `"missing"`. The recorded `content_hash` and `doc_id` stay.
  - A `process` job for a changed note, and a scan over a changed or deleted note, record that state, succeed, and neither re-extract nor remove the note.
  - `services.notes.has_changes` stops reporting a note once its state is recorded.
  - An `ingest` job with `force` re-reads only notes that are not fully ingested.
  - A moved note keeps its `doc_id` at the new path with `"current"`.
  - `GET /catalog?file=<rel>` carries `data-note-state="changed"`, or renders a missing note at 200 with `data-note-state="missing"`. A current note carries neither.
- Protected paths: `tests/test_catalyst_resolution.py`.
- Protected revision: git blob `27cf3faca1e8501b80418e926c395401c29eaef9` (`git hash-object tests/test_catalyst_resolution.py`) on top of `f960761`. This replaces `07949916f70798ed6398969b5d17af92f0712381`.

**Red evidence**
- `uv run pytest tests/test_catalyst_resolution.py -v` gives 3 failed and 4 passed, with no errors. Each failure is the missing behavior:
  - File changes: the edited note's `process` job is `queued`, not `succeeded`. The worker logs "attempt 1 failed: FOREIGN KEY constraint failed", which is the R1 defect.
  - File deleted: `_unfinished_jobs == [('ingest', 'queued', 'FOREIGN KEY constraint failed')]`, so the scan is blocked by the removal of the linked note.
  - Force: "ingest --force never re-extracts a fully ingested note". The extract calls were `['seed.md', 'nvda_1.md', 'nvda_1.md', 'nvda_2.md', 'seed.md']`.
  - The 4 existing witnesses pass on the Build.
  - Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-Srd2IS/99adb73d-1ffb-4b88-ba3f-13a991992434/scratchpad/logs/catalyst-resolution-red-r1.log`.
- In each new test, the assertions after its first failing line did not run on this candidate, so they were not observed RED. That covers `disk_state`, `has_changes`, the reader markers, later notes, the moved note, and the accept after delete. Build must make the whole file GREEN without editing it.
- The note-immutability claim has no proof until this command is observed RED. That is recorded above.

**Supporting test plan**
- `tests/test_pipeline.py` tests that the "Invariants changed" override. Build rewrites each one to the immutable rule, keeping its other assertions:
  - `test_pipeline_ingest_idempotent_edit_delete_and_resolution`: an edit at `:476`/`:489` re-extracts, and a delete at `:501` removes artifacts.
  - `test_pipeline_sets_edge_basis_by_code_not_by_llm`: an edit at `:1745` expects `files_processed == 1` and a SUPERSEDES consensus.
  - `test_reingesting_one_note_clears_only_its_own_pending_edges`: an edit at `:1994` re-extracts.
  - `test_registry_person_identity_correction_survives_matching_extraction`: an edit at `:2191` then `process_note` re-extracts.
  - `test_reingest_never_sets_or_changes_person_accuracy`: an edit at `:2402` re-extracts.
  - Build should also check `test_selected_note_cannot_replace_a_newer_batch_extraction` and `test_apply_note_correction_writes_reviewed_person_and_edges_and_queues_consensus`. The second edits at `:2525` and expects a `NoteConflictError`, which the immutable rule keeps with the changed-note message.
- Outside `tests/test_pipeline.py`, `tests/test_db.py::test_moves_handle_root_folder_ambiguity_reused_paths_and_force` also asserts "--force reads and re-extracts everything" (`:986-988`), so Build must rewrite it to the skip rule.
- A note whose earlier processing never completed still ingests → Build: `tests/test_pipeline.py::test_pipeline_mid_note_failure_leaves_no_rows_and_rerun_yields_one_copy` stays green unchanged, plus one case with `entities_recorded` unset. Catches the immutable skip swallowing an unfinished note.
- A correction on a changed note refuses with the changed-note message → Build: `tests/test_web_notes.py` or `tests/test_pipeline.py`. Catches a silent refusal.
- `repair` orphan cleanup leaves changed and missing notes' artifacts alone → Build: `tests/test_repair.py`. Catches repair deleting a missing note's facts.
- Reader and catalog locale keys in six languages → Build: `tests/test_i18n.py`.
- The `--force` CLI help text → Build: a CLI help assertion in `tests/test_worker.py` or `tests/test_db.py`.
- From the first Proof: the mutation cases per kind (`tests/test_ontology_mutations.py`), `_DECLARED_KINDS` (`tests/test_worker.py`), `claim_links` and `claim_history` DDL (`tests/test_db.py`), and router fallback (`tests/test_llm_router.py`) stay Build-owned.

## Build

## Audit

## Revisions

### R1 — 2026-11-28 — "the `process` job's ingestion writes" protected by Frame
- Verdict: REVISE — editing or deleting a processed note whose events carry claim links fails on the no-cascade `claim_links.event_id` foreign key; the `process` job retries forever and a deleted note blocks every later scan.
- Changed: `docs/proposals/catalyst-resolution.md` Proposal — the requester made every ingested note immutable and a deleted note keep its facts, so linked events are never removed by note changes; Frame, Proof, Build and Audit rerun from that.
- Re-audit: pending at the time of this entry; the next Audit section records it.
