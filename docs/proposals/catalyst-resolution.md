---
proposal_id: "catalyst-resolution"
state: PROPOSAL
witness: independent
candidate: "unassigned"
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

## Proof

## Build

## Audit

## Revisions

### R1 — 2026-11-28 — "the `process` job's ingestion writes" protected by Frame
- Verdict: REVISE — editing or deleting a processed note whose events carry claim links fails on the no-cascade `claim_links.event_id` foreign key; the `process` job retries forever and a deleted note blocks every later scan.
- Changed: `docs/proposals/catalyst-resolution.md` Proposal — the requester made every ingested note immutable and a deleted note keep its facts, so linked events are never removed by note changes; Frame, Proof, Build and Audit rerun from that.
- Re-audit: pending at the time of this entry; the next Audit section records it.
