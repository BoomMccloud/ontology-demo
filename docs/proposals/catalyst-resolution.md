---
proposal_id: "catalyst-resolution"
state: PROPOSAL
witness: builder
candidate: "unassigned"
---

# Proposal: Theme Catalysts Phase 2, Resolve Catalysts From News

## Proposal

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

For the demo, `.demo/simulate_news.py` feeds headlines through real ingestion today; after this change the same run should show catalysts resolving on Apple's thesis.

### Tentative primary claim

When a news note is ingested, the events it produces can be linked to the catalysts they resolve or bear on, and a teammate can see on the thesis each catalyst's occurred and followed verdicts change, with the linked evidence, the dates, and the thesis's resulting status.

### Why now

The claim graph and its verdict fields are merged on main (2026-11-28), but nothing can set them yet, so the demo's step 5 cannot run on the real app.

### Known constraints

- The claim graph stays separate from the ontology: claims point into it by ID, and the ontology never refers to a claim.
- Occurred and followed are separate verdicts, and followed is graded only after the catalyst occurred.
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

## Frame

<!-- Replaced only by proposal-frame. Include verified reality; one primary claim;
guardrail claims; supporting obligations; allowed scope with the reuse it extends and
the cheaper alternative it rejected; routing; witness owner; invariants changed;
blocking decisions. -->

## Proof

<!-- Replaced only by proposal-prove, or by the orchestrator with the builder-route
deferred-witness status. Reference native witness path, exact command, concise RED
result, and candidate identity. -->

## Build

<!-- Replaced only by proposal-build. Reference changed paths, protected witnesses,
exact GREEN command(s), concise result, candidate identity, and deviations. -->

## Audit

<!-- Replaced only by proposal-audit, and only after its outgoing verdict has been
appended to Revisions. Record primary/guardrail and scope/duty verdicts,
deterministic gate references, residual risks, and ACCEPT/REVISE/REJECT. -->

## Revisions

<!-- Append-only, written by the orchestrator. One entry per audit REVISE and the
work that answered it. Never delete an entry, never edit an earlier one, and never
move Frame, Proof, Build or Audit history into it. Empty until the first REVISE. -->
