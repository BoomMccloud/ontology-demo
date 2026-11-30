---
proposal_id: "measurable-predictions"
state: FRAMED
witness: independent
candidate: "d049f8b @ worktree/measurable-predictions (tree 97ac9074 plus docs/proposals)"
---

# Proposal: Measurable Predictions

Status: approved, 2026-11-30. The requester said on 2026-11-30: "there is no customer, we're the customer, proceed". That is recorded as approval of this proposal, its contract amendment and the recommendation in each choice that was still open. The amendment is applied to the contract just before this is built. This is the second half of step (c) of [Numbers, Dates and Memory for the Ontology and Claim Graph](ontology-and-claim-changes.md), which explains it as the measurable test in change 7. It follows [observations-and-metrics](observations-and-metrics.md). It doesn't wait for claim history, which would lock predictions and is on hold: asked "Build typed targets without waiting for claim history's lock?", the requester answered "Yes, don't wait" on 2026-11-30.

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

Candidate: `3634e374b4dfca749438edd609e63a5f292949b2 @ .claude/worktrees/measurable-predictions (branch proposal/measurable-predictions, cut from main 6667d23)`. Dependency: observations-and-metrics, ACCEPTED and uncommitted, git tree `97ac9074db19779a0866a1cc216f2267d9d27856`. Citations are to that tree. The read-only copy was checked against it with `git diff` on a temporary index: no difference and no extra file. The candidate doesn't hold the dependency's code, so Prove and Build start from that tree plus the candidate's `docs/proposals`, and the orchestrator then refreshes the candidate.

### Verified reality
- `python -m pytest -q -p no:cacheprovider` on a writable scratch copy of the tree: 1592 passed. `ruff check . --no-cache` clean. `validate_claim_connections.py`: 0 failed. Proves the suites were green before the change; limit: offline, run with the main checkout's virtual environment. Run from a read-only copy, 3 tests in `tests/test_pipeline.py` fail with `PermissionError`.
- `src/stock_ontology/services/processing.py:127, 200-208`: `claim.catalyst.add` takes six fields, and `check_claim` runs at submission and again on the spooled payload. Proves one shape check exists, and that its output must pass it again, so a threshold made a number has to be accepted as a number; limit: it never opens the database.
- `services/processing.py:61`, `tests/test_worker.py:1250-1254`: there is no kind that edits a catalyst, and `claim.catalyst.edit` is refused. Proves "not edited once saved" already holds; limit: a Waiting catalyst can be removed and added again, as the Proposal accepts.
- `worker.py:621-628, 785-788`, `db/claims.py:204-215`: the job rechecks, then writes the row in the job's own transaction. Proves where rules that need stored rows go.
- `worker.py:300-304`, `db/storage.py:139-147, 200-208`, `services/registry.py:93-96`, `web/shell.py:131-134`: a job's connection has the applied registry or the built-in minimal one, while a page falls back to the published file. `RegistryService.get_applied` gives the page's answer. Proves the job must read metrics through `get_applied`.
- `registry.py:154-160, 853`, `pipeline.py:785-797`: a metric has a unit and applies to every company or to those it lists, and a company node resolves to its registry entry by name, ticker and aliases. Proves the offer and check can be computed, and that Revenue applies to a company outside the registry; limit: such a company never has an Observation today.
- `observations.py:148-172`: every Observation period is whole months. `db/schema.py:85-101`: it stores first and last day, low, high, and a currency that is null for a percent. Proves a test can be matched exactly, and that a period such as 27 Sept to 26 Dec can never have an actual.
- `observations.py:25-30, 137-145`: a stored currency is one of 30 codes, or the company's reporting currency. Proves a closed list exists; limit: it's a private constant.
- `db/storage.py:759-772`: `list_observations(company_id)` gives every row with its note's path, and nothing on a read-only database without the table. `web/research/views.py:264-281, 574-589`, `templates/partials/section_numbers.html`: the value, words and source rows exist. Proves the read and display can be reused.
- `web/research/views.py:799-812, 886-945`, `templates/thesis.html:163-209`, `web/research/routes.py:93-106`: the thesis page is where the built app grades, one row per catalyst. `build_thesis_context` gets no `data_dir`, so it can't build source links yet.
- `db/schema.py:190-208, 249-273, 301-319`: an old claim shape is spotted by a column it lacks, and a writable open then refuses when a claim table holds rows. `_ADDED_COLUMNS` adds nullable columns by `ALTER`. Proves the new columns must go in the second list and never the first.
- SQLite 3.50.4, in memory: `ALTER TABLE ADD COLUMN` with a `CHECK` that names earlier columns kept an existing row and refused a row with only a metric. Proves an all-or-none rule can be stored without a rebuild.
- `db/claims.py:72, 106`: catalysts are read with `SELECT *`. Proves the columns reach readers, and that a read-only older database gives rows without them.
- `worker.py:233-258`: the model is offered a catalyst's `id`, `event` and `outcome` only. `db/claims.py:116-143`: match and evidence candidates read `nodes` and `edges`. Proves a test reaches no question or suggestion unless code adds it.
- `db/claims.py:268-289`, `db/storage.py:573-580`: a company merge repoints theses and Observations. Proves a test and its actuals stay together; limit: read.
- `docs/prototypes/validate_claim_connections.py:150`: a positional insert of 13 values into `claim_catalysts`. Proves added columns break the validator until it names its columns.
- `tests/test_web_research.py:659-681, 735-760`: the form test fills any plain input with "text". Its database has no metric list. Proves the test fields must be left out when no metric applies.

