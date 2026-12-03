# Data Model for the Demo

This document is the single data contract for the demo, example scenarios, and UI templates.

Two rules govern every screen and interaction:

1. **Every user choice comes from the graph contract.** Each button or edit action maps 1-to-1 to an ontology relation, a registry enum, or a claim-graph connection with fixed endpoints and fixed values. Screens never invent choices, rename values, or rephrase what an answer writes.
2. **Everything on screen comes from stored records.** Every entity, event, view, thesis, catalyst, date, status, count, and edge shown in the UI is queried directly from stored ontology or claim tables (plus fixed labels and `{...}` templates below) — never invented or hardcoded by an LLM.

Sources: `ontology_registry.json` (version 2), `src/stock_ontology/vocab.py`, `src/stock_ontology/db/schema.py`, `src/stock_ontology/db/claims.py`, and `src/stock_ontology/pipeline.py`. Ontology counts below reflect the local `ontology.db` snapshot: 362 nodes and 1,405 edges. All of that data is fake, so a count shows a case exists and not how common it is.

---

## Part 1 — Ontology Layer

The ontology holds facts and views extracted from source notes (`nodes`, `edges`). Facts only accumulate or get corrected; the ontology never points into the claim graph.

### Nodes

| Node | Subtypes / required facet | DB count | What it is |
| --- | --- | --- | --- |
| **entity** | `entity_type`: `company` (46), `person` (28), `institution` (25), `sector` (1), `region` (0). Companies also require `sector`; people require `role` and `organization`. | 100 | Who or what something is about |
| **event** | `event_type`: `news`, `earnings`, `meeting`. An event the model gives no type is stored as `news`. | 79 | Something reported as happening, observed, expected, or rumored |
| **view** | `view_type`: `consensus`, `analyst_report`, `pm_view`, `rumor`. | 175 | Someone's claim or market synthesis |
| **theme** | `stage`: `emerging`, `accelerating`, `consensus`, `fading`. | 8 | A structural narrative spanning companies |

Theses, catalysts and evidence links are **not** ontology nodes. They live in the claim-graph tables (Part 2) and point into `nodes.id`.

### Event types and status

`event_type` is a bucket with three members, and every member is a **trigger event**: one that occurred can resolve a watched catalyst. Information that can be publicly confirmed, such as government data with a source, is `news`. Private information, such as a channel contact, is a `meeting`. There is no `fact` or `catalyst` event type: a catalyst lives in the claim tables, as a thesis's belief about an event (Part 2).

| `event_type` | Definition in registry | Stored example (`ontology.db`) | Role in claim graph |
| --- | --- | --- | --- |
| **news** | Information that can be publicly confirmed, such as a reported news item or sourced government data | Apple Launches iPhone 18 and iPhone Duo | **Trigger event** (eligible for C4 when `status = occurred`) or C6 evidence |
| **earnings** | An earnings release or results call | Apple Issues Q1 FY2027 Margin Guidance Compression | **Trigger event** (eligible for C4 when `status = occurred`) or C6 evidence |
| **meeting** | Private information, such as a meeting, call or conference with a company, expert or channel contact | Microsoft Ignite 2026 Conference | **Trigger event** (eligible for C4 when `status = occurred`) or C6 evidence |

| Event `status` | Meaning | DB count | C4 trigger eligible? |
| --- | --- | --- | --- |
| **occurred** | It already happened | 77 | Yes (for `news`, `earnings`, `meeting`) |
| **rumored** | Reported but unconfirmed | 2 | Never |
| **upcoming** | Expected to happen | 0 | Never |

