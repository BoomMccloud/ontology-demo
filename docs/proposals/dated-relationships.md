---
proposal_id: "dated-relationships"
state: PROPOSAL
witness: builder
candidate: "unassigned"
---

# Proposal: Dated Relationships

Status: set aside by the requester on 2026-12-01, reopened by the requester on 2026-12-02 and resumed the same day once one shared `Period` (`src/stock_ontology/types.py`, from [registry typed definitions](registry-typed-definitions.md)) was on `main`. The requester's answers on 2026-12-02 are under [Decisions recorded](#decisions-recorded-2026-12-02) and replace the draft's dates wording where they differ. This is change 4 of [Numbers, Dates and Memory for the Ontology and Claim Graph](ontology-and-claim-changes.md), which explains it, and the second half of step 1.3 of the epic. It follows [replaced events](replaced-events-and-dated-relationships.md).

## What it's for

| A note says | Today | After |
| --- | --- | --- |
| A person was CFO until 2024 and CEO after. | One job link. The second merges into the first, and the first role is kept. | Two links: CFO until 2024, and CEO from 2024. |
| Two companies compete in etching and lithography. | One `COMPETE` link, for the first area. | Two links, one for each area. |
| A supply deal ended in 2025. | A link with no end, so it looks current. | A link that says "until 2025". |
| A doesn't compete with B. | It can be stored as A competes with B. | Nothing is stored. The sentence stays in the note. |

The examples are made up.

## Proposal

Drafted under `proposal-intake`. The human owns and approves this section.

### Intent

Let a current and a former relationship both be true in their own periods. Never store "A doesn't compete with B" as "A competes with B".

### Tentative primary claim

When a note gives a relationship's dates or scope, a reader of either end's page sees them, and one note's relationships that differ in them are kept apart.

### Why now

It should come before the first real notes. A note is extracted once, so links merged before this can't be recovered from the stored graph. All current data is fake, so nothing is lost until then.

### Known constraints

From the approved plan, and from the requester's answers since:

- Dates and scope apply to `BUY`, `COMPETE`, `OWNS` and `WORKS_AT`. They are part of what makes two relationships different.
- A relationship with no dates or scope is unknown, and not "always". Existing ones stay valid.
- The same relationship from two notes is still two.
- A denied relationship isn't stored.
- `SUPPORTS` and `CONTRADICTS` endpoints, and what existing facets mean, stay the same.
- The contract is updated before this is built.
- Keep it simple.

### Non-goals

- Notes already ingested.
- Working out which relationship is current, or ending one because a later note says so.
- A new page, or hiding a relationship that ended.
- Dates and scope on any other relation.
- Storing what a denied relationship was.

### Open choices

1. **Include dates now, or only scope?** Recommended: include dates. Without them an ended deal still looks current. Scope alone is smaller, as it uses fields that exist and asks the LLM for nothing new. The risk in dates is a misread date. Only a date the note states is kept, and a PM can correct it.

Taken as recommended, unless the requester overrules them:

1. **Scope has no new field.** It's `role` on `WORKS_AT`, `area` on `COMPETE` and `product_type` on `BUY`, which exist. `OWNS` has dates only.
2. **The LLM reads the dates**, as the requester asked for publish dates. A date is a day, a month or a year, as the note states it. None is guessed.
3. **A PM can change or clear dates and scope** with the relationship form that exists.
4. **Scope is free text.** Two spellings of one area in one note make two links. Letter case and spaces don't count.
5. **A denied relationship is left out by the LLM's instructions.** Nothing in the code can tell that the LLM missed one.

### Decisions recorded (2026-12-02)

The requester's answers in the session that reopened this, in their words where short:

1. **A period, not a date.** "An event with a specific occurrence date and an event that covers a period are separate concepts." A relationship holds over a period. It never has an occurrence date.
2. **One definition.** A relationship's period is the shared `Period` from `src/stock_ontology/types.py`, declared as a registry facet of kind `period`, the same as an event's. No second definition of start and end.
3. **Dates at the note's level.** "[Year] Required [Month] Optional [Day] Optional, so we record at the level of the note." Each end is `YYYY`, `YYYY-MM` or `YYYY-MM-DD`, never guessed.
4. **No open "since" or "until".** "Skip since, until … it should be noted at ingestion and converted into actual time periods." A stored period always has both ends. "Since 2019" in a note that states its own date becomes `2019` to that date. A period whose other end the note doesn't give is not stored, and the link stays undated.
5. **Dates now.** Open choice 1 below is settled as recommended, with the requester's resume on 2026-12-02.
6. **`BUY` keeps a period.** It is the standing supply link, not a purchase. A one-off purchase or order stays an `event:news`.

### Contract amendment

Proposed wording for `demo-data-model.md`, to be applied just before building:

- **Edges:** `BUY`, `COMPETE`, `OWNS` and `WORKS_AT` can carry a `period`: a start and an end, each a year, a month or a day as the note states it, and both always present. In one note, edges with the same ends and relation that differ in `period` or in `role`, `area` or `product_type` are separate edges. An edge with no period is unknown, and not "always". A denied relationship isn't stored.
- **Relationship correction (O2):** a PM can set or clear the period.
- **Part 5:** add this period to what may be added.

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
