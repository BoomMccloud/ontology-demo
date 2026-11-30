---
proposal_id: "measurable-predictions"
state: ACCEPTED
witness: independent
candidate: "git tree 625d93d9 @ worktree/measurable-predictions, uncommitted on 4004b5a"
---

# Proposal: Measurable Predictions

Status: approved, 2026-11-30. The requester said on 2026-11-30: "there is no customer, we're the customer, proceed". That is recorded as approval of this proposal, its contract amendment and the recommendation in each choice that was still open. The amendment is applied to the contract just before this is built. This is the second half of step (c) of [Numbers, Dates and Memory for the Ontology and Claim Graph](ontology-and-claim-changes.md), which explains it as the measurable test in change 7. It follows [observations-and-metrics](observations-and-metrics.md). It doesn't wait for claim history, which would lock predictions and is on hold: asked "Build typed targets without waiting for claim history's lock?", the requester answered "Yes, don't wait" on 2026-11-30. On 2026-11-30 the requester also approved Build's two deviations ("Yes, approve both"): the edit to `tests/test_worker.py::test_claim_rows_take_their_dates_from_the_worker_clock`, which reads its two dates by name, and the change to `add_catalyst` in `src/stock_ontology/db/claims.py`.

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

Candidate: `d049f8b @ .claude/worktrees/measurable-predictions, branch proposal/measurable-predictions`. RED was observed at head `a13f9ba`, which differs from `d049f8b` only in the ledger. The one change in the tree is the new, uncommitted witness file. Without it, the suite gives 1592 passed.

**Protected witness**

All are in `tests/test_measurable_predictions.py`. They use temporary databases, a fake LLM, the real worker and the real pages.

- Primary claim — `test_the_actuals_show_beside_the_prediction_they_measure_and_the_pm_grades_it` (money, per-share, percent)
  - Defect and boundary: a test or an actual is lost, mismatched or allowed to change the grade; crosses `POST /api/claims`, spool, job, `claim_catalysts`, `observations` and `GET /thesis/{id}`.
  - Assertion: after a second writable open, the row shows the test and exactly three actuals (a range, a single number and an equal number from a third note), each with its value, words and note link. Guidance, street estimates, another metric, company, period start, period end or currency don't show. With no number, the test stays alone. The PM grades one prediction Came true and one Did not come true on the same test. An untested prediction saves, and its row is otherwise the same. Proves the primary claim; limit: markup and text, not a browser's layout.
- Primary claim, the form — `test_the_add_form_offers_a_test_made_of_fixed_choices`
  - Defect and boundary: the PM can't enter a test, or can enter a likelihood; crosses the registry, the page and the job's fields.
  - Assertion: the form has today's seven fields plus the six test fields and no others. Selects start blank, nothing is preselected, periods are date inputs, and only metrics for the company are offered. Proves a typed, optional test; limit: not the unit shown beside a metric, the whole-months label or `claims.js`.
- Refusals — `test_a_test_that_is_not_whole_and_typed_is_refused` (53 cases)
  - Defect and boundary: a partial or untyped test is stored; crosses submission and job.
  - Assertion: each is refused as `invalid` and every claim row is unchanged. Proves Frame's refusal list; limit: doesn't tell which layer refused.
- Control for the refusals — `test_a_typed_test_is_accepted_at_its_edges`
  - Defect and boundary: a valid test is refused; crosses submission, spool, job and page.
  - Assertion: all four operators, negative and zero thresholds, a threshold sent as a number, TWD, a leap-year February and a whole year save and show. Proves the refusals aren't a blanket no; limit: these values only.
- Metric source — `test_a_test_may_name_the_applied_registrys_metrics_for_its_company` and `test_a_database_that_never_adopted_a_registry_takes_what_its_page_offers`
  - Defect and boundary: the form and the job read different registries; crosses the published file, the applied registry, the page and the job.
  - Assertion: both use the applied registry, or the published file when none was adopted. A metric limited to other companies is refused. Revenue works for a company outside the registry. A registry without metrics offers no test, refuses one, and still adds a prediction. Proves one answer for both; limit: temporary registries only.