Other event facets: optional `sentiment` (`positive`, `negative`, `neutral`, `mixed`), optional `event_date` (38 of 79 in `ontology.db` have one; an undated event can't resolve a catalyst or be evidence), and an optional `period` on earnings: `{start, end}`, the shared `Period`, each end a year, month or day (`2024`, `2024-03`, `2024-03-15`) as the note states it, the start not after the end.

### View types

| `view_type` | Definition | Made by | C6 evidence eligible? |
| --- | --- | --- | --- |
| **rumor** | An unconfirmed claim heard in the market | Ingestion | Yes (weighed by author `accuracy` and `SUPPORTS`/`CONTRADICTS` edges) |
| **analyst_report** | A sell-side or independent analyst's take | Ingestion | Yes |
| **pm_view** | A portfolio manager's own view | Ingestion | **No** — excluded from both `view:consensus` and C6 so internal notes never grade our own theses. Still listed on the Company page. |
| **consensus** | Synthesized **Market consensus** (external views and facts only, excluding `pm_view`), with falsifiable `pillars` | Synthesis only | No (derived aggregate) |

Every view has optional `sentiment` (`positive`, `negative`, `neutral`, `mixed`; a rating word the model gives, such as `buy`, `hold`, `sell` or `cautious`, is read into it, and `cautious` also sets low conviction), `conviction` (`high`, `medium`, `low`), `support_strength` (`strong`, `moderate`, `weak`), `as_of` (date), and `target_price` (`money`). There is no `stance`: sentiment says the same thing. Consensus views add `status` (`active`, `superseded`) and `pillars` (2–5 falsifiable assumptions; all 44 active consensus views in `ontology.db` carry them).

### Edges

Every edge stores a required `basis`: **`extracted`** (read from a source note) or **`synthesized`** (inferred by consensus synthesis).

| Relation | From | To | Required facets | Meaning | DB count |
| --- | --- | --- | --- | --- | --- |
| **SUPPORTS** | `event`, `view`, `theme` | `view`, `theme` | `basis` | Provides supporting evidence | 423 |
| **CONTRADICTS** | `event`, `view`, `theme` | `view`, `theme` | `basis` | Challenges or weakens | 121 |
| **RELATES_TO** | `event`, `view` | `entity`, `theme` | `basis` | Who or what it concerns. `ABOUT` is read as an alias of it. A per-company `sentiment` override goes on it | 506 |
| **AUTHORED_BY** | `event`, `view` | `entity:person`, `entity:institution` | `basis` | Who authored or reported it | 56 |
| **SUPERSEDES** | `view` | `view` | `basis` | Newer consensus replaces older one | 88 |
| **SUPERSEDES** | `event` | `event` | `basis` | Newer event replaces older one. Only a PM adds it (O2). A pair is view to view or event to event, never mixed | 0 |
| **EXPOSED_TO** | `entity` | `theme` | `basis`, `sentiment` | Entity exposure to a theme | 87 |
| **BUY** | `entity:company` | `entity:company` | `basis` | Buyer-to-seller supply link | 55 |
| **COMPETE** | `entity:company` | `entity:company` | `basis` (symmetric) | Competitive rivalry | 20 |
| **OWNS** | `entity:company` | `entity:company`, `entity:institution` | `basis` | Ownership stake | 16 |
| **WORKS_AT** | `entity:person` | `entity:company`, `entity:institution` | `basis` | Employment / affiliation | 33 |

`BUY`, `COMPETE`, `OWNS` and `WORKS_AT` can carry a `period`: a start and an end, each a year, a month or a day as the note states it (`2019`, `2019-03`, `2019-03-15`), and both always present. "Since 2019" in a note that states its own date runs from `2019` to that date. A period whose other end the note doesn't give isn't stored. In one note, edges with the same ends and relation that differ in `period` or in `role`, `area` or `product_type` are separate edges. An edge with no period is unknown, and not "always". A denied relationship ("A doesn't compete with B") isn't stored.

Breakdown of evidence edges in `ontology.db`: `SUPPORTS` (42 extracted, 381 synthesized), `CONTRADICTS` (3 extracted, 118 synthesized). All synthesized evidence edges point to a `view:consensus`.

### Observations

An Observation is one note putting one value on one metric, for one company and period. It isn't a node. It holds the metric, company, period start and end, number or range, currency for money, kind, the note's words, as-of date if the note states an exact day, and `source_doc_id`. Two notes make two. A revision adds one. A number that isn't for a metric on the list isn't stored, and neither is the team's own or one analyst's. Nothing is converted.

| Field | Stored value | Shown as |
| --- | --- | --- |
| `observations.kind` | `actual`, `guidance`, `street_estimate` | **Actual**, **Guidance**, **Street estimate** |

| Metric | Definition | Unit |
| --- | --- | --- |
| Revenue | Total company revenue for the period | Money |
| EPS | Earnings per share | Money per share |
| Gross margin | Gross profit divided by revenue | Percent |
| Greater China revenue | Revenue the company reports for Greater China. Apple only, for now | Money |

| Company | Reporting currency |
| --- | --- |
| Apple, Microsoft, NVIDIA, Vertiv | USD |
| TSMC | TWD |

### Fixed ontology actions (O1–O4)

| # | Action | Target | Fixed choices / constraints | Stored in | Status |
| --- | --- | --- | --- | --- | --- |
| **O1** | **Process note** | Source document | Ingestion extracts valid `nodes` + `extracted` `edges`, and Observations, refreshes `view:consensus` (via `upsert_consensus_view`), and queues a job that suggests eligible C6 links. It doesn't suggest C4 links yet. Notes are append-only: an append is a new note. Ingestion stores the note's publish date when the note states the exact day it was published, and leaves it empty otherwise. It's set once, at ingestion. | `nodes`, `edges`, `observations`, `ingestion_log`, `note_entities` | Ingestion and C6 suggestions built; C4 suggestions not built |
| **O2** | **Relationship correction** | Extracted edge (`basis = extracted`) | **Add**, **Change**, or **Delete**. Endpoints and relation must match `ontology_registry.json` (e.g., adding `SUPPORTS`/`CONTRADICTS` onto `view:rumor`, or setting `EXPOSED_TO.sentiment`). A PM can add and remove an event `SUPERSEDES` mark, in the newer event's note. An event can't replace itself, and replacements can't form a loop. A PM can set or clear the `period` of a `BUY`, `COMPETE`, `OWNS` or `WORKS_AT` edge. Cannot edit `synthesized` edges. | `edges` (correction job) | Built |
| **O3** | **Person accuracy correction** | `entity:person` | `accuracy` ∈ `{high, medium, low}` (plus `role`, `organization` edits). Never set on a source document or institution. | `nodes.facets_json` | Built |
| **O4** | **Theme discovery & stage** | `theme` / uncovered `entity:company` | Edit `theme.stage` ∈ `{emerging, accelerating, consensus, fading}`. For an `entity:company` linked to a `theme` (via `EXPOSED_TO`, or `RELATES_TO` to both) with **no** `claim_theses` row: **`Add thesis`** (opens C1/C2 form prefilled) or **`Leave uncovered`** (writes nothing). | `nodes.facets_json` / `claim_theses` | Theme stage & candidate listing built |

Nothing in the app mutates an event's `status` (`occurred` / `rumored` / `upcoming`), an event's `event_type`, or a view's `view_type` after extraction.

### Structural ontology limits

1. **Nothing mutates a rumored event into an occurred one.** A confirming note creates a new node. An event marked as replaced keeps its status, date and text.
2. **Duplicate real-world events across notes stay separate nodes.** Two notes covering the same event create two nodes; UI deduplication across source notes is not in the schema. Marking one event as replaced by another isn't merging.
3. **Nothing can `SUPPORTS` or `CONTRADICTS` an `event`.** Those edges target only `view` and `theme`. That is why rumors are stored as `view:rumor`, allowing `event` and `view` nodes to corroborate or challenge them directly.
4. **Claim rows cannot receive ontology edges.** `claim_theses` and `claim_catalysts` are external tables; `claim_evidence` bridges `nodes.id` to them.
5. **Consensus `pillars` cannot hold edges.** Pillars are structured text strings inside a `view:consensus` node.
6. **Credibility and `accuracy` belong to `entity:person`, never source documents.** Rumors (`view:rumor`) carry no manual source-confirmation flag; they are weighed by author `entity:person.accuracy` plus incoming `SUPPORTS`/`CONTRADICTS` edges.
7. **"Catalyst" has one meaning.** It is `claim_catalysts`, our thesis-bound watch item. A future event in a note is an `upcoming` event of its own type.

---

## Part 2. Claim layer

### Rules

1. **Choices come from the connection.** Each connection has fixed endpoints and fixed stored values. Buttons are those values, or a fixed name for a link, and nothing else.
2. **Every fact, claim, date and status comes from a record.** The only other words on screen are the fixed labels below and the questions in questions.md. Counts, Past due and the labels marked computed are worked out from records.
3. **One answer sets one connection.** Two theses watching the same event have two catalysts, and get two questions.
4. **Only a new event raises a question about a prediction, and nothing raises one about a thesis.** A view (analyst report, rumor) is shown beside it and never asks. Dates raise only Past due and Outcome, and never grade anything.
5. **A settled thesis asks nothing** until someone reopens it. That covers its catalysts too.
6. **The app raises questions and never answers them.**

### Fixed words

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
| `claim_evidence.basis` | `suggested`, `confirmed` | **New**, **Considered** | Whether an answer has taken it in |


### Connections

| # | Connection | From | To | Stored in | Status |
| --- | --- | --- | --- | --- | --- |
| **C1** | Thesis is about | thesis | `entity:company`, exactly one | `claim_theses.company_id` | Built |
| **C2** | Thesis is under | thesis | `theme`, exactly one | `claim_theses.theme_id` | Built |
| **C3** | Catalyst bears on | catalyst | thesis, exactly one | `claim_catalysts.thesis_id`, `polarity` | Built |
| **C4** | Catalyst is resolved by | catalyst | `event:news`, `event:earnings` or `event:meeting` | `claim_catalysts.occurred`, `event_id`, by `by_date` | Built |
| **C5** | Outcome followed | catalyst | its own `outcome` | `claim_catalysts.followed`, by `settle_by` | Built |
| **C6** | Evidence bears on | external `event` or `view` | thesis, or one of its catalysts | `claim_evidence` | Built |
| **C7** | We settled the thesis | team | thesis | `claim_theses.status`, `reason` | Built |

`settle_by` is required on every catalyst and can't be before `by_date`.

A catalyst may have a measurable test: metric, period start and end, operator, threshold, and currency for money. All of it is stored or none of it. The company is the thesis's company.

There is one default user until login exists, so nothing stores who predicted, graded or settled. Performance per PM starts with login.

### Questions and answers

[questions.md](questions.md) lists every question, the one state that asks it, its buttons, and the state each leads to. It's generated from the `connections` table in `ontolog-signal.html`, and that table is the only place they're written.

- A question belongs to one state. Each possible state asks one question or none.
- Every question is about a catalyst's event (C4) or its prediction (C5). It needs the thesis to be Undecided, and can be left undecided.
- The question says what the records already show. It never asks the PM to repeat it.
- A button is a stored value, or a fixed name for a link or for keeping a value. Hovering or focusing it shows the state it leads to. On touch, the state sits in the button.
- Event match is raised only for a suggested record, and event-match suggestions aren't built. Each suggested record is its own question.
- By hand is offered only when no record is linked to the prediction.
- Each linked event is its own question, such as "Does this show our prediction came true?" Views linked to the same prediction are listed under it.

**The app never asks about a thesis.** Only a PM accepts, rejects or reopens one, from the thesis itself. New evidence is shown and raises nothing about the thesis.

**New evidence on a thesis** is a C6 link on the thesis itself (`catalyst_id` null) with basis `suggested`. Accept or Reject takes it in as `confirmed`. A grade isn't copied to the thesis as evidence. The grade is shown beside it, right or wrong.

**A grade is about its own period.** If Q1 was great and Q3 isn't selling, the Q1 grade stands and Q3 is evidence against the thesis. A grade is asked about again only for new evidence on that same outcome, such as a restated Q1.

**A grade by hand** is shown as "Graded by hand, no record". The label is computed: no linked record agrees with the grade.

### Actions on a thesis

| Action | Choices | Stored |
| --- | --- | --- |
| Settle an Undecided thesis | Accept, Reject. With a reason | `status`, `reason`. It takes in any new evidence |
| Reopen a settled thesis | Undecided. With a reason | `status`, `reason` |
| Match an event to a Waiting catalyst | An eligible event | `occurred`, `event_id` |
| Link evidence | An eligible record. Supports or Contradicts. The thesis, or a catalyst whose event occurred | C6, `suggested` |
| Confirm a new link on a catalyst whose grade it agrees with | Confirm | C6, `confirmed` |
| Remove a link no answer has taken in | Remove | The link is deleted. The node and its edges stay |
| Reword or remove a thesis | New wording, or Remove | `statement`, or the rows are deleted. See Parked |
| Add or remove a catalyst | A new catalyst in the Supports or Detracts column, which sets `polarity`, or Remove one that is Waiting. A saved one isn't edited, so its added date always fits its event. The measurable test is set when the catalyst is added. It isn't edited | A `claim_catalysts` row is added or deleted. See Parked |

A settled thesis with new evidence shows "New evidence for" or "New evidence against". The label is computed and raises no question.

### Which records can be chosen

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

A record with no date can't be chosen, and is listed as "Needs a date". A note's publish date doesn't date its records. An Observation is never a choice for C4 or C6, and raises no question. A record about another company can be chosen once a relationship correction (O2) adds `RELATES_TO` to it. The schema can't enforce these rules, so the job that writes an answer has to.

Eligible means it can be chosen. Whether it's the event the catalyst means is the PM's judgment, because what a catalyst watches for is free text.

### Templates

Two templates show every question. A company, theme or event adds records and never a screen.

| Slot | Event template (C4) | Prediction template (C5) |
| --- | --- | --- |
| States | Event match, Past due with records, Past due without | A new event is linked, Settle by has passed, A new event disagrees with the grade |
| Left, what we wrote | `event`, `by_date` | `outcome`, `settle_by` |
| Right, what the records say | Event match: the suggested event. Past due: how many events are eligible, and how many are already matched | The linked event, with linked views below it. The linked evidence, or the evidence against the grade. Every actual for the test's metric, company, period and currency, each with the note's words and its source. If there are none, it's left out |
| Below | `reason`, `outcome` with `settle_by`, polarity, thesis | `reason`, `event`, polarity, thesis |
| Question, buttons | Connections table | Connections table |

**Record row.** Choose a record opens a list, one line for each eligible event of any type: source title, `event_type` and `event_date`. Choosing a line shows its text and source, and its fiscal period for `earnings`. Match then writes it. Events already matched to another catalyst sit behind "Show 3 already matched", and can still be chosen, because one event can resolve two catalysts. Newest come first.

**Needs review is grouped by event.** The list is on the left. Each heading is the event node its questions are about: company, type, date and title. Under it is one line for each question: its name, polarity and thesis. The card on the right shows one question. Each answer writes to one catalyst.

A passed date has no event, so Past due and Settle by come last, one row for each catalyst or prediction. The same event in two notes is two nodes, and two rows.

### The component

Needs review is one component. It loads suggestions from the states of the records, fills the question, lists the choices and runs the writes of the one chosen. It doesn't know which question it is showing, and the company page and the thesis use the same component. It shows claim suggestions only. Registry suggestions (companies, themes, relations, merges) stay with operators.

---

## Part 3. Where each screen reads from

### Field-to-record map

| What the user sees | Read from | Author |
| --- | --- | --- |
| Watched trigger event & deadline | `claim_catalysts.event`, `claim_catalysts.by_date` | Team |
| Expected outcome, settle by & why it matters | `claim_catalysts.outcome`, `settle_by`, `reason` | Team |
| Measurable test, on a prediction | `claim_catalysts.{metric, period_start, period_end, operator, threshold, currency}`. The app doesn't say whether the test is met | Team |
| Actuals beside a measurable test | `observations` of kind `actual` for the test's metric, the thesis's company, the period and the currency: the number or range, the note's words, and the note by `source_doc_id` | Ingestion |
| Graded by hand, no record | Computed: no C6 link agrees with `followed` | |
| House view ring | Computed: records with a C6 link to the company's theses that aren't rejected, each counted once, by `sentiment` | |
| Evidence for and evidence against | Computed: C6 links on the thesis and its outcomes, counted by record. A link that supports a detracting outcome counts against | |
| Predictions graded | Computed: count of `followed` that is not `open` | |
| Evidence over time on the market consensus page | `SUPPORTS` and `CONTRADICTS` edges to the active `view:consensus` | Synthesis |
| Support and Conviction on market consensus | `support_strength`, `conviction` | Synthesis |
| New evidence for, New evidence against | Computed from C6 on the thesis itself, when it's settled | |
| Linked trigger event | `nodes.{name, summary}`, `event_date`, `source_doc_id` via `claim_catalysts.event_id` | Ingestion |
| Evidence item & summary | `nodes.{name, summary}`, `event_date` or `as_of`, `source_doc_id` via `claim_evidence.node_id` | Ingestion |
| Published, on a note | The note's publish date, stored once for the note | Ingestion |
| Ingested, on a note | `ingestion_log.ingested_at` | Ingestion |
| Numbers, on a company, by metric and period | `observations`: metric, period, number or range, currency, `kind`, the note's words, and the note by `source_doc_id` | Ingestion |
| Author credibility on `view:rumor` | Linked `entity:person` (`AUTHORED_BY`) and its `accuracy` (`high \| medium \| low`) | Ingestion + Person correction (O3) |
| Corroboration / challenge on `view:rumor` | Incoming `SUPPORTS` / `CONTRADICTS` edges targeting that `view:rumor` node | Ingestion + Edge correction (O2) |
| Thesis, verdict & reason | `claim_theses.{statement, status, reason}` | Team |
| Market consensus & pillars | Active `view:consensus` for company (`status = active`), excluding `pm_view` | Synthesis |

If a field is null/empty on the record, the UI omits it — never backfills a placeholder.

### Screen-to-query projection table

| Screen | Deterministic query | Excluded / non-ontology items |
| --- | --- | --- |
| **Home, Needs review** | The questions in questions.md, on Undecided theses, grouped by the event they're about. Passed dates last | No thesis questions. No items from settled theses. No `Due soon` cards. No link-by-link prompts |
| **Home, New evidence** | `suggested` C6 links on an Undecided thesis or its outcome, dated in the last 30 days, with no question on that outcome. One row per record, with everything it bears on. A rumor shows what backs or contradicts it | No buttons. Opens the thesis |
| **Home, Coming up** | Next 30 days: `by_date` of a Waiting event, and `settle_by` of a Waiting prediction whose event occurred. Undecided theses | No buttons. Opens the thesis |
| **Recently changed** (left nav, under Home) | Last 30 days: events and views by `created_at`, market consensus versions, and theses and catalysts by `updated_at` with their current state | What a value was before. No history is stored |
| **Company page** | 1. `entity:company` header (`name`, `ticker`, `sector`)<br>2. `EXPOSED_TO` themes (`sentiment`) + `BUY` / `COMPETE` / `OWNS` peer edges<br>3. **Market consensus** (`sentiment` and `summary` of the active `view:consensus` that `RELATES_TO` the company)<br>4. **House view** (`claim_theses` for company, nested `claim_catalysts`, C4 linked events, C6 evidence on the thesis and its catalysts. Actions are on the thesis)<br>5. **Signals** (`RELATES_TO` `event` and `view` nodes sorted by `event_date` or `as_of`, undated last, including `pm_view` and `rumor`)<br>6. **Numbers** by metric and period, read from Observations, each with its kind, words and source. Empty ones are left out | No cross-note synthetic event deduplication; two notes = two event rows. |
| **Market consensus page** (under a company) | The active `view:consensus` and its `pillars`, every `SUPPORTS` and `CONTRADICTS` record in full excluding `pm_view`, each record's C6 links to our theses and predictions, and earlier versions by `SUPERSEDES` | Which pillar a record supports. Edges point to the whole consensus |
| **House view page** (under a company) | `claim_theses` for the company, with computed evidence counts and predictions graded | Any score |
| **Thesis** (opens over the page) | One `claim_theses` row with its waiting questions, C6 evidence, catalysts, verdicts and matched events, its actions, and the active market consensus | — |
| **Note page** | One note's title and text, its publish date and when it was ingested | No reliability score. Empty publish date shows nothing |
| **Theme page** | 1. `theme` header (`name`, `description`, `stage` with O4 edit)<br>2. `claim_theses` grouped by Undecided, Accept and Reject<br>3. **Uncovered companies** (`entity:company` with `EXPOSED_TO -> theme` or `RELATES_TO` evidence to both, minus `covered_company_ids(theme_id)`) → O4 `Add thesis` / `Leave uncovered`<br>4. Theme `event` & `view` feed (`RELATES_TO` theme) | — |
| **Catalyst detail** | Single `claim_catalysts` row + parent `claim_theses` + linked `event_id` node (if Occurred) + its C6 rows + eligible C4 events + grading by hand | Never shows thesis-level pre-event facts as C4 matches; shows thesis-level C6 clearly on the parent thesis. |
| **Rumor card (`view:rumor`)** | `nodes.{name, summary, as_of}` + `AUTHORED_BY -> entity:person.{name, role, organization, accuracy}` (+ O3 edit) + incoming `SUPPORTS` / `CONTRADICTS` edges (+ O2 edit) | Never shows a document-level reliability score or a "Confirm with another source" button. |
| **Process note** | `pipeline.ingest` output: created/matched `nodes` + `extracted` `edges` + updated `view:consensus` + suggested C4 and C6 links, once suggestions are built | No invented "source reliability" dropdown or cross-note duplicate-event merge toggle. |

---

## Part 4. Demo records and worked traces

### Theses and catalysts

Demo date: **1 Feb 2027**. Every thesis is Undecided and every catalyst was added on 1 Nov 2026. IDs match the traces.

| Catalyst | Thesis | Polarity | Event to watch | By | Outcome we predict | Settle by | Why | At the start |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `cat_gate` | Apple Bull | `support` | Apple limits new Siri AI features to iPhone 18 / A20 Pro | 30 Nov 2026 | Replacement cycle shortens below 40 months | 31 Jan 2027 | Feature gating forces the installed base onto new silicon | Occurred (`ev_siri_gate`), Came true (`ev_q1_earnings`) |
| `cat_holiday` | Apple Bull | `support` | US carriers launch holiday family-plan iPhone offers | 31 Dec 2026 | iPhone units beat +5% baseline | 31 Jan 2027 | Subsidized multi-line promos pull upgrades into Q1 | Occurred (`ev_carrier_promo`), Waiting |
| `cat_delay` | Apple Bull | `detract` | Apple confirms a Siri AI delay in the EU or China | 31 Dec 2026 | International unit demand slips | 31 Mar 2027 | Regional unavailability removes a key upgrade reason | Occurred (`ev_eu_delay`), Waiting |
| `cat_battery` | Apple Bull | `detract` | Apple issues a fix, throttle, or advisory on AI battery drain | 31 Jan 2027 | Buyers delay upgrades or turn AI off | 30 Apr 2027 | Thermal and battery issues kill daily utility | Waiting, past due |
| `cat_bull_ios` | Apple Bull | `detract` | Apple enables third-party default AI assistant in iOS | 28 Feb 2027 | iPhone units stay at or below +5% | 31 Jul 2027 | Standalone assistants work as well on older iPhones | Waiting |
| `cat_bear_ios` | Apple Bear | `support` | Apple enables third-party default AI assistant in iOS | 28 Feb 2027 | Standalone AI apps substitute for OS upgrades | 31 Jul 2027 | Equal third-party access removes OS lock-in | Waiting |
| `cat_samsung` | Samsung | `detract` | Samsung announces a paid tier for Galaxy AI | 31 Mar 2027 | Upgrade demand softens across mid and high tiers | 30 Sep 2027 | Paywalling core AI features lowers consumer pull | Waiting |
| `cat_tsmc` | TSMC | `support` | Second mobile customer books WMCM packaging at TSMC | 30 Jun 2027 | Advanced mobile packaging ASP rises | 31 Dec 2027 | Multi-customer demand tightens WMCM capacity | Waiting |
| `cat_groq_gm` | Groq | `detract` | Groq guides gross margin below 60% | 15 Feb 2027 | Long-term margin target is withdrawn | 31 May 2027 | Packaging and HBM inflation breaks unit economics | Waiting |

| Thesis | Company, theme | Statement |
| --- | --- | --- |
| Apple Bull | Apple, Edge AI | Apple Intelligence will drive an iPhone upgrade cycle |
| Apple Bear | Apple, Edge AI | Apple Intelligence will not shorten the replacement cycle |
| Samsung | Samsung, Edge AI | Galaxy AI subscription monetization offsets smartphone plateau |
| TSMC | TSMC, Edge AI | On-device AI packaging ramps TSMC WMCM pricing power |
| Groq | Groq, SRAM Latency | LPU inference margins justify fab expansion |

The sample idea isn't a record. Saved, it makes one Undecided Apple thesis under Edge AI, and each sample card saved adds one catalyst dated 1 Feb 2027.

**Needs review opens with three items:** Past due on `cat_battery`, and Prediction on `cat_holiday` twice, once under each event linked to it (`ev_retail_check` and `ev_q1_earnings`). Event match on the two iOS catalysts joins them once suggestions are built, which makes five. **New evidence** opens with four records: the rumor, the battery test, the survey (it contradicts Apple Bull and supports Apple Bear), and Groq's supplier call.

### Source notes → exact ontology records, edges, and claim roles

Every edge below complies strictly with `ontology_registry.json` v2 (`from_types`, `to_types`, `basis = extracted`, required `EXPOSED_TO.sentiment`).

The date beside a source note is its record's date, not a stored publish date.

| Source note (date) | Stored node | Extracted edges | Claim-graph role |
| --- | --- | --- | --- |
| Apple iOS 20 beta release notes (`20 Nov 2026`) | `ev_siri_gate`: `event:news` (`occurred`, `20 Nov 2026`) | `RELATES_TO -> Apple`; `RELATES_TO -> Edge AI` | **C4 `event_id`** on Apple Bull `"Apple limits new Siri AI..."` |
| Carrier holiday promo filings (`12 Dec 2026`) | `ev_carrier_promo`: `event:news` (`occurred`, `12 Dec 2026`) | `RELATES_TO -> Apple`; `RELATES_TO -> Edge AI` | **C4 `event_id`** on Apple Bull `"US carriers launch holiday..."` |
| EU/China compliance filing (`28 Nov 2026`) | `ev_eu_delay`: `event:news` (`occurred`, `28 Nov 2026`) | `RELATES_TO -> Apple`; `RELATES_TO -> Edge AI` | **C4 `event_id`** on Apple Bull `"Apple confirms a Siri AI delay..."` |
| **Verizon & Best Buy retail check** (`15 Dec 2026`) | `ev_retail_check`: `event:meeting` (`occurred`, `15 Dec 2026`), private channel information | `RELATES_TO -> Apple`; `RELATES_TO -> Edge AI` | **Catalyst-level C6** (`supports`) on `"US carriers launch holiday..."` (`15 Dec >= 12 Dec`). An event, so it also asks the prediction question, and is eligible C4 for `cat_battery` |
| **Apple Q1 FY27 earnings** (+11% units, 37m age, `28 Jan 2027`) | `ev_q1_earnings`: `event:earnings` (`occurred`, `28 Jan 2027`) | `RELATES_TO -> Apple`; `RELATES_TO -> Edge AI`; `CONTRADICTS -> vw_build_rumor` | **Catalyst-level C6** (`supports`) on `"US carriers launch holiday..."` (`28 Jan >= 12 Dec`), suggested, and the record behind `cat_gate`; also ontology `CONTRADICTS` on rumor |
| **iOS 20.3 release announcement** (`25 Jan 2027`) | `ev_ios203_default`: `event:news` (`occurred`, `25 Jan 2027`) | `RELATES_TO -> Apple`; `RELATES_TO -> Edge AI` | Eligible C4 event for `cat_bull_ios` and `cat_bear_ios`, asked separately |
| **CIRP retention survey** (68% daily standalone AI, `25 Jan 2027`) | `ev_cirp_survey`: `event:news` (`occurred`, `25 Jan 2027`), sourced public data | `RELATES_TO -> Apple`; `AUTHORED_BY -> CIRP` (`institution`); `RELATES_TO -> Edge AI`; `CONTRADICTS -> Edge AI` | **Thesis-level C6** (`catalyst_id = NULL`): `contradicts` Apple Bull, `supports` Apple Bear. Eligible C4 for `cat_battery`; no catalyst has matched it. |
| **TechInsights A20 Pro battery lab test** (4% drain, `29 Jan 2027`) | `ev_battery_test`: `event:news` (`occurred`, `29 Jan 2027`), sourced public data | `RELATES_TO -> Apple`; `AUTHORED_BY -> TechInsights` (`institution`); `RELATES_TO -> Edge AI` | **Thesis-level C6** (`catalyst_id = NULL`, `supports` Apple Bull). Eligible C4 for `cat_battery` (Trace 3). Can't attach to `cat_battery` as evidence while its event is Waiting. |
| **Forwarded chat message** (10% iPhone 18 build cut, `30 Jan 2027`) | `vw_build_rumor`: `view:rumor` (`as_of: 30 Jan 2027`, `sentiment: negative`) | `RELATES_TO -> Apple`; `AUTHORED_BY -> per_unrated_contact` (`accuracy: null`); `RELATES_TO -> Edge AI` | **Thesis-level C6** (`catalyst_id = NULL`, `contradicts` Apple Bull). Weighted by author `accuracy` and incoming `CONTRADICTS` edges. |
| **Morgan Stanley supply-chain note** (`31 Jan 2027`) | `vw_ms_note`: `view:analyst_report` (`as_of: 31 Jan 2027`, `sentiment: positive`) | `RELATES_TO -> Apple`; `AUTHORED_BY -> Erik Woodring` (`entity:person`, `accuracy: high`); `CONTRADICTS -> vw_build_rumor` | Ontology challenge to `vw_build_rumor` (`view:analyst_report --CONTRADICTS--> view:rumor`). Visible on Rumor card and Apple Signals. |
| **Groq background** (`9` and `10 Jan 2027`) | Stored by the pipeline: `event:news` (latency benchmark and a news item) and `view:analyst_report` (broker initiation) | `RELATES_TO -> Groq`. Full edges in [groq-run.json](groq-run.json) | None. Evidence for Market consensus on Groq |
| **Packaging supplier call on Groq** (about 52% gross margin, `22 Jan 2027`) | Stored by the pipeline: `ev_groq_channel`: `event:meeting` (`occurred`, `22 Jan 2027`, `sentiment: negative`), private channel information | `RELATES_TO -> Groq`. Full edges in [groq-run.json](groq-run.json), stored before this change | **Thesis-level C6** (`catalyst_id = NULL`, `contradicts` Groq Bull). Eligible C4 for `"Groq guides gross margin below 60%"`; the PM matches the earnings instead (Trace 4). Can't attach to that catalyst as evidence while it is `Waiting`. |
| **Groq Q4 FY26 earnings call** (54% gross margin guidance, 65% target withdrawn, `1 Feb 2027`) | Stored by the pipeline: `event:earnings` (`occurred`), called `ev_groq_q4_earnings` in this file, and two views stored as `pm_view` | `RELATES_TO -> Groq`. Full edges in [groq-run.json](groq-run.json) | Added through Add source. The event is **C4 `event_id`** on `cat_groq_gm`, **and catalyst-level C6** (`1 Feb >= 1 Feb`, `supports` the outcome). The match and the link are set by hand |
| **TSMC supplier call** (`20 Nov 2026`) | `ev_tsmc_ramp`: `event:meeting` (`occurred`, `20 Nov 2026`), private channel information | `RELATES_TO -> TSMC`; `RELATES_TO -> Edge AI` | None. Evidence for Market consensus on TSMC |
| **Cerebras customer pilot** (`18 Nov 2026`) | `ev_cerebras_pilot`: `event:news` (`occurred`, `18 Nov 2026`) | `RELATES_TO -> Cerebras`; `RELATES_TO -> SRAM Latency`; `Cerebras --EXPOSED_TO (positive)--> SRAM Latency` | Uncovered company under `SRAM Latency` (O4 discovery → `Add thesis` / `Leave uncovered`). |

---

### Worked traces

#### Trace 1. One event, two theses

1. `ev_ios203_default` is `news`, `occurred`, `RELATES_TO` Apple, and dated 25 Jan 2027. That's between 1 Nov 2026 and 28 Feb 2027, so it's eligible for `cat_bull_ios` and `cat_bear_ios`.
2. Two questions, one for each catalyst. Each asks whether this is the event we watch for, and offers Yes, this is it and Leave waiting.
3. Yes on `cat_bull_ios` stores `occurred` and `event_id`. `cat_bear_ios` stays Waiting until it's answered.

#### Trace 2. An outcome, and the thesis beside it

1. `cat_holiday` has occurred. `ev_retail_check` and `ev_q1_earnings` are linked as new evidence. Both are events, so each raises the prediction question under its own heading.
2. The PM chooses Yes, it came true. `followed` is stored, and both links become `confirmed`. Both agree with the grade, so neither asks again.
3. Nothing asks about Apple Bull. Its page shows the grade, and its own evidence: `ev_battery_test` (supports), `ev_cirp_survey` and `vw_build_rumor` (contradicts).
4. If the PM accepts or rejects it, with a reason, those three links become `confirmed`.

#### Trace 3. Past due, and a lab test that can resolve it

1. `ev_battery_test` is sourced data, so it's an `event:news`, dated 29 Jan 2027, inside `cat_battery`'s window. It can be matched to `cat_battery`, and it's also linked to Apple Bull as new evidence.
2. `by_date` was 31 Jan, so Past due is raised. Eight events are eligible, and three are already matched. The PM chooses whether the lab test is the event to watch for. Matching it stores `occurred` and `event_id`, ends Past due and raises the prediction question. Choosing Did not occur instead means the outcome is never graded. Either way the thesis stays Undecided.

#### Trace 4. Rejected, then quiet

1. The PM adds the Groq sample. `ev_groq_q4_earnings` is eligible for `cat_groq_gm`. The PM matches it. The same record is then linked as evidence, so the prediction question is raised, and the PM chooses Yes, it came true.
2. `cat_groq_gm` detracts, so a prediction that came true counts against the Groq thesis. Nothing asks about the thesis.
3. The PM opens the Groq page and chooses Reject with a reason. Groq asks nothing more, whatever arrives, until someone reopens it.

#### Trace 5. Q1 great, Q3 not selling

1. Q1 is graded Came true on a supporting catalyst. The thesis stays Undecided.
2. Q3 earnings are weak, and someone links them to the thesis as Contradicts. They're listed under New evidence and ask nothing. The Q1 grade stands.
3. Had the PM accepted after Q1, the thesis would show "New evidence against". The PM decides whether to reopen it.

---

## Part 5. Built today and still needed

| Part | Today | Needed |
| --- | --- | --- |
| Publish date of a note | Built in `ingestion_log` | One date for each note, never on a node. Earlier notes stay empty |
| Observations | Built in `observations`, with the metric list and reporting currencies in `ontology_registry.json` | Notes ingested before the lists were applied have none |
| Theses and catalysts (C1, C2, C3, C7) | Built in `claim_theses` and `claim_catalysts`, with the statuses `open`, `accept` and `reject` | Locking. See Parked |
| Measurable test | Built in `claim_catalysts`, set when the catalyst is added | Locking it with its prediction |
| Grading (C4, C5) | Built: worker jobs match an event, mark Did not occur and grade, and `settle_by` is required | Nothing |
| Evidence (C6) | Built in `claim_evidence(thesis_id NOT NULL, catalyst_id, node_id NOT NULL, polarity, basis)` | Nothing |
| Replaced events | Built as the event `SUPERSEDES` mark (O2) | Nothing |
| Relationship periods | `period` on `BUY`, `COMPETE`, `OWNS` and `WORKS_AT` | Notes ingested before it have none |
| Suggestions for C4 and C6 | C6: built, an LLM job suggests links for a newly logged note. C4: not built | Event-match suggestions. Until then people match events by hand |
| Reprocessing a note with a matched event | Fails on the foreign key, or aborts the run | The protections in the epic's Phase 2 section |

No other field or table is added except a note's publish date, Observations, the metric list, a company's reporting currency, a catalyst's measurable test and a relationship's period. No node type is added. The only addition to the ontology's relations is the event `SUPERSEDES` mark.

### Decisions (29 Nov 2026)

1. **Undecided, Accept, Reject.** Accept and Reject are settled. Only an Undecided thesis's catalysts ask, and only about new events.
2. **Evidence is an external record,** never our own analyst's note. The PM's judgment goes in the thesis reason.
3. **Grading by hand is allowed and labeled.** One default user until login exists.
4. **Every prediction has a Settle by date.** Passing it only asks.
5. **An event from before the catalyst was added** can't resolve it. No exceptions.
6. **An undated record** can't resolve a catalyst or be evidence.
7. **No other new fields in this version, except a note's publish date, Observations, the metric list, reporting currency, the measurable test and a relationship's period.** No suggestions table, processed date or history table.
8. **Notes are append-only.** An append is a new note, and a note with a matched event is never extracted again.
9. **Market consensus excludes `pm_view`,** and is separate from the House view in `claim_theses`.
10. **Event types are `news`, `earnings` and `meeting`,** and each that occurred can resolve a catalyst. Something that shouldn't resolve one is a view. (Changed 3 Dec 2026: `fact` and `catalyst` were removed.)
11. **Only an event raises a question** about a prediction. Views are shown and never ask. The two date questions, Past due and Settle by, are reminders and not suggestions.

12. **Clashing theses are allowed.** Two opposing theses can both be Accept, and the PM reconciles them. The app doesn't warn.
13. **The app never asks about a thesis.** Only PMs settle or reopen one. Evidence behind a grade isn't copied to the thesis.
14. **Two templates,** Event and Prediction, show every question, grouped by event.
15. **Home has Needs review, New evidence and Coming up.** Recently changed is in the left nav.

### Validation

Run `uv run python docs/prototypes/validate_claim_connections.py`. It loads fixtures into a throwaway database through the real schema and registry, adds `claim_evidence` and `settle_by`, and uses today's status values. The prototype check needs Node. The prototype's suggested matches and links are written in advance, and stand in for the similarity check. Results on 29 Nov 2026:

| Check | Result |
| --- | --- |
| Values equal the schema's, and every offered answer is legal | Pass, over 3,360 combinations |
| Every possible state of a catalyst asks one question or none, and every question has a state | Pass, 216 states |
| Nothing asks about a thesis, a settled one asks nothing about its catalysts, every question can be left, and an answer holds until new evidence | Pass |
| Q1 great, Q3 not selling, Q4 recovers, Q1 restated, graded by hand | Pass |
| Part 4's records open Needs review with the items listed, and New evidence with its four records | Pass |
| Only eligible events and records can be chosen | Pass |
| Screen text changes only when a record changes | Pass, on shortened templates |
| Answers point at nodes | `occurred` always. `followed`, `did_not_follow`, Accept and Reject when there is evidence. `did_not_occur`, a grade by hand, and settling with no evidence don't |
| The schema refuses a wrong match or a missing record | No. The job that writes the answer has to |
| `ontolog-signal.html` opens with these questions, offers these answers, asks each catalyst separately, asks nothing about a thesis or on a settled one, and builds its questions from its records | Pass |

Not covered: real ingestion of a source, suggestions, every screen outside the questions, and Part 4's source table beyond the records above.

### Parked

1. **Locking.** Saved catalysts and grades can still be edited or removed, as built. Performance scores need a lock or a history.
2. **Login,** and who predicted, graded and settled.
3. **Weak events.** Any occurred event can raise a question about a prediction. How strong an event is isn't stored.
4. **Company page.** Back to waiting for an answered event or prediction. Predictions, grades and grouped evidence where the PM settles a thesis. Saying how many questions Reject closes.
5. **Who links evidence to a thesis.** No ontology edge reaches a thesis, so until suggestions exist a record like Q3 reaches nothing unless someone links it.
6. **Dates and types in ingestion.** Month-only dates aren't stored, an untyped event is stored as `news`, and some outside views are stored as `pm_view`.
