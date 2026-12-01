---
proposal_id: "replaced-events-and-dated-relationships"
state: PROPOSAL
witness: builder
candidate: "e89c80f @ worktree/replaced-events"
---

# Proposal: Replaced Events

Status: approved, 2026-12-01. Asked "Approve replaced events first, marked by a PM?", the requester answered "Yes, approve". That is recorded as approval of this proposal, its contract amendment and the recommendations below. The draft also covered dated relationships, change 4 of the plan. They're left to a later ledger, before the first real notes are ingested, and nothing here builds them. This is change 3 of [Numbers, Dates and Memory for the Ontology and Claim Graph](ontology-and-claim-changes.md), which explains it, and half of step 1.3 of the epic. `witness: builder` is the template's default. Frame sets the real value.

## What it's for

| | Today | After |
| --- | --- | --- |
| **Replaced event.** A March note says a launch is planned for September. A June note says November. | Two events. Nothing says which is newer information about the same thing. | The September event shows "Replaced by" the November one. Both keep their date, status and text. |

The example is made up.

## Proposal

Drafted under `proposal-intake`. The human owns and approves this section.

### Intent

Let newer information replace older information without rewriting what the earlier note said.

### Tentative primary claim

A PM can mark a newer event as replacing an older one, and a reader of either event sees it, while both events stay as their notes stated them.

### Why now

The requester put the ontology before the front end, and this is the next ontology step in the epic.

### Known constraints

From the approved plan:

- One event can supersede another. The edge goes from the newer event to the older one and changes neither.
- An event replaces only an event. A market consensus replaces a market consensus as it does now.
- A catalyst keeps the event a PM matched to it, even if another event replaces that event. Nothing asks about it again.
- The contract is updated before this is built.
- Keep it simple.

### Non-goals

- Merging duplicate reports of one event.
- Turning a rumored event into an occurred one, or a "failed" event status.
- Changing a catalyst's match, a grade, evidence or a question.
- `SUPPORTS` and `CONTRADICTS` endpoints.
- Dates and scope on relationships, and denied relationships.
- The LLM marking or suggesting a replacement.

### Open choices

None open. Settled by the requester on 2026-12-01: a PM marks a replacement by hand, and replaced events are built without dated relationships.

Taken as recommended, unless the requester overrules them:

1. The PM decides which event is newer. Event dates aren't compared, since a launch can move earlier. On 2026-12-01 the requester dropped a date-order rule: "yes, drop it, kiss". An event can't replace itself, and replacements can't form a loop.
2. A replaced event stays in every list, marked "Replaced by", with a link. Nothing is hidden.
3. A PM can remove the mark.

### Contract amendment

Wording for `demo-data-model.md`, approved with this proposal and applied just before building:

- **Edges:** `SUPERSEDES` also goes from a newer event to an older event. A pair is view to view or event to event, never mixed.
- **Structural limits 1 and 2:** still true. Add that an event marked as replaced keeps its status, date and text, and that marking isn't merging.
- **Relationship correction (O2):** a PM can add and remove the event `SUPERSEDES` mark.
- **Part 5, "nothing is added to the ontology":** add this.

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