- Guardrail, only inform — `test_a_test_and_its_numbers_change_no_question_choice_suggestion_or_model_call`
  - Defect and boundary: a test or number reaches a question, choice, suggestion or model input; crosses claims, pages, suggestion jobs and the LLM interface.
  - Assertion: two workspaces that differ only by tests have the same thesis page outside the test elements, and the same theme page, company page, model call inputs, jobs, verdicts and evidence. Past due, Past settle by and Change the grade? are all present. Proves the guardrail for those surfaces; limit: English pages, and no agent chat.
- Guardrail, no verdict — `test_the_page_says_nothing_about_whether_a_test_is_met`
  - Defect and boundary: a met mark, a style or a calculated difference; crosses stored numbers and the page.
  - Assertion: for four operators and thresholds below and above the actuals, rows are identical except operator and threshold. Proves nothing depends on the comparison; limit: ungraded predictions on one metric.
- Guardrail, existing rows — `test_older_claims_gain_the_columns_and_keep_every_value`
  - Defect and boundary: an upgrade refuses, drops or changes old claims, or breaks a read-only page; crosses the old schema, the read-only and writable opens, and the pages.
  - Assertion: an old database with a settled thesis, a grade and evidence serves all three pages unchanged, then gains the six columns with every old value kept, twice. A new test then works. Without `observations` the pages still serve. Proves the guardrail; limit: the 13-column shape, not a real database.
- Guardrail, a saved test doesn't change — `test_a_saved_test_outlives_every_later_write`
  - Defect and boundary: a later write changes a test or parts it from its actuals; crosses claim jobs, ingestion, registry adoption and company merge.
  - Assertion: the test stays the same and on the page through match, grade, evidence, regrade, reword, settle, reopen, a later note, a registry change that drops its metric, and a merge. It goes only with its catalyst or thesis. Proves the guardrail; limit: `tests/test_worker.py` already owns the refused `claim.catalyst.edit`.
- Names the witness fixes: params, form fields and `claim_catalysts` columns `metric`, `period_start`, `period_end`, `operator`, `threshold`, `currency`. Stored operators `above`, `at_least`, `below`, `at_most`. One `data-prediction-test` element in the catalyst's `data-catalyst-id` row holds the test first, then its actuals. One `data-observation-id` element per actual holds the stored ID, value, words and `/catalog?file=` link. Metric option values are the metric names.
- Protected paths: `tests/test_measurable_predictions.py`. Frame's excluded `tests/test_observations.py`, `tests/test_observation_rules.py` and `tests/test_publish_date.py` also stay unchanged.
- Protected revision: git blob `ced52be985ec28228f04a21cb33d9f2b9c371fe1`, written to the repository's object store. Compare with `git hash-object tests/test_measurable_predictions.py`. A copy is at `work/measurable-predictions/proof/test_measurable_predictions.py`.

**Red evidence**
- `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_measurable_predictions.py` → 64 failed, all on assertions, with no import, setup or key error. The 53 refusal cases fail because the job succeeds and ignores the test. The others fail because no test is stored (`{}` or `None`), the form has no test fields, or the columns are missing; log: `work/measurable-predictions/proof/red.log`.
- `.venv/bin/python -m pytest -q -p no:cacheprovider --ignore tests/test_measurable_predictions.py` → 1592 passed. `.venv/bin/ruff check --no-cache .` → clean. Neither has a log.
- The witness can pass: a rough throwaway implementation, made in a copy outside the worktree and not kept for Build, gives 64 passed; log: `work/measurable-predictions/proof/reference-green.log`.
- It catches defects: 26 one-line defects in that copy each turned the witness red. One, ignoring the period end, survived the first run. A later-ending number was added to the witness, and the rerun caught it; log: `work/measurable-predictions/proof/mutations.log`. The last edit after that run only made three lookups fail as assertions instead of key errors.
- Every claim above was observed RED. Parts that already hold, such as old pages serving read-only, are green today and sit in tests that fail on the missing behavior.

