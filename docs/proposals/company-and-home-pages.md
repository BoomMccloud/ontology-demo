---
proposal_id: "company-and-home-pages"
state: PROPOSAL
witness: builder
candidate: "unassigned"
---

# Proposal: Company Page and Home Page

## Proposal

Status: approved by the requester on 2026-12-03, with the recommendation in each open choice. This starts Phase 2 of [New Ontology and Front End](epics/new-ontology-and-front-end.md). By choice 1, this ledger now covers the company page only. Home gets its own ledger after this one, and choices 2 to 4 carry over to it.

### Intent

Start Phase 2 with the company page and the Home page. Build the front end in the real app to use the new ontology, as the requester put it: "build the FE to use this new ontology". The design is the Signal prototype. Updating the prototype itself for the cleaned ontology is skipped.

### Tentative primary claim

A PM opens a company or Home in the real app and sees what the new ontology and claim records hold for it.

### Why now

Phase 1, the ontology, is done with the cleanup merged on 2026-12-03. The requester's order is ontology first, then the front end.

### Known constraints

Stated by the requester:

- Built in the real app, on the new ontology.
- The company page first, read only. Said on 2026-11-30.

### Non-goals

- Updating the Signal prototype's loader and labels for the cleaned ontology.

### Open choices

Settled by the requester on 2026-12-03 by taking each recommendation.

1. **One proposal or two?** The company page and Home could ship separately. Recommended: two, company page first, since it only reads and Home asks questions.
2. **What does Home ask while claim history is on hold?** Claim history would lock a matched prediction and let a PM change the match. Building Home first means its questions may change later. Recommended: build Home on today's rules and revisit when claim history is decided.
3. **Today's date on demo data.** The app judges "past due" against the real date, and the demo records are dated in 2027, so Home on demo data shows nothing past due. Recommended: a date setting for demo and test data only.
4. **One question per catalyst, or per event?** The contract's Home asks a catalyst's question once for each linked event. The thesis page today asks once per catalyst. Recommended: follow the contract.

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
