---
proposal_id: "publish-date"
state: PROPOSAL
witness: builder
candidate: "unassigned"
---

# Proposal: Store Each Note's Publish Date

## Proposal

Status: approved by the requester on 2026-11-30, as drafted, with the recommended choice for each of the eight open choices and the contract amendment. This is change 5 of [Numbers, Dates and Memory for the Ontology and Claim Graph](ontology-and-claim-changes.md), which gives the terms, today's behavior and an example.

The plan's sequence put change 6, claim history, first. On 2026-11-30 the requester chose to do the ontology first, so this is now the first step and change 6 is on hold. Change 6's approved ledger and contract amendment are unmerged on the branch `proposal/claim-history`. The plan still shows the old order, and this ledger records the new one.

### Intent

Store one publish date for each note, so "What was public then?" and "What did we know then?" can be answered separately. Publish date answers the first. Ingestion time answers the second.

### Tentative primary claim

When a note gives the exact day it was published, we can tell when it became public separately from when our database had it.

### Why now

The requester chose on 2026-11-30 to do the ontology changes first. No deadline stated.

### Known constraints

- One publish date for each note.
- If the note doesn't give an exact day, it's empty. Don't guess.
- It doesn't fill in `event_date` or `as_of`. An undated record still can't resolve a catalyst or be evidence.
- Notes stay append-only.
- It says nothing about a source's reliability.
- The contract is updated before this is built. The amendment is below.

### Non-goals

None stated.

### Open choices

None open. The requester settled each on 2026-11-30 by taking its recommendation: 1A, 2A, 3A, 4A, 5A, 6A, 7A, 8A.

1. **Which stated dates count?** A note can state several.
   - A. Only a date given as the note's own: "Published", "Released" or "Dated", or a dateline or date under its title. "As of", the date of a source it quotes, and a date only in its file name don't count.
   - B. The same, and "As of" counts when there's nothing else.
   - C. The latest date in the note.

   Recommended: A. "As of" says when the contents held, which can be before the note was public. C is a guess. The cost is that a note headed only "As of 21 November 2026" has no publish date.
2. **A note that gives both an original and an updated date.**
   - A. The updated date.
   - B. The original date.

   Recommended: A. The text we hold wasn't public before the update. If two dates both claim to be the publish date and the note doesn't say why, it's empty.
3. **A dated note that was never public,** such as our PM's own note, an internal call write-up or a forwarded message.
   - A. Empty when the note says it's internal or private. Otherwise choice 1 applies.
   - B. The day it was written.

   Recommended: A. B would answer "What was public then?" with something that wasn't.
4. **Notes ingested earlier.**
   - A. They stay empty. Only notes ingested after this is built get a date.
   - B. A one-time job reads the date from each earlier note's text. It changes nothing else the note gave us.

   Recommended: A. All data is fake today, and B can be added later.
5. **Can a person set or correct it?**
   - A. No.
   - B. Yes. A person can set, change or clear it.

   Recommended: A for now. No rule or button uses the date yet, so a wrong one misleads only someone reading it. The cost is that it stays wrong, because the note is final. Add B before anything is decided by this date.
6. **Where is it shown?**
   - A. On the note's own page, as "Published", beside when it was ingested.
   - B. A, and in the list of notes.
   - C. B, and wherever a record shows its source.

   Recommended: A. It's the fewest places that let someone check it. Lists keep their own dates as they are. Empty shows nothing.
7. **A date later than the day we ingested the note.**
   - A. Keep what the note states.
   - B. Leave it empty.

   Recommended: A. The note states it, and showing both dates makes the mismatch visible. The demo's notes are dated in 2027 and ingested before that, so B would empty all of theirs.
8. **The free-form source date** that extraction sometimes puts on an event or view. It can differ from the publish date.
   - A. Leave it as it is.
   - B. Stop collecting it for new notes.
   - C. Stop using it anywhere.

   Recommended: A. Publish date doesn't depend on it, and B and C change something this request didn't ask to change. Decide it separately.

### Contract amendment

Wording for `demo-data-model.md`, approved with this proposal. Line numbers are from before the amendment, where `proposal/claim-history` isn't merged.

Lines that would contradict the change:

- **Process note (O1), line 87.** After "Notes are append-only: an append is a new note." add: "Ingestion stores the note's publish date when the note states the exact day it was published, and leaves it empty otherwise. It's set once, at ingestion."
- **Part 5, line 366.** "No other field or table is added, and nothing is added to the ontology." becomes: "No other field or table is added except a note's publish date, which belongs to the note and not to a node or edge. Nothing is added to the ontology." The plan's table lists this line for other changes and not for this one, but "No other field" contradicts it.
- **Decision 7, line 376.** "**No other new fields.** No suggestions table, processed date or history table." becomes: "**No other new fields in this version, except a note's publish date.** No suggestions table, processed date or history table." The publish date is when the source became public, not when we processed it.

Lines to add, because a screen can show only what the contract lists:

- **Field-to-record map,** new row after "Evidence item & summary", line 240: "| Published, on a note | The note's publish date, stored once for the note | Ingestion |"
- **Field-to-record map,** next row: "| Ingested, on a note | `ingestion_log.ingested_at` | Ingestion |"
- **Screen-to-query table,** new row after "Thesis", line 259: "| **Note page** | One note's title and text, its publish date and when it was ingested | No reliability score. Empty publish date shows nothing |"
- **Part 5 table,** new first row: "| Publish date of a note | Not built | One date for each note, never on a node. Earlier notes stay empty |"

Lines to make clear, because they could be read to contradict it:

- **Which records can be chosen, line 196.** After 'is listed as "Needs a date".' add: "A note's publish date doesn't date its records."
- **Part 4, line 301.** "Source note (date)" stays. After the paragraph above it, line 299, add: "The date beside a source note is its record's date, not a stored publish date."

If choice 5 is B, add an action O5, change the O1 to O4 heading to include it, and drop "It's set once, at ingestion." If choice 4 is B, drop "Earlier notes stay empty".

Merging with `proposal/claim-history`, which edits O1, Part 5's line and decision 7 too. Whichever merges second uses this combined wording:

- **O1:** claim-history's wording for suggestions, with the sentences above at its end.
- **Part 5:** "No other field or table is added except the claim history and a note's publish date, which belongs to the note and not to a node or edge. Nothing is added to the ontology."
- **Decision 7:** "**No other new fields in this version, except a claim history and a note's publish date.** No suggestions table or processed date."

Claim-history changes none of the other lines above. Decision 6 is left alone because it sits next to decision 7, and line 196 makes the same point.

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
