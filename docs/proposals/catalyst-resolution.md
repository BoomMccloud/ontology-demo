---
proposal_id: "catalyst-resolution"
state: PROPOSAL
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

## Proof

## Build

## Audit

## Revisions

### R1 — 2026-11-28 — "the `process` job's ingestion writes" protected by Frame
- Verdict: REVISE — editing or deleting a processed note whose events carry claim links fails on the no-cascade `claim_links.event_id` foreign key; the `process` job retries forever and a deleted note blocks every later scan.
- Changed: `docs/proposals/catalyst-resolution.md` Proposal — the requester made every ingested note immutable and a deleted note keep its facts, so linked events are never removed by note changes; Frame, Proof, Build and Audit rerun from that.
- Re-audit: pending at the time of this entry; the next Audit section records it.
