---
proposal_id: "measurable-predictions"
state: PROPOSAL
witness: builder
candidate: "unassigned"
---

# Proposal: Measurable Predictions

Status: approved, 2026-11-30. The requester said on 2026-11-30: "there is no customer, we're the customer, proceed". That is recorded as approval of this proposal, its contract amendment and the recommendation in each choice that was still open. The amendment is applied to the contract just before this is built. This is the second half of step (c) of [Numbers, Dates and Memory for the Ontology and Claim Graph](ontology-and-claim-changes.md), which explains it as the measurable test in change 7. It follows [observations-and-metrics](observations-and-metrics.md). It doesn't wait for claim history, which would lock predictions and is on hold: asked "Build typed targets without waiting for claim history's lock?", the requester answered "Yes, don't wait" on 2026-11-30.

`witness: builder` is the ledger template's default. Frame sets the real value.

## Proposal

Drafted under `proposal-intake`. The human owns and approves this section.

### Intent

Make predictions measurable, so we can revisit claims and make better predictions.

### Tentative primary claim

A PM can see the actual number beside a prediction that has a measurable test, and still chooses Came true or Did not come true.

### Why now

None stated.

### Known constraints

Stated by the requester on 29 or 30 November:

- Metrics come from the curated list that the requester owns.
- Inputs are typed and safe. A PM can't enter a percentage as a likelihood.
- The contract is updated before this is built.

Recommended in the approved plan, and not overruled:

- The test is optional: metric, period, operator and threshold. The written outcome stays.
- The threshold is a number in the metric's unit, the period is valid dates, and the operator comes from a fixed list.
- The app shows the comparison. It never grades or suggests a verdict, and a number raises no question.
- The test isn't edited once saved. Locking it with its prediction waits for claim history, so until then a PM can delete a prediction and add it again with another test.

### Non-goals

- Locking predictions.
- Stacking predictions by likelihood.
- Scenarios.

### Open choices

None open. Settled on the requester's go-ahead, 2026-11-30:

1. **Operators:** Above, At least, Below, At most.

Settled by the requester on 2026-11-30, who took the recommendations:

1. **The test is set only when the prediction is added.** A saved catalyst isn't edited, as the contract says.
2. **Every actual is shown** for that metric, company and period, each with the note's words and its source. The app picks none.
3. **The test names its currency** for money. Numbers in another currency aren't shown beside it, and nothing is converted.
4. **Customer.** Dropped. The requester is the customer.

### Contract amendment

Wording for `demo-data-model.md`, approved with this proposal and not applied yet. It follows the amendment in [observations-and-metrics](observations-and-metrics.md).

- **Catalyst fields:** add an optional measurable test: metric, period start and end, operator, threshold, and currency for money. All of it is stored or none of it. The company is the thesis's company.
- **Fixed words:** the operator is Above, At least, Below or At most.
- **Add or remove a catalyst:** the test is set when the catalyst is added. It isn't edited.
- **Prediction template, Right:** add every actual for the test's metric, company, period and currency, each with the note's words and its source. If there are none, it's left out.
- **Field-to-record map:** the predicted test is read from the catalyst. The actuals are read from Observations. The app doesn't say whether the test is met.
- **Grading (C5):** unchanged. The PM chooses Came true or Did not come true, and no number grades or asks.
- **Part 5 and Decision 7:** add the measurable test to what may be added.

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