### Final primary claim
- A PM who adds a prediction with a measurable test sees on the thesis page, beside that prediction and in its grading row, the test and every stored actual for its metric, company, period and currency, each with the note's words and a link to the note. The PM still chooses Came true or Did not come true, and nothing else changes the grade.

### Routing
- Witness: `independent`
- Why: it adds stored columns to a claim table nothing can rebuild, changes a claim write's shape across the form, spool and job, and joins Observations to the page that grades.
- Human-owned irreversible action: committing, merging or pushing either proposal, deploying, `registry-publish` and `registry-apply` on a real database, and opening the real, `.demo` or server database.

### Decisive witness
- Layer: worker-backed integration with a fake LLM, through `submit_claim` or `POST /api/claims`, the job, the stored rows and `GET /thesis/{id}`.
- Permanent owner: a new `tests/test_measurable_predictions.py`, authored by Proof.
- Witness: for a money, a per-share and a percent metric, a test saved with its catalyst shows on the thesis page after a second open. Two actuals from two notes, one a range, both show, each with its words and note link. Not shown: guidance, a street estimate, another metric, company, period start, period end or currency. With none, the actuals part is left out and the test stays. The PM can give either grade whatever the number says, with the same grading forms, records and buttons as without a test. A prediction with no test saves and shows as today.
- Refused, at submission or by the job, leaving every claim row as it was: any part missing; a metric off the applied list, or one that lists companies and not this one; an operator outside the four; a threshold that isn't one plain finite number, such as `46%`, `$138B`, `nan`, a blank or a boolean; an unreal date, an end before its start, or a period that isn't whole months; a money or per-share test with no currency or one off the list; a percent test with a currency.

### Guardrail claims
- A test and a number only inform. With or without them, the questions, labels, forms, match and evidence choices, New evidence, suggestions and every model call's input are the same. Nothing says whether the test is met, and no difference is calculated.
- Existing claim rows survive. A database with theses, catalysts, grades and evidence gains the columns on a writable open with every old value unchanged and no refusal. The same database opened read-only without the columns, or without `observations`, still serves the thesis, theme and company pages. An applied registry without metrics works as before and offers no test.
- A saved test doesn't change. Matching, grading, rewording, settling, reopening, a later note, a registry change and a merge leave it as stored. It goes only with its catalyst or thesis. No input takes a likelihood.

