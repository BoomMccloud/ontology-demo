---
proposal_id: "note-date"
state: PROPOSAL
witness: builder
candidate: "unassigned"
---

# Proposal: Give Every Note a Date, and Say Where It Came From

## Proposal

Status: draft, never approved, and set aside by the requester on 2026-11-30. The only use found for the date is avoiding hindsight when old notes are loaded or past days are replayed, and neither is planned. Publish-date stays unmerged with it. If either is picked up again: the requester wants the LLM to extract the date, with PM entry and creation as fallback, and there are no private notes, so choices 2, 3, 4 and 7 below no longer apply as written. It replaces part of [publish-date](publish-date.md), which is accepted on this branch and not merged. The two would merge together. An earlier draft, publish-date-checks, was never approved or committed, and this replaces it.

A live check on 2026-11-30 found that a model, asked for a note's publish date, named dates it shouldn't: from notes marked internal or private, from a quoted source, and one of two unexplained dates. The notes were made up and chosen to be hard, so this shows the mistakes happen and not how often.

### Intent

A note's date is extracted from its content, entered by the PM, or falls back to its creation.

### Tentative primary claim

Every note shows one date and whether the PM entered it, the note states it, or it's the day the note was created.

### Why now

Publish-date isn't merged, and as built a wrong date can't be corrected.

### Known constraints

- Three sources: extracted from the content, entered by the PM, or creation as the fallback.
- Creation is the day the app first logged the note.
- A Created date never counts as a publish date.

Carried over from publish-date:

- The date doesn't fill in `event_date` or `as_of`. An undated record still can't resolve a catalyst or be evidence.
- Notes stay append-only, and an ingested note is never read again.
- It says nothing about a source's reliability.
- The rules for which stated date is the note's own stay: 1A, 2A, 3A, 7A and 8A.

### Non-goals

None stated.

### Open choices

1. **Which source wins?**
   - A. Entered, then Stated, then Created.
   - B. Stated, then Entered, then Created.

   Recommended: A. Otherwise the PM can't fix a date read wrongly.
2. **How is the date read from the content?**
   - A. By fixed rules on the note's text. The model isn't asked.
   - B. The model names the passage, as built.

   Recommended: A. It gives the same answer with every model and can be fully tested without one. A note headed in a way the rules don't know shows Created until the PM enters a date.
3. **Where do the rules look?**
   - A. The note's header: its title and the lines above its first paragraph, or a dateline that opens that paragraph. A label (Published, Released, Dated, Updated, in the app's six languages), a dateline, or a date alone under the title.
   - B. Anywhere in the note, if labelled.

   Recommended: A. A label further down is often about a quoted source.
4. **When do the rules give nothing?** Two different labelled publish dates, unless one is an Updated date. A month, a range, or a date like `11/12/2026`. A header marked internal, private, confidential or not for distribution.
   - A. Yes, in all of those cases. Created is shown instead.
   - B. Pick one.

   Recommended: A.
5. **Changing an entered date.** The PM can set, change or clear it. Clearing goes back to Stated, then Created.
   - A. Only the latest entered date is kept. The stated date is never lost.
   - B. Every entered date is kept, with when it was entered.

   Recommended: A. Who entered it waits for login. The cost is that an earlier entry can't be seen.
6. **Can the PM enter any day?**
   - A. Yes, including one after the note was created. Both dates show.
   - B. No day after the note was created.

   Recommended: A, as approved for stated dates.
7. **Does an entered date on an internal or private note count as a publish date?**
   - A. Yes. The PM decides by entering it.
   - B. No. The PM can also mark the note as never public.

   Recommended: A. B needs another field. The cost is that the PM has to leave the date of a private note blank, or it counts as public that day.
8. **Where is it shown?**
   - A. The note's page and the list of notes, with its source. The list's own date, which comes from the file, goes away.
   - B. The note's page only, and the list keeps its date.

   Recommended: A. With B, one note can show two different dates.
9. **Notes ingested earlier.** They show Created, and the PM can enter a date. Nothing reads their text again.
   - A. Yes.
   - B. A one-time job reads the stated date from each.

   Recommended: A. All data is fake today, and B can be added later.

### Contract amendment

Proposed wording for `demo-data-model.md`, for approval with this proposal. It assumes the recommended choices. Line numbers are from this branch.

- **Fixed ontology actions, line 83:** the heading becomes "(O1–O5)".
- **O1, line 87:** the two publish date sentences become: "Ingestion stores the date the note states for itself, and leaves it empty when the note doesn't state one exact day. It's set once, at ingestion."
- **O5,** new row after O4: "| **O5** | **Note date** | A logged note | Set, change or clear the date a PM enters. Clearing goes back to the stated date, then to the day the app first logged the note. Never set on a node or edge | `ingestion_log` | Not built |"
- **Which records can be chosen, line 196:** "A note's publish date doesn't date its records." becomes "A note's date doesn't date its records."
- **Field-to-record map, line 241:** the Published row becomes: "| Note date, and whether it's Entered, Stated or Created | The PM's date, else the date the note states, else the day of `ingestion_log.ingested_at`. Only Entered and Stated count as a publish date | PM, ingestion |"
- **Note page, line 262:** "its publish date and when it was ingested" becomes "its date with its source, and when it was ingested". "Empty publish date shows nothing" is removed.
- **Part 4, line 304:** "not a stored publish date" becomes "not the note's date".
- **Part 5 table, line 364:** "| Note date | The stated date is built in `ingestion_log` | The PM's date, the fallback, and fixed rules for reading the stated date |"
- **Part 5, line 372, and decision 7, line 382:** "a note's publish date" becomes "a note's stated and entered dates".

The combined wording for merging with `proposal/claim-history` in publish-date's ledger changes the same way.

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
