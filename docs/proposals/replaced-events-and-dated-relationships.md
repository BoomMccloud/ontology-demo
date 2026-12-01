---
proposal_id: "replaced-events-and-dated-relationships"
state: PROPOSAL
witness: builder
candidate: "unassigned"
---

# Proposal: Replaced Events and Dated Relationships

Status: draft for the requester's approval, 2026-12-01. This is changes 3 and 4 of [Numbers, Dates and Memory for the Ontology and Claim Graph](ontology-and-claim-changes.md), which explains them, and step 1.3 of the epic. `witness: builder` is the template's default. Frame sets the real value.

## What it's for

| | Today | After |
| --- | --- | --- |
| **Replaced event.** A March note says a launch is planned for September. A June note says November. | Two events. Nothing says which is newer information about the same thing. | The September event shows "Replaced by" the November one. Both keep their date, status and text. |
| **Dated relationship.** A note says a person was CFO until 2024 and CEO after. | One job link. The second merges into the first. | Two links, each with its dates. |
| **Scope.** A note says two companies compete in etching and lithography. | One `COMPETE` link, for the first area. | Two links, one for each area. |
| **Denied relationship.** A note says A doesn't compete with B. | It can be stored as A competes with B. | Nothing is stored. The sentence stays in the note. |

The examples are made up.

## Proposal

Drafted under `proposal-intake`. The human owns and approves this section.

### Intent

Let newer information replace older information without rewriting what the earlier note said. Let a current and a former relationship both be true in their own periods, and never store "A doesn't compete with B" as "A competes with B".

### Tentative primary claim

A reader can see that a later event replaced an earlier one, and when and in what scope a relationship holds, while both events and both relationships stay as their notes stated them.

### Why now

The requester put the ontology before the front end, and this is the next ontology step in the epic. A logged note is extracted once, so links merged before this can't be recovered from the stored graph.

### Known constraints

From the approved plan:

- One event can supersede another. The edge goes from the later event to the earlier one and changes neither.
- An event replaces only an event. A market consensus replaces a market consensus as it does now.
- A catalyst keeps the event a PM matched to it, even if a later event replaces that event. Nothing asks about it again.
- Relationship dates and scope are part of what makes two relationships different.
- A relationship with no dates or scope is unknown, and not "always". Existing ones stay valid.
- The same relationship from two notes is still two edges.
- A denied relationship isn't stored. The statement stays in the note.
- The contract is updated before this is built.

### Non-goals

- Merging duplicate reports of one event.
- Turning a rumored event into an occurred one, or a "failed" event status.
- Changing a catalyst's match, a grade, evidence or a question.
- `SUPPORTS` and `CONTRADICTS` endpoints.
- Notes already ingested.

### Open choices

1. **Who says one event replaced another?** (a) A PM, by hand. (b) The LLM, when it reads the later note. Recommended: (a). The LLM isn't shown earlier events when it reads a note, so (b) needs that added, and a wrong guess would mark a true event as replaced.
2. **Both parts together, or replaced events first?** Recommended: replaced events first, as it's smaller and has its own use. Dated relationships follow in this ledger's successor, before the first real notes are ingested. Until then they cost nothing to delay, since all current data is fake.

Taken as recommended, unless the requester overrules them:

1. The later event must have the later date, when both have one.
2. A replaced event stays in every list, marked "Replaced by", with a link. Nothing is hidden.
3. A PM can remove the mark.
4. Relationship dates can be a day, a month or a year, as the note states.
5. A relationship's dates and scope apply to `BUY`, `COMPETE`, `OWNS` and `WORKS_AT` only.

### Contract amendment

Proposed wording for `demo-data-model.md`, to be applied just before building:

- **Edges:** `SUPERSEDES` also goes from a later event to an earlier event. A pair is view to view or event to event, never mixed. If dated relationships are included: `BUY`, `COMPETE`, `OWNS` and `WORKS_AT` can carry a start, an end and a scope, and edges that differ in these are separate edges.
- **Structural limits 1 and 2:** still true. Add that an event marked as replaced keeps its status, date and text, and that marking isn't merging.
- **Relationship correction (O2):** add and remove the event `SUPERSEDES` mark, if a PM adds it. If dated relationships are included, change dates and scope.
- **Part 5, "nothing is added to the ontology":** add these.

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
