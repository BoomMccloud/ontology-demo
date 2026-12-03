# Claims

The rules behind the claim tables: theses, catalysts and evidence links. They
sit outside the ontology and point into `nodes.id`, and no ontology edge reaches
them. [storage.md](storage.md) describes their columns, CHECKs and `ClaimStore`
methods. This page says what they mean and what the app may offer. The worker's
claim jobs enforce these rules: the schema can't, so the job that writes an
answer checks it again.

## Rules

1. **Choices come from the connection.** Each connection has fixed endpoints and
   fixed stored values. Buttons are those values, or a fixed name for a link, and
   nothing else.
2. **Every fact, claim, date and status comes from a record.** The only other
   words on screen are the fixed labels below and the questions in
   [questions.md](../prototypes/questions.md). Counts, Past due and the labels
   marked computed are worked out from records.
3. **One answer sets one connection.** Two theses watching the same event have
   two catalysts, and get two questions.
4. **Only a new event raises a question about a prediction, and nothing raises
   one about a thesis.** A view (analyst report, rumor) is shown beside it and
   never asks. Past due and Settle by are reminders, not suggestions, and never
   grade anything.
5. **A settled thesis asks nothing** until someone reopens it. That covers its
   catalysts too.
6. **The app raises questions and never answers them.** Only a PM accepts,
   rejects or reopens a thesis, from the thesis itself.
7. **Clashing theses are allowed.** Two opposing theses can both be Accept, and
   the PM reconciles them. The app doesn't warn.
8. **Evidence is an external record,** never our own analyst's note. The PM's
   judgment goes in the thesis reason.
9. **An event from before the catalyst was added can't resolve it,** and an
   undated record can't resolve a catalyst or be evidence. No exceptions.
10. **Every prediction has a Settle by date,** not before its `by_date`. Passing
    it only asks.
11. **Market consensus is separate from the House view.** Consensus is a
    `view:consensus` node and leaves out `pm_view`; the House view is
    `claim_theses`.

## Fixed words

The English labels are the ones in `src/stock_ontology/locales/en.json`, the
source for every language. `tests/test_i18n.py` checks each one has a key.

| Field | Stored value | Shown as | Meaning |
| --- | --- | --- | --- |
| `claim_theses.status` | `open` | **Undecided** | We haven't accepted or rejected it |
| | `accept` | **Accept** | Settled. We believe the thesis holds for this company. It isn't a trade |
| | `reject` | **Reject** | Settled. We don't believe it |
| `claim_theses.sentiment` | `positive`, `negative` | **Positive**, **Negative** | What the thesis means for its company. The PM sets it when adding the thesis. It isn't a trade, and the app never sets it |
| `claim_catalysts.polarity` | `support`, `detract` | **Supports**, **Detracts** | What it means for the thesis if the prediction comes true, not if the event occurs |
| `claim_catalysts.occurred` | `open`, `occurred`, `did_not_occur` | **Waiting**, **Occurred**, **Did not occur** | Whether the event we watch for occurred |
| `claim_catalysts.followed` | `open`, `followed`, `did_not_follow` | **Waiting**, **Came true**, **Did not come true** | Whether our prediction came true |
| `claim_catalysts.operator` | `above`, `at_least`, `below`, `at_most` | **Above**, **At least**, **Below**, **At most** | How the prediction's measurable test compares the number with its threshold |
| `claim_evidence.polarity` | `supports`, `contradicts` | **Supports**, **Contradicts** | What the record says about the thesis or outcome it's linked to. Evidence that supports a detracting outcome counts against the thesis |
| `claim_evidence.basis` | `suggested`, `confirmed` | **New**, **Acknowledged** | Whether the link has been taken into account by a grade, thesis decision or explicit confirmation |

## Connections

| # | Connection | From | To | Stored in |
| --- | --- | --- | --- | --- |
| **C1** | Thesis is about | thesis | `entity:company`, exactly one | `claim_theses.company_id` |
| **C2** | Thesis is under | thesis | `theme`, exactly one | `claim_theses.theme_id` |
| **C3** | Catalyst bears on | catalyst | thesis, exactly one | `claim_catalysts.thesis_id`, `polarity` |
| **C4** | Catalyst is resolved by | catalyst | `event:news`, `event:earnings` or `event:meeting` | `claim_catalysts.occurred`, `event_id`, by `by_date` |
| **C5** | Outcome followed | catalyst | its own `outcome` | `claim_catalysts.followed`, by `settle_by` |
| **C6** | Evidence bears on | external `event` or `view` | thesis, or one of its catalysts | `claim_evidence` |
| **C7** | We settled the thesis | team | thesis | `claim_theses.status`, `reason` |

A catalyst's watched event is a discrete, falsifiable, dated action. A routine
guaranteed event, like "reports quarterly earnings", isn't a catalyst. "Catalyst"
has one meaning: a `claim_catalysts` row. A future event in a note is an
`upcoming` event of its own type.

A catalyst may have a measurable test: metric, period start and end, operator,
threshold, and currency for money. All of it is stored or none of it. The company
is the thesis's company. The app shows the test's actuals beside it and never
says whether the test is met.