**Supporting test plan**
- `check_claim` takes the optional test, treats blanks as absent and accepts its own output. The job refuses a bad test spooled past submission → Build: `tests/test_worker.py`, beside line 1227; catches a check that runs only at submission, or that fails on its own number.
- The stored rule refuses a row with some parts, a currency alone or an unknown operator, on both a new and an upgraded database → Build: `tests/test_db.py`, beside line 1780; catches a missing or half-applied `CHECK`.
- The shared currency list and whole-month check, with a company's reporting currency allowed even when it's off the list → Build: the unit tests for `observations.py`, without changing the three protected files; catches a second list that drifts.
- The six locales hold the new labels, each metric shows its unit, and the dates are labelled whole months → Build: the existing locale tests and `tests/test_web_research.py`; catches a missing or wrong label.
- The existing form test still sends what its job takes → Build: `tests/test_web_research.py`; catches a test field that blocks an add with no metric.
- `tests/test_claim_contract.py` names the six columns and the optional test → Build, under Invariants changed; catches an unlisted column.
- `docs/prototypes/validate_claim_connections.py` names its insert's columns → Build: run it and expect 0 failed; catches the positional insert breaking.

## Build

Candidate: git tree `625d93d912b33cb8ae73b514230e9b476a6e9e37`, made with a throwaway index from HEAD `4004b5a` @ `.claude/worktrees/measurable-predictions`, branch `proposal/measurable-predictions`. It's the uncommitted working tree, with `docs/proposals` left at HEAD. 24 files differ from HEAD.

Witness: `tests/test_measurable_predictions.py` is at blob `ced52be985ec28228f04a21cb33d9f2b9c371fe1`, as protected. `tests/test_observations.py`, `tests/test_observation_rules.py` and `tests/test_publish_date.py` have the same blobs as HEAD.

### Files changed

- `docs/prototypes/demo-data-model.md`: the approved contract amendment, applied first. Nothing else in it changed.
- `src/stock_ontology/observations.py`: one public currency list (`CURRENCIES`, which the number reader now uses too), `is_whole_months`, and `measurable`. `measurable` gives the metrics and currencies a company's test may use, for both the form and the job.
- `src/stock_ontology/services/processing.py`: `check_claim` takes the optional test. All or none, blanks count as absent, one plain finite threshold, whole months. It accepts its own output.
- `src/stock_ontology/worker.py`: the add job checks the metric, company and currency against `get_applied`, then stores the test.
- `src/stock_ontology/db/claims.py`: `add_catalyst` writes the six columns. They're optional arguments, so existing callers still work.
- `src/stock_ontology/db/schema.py`: six nullable columns in `_ADDED_COLUMNS`, with the all-or-none, currency and operator `CHECK`s. `_NEW_CLAIM_COLUMNS` is unchanged. Two comments updated.
- `src/stock_ontology/web/research/views.py`, `routes.py`, `web/templates/thesis.html`: the test and its actuals in the outcome cell, directly above the grading forms, and the test fields at the end of the add form. Observations are read once for the page, and the value formatter is shared with the company page. No existing control moved. No CSS or script changed.
- `src/stock_ontology/locales/{en,es,fr,ja,ko,zh}.json`: 15 labels each.
- `docs/prototypes/validate_claim_connections.py`: names its insert's columns.
- `README.md`: the `claim_*` reshape rule, under Invariants changed. `docs/architecture/{README,storage,web}.md`: the test, the add write and the thesis page.
- `tests/test_claim_contract.py`: the six columns and the optional test, under Invariants changed.
- `tests/test_worker.py`, `tests/test_db.py`, `tests/test_web_research.py`: unit tests for the supporting obligations. `test_worker.py` also has one existing test edited (see Deviations).

### Unit evidence

Logs are in `work/measurable-predictions/build/`.

- Builder-owned decisive witness: none, the route is `independent`.
- `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_worker.py tests/test_db.py tests/test_web_research.py tests/test_claim_contract.py`: RED, 33 failed and 262 passed. Every failure was missing test behavior, columns or functions; log: `unit-red.log`. After RED, two fields the `Observation` model requires were added to one new page test's fixture. Its assertions didn't change.
- The same command plus `tests/test_i18n.py`: GREEN, 308 passed; log: `unit-green.log`.

### Green evidence