### Supporting obligations
- `services/processing.py`: optional `metric`, `period_start`, `period_end`, `operator`, `threshold` and `currency` in `claim.catalyst.add`, all or none, with blanks as absent, since `claims.js` sends every field. Stored operators are `above`, `at_least`, `below` and `at_most`. `check_claim` accepts its own output. Unit tests beside `tests/test_worker.py:1227`.
- `worker.py`: in the add job, check the metric, its company and its unit's currency rule against `get_applied` and the thesis's company node.
- `db/schema.py`: nullable columns on `claim_catalysts` through `_ADDED_COLUMNS` only, with a `CHECK` on the operator and one that the five required parts are all null or all set, with no currency alone. `_NEW_CLAIM_COLUMNS` unchanged. Unit tests beside `tests/test_db.py:1780`.
- `observations.py`: one shared currency list and a whole-month check, beside the code that limits what an Observation can hold. The company's reporting currency is always allowed.
- `web/research/views.py`, `routes.py`, `thesis.html`, six locales: pass `data_dir`; read the company's Observations once for the page; frozen rows with the stored id; fixed labels Above, At least, Below and At most. The value formatter is shared, so `USD 138,000,000,000` and `46%` print as on the company page.
- The add form offers only metrics that apply to the company, each with its unit, with a blank first choice in each test select and no currency preselected. The threshold is the full number in the metric's unit, so 138 billion is typed as 138000000000. Two date inputs, labelled as whole months, since a saved test can't be edited and any other period never matches.
- `validate_claim_connections.py:150`: name the columns. `docs/prototypes/questions.md` doesn't change.

### Allowed scope
- Reuse: `check_claim`, the add job, `_ADDED_COLUMNS`, `get_applied`, `resolve_company`, `list_observations`, `ObservationRow`, `_observation_value`, the note link and the thesis page's outcome cell. `numbers` partial markup is reused only if it fits the cell.
- Cheaper alternative: show the company's Numbers on the thesis page with no stored test. Rejected, because the claim needs the prediction's own metric, period, operator and threshold. A `claim_tests` table was also rejected: the contract calls these catalyst fields, and it changes the claim table set that four tests fix.
- Include: the obligations above, their tests, the entries below, and the approved contract amendment, applied first.
- Exclude/protect: editing or locking a test, likelihood, stacking, scenarios, any met or not met mark, converting currency, a scale picker, the theme and company pages' catalyst lists, `ontolog-signal.html` and the mock scripts, questions, suggestions, the agent, search, ingestion, prompts, the metric list, `tests/test_observations.py`, `tests/test_observation_rules.py`, `tests/test_publish_date.py`, `proposal/claim-history`, live LLM calls, and the real and `.demo` databases.

### Invariants changed
- `README.md:206`: today: a `claim_*` table is reshaped only by a step that drops empty old tables and refuses when any holds a row; after: the same for a change old rows can't fit, and an optional column that old rows fit is added through `_ADDED_COLUMNS`, keeping every row. The Proposal's optional test needs this, since the refusal would lock out existing claims.
- `tests/test_claim_contract.py:33, 882-888`: today: `claim_catalysts` has exactly 13 columns; after: also the test's columns.
- `tests/test_claim_contract.py:16-17`: today: `claim.catalyst.add` takes six fields and the thesis; after: also the optional test.
- `docs/prototypes/demo-data-model.md:394, 407`: today: no other field or table except the listed four; after: also the measurable test.
- `docs/prototypes/demo-data-model.md:139-149, 199, 226-230, 248-251`: today: catalysts have no test, and the Prediction template shows linked records only; after: as the amendment says. Line 199's "The built app can still edit one" is already untrue and isn't relied on. The C5 rule at `:160` and the Observation rule at `:216` don't change.
- `docs/architecture/storage.md:23-27`, `src/stock_ontology/db/schema.py:81-84`: today: only the company page reads Observations, and no claim query does; after: the thesis page also reads a test's actuals to show them.
- `docs/architecture/storage.md:36-46, 85-91`, `web.md:33-48, 108-113`, `README.md:68-79` in `docs/architecture`: today: catalysts, the add write and the thesis page without a test; after: with one.
- Searched `README.md`, `docs/architecture`, `docs/worker.md`, `docs/prototypes` and tests. Kept as they are: `README.md:191, 209, 215`, and `tests/test_observations.py::test_numbers_reach_nothing_but_their_section`, whose thesis has no test.

### Decisions required
- None.

## Proof

Not started.

## Build

Not started.

## Audit

Not started.

## Revisions

None.
