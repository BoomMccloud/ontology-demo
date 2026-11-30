---
proposal_id: "ontology-and-claim-changes"
state: PROPOSAL
witness: builder
candidate: "unassigned"
---

# Proposal: Numbers, Dates and Memory for the Ontology and Claim Graph

Approved by the requester on 30 November 2026 as the plan. Nothing here is built. Each step still gets its own ledger and approval.

Review Part A (five ontology changes) and Part B (three claim graph changes). [Proposal](#proposal) lists what the requester settled on 30 November and what's still open.

The `proposal-intake` skill drafts only the Proposal section and allows no codebase facts in it. The change list needs those facts, so it sits outside that section, above it. `witness: builder` is the ledger template's default. Frame, the pipeline stage after approval, sets the real value.

## Background

**The system today.** Research notes are read into a database of facts and opinions called the ontology. The team's own predictions sit beside it in the claim graph. The claim graph points at the ontology, and nothing in the ontology points back.

**Where this came from.** We compared our model with an outside document, the AI Investment Ontology Schema Specification v0.3.1. It's a possible source of structured data. This proposal takes what's useful from it and doesn't adopt the rest. You don't need to read it.

**Merged with the 29 November plan.** The requester also approved an Ontology Map epic, which exists only on the unmerged branch `proposal/sector-hierarchy`. It planned metrics and measurable predictions before the current claim model was built. On 30 November the requester chose to merge that work into this proposal. [Merged from the Ontology Map](#merged-from-the-ontology-map) says what was kept, replaced and left separate.

**The gaps.** We store statements as text, so two numbers can't be compared. Relationships carry no official dates. The claim tables keep only their current state, so they can't show what we believed in March.

**What is agreed.** The requester agreed to four things: a metric is metadata and not a type, one source per observation is enough, one event can supersede another, and their names for market logic and internal view don't matter. On 29 November the requester approved the metric value fields, the kinds and the first metrics. The requester also raised the Observation type, and wants claims that can be revisited for better predictions and scenarios. The answers of 30 November are listed under Open choices. Every other detail is a recommendation.

### Terms

| Term | Meaning here |
| --- | --- |
| **Node** | One record in the ontology. Its type is `entity`, `event`, `view` or `theme` |
| **Event** | Something reported as happening, observed, expected or rumored, such as an earnings release |
| **View** | Someone's claim or a market synthesis, such as an analyst report. A rumor can be stored as `view:rumor` |
| **Theme** | A market storyline across companies, such as Edge AI. The outside document calls this a Narrative |
| **Edge** | A relationship between two nodes, such as Apple `COMPETE` Samsung |
| **Facet** | A named field on a node or an edge, such as `role` on a `WORKS_AT` edge |
| **Registry** | [`ontology_registry.json`](../../ontology_registry.json), the official list of types, relations and facets |
| **Market consensus** | `view:consensus`, our synthesis of the market's opinion. It isn't a street estimate. The contract leaves our PM's notes out of it, but the code still reads them |
| **Claim graph** | Three tables outside the ontology: `claim_theses`, `claim_catalysts` and `claim_evidence` |
| **Thesis** | Our belief about one company under one theme. Only a PM accepts, rejects or reopens it |
| **Catalyst** | An event we're watching for, plus the outcome we predict from it. It belongs to one thesis. Don't confuse it with `event:catalyst`, a future event mentioned in a note |
| **Prediction** | The outcome on a catalyst. A PM grades whether it came true |
| **Evidence** | A link from an external event or view to a thesis or prediction, marked supports or contradicts |
| **Contract** | [`demo-data-model.md`](../prototypes/demo-data-model.md), the customer's data contract. It says which fields, choices and rules a screen may use |

Apple and Groq examples use the contract's demo records, which are fake. Other examples are made up. None of them says how common a case is.

### The eight changes

| # | Change | Part | Standing |
| --- | --- | --- | --- |
| 1 | Add an Observation type for stated numbers | A | Type raised by the requester. Single source, value fields and kind agreed. Perspective recommended |
| 2 | Add Metric as a governed registry list | A | Agreed |
| 3 | Let one event supersede another | A | Agreed |
| 4 | Add dates and scope to relationships, and hold negated ones out | A | Recommended |
| 5 | Store each source's publish date | A | Recommended |
| 6 | Keep a dated claim history, and lock predictions | B | Need raised by the requester. Design recommended |
| 7 | Make predictions measurable, and later stack them by likelihood | B | Need and stacking raised by the requester. Other design recommended |
| 8 | Add scenarios under a thesis, later | B | Need raised by the requester. Design recommended |

These numbers are only for this list. They have nothing to do with the numbered decisions in the contract.

## Part A. Ontology changes

### 1. Add an Observation type

**Today.** There is no record for a stated number. A number in a note stays in the text of an event or view. The exceptions are narrow: `target_price` on a view and `transaction_value` on an `OWNS` edge. A node must be one of the four types, and the `nodes` table checks that ([schema.py](../../src/stock_ontology/db/schema.py)).

**Change.** Add an **Observation**: one source putting one value on one measurement.

| Part | What it holds |
| --- | --- |
| Metric | What is measured, from the list in change 2 |
| Value and unit | A number, range or limit, in a stated unit |
| Kind | Actual, guidance or estimate. Guidance is the company's own forward number. An estimate is anyone else's number, including the street's |
| Period | The start and end dates the number covers |
| Perspective | Whose number it is: company-reported, street consensus, external claim, or ours |
| As-of date | The exact day the number was stated, if the note gives one. It can differ from the note's publish date. Never guessed |
| `ABOUT` | The company it measures |
| `source_doc_id` | The one note it came from |

Two observations measure the same thing when their metric, company and period match. Their values and perspectives can differ. Two notes always make two observations, even when the numbers agree. A revised number adds an Observation and never replaces one.

Kind and perspective answer different questions, so both are needed. A company's reported margin and its margin guidance are both company-reported, but one is an actual and one is guidance. Both fields are fixed lists, and the combinations are checked: street consensus is always an estimate. A news story that repeats a company's guidance keeps the kind, but its perspective is external claim.

An Observation sits beside an event or view. It never replaces one.

**Why.** Numbers become comparable without asking a model or a person to read two paragraphs.

**Example.** Demo Apple's FY2027 Q1 earnings note reports 11% unit growth. Today, "+11% units" is text in an `event:earnings`. After this, the event stays as it is, and an Observation sits beside it:

| Metric | Company | Period | Value | Kind | Perspective |
| --- | --- | --- | --- | --- | --- |
| iPhone unit growth | Apple | 1 Oct to 31 Dec 2026 | 11% | Actual | Company-reported |
| iPhone unit growth | Apple | 1 Oct to 31 Dec 2026 | 5% | Estimate | Street consensus, from a second note (made up) |

The 6 point gap is computed. Nothing is graded or linked by it.

A street estimate is an Observation. It doesn't change `view:consensus`, which remains our market synthesis.

**A mention or the official number.** A news story can repeat Apple's 11%. Its perspective shouldn't make that repeat look like Apple's own disclosure. Company-reported is only for a note that is the company's own disclosure. A news repeat is an external claim.

**What one source costs.** `source_doc_id` identifies the note. It doesn't say which speaker in the note gave the number, or which event in the note it belongs to. So we can revisit numbers by note, but not by speaker. When a note quotes several people, its author has to make clear who said what. The text keeps that, and no speaker is stored. We aren't adding `AUTHORED_BY` from an Observation, `STATED_IN` or `ASSERTED_BY`.

**What stays the same.**

- Events and views stay separate types. A `fact` stays an event.
- An Observation never resolves a catalyst, raises a question or counts as evidence. The event or view beside it still can, under today's rules.
- `SUPPORTS` and `CONTRADICTS` point only to views and themes, so never to an Observation.
- A number from our PM's own note is "ours". It stays out of market consensus and evidence.
- Accuracy belongs to people. An Observation and a source carry no reliability score.

**What building it touches.** Adding a fifth node type means rebuilding the `nodes` table, because its type check is fixed. A separate table avoids that. Frame should choose the storage. `ABOUT` accepts any entity or theme today, so limiting Observations to companies needs a new rule. Ingested notes are final, so getting numbers from old notes would need a separate job.

### 2. Add Metric as a governed registry list

**Today.** The registry has official lists of companies, themes and relations. It has no list of metrics.

**Change.** Add a list. Each metric has a name, a definition, a unit and a **basis**, meaning the rule for how it's counted, such as GAAP or non-GAAP. Every Observation must use a metric on the list. A metric is a registry entry, not a node, and has no edges.

**Why.** "Gross margin" can mean several calculations. A shared definition stops us comparing unlike numbers.

**First metrics.** Revenue, EPS, gross margin and Greater China revenue, on the five companies in the registry: Apple, Microsoft, NVIDIA, TSMC and Vertiv. Greater China revenue tests a segment. The requester owns the list, and the agent drafts the first version of each definition.

**Example.** Gross margin is one of the first metrics. iPhone unit growth is shown because the demo uses it, and would be added later.

| Name | Definition | Unit | Basis |
| --- | --- | --- | --- |
| iPhone unit growth | Change in iPhone units from the same quarter a year earlier | Percent | Units sold to customers and channels |
| Gross margin | Gross profit divided by revenue | Percent | Non-GAAP |

A note about GAAP gross margin doesn't use the second row. It needs its own metric. In the demo, Groq's supplier says about 52% gross margin and its earnings call guides to 54%. The 54% is guidance. They compare only if the notes support the same basis and period.

Put the product or segment in the metric at first, as with iPhone unit growth or Greater China revenue. The extraction rules keep products in text, so there's no product entity to point at.

**What stays the same.** Macro, Product and Financials types stay out until someone needs them. Existing node types stay the same.

**What building it touches.** A new list means a change to the registry's code model as well as its JSON file. Extraction must map a note's words to the right metric. That mapping is the hard part, so test it on a few metrics first.

### 3. Let one event supersede another

**Today.** The registry's `SUPERSEDES` relation goes from a view to a view. The code writes it when a new market consensus replaces an old one. Two notes about one real event make two nodes, and nothing changes a rumored event into an occurred one.

**Change.** Allow `SUPERSEDES` from a later event to an earlier event. The edge changes neither event.

**Why.** We can show that newer information replaced older information without rewriting what the earlier note said.

**Example.** In March, a company guides 2027 capital spending to USD 10 billion. In June, it raises that to USD 12 billion. The June event `SUPERSEDES` the March event. Both keep their date, status and text.

The same works for a rumored event followed by an occurred one. The rumored event stays rumored.

**What stays the same.** View to view works as it does now. A catalyst keeps the event a PM matched to it, even if a later event supersedes that event. This doesn't merge duplicate reports or add a "failed" event status. "Did not occur" stays on our catalyst.

**What building it touches.** A relation has one list of allowed starting types and one of ending types, and any pair is accepted. Adding `event` to both lists would also allow event to view and view to event. The rule needs to allow only same-type pairs. Frame also decides whether extraction, a person or both can add these edges.

### 4. Add dates and scope to relationships

**Today.** Edges have no official validity dates. Some have a facet that acts like scope: `COMPETE.area` and `BUY.product_type`. `WORKS_AT.role` is a related detail. The database identifies an edge by four values: **from, to, relation and source note**. Facets aren't part of that identity.

**Change.**

1. Add dates (`valid_from`, `valid_to`) and a scope to relationships such as `BUY`, `COMPETE`, `OWNS` and `WORKS_AT`.
2. Include those dates and scope in an edge's identity.
3. Hold negated edges out of the graph. A **negated edge** says a relationship does not exist.

**Why.** A current and a former relationship can both be true in their own periods. And "A doesn't compete with B" must never be stored as "A competes with B".

**Are dates and scope facets of the edge?** Yes. The registry already supports facets on a relation. But adding them as facets isn't enough, because facets don't make two edges distinct.

**Example.** One note says NAURA and ASML compete in etching and lithography:

| | Stored |
| --- | --- |
| Today | One `COMPETE` edge. The second merges into the first, and the first `area` is kept |
| With facets only | Still one edge |
| With facets in the identity | Two edges, one for etching and one for lithography |

The same happens if one note says a person was CFO until 2024 and CEO after that.

**Negation.** The outside data may flag a relationship as negated. We have no such flag in our registry. An undeclared facet can pass through, and code that ignores it would read the edge as true. The current holding table, `pending_edges`, isn't safe for this: repair moves a held edge into the graph once its relation and endpoints are allowed. So we need a different way to hold negated edges out. The sentence stays in the note.

**What stays the same.** Existing edges stay valid with no dates or scope, which means unknown and not "always". `SUPPORTS` and `CONTRADICTS` keep their endpoints. Existing facets keep their meaning. The same relationship from two notes is still two edges.

**What building it touches.** This is a registry and code change. The four-part identity is applied on write ([storage.py](../../src/stock_ontology/db/storage.py), `upsert_edge`) and when repair deletes duplicates ([repair.py](../../src/stock_ontology/repair.py)). Corrections refuse a second edge with the same ends and relation in one note ([registry.py](../../src/stock_ontology/registry.py), `check_note_edge`). Some reads in `storage.py` also merge parallel edges before showing them. All must change, or scoped edges would collapse again.

### 5. Store the source's publish date

**Today.** We record when we ingested a note. An event can have `event_date`, when it happened, and a view can have `as_of`, when it was held. Extraction can put a free-form `source_date` on an event or view. If it does, that date is copied into the record's source details. No official, checked publish date exists for the note.

**Change.** Store one publish date for each note. If the note doesn't give an exact day, leave it empty. Don't guess.

**Why.** "What was public then?" and "What did we know then?" are different questions. Publish date answers the first. Ingestion time answers the second.

**Example.** Apple reports on 28 January. A research note about it is published on 30 January. We ingest it on 3 February.

| Date | Field | Meaning |
| --- | --- | --- |
| 28 January | `event_date` | When it happened |
| 30 January | Publish date, new | When the note became public |
| 3 February | `ingested_at` | When our database had it |

On 1 February, the note was public and our database didn't have it.

**What stays the same.** Publish date doesn't fill in `event_date` or `as_of`. An undated record still can't resolve a catalyst or be evidence. Notes stay append-only. Publish date says nothing about a source's reliability.

## Part B. Claim graph changes

Everything in Part B stays outside the ontology. No ontology edge will point to a thesis, catalyst, evidence link or scenario.

### 6. Keep a dated claim history, and lock predictions

**Today.** The claim tables keep the current state. A settlement overwrites the status, reason and `updated_at`. A regrade overwrites the last grade. A rewording overwrites the statement. An evidence link stores whether an answer took it in, but no date.

Finished job rows still contain the payload of each claim change, such as a new statement or grade. Current code doesn't delete those rows. They give a partial trail, but they don't store the state a change replaced or the evidence set behind a decision. They're also operational records, not a history that the product can show or rely on.

Predictions are partly locked already. Nothing edits a saved catalyst, and one whose event is no longer Waiting can't be removed on its own. But removing its thesis deletes the catalyst, its grade and its evidence. A thesis can be reworded even after it's settled. A Waiting catalyst can be removed and added again with different words.

**Change.**

1. Add a dated history of everything: each thesis and prediction added or removed, settlement, reopening, rewording, match, grade, and evidence link, confirmation and removal. Each entry keeps the before and after values and its reason if one was given. So the evidence behind any decision can be read back as it stood. History survives removal of its subject.
2. Lock a prediction when its event is matched or marked Did not occur. What it watches for, its dates, outcome, reason, measurable test and place in the stack can't then change. It can't be removed, and neither can its thesis. A thesis added by mistake can then only be rejected, with a reason.
3. Let the PM change which event is matched, or put the prediction back to Waiting with a reason. Every match stays in history, so a wrong one doesn't need a deletion. The prediction stays locked. Other eligible events that arrive later are shown, and nothing asks about them.
4. Let a thesis be reworded, with every version kept.

Grading is still allowed after the lock. A new event against a grade can still make a PM answer again, as it can today. History keeps both grades.

**Why.** We can see what we believed and why, and whether the prediction changed after we saw the answer.

**Example.** The dates below are made up around the demo Apple thesis.

| Date | Entry |
| --- | --- |
| 1 Nov 2026 | Apple thesis added, Undecided |
| 12 Dec 2026 | Event matched to the holiday-offer catalyst, so its prediction locks |
| 29 Jan 2027 | Prediction graded Came true, with the earnings and retail check linked |
| 2 Feb 2027 | Thesis accepted, with reason and three evidence links taken in |
| 20 Aug 2027 | Thesis reopened, with reason |

Today the last change replaces the accepted status and its reason in the thesis row. After this, all five entries remain.

**What stays the same.** The app never grades or asks about a thesis. Only a PM settles or reopens one. Until login exists, history records one default user. It can later record a name on new entries, but can't identify who made earlier ones.

**What building it touches.** This needs a new claim table and checks in the worker. Merging two nodes also repoints claim rows, so those changes need recording too. Nothing changes a stored match today, so changing one needs a new action. The contract's decision 7 says there is no history table in the current version, so the contract must be updated first. See [Questions this raised before](#questions-this-raised-before).

### 7. Make predictions measurable, and later stack them by likelihood

**Today.** A catalyst's event, predicted outcome and reason are free text. It also has two deadlines: `by_date` for the event and `settle_by` for the outcome. It has no metric, threshold or order against other predictions.

**Change.** Let a prediction also store:

- **A measurable test:** metric, period, operator and threshold. The metric comes from the list in change 2. The operator comes from a fixed list, such as above or at most. The threshold must be a number in the metric's unit. The period must be valid dates.

The test is optional. Every input is typed and checked, so a value outside its list or type is refused. The written outcome remains, since some predictions can't be reduced to one number.

**Later: stacking.** A PM says how likely a prediction is by placing it among others: more likely than X, less likely than Y. X and Y are saved predictions picked from a list. Nobody enters a percentage or picks a band, and one ordered list can't contradict itself.

A placement compares two outcomes as if each one's watched event occurs, because today an outcome is graded only after its event occurs. The history keeps each placement as it stood, and it freezes when the prediction locks. Otherwise later additions would change what we said at the time.

**What stacking can and can't tell us.** It can show whether predictions placed higher came true more often than those placed lower. It can't say how likely any one is. Two long shots and two near certainties can have the same order. So it can't produce the percentages that the scenarios epic uses for updates and scores.

**Why.** We can compare the prediction with the actual number, and later check whether our order of likelihood was right.

**Example.** In the demo, "iPhone units beat +5% baseline" becomes:

| Metric | Company | Period | Operator | Threshold |
| --- | --- | --- | --- | --- |
| iPhone unit growth | Apple | 1 Oct to 31 Dec 2026 | Above | 5% |

Later, a PM could place it: more likely than "International unit demand slips", less likely than "Replacement cycle shortens below 40 months".

When the 11% Observation arrives, the app can show "Predicted above 5%. Company-reported 11%." beside the prediction. The PM still chooses Came true or Did not come true.

**What stays the same.** The match is shown, never turned into a grade. An Observation raises no question. An event linked as evidence still can. A detracting prediction that comes true still counts against its thesis. A placement isn't a trade or a thesis verdict.

### 8. Add scenarios under a thesis, later

**Today.** A thesis has catalysts with one predicted outcome each. No scenario record exists. The [Scenarios & Prediction epic](epics/scenarios-and-prediction.md) already plans scenarios, but in a different shape. In it, a catalyst can have several mutually exclusive predictions, whose probabilities add to 100%.

**Change.** Add a named scenario under a thesis: a set of assumptions. Each assumption has a metric, period and value.

**Why.** We can compare different futures without turning any one of them into a fact.

**Example.** Made-up values for the Apple thesis. How a scenario's likelihood is expressed is decided with this change:

| Scenario | iPhone unit growth, FY2027 Q1 | Gross margin, FY2027 Q1 |
| --- | --- | --- |
| Strong cycle | 12% | 47% |
| Normal cycle | 6% | 46% |
| Weak cycle | 0% | 44% |

Assumptions aren't Observations, since no source measured them. They use the same metrics, so actual numbers can be compared with them later.

**What stays the same.** Scenarios never change the ontology or settle a thesis. The epic's other plans, such as proposed graph changes, aren't in this proposal. The requester chose to settle between its shape and this one later. Stacking also conflicts with the epic, which has the analyst set a starting probability and calculates updates and scores from percentages. Build this only after measurable predictions work.

## Questions this raised before

**Are dates and scope facets of the edge?** Yes. But identity is from, to, relation and source note, so facets alone don't make two edges distinct. Adding dates and scope to that identity needs a code change. See change 4.

**Does this break the customer contract?** No. The contract describes the current version, and these changes aren't in it. Update the document before building a change. "Goes past the contract" means only that the document needs updating. The decisions listed there don't say which came from the customer, so you can decide whom to ask.

**Does decision 7 forbid future fields or history?** No. It says: "No other new fields. No suggestions table, processed date or history table." It sits with the other 29 November choices and gives no reason or permanent ban. Two parts of our documents expect later work. The contract's Parked section says performance scores "need a lock or a history". The [Theme Catalysts epic](epics/theme-catalysts.md) puts a lock or dated history with login. Thesis `sentiment` also joined the contract and then the code. Decision 7 is a scope line for this version.

**Isn't decision 6 the one that creates history?** No. In the contract, decision 6 says an undated record can't resolve a catalyst or be evidence. Change 6 in this list is claim history. The two lists just happen to use the same numbers.

**Was a history table deleted?** Not from main. An earlier branch had one. `claim-contract` replaced that work and left history out, as decision 7 requires.

**Why add history before login?** What changed, when and why can be recorded now with one default user. Who changed it can wait. All data is fake today, so nothing real has been lost. Job rows preserve part of the trail, but not reliable evidence snapshots. History should exist before the first real thesis.

## Merged from the Ontology Map

This proposal replaces two ledgers on `proposal/sector-hierarchy`: `metrics-and-consensus` and `catalyst-variables`. Both were at the Proposal stage, with nothing built from them. When that branch is next worked on, mark both ABANDONED and point the epic here.

| Topic | 29 November | Result |
| --- | --- | --- |
| Kinds of number | Actual, guidance or market consensus | Kept as Kind. Market consensus becomes an estimate with the street consensus perspective |
| Value fields | Metric, subject, unit, period, number or range, kind, source, as-of date | Kept, plus perspective |
| Revisions | Add a value, never replace one | Kept |
| First metrics and companies | Revenue, EPS, gross margin and Greater China revenue, on five companies | Kept |
| Who owns the metric list | The requester | Kept |
| Financials | Metrics on a company, not a separate model | Kept |
| House and market consensus views | One active view of each per company, and existing views become house | Replaced by the contract. `view:consensus` is the market synthesis, and the house view is our theses. The market's numbers are Observations |
| Prediction with one outcome and many drivers | A separate prediction record | Replaced by the contract and code: one event and one outcome per catalyst |
| Measurable outcome | A metric, threshold and period, where the value can suggest a verdict | Kept as change 7, except that the app shows the comparison and suggests no verdict |
| A value alone can't grade an outcome | A linked event does | A value never grades. Grading by a PM stays as it is today, including by hand |
| Sector as a thesis subject | Company or sector | Company only for now, as in the contract |
| Sector hierarchy | Its own ledger | Left separate. Whether to finish it is a later decision |
| Macro | Excluded | Excluded |

The [Claim Graph Refinements epic](epics/refinements.md) also plans to compare forecasts with market estimates. Changes 1, 2 and 7 would supply the records for that. Its other ideas aren't in this proposal.

## What must change in the contract first

| Change | Contract sections |
| --- | --- |
| 1 and 2 | Nodes, Edges, the Part 2 eligibility rules, and Part 5's "nothing is added to the ontology" |
| 3 | Edges, the structural limits on duplicate events, and the Part 5 line above |
| 4 | Edges, relationship corrections (O2), and the Part 5 line above |
| 5 | Process note (O1), the field-to-record map, and decision 7 |
| 6 | Decision 7, Part 5's "No other field or table is added", Recently changed, Actions on a thesis, and Parked 1 |
| 7 | Catalyst fields, grading templates, field-to-record map, decision 7 and Part 5 |
| 8 | A new claim section, decision 7 and Part 5. It also needs a choice against the scenarios epic |

Parts of the contract already lag the code. It says the app can still edit a saved catalyst, but there is no such action. It says evidence suggestions and `claim_evidence` aren't built, but both are. Event-match suggestions still aren't. Update those lines in the same edit.

## What stays the same across the list

- Events and views stay separate. A rumor stays `view:rumor` when it needs to be contradicted.
- Theses, catalysts and evidence stay outside the ontology.
- Only a PM settles or reopens a thesis. The app never grades or asks about a thesis.
- `SUPPORTS` and `CONTRADICTS` point only to views and themes.
- Accuracy belongs to people, never sources.
- The outside document's Narrative maps to our theme, and its Thesis to our claim graph. Extraction never writes a market opinion as our view.
- Macro, Product, Financials and the other missing relations stay out until someone needs them.
- Current data is fake. No rate or frequency is used.

## Proposal

Drafted under `proposal-intake`. The human owns and approves this section.

### Intent

The final list of ontology changes, written so a reader can understand it in context. The requester wants an Observation type, with metric as metadata and one source for now. In the future, they want to be able to revisit claims, so the team can make better predictions and do scenario planning.

### Tentative primary claim

In the future, we can revisit claims so we can make better predictions and do scenario planning.

### Why now

None stated.

### Known constraints

- Metric is metadata.
- A single source is enough for now.
- Metrics come from a curated list that the requester owns.
- Start with revenue, EPS, gross margin and Greater China revenue, on the five covered companies.
- A value records its kind (actual, guidance or market consensus), source and as-of date. A revision adds a value.
- One event can supersede another.
- External market logic and the internal view both exist, and the naming difference doesn't matter.
- Inputs are typed and safe. A PM can't enter a percentage.
- If several people are quoted in one note, its author needs to make it clear.
- A thesis with a locked prediction can't be deleted.

### Non-goals

- `STATED_IN` and `ASSERTED_BY`.
- Deciding the scenario shape now.

### Open choices

1. **What goes in one stack?** Predictions on one thesis, or all of a PM's predictions across companies. One thesis is easier to judge, but a short list says little about how good our judgment is. All of them can be scored, but comparing an Apple prediction with a Groq one is harder. Decide this when stacking is built.

Settled or accepted by the requester on 2026-11-30:

1. Part B stays. Each step still gets its own ledger and approval.
2. The sequence is (a) change 6, (b) change 5, (c) changes 1 and 2 and the measurable test from 7, (d) changes 3 and 4, (e) change 8. The contract is updated before each step.
3. Once a prediction's event is matched, its thesis can't be deleted. The PM can change the matched event or put it back to Waiting instead. History records everything, including each evidence link and removal, and each wording of a thesis. The step (a) ledger is [claim-history](claim-history.md).
4. No speaker is stored on an Observation. The note's author has to make it clear.
5. In the future, likelihood is stacking: more likely than X, less likely than Y. No percentages or bands.
6. The scenario shape is decided later.
7. The 29 November metrics and prediction plans are merged here, as set out in [Merged from the Ontology Map](#merged-from-the-ontology-map).

Taken as recommended, unless the requester overrules them:

1. Claim history doesn't wait for login. Who made a change does.
2. A news repeat isn't company-reported.
3. A product is part of the metric for the first few metrics.
4. A negated edge isn't stored. The statement stays in the note.
5. A placement assumes each event occurs, as grading does today. Stacking has no step in the sequence yet, and nothing stands in for it until then.
6. A prediction also locks when its event is marked Did not occur.
7. Ask the customer at least about history and locking, together.

Whether scope is one shared field or one per relation is left to Frame.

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