- Decisive witness: `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_measurable_predictions.py`: 64 failed before the code (`witness-red.log`), 64 passed after (`witness-green.log`).
- Gate: `.venv/bin/python -m pytest -q -p no:cacheprovider`: 1688 passed; log: `full.log`.
- Gate: `.venv/bin/ruff check --no-cache .`: clean; log: `ruff.log`.
- Gate: `PYTHONPATH=src .venv/bin/python docs/prototypes/validate_claim_connections.py`: 0 failed; log: `validate.log`.
- Rendered page: `work/measurable-predictions/build/thesis.html`, from a temporary database through the worker with the witness's fake notes. It has a money test with two actuals, a percent test with none, and a prediction with no test. The stylesheet is inlined so the file opens alone. It was checked in headless Chrome, in English at desktop width only.

### Intervention record

- None. The ledger names no intervention ledger and no outcome to measure.

### Deviations

- `tests/test_worker.py::test_claim_rows_take_their_dates_from_the_worker_clock` was edited, and Frame's Invariants changed doesn't list it. It read `created_at` and `updated_at` as the last two columns of a row. `_ADDED_COLUMNS` always appends, so it failed once the columns existed. It now selects the two columns by name and asserts the same values. The rule it checks is unchanged. Please approve this edit.
- `src/stock_ontology/db/claims.py` isn't a path in Frame's supporting obligations. Frame does cite its insert (`:204-215`) as part of the add job it reuses, and the test can't be stored without it. Only `add_catalyst` changed. Please confirm it's in scope.

Doubts, none blocking:

- If the published registry file can't be read and no registry was ever adopted, the page offers no test, and the job refuses one with an error. A prediction without a test still adds.
- The threshold is a number box, as a typed input. A browser lets someone type `1e11` there. The job refuses it and says why.
- The currency select shows for every metric, labelled "leave blank for a percent". Picking one for a percent is refused by the job, not in the browser.
- The five non-English translations haven't been read by a native speaker.
- Helper scripts went to the shared session scratchpad under plain names (`amend.py`, `tests.py`, `impl.py`, `fix.py`, `render.py`). Other sessions' files are there too, and I didn't check for name clashes before writing. Nothing in the repository depends on them.

## Audit

Candidate: git tree `625d93d912b33cb8ae73b514230e9b476a6e9e37`, the uncommitted working tree at `.claude/worktrees/measurable-predictions`, branch `proposal/measurable-predictions`, HEAD `0235d0f`, with `docs/proposals` as at `4004b5a`. Recomputed with a throwaway index before and after the audit, same both times.

Independence: fresh-context. This context had seen the ledger, the candidate and the repository only. It authored none of the proposal, proof or code, and it didn't rely on Build's logs.

Primary-claim verdict: PROVED
- Evidence, witness: `tests/test_measurable_predictions.py` is at protected blob `ced52be985ec28228f04a21cb33d9f2b9c371fe1`, the same as at `4004b5a`. Proof wrote it before Build, under its permanent owner. It gave 64 failed on an export of `4004b5a`, every one an assertion (`work/measurable-predictions/audit/red.log`), and 64 passed on the candidate (`audit/witness.log`).
- Evidence, strength: I made 19 one-line defects in a copy. Each turned the witness red (`audit/mutations.log`). They cover kind, metric, period end and currency matching, the job check, the registry source, rounding, the note's words, when the test shows, and an offered metric for another company.
- Evidence, browser: I drove the real page, `claims.js`, API and worker on a temporary database with a fake LLM (`audit/serve.py`). A test with two actuals, one a range, showed above the grading forms with words and note links. A test with no actuals stood alone. A test added through the form appeared after reload, and a prediction with every test field blank was added. Six bad tests were each refused with a clear message and stored nothing.
- Limit: synthetic notes, English, one desktop-size window. Grading was driven by the witness, not clicked in the browser.