There is one default user until login exists, so nothing stores who predicted,
graded or settled. Performance per PM starts with login.

No other claim field or table is added in this version: no suggestions table,
processed date or history table.

## Which records can be chosen

`ClaimStore.trigger_events` (C4) and `evidence_records` (C6) hold these rules;
`match_events` and `target_records` apply them to one catalyst or target.

| Connection | Rule | Read from |
| --- | --- | --- |
| **C4** | Type is `news`, `earnings` or `meeting` | `event_type` |
| | It occurred, so never `rumored` or `upcoming` | `status` |
| | About the thesis's company | `event --RELATES_TO--> company` |
| | Dated from the day the catalyst was added to `by_date` | `event_date`, `claim_catalysts.created_at` |
| **C6** | An event that occurred, or an `analyst_report` or `rumor`. Never `pm_view` or `consensus` | `event_type`, `status`, `view_type` |
| | About the thesis's company | `event` or `view --RELATES_TO--> company` |
| | Dated | `event_date`, or `as_of` for a view |
| | On a catalyst: its event occurred, and the record is dated on or after that event | `event_date`, `as_of` |

A record with no date can't be chosen, and is listed as "Needs a date". A note's
publish date doesn't date its records. An Observation is never a choice for C4 or
C6, and raises no question. A record about another company can be chosen once a
relationship correction adds `RELATES_TO` to it.

Eligible means it can be chosen. Whether it's the event the catalyst means is the
PM's judgment, because what a catalyst watches for is free text.

## Questions and answers

[questions.md](../prototypes/questions.md) lists every question, the one state
that asks it, its buttons, and the state each leads to. It's generated from the
`connections` table in `docs/prototypes/ontolog-signal.html`, the only place they
are written.

- A question belongs to one state. Each possible state asks one question or none.
- Every question is about a catalyst's event (C4) or its prediction (C5). It needs
  the thesis to be Undecided, and can be left undecided.
- The question says what the records already show. It never asks the PM to repeat
  it.
- A button is a stored value, or a fixed name for a link or for keeping a value.
- Event match is raised only for a suggested record. Each suggested record is its
  own question.
- By hand is offered only when no record is linked to the prediction.
- Each linked event is its own question, such as "Does this show our prediction
  came true?" Views linked to the same prediction are listed under it.

**New evidence on a thesis** is a C6 link on the thesis itself (`catalyst_id`
null) with basis `suggested`. It is shown and raises nothing about the thesis.
Accept or Reject takes it in as `confirmed`. A grade isn't copied to the thesis
as evidence; the grade is shown beside it, right or wrong. A settled thesis with
new evidence shows "New evidence for" or "New evidence against", a computed label
that raises no question.

**A grade is about its own period.** If Q1 was great and Q3 isn't selling, the Q1
grade stands and Q3 is evidence against the thesis. A grade is asked about again
only for new evidence on that same outcome, such as a restated Q1.

**A grade by hand is allowed and labeled** "Graded by hand, no record". The label
is computed: no linked record agrees with the grade.

## Actions on a thesis

| Action | Choices | Stored |
| --- | --- | --- |
| Add a thesis | One statement and one sentiment for one or more companies under a theme, one thesis per company | `claim_theses` rows, Undecided |
| Settle an Undecided thesis | Accept, Reject. With a reason | `status`, `reason`. It takes in any new evidence |
| Reopen a settled thesis | Undecided. With a reason | `status`, `reason` |
| Match an event to a Waiting catalyst | An eligible event | `occurred`, `event_id` |
| Link evidence | An eligible record. Supports or Contradicts. The thesis, or a catalyst whose event occurred | C6, `suggested` |
| Confirm a new link on a catalyst whose grade it agrees with | Confirm | C6, `confirmed` |
| Remove a link no answer has taken in | Remove | The link is deleted. The node and its edges stay |
| Reword or remove a thesis | New wording, or Remove | `statement`, or the rows are deleted |
| Add or remove a catalyst | A new catalyst in the Supports or Detracts column, which sets `polarity`, or Remove one that is Waiting. A saved one isn't edited, so its added date always fits its event. The measurable test is set when the catalyst is added and isn't edited | A `claim_catalysts` row is added or deleted |

An uncovered company under a theme (an `entity:company` linked to it by
`EXPOSED_TO`, or by `RELATES_TO` evidence to both, with no thesis) offers
**Add thesis**, which opens the thesis form with C1 and C2 filled in, or **Leave
uncovered**, which writes nothing.

## Depends on

[storage.md](storage.md) for the tables and `ClaimStore`, and
[ontology.md](ontology.md) for the node types the connections point at.

## Tests

`tests/test_claims.py` covers claim writes end to end and
`tests/test_claim_contract.py` the rules on this page.
`tests/test_workflow_traces.py` walks the demo traces against a seeded database
(`docs/prototypes/workflow_seed.py`). `uv run python
docs/prototypes/validate_claim_connections.py` checks the prototype's questions
against the real schema and registry and regenerates `questions.md` with
`--write`. It needs Node.
