---
proposal_id: "claim-history"
state: PROPOSAL
witness: builder
candidate: "unassigned"
---

# Proposal: Claim History and Locked Predictions

## Proposal

Status: draft for the requester's approval, 2026-11-30. This is step (a) of [Numbers, Dates and Memory for the Ontology and Claim Graph](ontology-and-claim-changes.md), which explains it as change 6, with terms, today's behavior and an example.

### Intent

Keep a dated history of our claims, so we can revisit what we believed and why, and make better predictions. Record everything. Lock a prediction once its event is matched, and let the PM change the link to a different event instead of deleting anything.

### Tentative primary claim

A PM can open a thesis and see everything that was recorded about it and its predictions, in order and dated, including what each change replaced and why.

### Why now

History has to exist before the first real thesis.

### Known constraints

- Record everything: theses, predictions, matches, grades, and every evidence link and removal.
- A prediction whose event is matched is locked, and its thesis can't be deleted.
- The PM can change the link to a different event, or put the prediction back to Waiting with a reason. They don't have to delete it. Every match stays in history, including one fixed seconds later.
- A prediction put back to Waiting stays locked.
- The app doesn't judge a match or ask about it again. A matched prediction shows other eligible events that arrived after the match.
- A thesis can be reworded, with every version kept in history.
- Only a PM settles or reopens a thesis. The app never grades or asks about a thesis.
- History doesn't wait for login. Who made a change does.
- The contract is updated before this is built. The amendment is below.
- Local only. No push, deploy, or opening the real or server database.

### Non-goals

- Login, and who made a change.
- Likelihood and stacking.
- Measurable tests, observations and metrics.
- Scenarios.

### Open choices

None open. Settled by the requester on 2026-11-30: record everything, change the link instead of deleting, versioned history for a reworded thesis, both moves for a wrong match, and show only.

Taken as recommended, unless the requester overrules them:

1. When the link changes or goes back to Waiting, the grade goes back to Waiting too, since it was about the old event. History keeps it.
2. When the link changes or goes back to Waiting, evidence on the prediction that no longer fits leaves it, and stays in history. Evidence on the thesis isn't touched.
3. A prediction also locks when its event is marked Did not occur.
4. On a settled thesis, the PM reopens it before either move, as for other answers about its predictions.

### Contract amendment

Proposed wording for `demo-data-model.md`, for the requester to approve with this proposal:

- **Decision 7:** "No other new fields in this version, except a claim history. No suggestions table or processed date."
- **Parked 1, Locking:** removed, since this does it.
- **Actions on a thesis:** add changing a matched event, and putting a matched prediction back to Waiting with a reason. A thesis with a locked prediction can't be removed. Rewording keeps every version.
- **Catalyst detail:** a matched prediction lists other eligible events that arrived after the match. Nothing asks.
- **Recently changed:** can show what a value was before.
- **Out of date lines, corrected in the same edit:** that the app can still edit a saved catalyst, and that evidence links and evidence suggestions aren't built.

## Frame

Not started.

## Proof

Not started.

## Build

Not started.

## Audit

Not started.

## Revisions

None.
