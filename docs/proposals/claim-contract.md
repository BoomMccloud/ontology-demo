---
proposal_id: "claim-contract"
state: PROPOSAL
witness: builder
candidate: "unassigned"
---

# Proposal: Match the Claim Layer to the Customer's Data Contract

## Proposal

Status: approved by the requester on 2026-11-30, with the five choices below settled as recommended.

### Intent

The model was updated after significant talks with the customer, and the new model is the desired one. Make the claim layer match it: `docs/prototypes/demo-data-model.md` and the rules in `AGENTS.md`. It replaces the predictions and drivers built in `catalyst-resolution`, which was accepted and never merged.

Make sure the underlying system works before the new front end is connected to it.

### Tentative primary claim

A PM can match an eligible event to a catalyst, link dated evidence to a thesis or to a catalyst whose event occurred, and grade the catalyst's prediction, and only the PM can accept, reject or reopen the thesis.

### Why now

The front end is being built to the contract. Merging predictions and drivers would move main away from it. There is no real data to migrate.

### Known constraints

- A catalyst has one watched event, one expected outcome, a date to watch by, and a required settle by date that can't be before it.
- Only a `news`, `earnings` or `meeting` event that occurred, is about the thesis's company, and is dated from the day the catalyst was added to its by date can resolve it.
- Evidence is an event that occurred, or an analyst report, channel check or rumor. It's dated and about the company. On a catalyst, it's dated on or after the catalyst's event. Never `pm_view` or `consensus`.
- Evidence lives in `claim_evidence`, as the contract's Part 5 gives it. No suggestions table and no history table.
- Thesis status is open, accept or reject. Nothing moves it but the PM, with a reason. A settled thesis asks nothing.
- A passed date only asks. It never marks an event or a prediction.
- Nothing is graded before the event occurred. Grading by hand, with no record, is allowed and labeled.
- The job that writes an answer enforces these rules.
- Keep from `catalyst-resolution` what the contract allows: final notes, and the fixes from the live test.
- Local only. No push, deploy, or opening the real or server database.

### Non-goals

- The new front end and its screens.
- Login, performance per PM, and who graded or settled.
- Market consensus leaving out `pm_view`. It's in the contract and can ship separately.
- Small fixes the requester set aside on 2026-11-29.

### Open choices

None. Settled by the requester on 2026-11-30:

1. Every ingested note is final, as `catalyst-resolution` built it. This is stricter than the epic's draft, which protects only a note with a matched event.
2. No history table, as the contract says.
3. The model suggests evidence only, stored in `claim_evidence`. People match events by hand.
4. Event dates are fixed first, as a small separate change.
5. The existing thesis page is updated just enough to use and test this. The rest is for the new front end.

## Frame

## Proof

## Build

## Audit

## Revisions