Guardrail verdicts:
- A test and a number only inform: PROVED. Evidence: `test_a_test_and_its_numbers_change_no_question_choice_suggestion_or_model_call` and `test_the_page_says_nothing_about_whether_a_test_is_met`, both RED before and green now. Sending the threshold to the model turned the first red, and a style tied to the operator turned the second red. Reading the code, `PredictionTest` compares nothing, and `worker._offer` still names only a catalyst's ID, event, outcome and eligible records. Limit: English pages. The agent chat was only searched: `agent.py` doesn't read the claim tables.
- Existing claim rows survive: PROVED. Evidence: `test_older_claims_gain_the_columns_and_keep_every_value`. Putting a new column in `_NEW_CLAIM_COLUMNS`, or reading `metric` from a row without it, turned it red. `tests/test_db.py::test_a_catalysts_test_is_stored_whole_or_not_at_all` holds the CHECKs on new and upgraded databases. A registry without metrics is covered by `test_a_test_may_name_the_applied_registrys_metrics_for_its_company`. Limit: temporary databases only. No real, `.demo` or server database was opened.
- A saved test doesn't change: PROVED. Evidence: `test_a_saved_test_outlives_every_later_write`. No UPDATE in `db/claims.py` names a test column. The form has seven old fields and six test fields, and none is a likelihood. Limit: named claim jobs, later ingestion, registry adoption and one merge.

Scope and duty verdict: scope HELD; duties HELD
- Evidence, scope: 24 files differ from `4004b5a` outside `docs/proposals`. Each is in Frame's obligations, its Invariants changed, or the two deviations. The human approved both deviations on 2026-11-30, as the ledger's status and commit `0235d0f` record. `tests/test_worker.py::test_claim_rows_take_their_dates_from_the_worker_clock` still asserts the same four dates, by column name. Only `add_catalyst` changed in `db/claims.py`. Other test edits are additions, the listed contract edit, and one helper's type hint.
- Evidence, protected paths: `tests/test_observations.py`, `tests/test_observation_rules.py` and `tests/test_publish_date.py` are byte-identical to `4004b5a`. No CSS, script, prompt, registry, ingestion or agent file changed. No control moved.
- Evidence, smallest: it reuses `check_claim`, the add job, `_ADDED_COLUMNS`, `get_applied`, `resolve_company`, `list_observations`, `ObservationRow` and the value formatter, as Frame named. No new table, scale picker or verdict mark.
- Evidence, Invariants changed: every listed entry was made. The contract amendment matches the approved wording, with the Part 5 and Decision 7 lines.
- Evidence, constraint capture: the new durable rule, adding an optional claim column through `_ADDED_COLUMNS`, is in the `README.md` reshape entry with its Why and a Guarded by test that exists.
- Limit: file order can't be checked in an uncommitted tree, so "amendment applied first" rests on Build's word. Translations were checked for presence, not wording.

Test homes: `tests/test_measurable_predictions.py` (Proof's, unchanged) owns the journey across form, job, rows and page. `tests/test_worker.py` owns submission shape, the spooled-job recheck, and the shared currency and month checks. `tests/test_db.py` owns the stored CHECKs. `tests/test_web_research.py` owns the six languages and the reader view. `tests/test_claim_contract.py` owns the column list.

Full gates: PASS
- `.venv/bin/python -m pytest -q -p no:cacheprovider`: 1688 passed; `work/measurable-predictions/audit/full.log`.
- `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_measurable_predictions.py`: 64 passed; `audit/witness.log`.
- `.venv/bin/ruff check --no-cache .`: clean; `audit/ruff.log`.
- `PYTHONPATH=src .venv/bin/python docs/prototypes/validate_claim_connections.py`: 0 failed; `audit/validate.log`.
- `git diff --check`: clean.
- Limit: offline with fake LLMs, on this machine.

Residual risks:
- The label doesn't say how to enter a percent. A PM who types 0.46 for 46% saves a test that shows 0.46%. It's visible on the row, and the Waiting catalyst can be removed and added again.
- A PM has to know a company's fiscal quarter as whole months. A valid period no note uses saves and never gets an actual.
- A number box accepts `1e11`. The job refuses it, with a message.
- A test on a company outside the registry never gets an actual, as Frame accepts.
- Threshold input is stored as a float, so more than about 15 digits is rounded.
- If a later registry gives a metric a different unit, saved tests keep their old currency and print as before.
- With an unreadable published registry and none adopted, a test is refused and a plain prediction still adds. This is Build's report, and I didn't run it.
- Five translations need a native reader.
- Narrow screens weren't checked.

Recommendation: ACCEPT
Packet: none needed to re-audit. The next step is the human's: commit the candidate on this branch. Merge, push, deploy, `registry-publish`, `registry-apply`, and opening the real, `.demo` or server database each stay separate human actions. A new audit is needed only if the tree stops being `625d93d9`.

## Revisions

None.
