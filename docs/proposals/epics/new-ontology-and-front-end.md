# New Ontology and Front End

Draft, 2026-11-30. The requester set the two phases: update the ontology, then build the front end on it. Steps marked Recommended are the agent's placement and wait for the requester. Branch status is from 2026-11-30.

## Outcome

The ontology holds stated numbers, publish dates, replaced events, dated relationships and sectors. The app's screens read those records, so an analyst can open a company and compare what happened with what was expected, each with its source.

## Benefits

Numbers can be compared without rereading notes. A PM can tell when a note became public from when we had it. The front end is built once, on the finished records.

## Scope

[Numbers, Dates and Memory](../ontology-and-claim-changes.md) explains the changes and their reasons. Change numbers below are from that plan. This epic sets the order, and its order replaces the plan's (a) to (e).

It also replaces the Ontology Map epic, which exists only on `proposal/sector-hierarchy`. The plan's "Merged from the Ontology Map" section says what was kept.

The contract is [ontology.md](../../architecture/ontology.md) Domain rules, [claims.md](../../architecture/claims.md) and [web.md](../../architecture/web.md) What each screen reads. They're updated before each step is built. Each step keeps its own ledger and needs its own approval.

## Phase 1. Update the ontology

### Ontology records

| Step | Work | Where it is | What it waits for |
| --- | --- | --- | --- |
| 1.1 | Publish date for each note (change 5) | Branch `proposal/publish-date`. Approved and framed, with the contract amendment committed. Witness tests being written | Proof |
| 1.2 | Observations and metrics (changes 1 and 2) | Branch `proposal/observations-and-metrics`. Ledger drafted, uncommitted. Its eleven choices are settled | Approval of the proposal and its amendment |
| 1.3 | Event supersession, and dates and scope on relationships (changes 3 and 4) | In the plan only. No ledger | A ledger |
| 1.4 | Sector hierarchy. Recommended after 1.1 to 1.3, because none of them needs it | Branch `proposal/sector-hierarchy`. Built, not audited, 54 commits behind `main` | A decision to finish it. Then Frame must allow 12 existing tests to change, and three files conflict |
| 1.5 | PM views left out of market consensus. Recommended, since the contract requires it and the code and registry don't | No ledger. Not one of the eight changes | Approval to add it. Stored consensus must be rebuilt with an LLM |

### Claim graph

These are outside the ontology, but the screens show them. Recommended after the ontology records and before Phase 2.

| Step | Work | Where it is | What it waits for |
| --- | --- | --- | --- |
| 1.6 | Claim history and locked predictions (change 6) | Branch `proposal/claim-history`. Proposal and amendment approved. Frame not written | On hold. The requester put the ontology first |
| 1.7 | Measurable test on a prediction (the first part of change 7) | Branch `proposal/observations-and-metrics`. Its own ledger, `measurable-predictions`, drafted, uncommitted | Approval. Needs 1.2 |

Phase 1 is done when every accepted step is merged, its contract amendment is in, and the stored registry can be brought up to date with `registry-apply`.

## Phase 2. Build the front end on the new ontology

[ontolog-signal.html](../../prototypes/ontolog-signal.html) and [desktop-demo-journey.md](../../prototypes/desktop-demo-journey.md) are the design. The recommended approach is to build the screens in the real app under `src/stock_ontology/web`, not to wire up the prototype. Every value on screen is a stored record or computed from one.

None of these steps has a ledger except 2.1.

| Step | Work | Needs |
| --- | --- | --- |
| 2.1 | Login. Recommended first, because it edits the same shell and templates. Password login is accepted but uncommitted on `proposal/app-login`, 164 commits behind `main`. The `social-login` draft there replaces passwords with Cloudflare sign-in | A choice between porting password login and going straight to social login |
| 2.2 | Company page: market consensus, House view, theses, and the actual, guidance and consensus for a metric and period | 1.2, 1.5 |
| 2.3 | Source page: publish date beside ingestion date | 1.1 |
| 2.4 | Thesis page: history, changing a match, and the number beside a measurable prediction | 1.2, 1.6, 1.7 |
| 2.5 | Home: Needs review, New evidence and Coming up | 1.6, which changes the rules behind some questions |
| 2.6 | Sectors, Themes, Recently changed and Search | 1.3 for replaced events and dated relationships, 1.4 for sectors, 1.6 for earlier values |

