---
proposal_id: "market-consensus"
state: PROPOSAL
witness: builder
candidate: "5f56717 @ worktree/market-consensus"
---

# Proposal: Market Consensus Without Our Own Views

Status: approved, 2026-12-01. Asked "Approve it, with the LLM no longer shown the previous consensus?", the requester answered: "1. approve, it's okay, we don't have production data, so we don't have to worry about it". That is recorded as approval of this proposal, its contract amendment and the recommendations below. Frame sets `witness`. This is step 1.5 of the epic. `demo-data-model.md` already requires it (Part 1's alignment note, Part 5 and decision 9).

## What it's for

A PM compares what the market thinks with what we think. Today the market's side is partly us: the app gives our PM views to the LLM that writes it, and the page calls it "House Consensus View".

| | Today | After |
| --- | --- | --- |
| Two broker reports are bearish on a company and one of our PMs is bullish. | The consensus is written from all three, and can read as mixed. | It's written from the two reports and the events. |
| A company has only our PM's view, and no event. | It gets a consensus. | It has none. The PM's view is still listed. |
| The card's heading | House Consensus View | Market consensus |

The examples are made up. Our own view stays in the theses.

## Proposal

Drafted under `proposal-intake`. The human owns and approves this section.

### Intent

Market consensus is the market's view only, so a PM can compare it with ours.

### Tentative primary claim

A company's market consensus is written without any `pm_view`, and the page calls it Market consensus.

### Why now

The contract requires it and the company page shows the mixed one today. The company page is the first page of the new front end.

### Known constraints

- The contract: market consensus reads external views and facts only, excluding `pm_view`. The House view is our theses.
- `pm_view` records stay stored and listed on the company page.
- Keep it simple.

### Non-goals

- Changing how a note's views are sorted into `pm_view` or another type. That's extraction, a separate workstream.
- Leaving out events and facts from our own notes.
- Showing the House view, or a page for market consensus.
- Rebuilding consensus on a real database, which needs its own authorization and an LLM.

### Open choices

None open. Settled by the requester on 2026-12-01: the LLM isn't shown the previous consensus. Stored consensus needs no care, since there is no production data.

Taken as recommended, unless the requester overrules them:

1. Stored consensus isn't edited. Each company's is replaced the next time it's rebuilt. Until then the page shows the old one.
2. A company left with no event and no outside view loses its active consensus on that rebuild, as a company with no evidence does today.
3. A note that gives a company only a `pm_view` may still trigger a rebuild. It just doesn't change what the LLM reads.

### Contract amendment

None of its rules change. Its notes that the code and registry don't match yet are removed (Part 1's alignment note and the Part 5 row), and the registry's description of `consensus` becomes "The market's view of a company, synthesized by the pipeline only."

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
