---
proposal_id: "catalyst-resolution"
state: FRAMED
witness: independent
candidate: "00e955e @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)"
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

## Build

## Audit

## Revisions

### R1 — 2026-11-28 — "the `process` job's ingestion writes" protected by Frame
- Verdict: REVISE — editing or deleting a processed note whose events carry claim links fails on the no-cascade `claim_links.event_id` foreign key; the `process` job retries forever and a deleted note blocks every later scan.
- Changed: `docs/proposals/catalyst-resolution.md` Proposal — the requester made every ingested note immutable and a deleted note keep its facts, so linked events are never removed by note changes; Frame, Proof, Build and Audit rerun from that.
- Re-audit: pending at the time of this entry; the next Audit section records it.