If 1.4 is held, Sectors keeps reading the company's `sector` text. The rest of 2.6 doesn't wait for it.

## Draft user journey

The figures are made up.

1. A PM opens Apple. For gross margin in one quarter, the page shows 46% as guidance, 45.5% as street consensus and 47% as the actual. Each names its note.
2. The PM opens the note behind the actual and sees when it was published and when we ingested it.
3. The PM opens a thesis whose prediction says gross margin above 46%. The page shows 47% beside it and suggests no verdict. The PM chooses Came true.
4. The PM opens the thesis history and reads the grade, its date and the evidence linked when it was made.

## Not in this epic

- **Scenarios and stacking** (change 8 and the rest of change 7). They follow this epic. The scenario shape is undecided.
- **Macro, Product and Financials types.**
- **Deploying, pushing or opening the server database.** Each needs separate authorization.

## Built and still needed

Moved here from the demo data model on 2026-12-03.

| Part | Today | Needed |
| --- | --- | --- |
| Publish date of a note | Built in `ingestion_log` | One date for each note, never on a node. Earlier notes stay empty |
| Observations | Built in `observations`, with the metric list and reporting currencies in `ontology_registry.json` | Notes ingested before the lists were applied have none |
| Theses and catalysts (C1, C2, C3, C7) | Built in `claim_theses` and `claim_catalysts`, with the statuses `open`, `accept` and `reject` | Locking. See Parked |
| Measurable test | Built in `claim_catalysts`, set when the catalyst is added | Locking it with its prediction |
| Grading (C4, C5) | Built: worker jobs match an event, mark Did not occur and grade, and `settle_by` is required | Nothing |
| Evidence (C6) | Built in `claim_evidence` | Nothing |
| Replaced events | Built as the event `SUPERSEDES` mark | Nothing |
| Relationship periods | `period` on `BUY`, `COMPETE`, `OWNS` and `WORKS_AT` | Notes ingested before it have none |
| Suggestions for C4 and C6 | C6: built, an LLM job suggests links for a newly logged note. C4: not built | Event-match suggestions. Until then people match events by hand |
| Reprocessing a note with a matched event | Fails on the foreign key, or aborts the run | The protections in Phase 2 |
| Screens | Home, company, theme, thesis and note pages | Recently changed and the rumor card (see web.md) |

## Parked

1. **Locking.** Saved catalysts and grades can still be edited or removed, as built. Performance scores need a lock or a history.
2. **Login,** and who predicted, graded and settled.
3. **Weak events.** Any occurred event can raise a question about a prediction. How strong an event is isn't stored.
4. **Company page.** Back to waiting for an answered event or prediction. Predictions, grades and grouped evidence where the PM settles a thesis. Saying how many questions Reject closes.
5. **Who links evidence to a thesis.** No ontology edge reaches a thesis, so until C4 suggestions exist a record like Q3 reaches nothing unless someone links it.
6. **Dates and types in ingestion.** Month-only dates aren't stored, an untyped event is stored as `news`, and some outside views are stored as `pm_view`.

## Branch work before building

1. `proposal/observations-and-metrics` is cut from `proposal/claim-history`, which is now later in the order. Move it onto `main`, or the claim history amendment lands with it.
2. `claim-history.md` and `ontology-and-claim-changes.md` are uncommitted in the main checkout. Merging `proposal/claim-history` would stop on them. The plan copies match, but the branch has the newer `claim-history.md`.
3. Publish date and claim history both edit three contract lines: O1, Part 5 and decision 7. The publish date ledger has combined wording for whichever merges second.
4. When sector work resumes, mark `metrics-and-consensus` and `catalyst-variables` ABANDONED, and point the Ontology Map epic to the plan and this epic.
5. One worktree for each step. Nothing is built in the main checkout.

## Decisions for the requester

1. Approve observations and metrics (1.2) and its contract amendment.
2. Approve measurable predictions (1.7).
3. Finish or hold sector hierarchy (1.4).
4. Add PM views out of market consensus (1.5), or leave it out.
5. Keep claim history and the measurable test in Phase 1, or let Phase 2 start before them.
6. Password login or straight to social login (2.1).
