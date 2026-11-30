---
proposal_id: "claim-contract"
state: ACCEPTED
witness: independent
candidate: "c55dfe4 @ .claude/worktrees/merge-catalysts"
---

# Proposal: Match the Claim Layer to the Customer's Data Contract

## Proposal

Status: approved by the requester on 2026-11-30, with the five choices below settled as recommended.

### Intent

The model was updated after significant talks with the customer, and the new model is the desired one. Make the claim layer match it: `docs/prototypes/demo-data-model.md` and the rules in `AGENTS.md`. It replaces the predictions and drivers built in `catalyst-resolution`, which was accepted and never merged.

Make sure the underlying system works before the new front end is connected to it.

### Tentative primary claim

A PM can match an eligible event to a catalyst, link dated evidence to a thesis or to a catalyst whose event occurred, and grade the catalyst's prediction, and only the PM can accept, reject or reopen the thesis.

### Why now

The front end is being built to the contract. Merging predictions and drivers would move main away from it. There is no real data to migrate.

### Known constraints

- A catalyst has one watched event, one expected outcome, a date to watch by, and a required settle by date that can't be before it.
- Only a `news`, `earnings` or `meeting` event that occurred, is about the thesis's company, and is dated from the day the catalyst was added to its by date can resolve it.
- Evidence is an event that occurred, or an analyst report, channel check or rumor. It's dated and about the company. On a catalyst, it's dated on or after the catalyst's event. Never `pm_view` or `consensus`.
- Evidence lives in `claim_evidence`, as the contract's Part 5 gives it. No suggestions table and no history table.
- Thesis status is open, accept or reject. Nothing moves it but the PM, with a reason. A settled thesis asks nothing.
- A passed date only asks. It never marks an event or a prediction.
- Nothing is graded before the event occurred. Grading by hand, with no record, is allowed and labeled.
- The job that writes an answer enforces these rules.
- Keep from `catalyst-resolution` what the contract allows: final notes, and the fixes from the live test.
- Local only. No push, deploy, or opening the real or server database.

### Non-goals

- The new front end and its screens.
- Login, performance per PM, and who graded or settled.
- Market consensus leaving out `pm_view`. It's in the contract and can ship separately.
- Small fixes the requester set aside on 2026-11-29.

### Open choices

None. Settled by the requester on 2026-11-30:

1. Every ingested note is final, as `catalyst-resolution` built it. This is stricter than the epic's draft, which protects only a note with a matched event.
2. No history table, as the contract says.
3. The model suggests evidence only, stored in `claim_evidence`. People match events by hand.
4. Event dates are fixed first, as a small separate change.
5. The existing thesis page is updated just enough to use and test this. The rest is for the new front end.

## Frame

Candidate: `49e4cf8 @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)`. Contract: `docs/prototypes/demo-data-model.md` blob `ab0fe7c7094cf2f800309a2f4228916acbff24eb` and `docs/prototypes/questions.md` blob `94da49c9905efa9b1c172b2c0b6287f6ecd6b537`, both readable with `git cat-file -p`, as they stood uncommitted in the main checkout on 2026-11-30. Main is `d746a3c`; its `AGENTS.md` rules apply and are not merged here.

### Verified reality
- `uv run pytest -q` and `uv run ruff check` at 49e4cf8 — 855 passed, clean; limit: offline.
- `db/schema.py` — this branch stores `claim_predictions`, `claim_drivers`, `claim_links` and `claim_history`; main (`git show main:src/stock_ontology/db/schema.py`) stores `claim_theses` (candidate, in, out) and `claim_catalysts` with `event`, `by_date`, `polarity`, `outcome`, `reason`, `occurred`, `event_id`, `followed` and the CHECKs that tie them, which is the contract's catalyst less `settle_by` — proves the reshape goes back to main's shape plus one column and one table; limit: read, not run.
- `worker.py::_grade_outcome` — an outcome that happened moves the thesis, and `_run_window` closes a driver when its date passes; both break the contract's rules that only a PM settles a thesis and a date only asks.
- `worker.py::_queue_suggestions` and `pipeline.note_logged` — queue one suggestion job in the note's own commit, on every ingestion path; `llm/base.py::suggest_catalyst_links` with router fallback and `CatalystLinkAnswer` carry it.
- 49e4cf8 — an event or view keeps a date only when its note states that day. On `clover`, 4 of 4 events and 4 of 4 views in three short notes were dated correctly; a live 10-note run before it dated 0 of 132 events; limit: not measured on another model.
- Live, `clover` once linked two one-paragraph notes `ABOUT` 107 and 108 entities, and did not in 4 of 4 repeats — so a record about the thesis's company can be wrong, and the PM's confirm is the safeguard.

### Final primary claim
- A PM can match an eligible event to a Waiting catalyst on an Open thesis, or mark it Did not occur once its by date has passed; link dated external evidence to a thesis or to a catalyst whose event occurred; grade the prediction with records or by hand; and accept, reject or reopen the thesis with a reason. Nothing else changes any of those, and an ineligible answer is refused and writes nothing. After a note is ingested on any path, suggested evidence appears as New, and settles nothing.

### Routing
- Witness: `independent`
- Why: it reshapes stored claim records and rewrites the jobs that write them.
- Human-owned irreversible action: merging into or pushing `main`, deploying, and opening the real or server database.

### Decisive witness
- Layer: worker-backed integration with a fake LLM, read back through read-only contexts and `GET /thesis/{id}`.
- Permanent owner: `tests/test_claim_contract.py`, authored by Proof.
- Witness: each eligibility rule (type, status, company, date window; evidence type, company, date, on or after the event) accepted at its edge and refused just past it with no row changed; the two verdicts and their order; settled theses refusing every catalyst answer; grading with records, by hand, and the four changes in the questions' table; settle and reopen taking evidence in as confirmed; passed dates changing nothing over worker passes; a suggestion stored as suggested and moving nothing; the contract's traces 2 to 5.

### Guardrail claims
- A note's facts, its matched event and its evidence survive its file changing or disappearing, as built, and later ingestion works.
- A merge repoints matched events and evidence without losing a confirmed link, and deleting a linked node is refused.
- An empty database in the Phase 1, main or prediction shape opens in the new shape, which reopening keeps; with any claim row it refuses and drops nothing.

### Supporting obligations
- `claim_theses.status`: `open`, `accept`, `reject`; accept and reject need a reason. `claim_catalysts`: main's columns and CHECKs plus required `settle_by`, not before `by_date`. `claim_evidence(thesis_id, catalyst_id, node_id, polarity, basis)` with closed sets, one row per thesis, catalyst or none, and node; a catalyst's evidence names that catalyst's thesis. No other claim table, column or history.
- Claim kinds: thesis add, reword, settle, reopen, remove; catalyst add and remove while Waiting, and no edit; event match and did not occur; prediction grade; evidence link, confirm, remove. The job enforces every rule and is the only place that does. Remove refuses a confirmed link. Confirm needs a catalyst link that agrees with the grade.
- Suggestions: the existing job offers a note's dated records about the company's Open theses, and stores evidence as suggested: on a catalyst whose event occurred when the record is dated on or after it, else on the thesis. It offers no event match. `consensus` and `pm_view` are never offered.
- The window job and its kind go. Dates are only shown as past due or past settle by.
- The theme, company and thesis pages show the new shape with its fixed words, in six languages; the thesis page has the actions each state allows.
- New behavior gets its unit test first. Docs: README constraints, `docs/architecture/{README,pipeline,storage,web}.md`.

### Allowed scope
- Reuse: main's `claim_catalysts` shape, `ClaimStore`, the claim job path and forms, the suggestion job and router call, merge repointing, the shape check that refuses rows, final notes.
- Cheaper alternative: rename words and drop automatic moves over predictions and drivers; rejected because the outcome there is gradable with no event, evidence has no polarity, and main already holds the contract's catalyst.
- Include: `db/{schema,claims,storage,jobs}.py`, `services/processing.py`, `worker.py`, `pipeline.py` hook use only, `models.py`, `llm/{base,prompts,router}.py`, `web/research/*`, `web/templates/{thesis,theme}.html`, `web/templates/partials/section_theses.html`, `web/static/claims.js`, `locales/*`, their tests, and the docs above.
- Exclude/protect: `docs/prototypes/*`, `docs/proposals/epics/*` and `AGENTS.md` (edited by other sessions); the registry; consensus synthesis; extraction prompts and dates; notes behavior; `.demo/` and every real database; merging or pushing.

### Invariants changed
- `README.md:203` claim reshape and `tests/test_claims.py:533`-`:565`, `tests/test_catalyst_resolution.py:927`, `:950` — today: the new shape is predictions; after: it is the contract's, and the prediction shape is an old one.
- `README.md:206` duplicate claim rows, guarded by `tests/test_db.py::test_claim_link_role_state_and_history_change_are_closed_sets` — the rule stays; its guard becomes the evidence sets.
- `README.md:212` count evidence by underlying event and `tests/test_claims.py:398` — today: repeats count once; after: removed, since two notes are two records.
- `README.md:159` wording — today: drivers, outcomes and links; after: matched events and evidence.
- `tests/test_catalyst_resolution.py` claim cases `:435`, `:572`, `:663`, `:725`, `:779`, `:811` — today: predictions, drivers, automatic moves and history; after: replaced by `tests/test_claim_contract.py`, keeping the per-path once-only suggestion and the failure isolation. Its note cases `:1075`-`:1281` keep their assertions, with claim rows in the new shape.
- `tests/test_claims.py:150`, `:290`, `:404`; claim cases in `tests/test_db.py`, `tests/test_worker.py`, `tests/test_ontology_mutations.py`, `tests/test_i18n.py`, `tests/test_llm_router.py` — today: predictions and candidate, in, out; after: the contract's shape and words.
- `README.md:183` Why — today: final notes keep claim links' events; after: matched events and evidence keep their records. The rule is unchanged.
- `README.md:185` schema rule and `:187` guards — today: each kind of link has its own type, as `CatalystLinkAnswer` does, so no combination of target and role exists that the worker drops; after: as `EvidenceAnswer` does, so a link can't name an outcome with another thesis or leave its target out. The promise is narrower because the contract's eligibility rules (company, date, type) depend on stored records, which a schema can't state, so the worker still drops a link to a record its target can't take.
- `README.md:211` guards of the once-per-note suggestion rule — today: names `tests/test_catalyst_resolution.py`; after: names `tests/test_claim_contract.py`. The rule is unchanged.
- `docs/architecture/README.md:135`-`:144` repoint claims on a merge — today: Why and guards name predictions, drivers and links; after: matched events and evidence. The rule is unchanged.
- `catalyst-resolution`'s accepted claims on predictions, drivers, automatic status moves and dated history — overridden by the approved Proposal; its note claims stand.

### Decisions required
- None. The requester settled the five open choices on 2026-11-30.

## Proof

Candidate: `3cb850261bd4406c8aa32422099ca9e710db9f73 @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)`, tree `733ca23e4d0b5bfaa2d2964a62080514e35eaa99`. Its non-docs tree equals `49e4cf8`. The only uncommitted file is the witness. Contract read from blobs `ab0fe7c7` and `94da49c9`.

**Protected witness**

All are in `tests/test_claim_contract.py`. Its module docstring fixes the interface: claim kinds and params, tables, suggestion call, context rows, page markers.

- Match an eligible event — `test_only_an_eligible_event_matches_a_waiting_catalyst`
  - Defect and boundary: a fact, a rumored, upcoming, undated or out-of-window event, or another company's event resolves a catalyst; claim job to stored row to page.
  - Assertion: news on the added day, earnings on the by date and a meeting match. One step past each type, status, company, date and Waiting rule is refused and every claim row stays as it was. One event matches two catalysts separately. The match form offers only eligible events. Proves C4 and trace 1's independence. Limit: window days are the worker clock's UTC days.
- Did not occur, and dates only ask — `test_a_passed_date_only_asks_and_did_not_occur_needs_it`
  - Defect and boundary: a passed date marks an event, queues a job, or lets the answer in early; worker scan to rows and page.
  - Assertion: three passes after both dates change no claim row and no job. Did not occur is refused on the by date and allowed after it, then never matched, graded or given evidence. Limit: page dates use the real day.
- Evidence eligibility — `test_only_dated_external_records_about_the_company_are_evidence`
  - Defect and boundary: `pm_view`, `consensus`, undated, unoccurred or foreign records, or records from before the event, become evidence; claim job to `claim_evidence` to page.
  - Assertion: every eligible type links on a thesis and on an occurred catalyst, at the event's own date. Each ineligible one, a Waiting catalyst and another thesis's catalyst are refused. Linking a linked record again is refused. Limit: SQL constraints are Build's.
- Confirm and remove — `test_a_link_is_confirmed_only_when_it_agrees_with_the_grade_and_removed_only_while_new`
  - Defect and boundary: evidence becomes Considered outside an answer, or Considered evidence disappears; claim job to row.
  - Assertion: confirm needs an agreeing catalyst grade; remove is refused once confirmed; no node or edge changes. Limit: Open thesis only.
- Grade — `test_a_prediction_is_graded_after_its_event_with_records_or_by_hand`
  - Defect and boundary: grading before the event, with an ineligible record, by hand over a linked record, or moving the thesis; claim job to rows and page.
  - Assertion: grading with records stores agreeing confirmed links and takes in the catalyst's other New evidence. One bad record stops the whole answer. By hand is allowed and labeled. The thesis stays Open and gets no copy. Limit: English labels.
- Grade again — `test_a_grade_is_asked_again_only_for_a_new_event_against_it` (6 cases)
  - Defect and boundary: a view, an agreeing event, a thesis-level record or a considered one reopens a grade; claim job to rows and page.
  - Assertion: for both grades, keep, change and back to waiting work only with a New opposing event on that catalyst, take in its New evidence, and change no polarity or status. Limit: one opposing event.
- Settle and reopen — `test_only_the_pm_settles_and_reopens_and_a_settled_thesis_refuses_every_catalyst_answer` (accept, reject)
  - Defect and boundary: settling without a reason or over a settlement, or answering a settled thesis's catalyst; claim job to rows and page.
  - Assertion: settling takes in the thesis's own evidence only. Match, Did not occur, grade and regrade are refused while settled. New evidence shows for and against and moves nothing. Reopening needs a reason and leaves New as New. Limit: evidence writes on a settled thesis's catalyst are not asserted.
- Stored shape — `test_theses_and_catalysts_are_stored_as_the_contract_says`
  - Defect and boundary: an extra kind, table, column or history, a catalyst edit, or a missing or early `settle_by`; submission and job to schema and page.
  - Assertion: exact claim kinds, tables and columns; adding never settles; catalysts are removed only while Waiting; removing a thesis removes only its rows. Limit: does not read indexes or CHECKs.
- Suggestions — `test_a_notes_dated_external_records_are_suggested_and_settle_nothing`
  - Defect and boundary: an internal or undated record is offered, evidence lands on an ineligible catalyst or a settled thesis, or a suggestion answers something; note job to LLM call to rows.
  - Assertion: exact records and Open theses offered; eligible links stored as New; stray answers dropped; no match, grade or status moves. Limit: not model quality.
- Every path, once — `test_a_note_first_ingested_on_any_path_gets_its_suggestions_once` (8 cases) and `test_ingestion_is_unchanged_when_suggesting_fails_or_has_nothing_to_ask` (3 cases)
  - Defect and boundary: a path or a worker death loses or repeats suggestions, or their failure breaks ingestion; ingestion to job queue to LLM call.
  - Assertion: each record is offered once and stored as New. A failed call leaves the process job and consensus as usual. With nothing to ask, no job and no call. Limit: one death per run.
- Traces 2 to 5 — `test_the_contracts_worked_traces`
  - Defect and boundary: steps that pass alone disagree in sequence; notes and claim jobs to context and page.
  - Assertion: the traces' results on the contract's dates, with NVIDIA for Apple and TSMC for Groq. Limit: not the new front end's questions.
- Final notes guardrail — `test_a_notes_facts_match_and_evidence_survive_its_file_changing_or_disappearing` (2 cases)
  - Defect and boundary: an edited or deleted file loses claims or facts; disk to scan and forced ingest to rows.
  - Assertion: claim and ontology rows are identical after both, and later notes ingest and settle. Limit: reader markers stay with `tests/test_catalyst_resolution.py`.
- Merge and delete guardrail — `test_a_merge_repoints_matches_and_evidence_and_a_linked_node_cannot_be_deleted`
  - Defect and boundary: a merge loses a confirmed link or leaves a dangling ID; storage merge to claim rows.
  - Assertion: matches and evidence repoint; the confirmed link wins in either direction, on catalysts and theses; deleting a linked node raises. Limit: not through the operator job.
- Older databases guardrail — `test_opening_empty_old_claim_tables_gives_the_contracts_shape_which_reopening_keeps` (3 cases) and `test_opening_old_claim_tables_that_hold_a_row_refuses_and_drops_nothing` (6 cases)
  - Defect and boundary: an old shape is kept, or held rows are dropped; stored database to writable open.
  - Assertion: empty Phase 1, main and prediction shapes open in the new shape with usable jobs, and reopening keeps it. Any held row raises `LegacyClaimRowsError` and the tables stay. Limit: these three shapes.
- Protected paths: `tests/test_claim_contract.py`.
- Protected revision: blob `633d8a7abf91a407ad86a6b1c3f6b052ba154275`, written to the object store and readable with `git cat-file -p`; not committed.

**Red evidence**

- `uv run pytest -q tests/test_claim_contract.py` → 35 failed, 4 passed, no collection or import error; log: `/private/tmp/claude-502/-Users-jasonbxu-Documents-GitHub-stock-ontology/9b2e811a-8690-4aa2-9e0d-12d04beaa69e/scratchpad/proof-cc/red.log`.
  - 18 fail on the unknown kind `claim.catalyst.add` and 1 on `claim.thesis.settle`. 10 fail because the thesis context has no `evidence`. 3 find old claim tables on opening and 1 finds the old kinds. 2 find that the prediction shape with rows is not refused.
  - The 4 passes are regression guards: Phase 1 and main shapes with rows are already refused. They aren't RED proof. The refusal claim's RED is the two prediction-shape cases.
- The rest of the suite at the candidate: 855 passed. `uv run ruff check` is clean.
- Satisfiable: a throwaway implementation in `/private/tmp/claude-502/-Users-jasonbxu-Documents-GitHub-stock-ontology/9b2e811a-8690-4aa2-9e0d-12d04beaa69e/scratchpad/proof-cc` passes 39 of 39. It also passes when every catalyst is offered, and when a link to an ineligible catalyst falls back to the thesis.
- Sensitive: 57 single-rule mutants of it, 56 caught. The survivor removes only the database's unique index, listed below.
- Independence: not given Build's plan and authored no Proposal, Frame or production code. The throwaway is not evidence of the product and must not be copied.

**Supporting test plan**

- Closed sets, `settle_by` not before `by_date`, accept and reject needing a reason, one evidence row per thesis, catalyst or none, and node (SQLite treats NULL catalysts as distinct), and a catalyst's evidence naming its thesis → Build: `tests/test_db.py`; catches a bad row written outside the job.
- Rules enforced by the job when a spooled payload skips submission checks (blank settle reason, unknown status, polarity or grade) → Build: `tests/test_worker.py`; catches rules living only in `check_claim`.
- `suggest_evidence` prompt, answer schema, dropped unreadable links and router fallback → Build: `tests/test_llm_router.py`; catches a broken provider call.
- Theme and company pages, fixed words and six languages → Build: `tests/test_claims.py`, `tests/test_i18n.py`; catches old words or missing keys.
- Claim forms: `node_ids` sent as a list (`web/static/claims.js` sends one only for a multi-select) and read-only pages showing no forms → Build: `tests/test_web_research.py`; catches a form the job refuses.
- Operator merge and note cases with claim rows in the new shape → Build: `tests/test_ontology_mutations.py`, `tests/test_catalyst_resolution.py`; catches a lost guardrail path. Its existing one-event-with-links shape is not in this witness, so keep it as an old shape.

**Frame gaps for Build**

None blocks proof.

- Reopening takes in no evidence. Frame's witness line reads "settle and reopen taking evidence in as confirmed", but `questions.md` gives New evidence: Considered only to Accept and Reject. The witness follows the contract.
- Frame's "four changes" are change and back to waiting, from each grade. The contract's two keeps are also witnessed.
- Frame stores a suggestion "else on the thesis". When the model names a catalyst that can't take the record, its polarity is about that outcome, and a detracting outcome reverses it. The witness requires only that the link never lands on that catalyst, so dropping it and storing it on the thesis both pass. The safe way is to offer only targets that can take the record.
- The contract doesn't say whether a settled thesis's catalysts can be added or removed, or take, confirm or remove evidence. The witness reads "catalyst answer" as C4 and C5 and asserts none of those.
- A catalyst's `created_at` must come from the worker clock. `ClaimStore` uses `now_iso()` today, and the match window starts on that day.
- `claim_evidence` has no ID, so confirm and remove name `{thesis_id, catalyst_id, node_id}`.
- `claim.thesis.add` no longer sets a status, so the theme page's add form loses its status and reason fields.

## Build

Candidate: `c55dfe4 @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)`, the commit of the reported uncommitted tree on `d2c3603`, unchanged. Protected witness `tests/test_claim_contract.py` is still blob `633d8a7abf91a407ad86a6b1c3f6b052ba154275`.

### Files changed

- `src/stock_ontology/db/schema.py`: the three contract tables. CHECKs cover closed sets, a reason once settled, and `settle_by` not before `by_date`. Evidence has a unique index on thesis, `COALESCE(catalyst_id, '')` and node, and a composite key that keeps a catalyst's evidence under its own thesis. The shape check refuses Phase 1, one-event and prediction shapes that hold rows and drops empty ones.
- `src/stock_ontology/db/claims.py`: `ClaimStore` in the new shape, taking the worker clock's timestamp. `match_events` and `target_records` define which records can be chosen, for both the job and the page. Merge repointing keeps a confirmed link.
- `src/stock_ontology/services/processing.py`: the 13 claim kinds and their shape checks. The window kind is gone.
- `src/stock_ontology/worker.py`: the claim job reruns `check_claim` and enforces every rule. The suggestion job offers each target only records it can take and rechecks them when storing. The window job, automatic moves and history are gone.
- `src/stock_ontology/models.py`, `src/stock_ontology/llm/{base,prompts,router}.py`: `suggest_evidence`, and the strict `EvidenceAnswer` with one list per kind of link.
- `src/stock_ontology/web/research/{views,routes}.py`, `web/templates/{thesis,theme}.html`, `web/templates/partials/section_theses.html`, `web/static/claims.js`: the new shape on all three pages, and the thesis page's forms in each state that allows them. `claims.js` changed only its comments.
- `src/stock_ontology/locales/{en,es,fr,ja,ko,zh}.json`: the contract's fixed words. The dropped features' keys are removed.
- `README.md`: the theme paragraph, the listed constraints, and the evidence-count entry removed. One constraint added: offer the model only the targets each record can take, and never move a suggested link from a catalyst to its thesis.
- `docs/architecture/{README,pipeline,storage,web}.md`: the new shape, jobs and pages. Every `::test_` name cited in README and docs/architecture exists (checked by script).
- `tests/test_db.py`, `tests/test_worker.py`, `tests/test_llm_router.py`, `tests/test_claims.py`, `tests/test_i18n.py`, `tests/test_web_research.py`, `tests/test_ontology_mutations.py`: Build's unit tests, with the claim cases Frame lists in the new shape.
- `tests/test_catalyst_resolution.py`: its six listed claim cases removed, since the witness replaces them. Its note cases keep their assertions, with claim rows in the new shape. The one-event shape with links stays as an old shape. `NOTE_1`'s event dates moved from February to March 2025 so its event falls in the match window.

### Unit evidence

Logs are in `/private/tmp/claude-502/-Users-jasonbxu-Documents-GitHub-stock-ontology/9b2e811a-8690-4aa2-9e0d-12d04beaa69e/scratchpad/build-cc`. The log names below are in that folder.

- `uv run pytest -q tests/test_db.py`: RED before its code, 39 failed (missing store methods, tables and columns); log: `red-db.log`. GREEN: 83 passed; log: `green-db.log`. The 2 failures left in that log are CLI ingest tests that were waiting on the worker change; they pass in the final run.
- `python -m pytest -q tests/test_worker.py`, against an unmodified `git archive d2c3603` copy: RED, 82 failed (unknown claim kinds, no `suggest_evidence`); log: `red-worker.log`. The same tests were also run in the worktree, and failed, before the job code.
- `python -m pytest -q tests/test_llm_router.py`, against the same copy: RED, 5 failed (no `EvidenceAnswer`, `EvidenceSuggestions` or prompt); log: `red-router.log`. GREEN: 22 passed; log: `green-router.log`. I drafted the answer format before these tests, so this RED comes from the d2c3603 sources and not from a run before the code was written.
- `uv run pytest -q tests/test_claims.py tests/test_i18n.py tests/test_web_research.py`: RED before the views, templates and locales, 8 failed; log: `red-web.log`.
- `uv run pytest -q tests/test_db.py tests/test_worker.py tests/test_llm_router.py tests/test_claims.py tests/test_i18n.py tests/test_web_research.py tests/test_ontology_mutations.py tests/test_catalyst_resolution.py`: GREEN, 333 passed; log: `unit-green.log`. After it I corrected one test comment in `tests/test_worker.py`; the full gate below covers that.
- `tests/test_ontology_mutations.py` and `tests/test_catalyst_resolution.py` have no RED of their own. They were migrated after the job code. New cases there include an operator repair that merges a company holding claims.

### Green evidence

- Decisive witness: `uv run pytest -q tests/test_claim_contract.py` at d2c3603: 35 failed, 4 passed; log: `witness-red.log`. Now: 39 passed; log: `witness-green.log`.
- Gate: `uv run pytest -q`: 913 passed; log: `gate-pytest.log`.
- Gate: `uv run ruff check`: clean; log: `gate-ruff.log`.

Limits: no live model was called, so the new prompt's answer quality is unmeasured. The pages were checked through `TestClient` only, not viewed in a browser. The five non-English translations are mine and no speaker has reviewed them.

### Intervention record

- `None`. I added no intervention ledger entry; Frame and Proof name none.

### Deviations

- None.

Choices made inside the contract, for Audit:

- A suggested link to a target that can't take the record is dropped with a warning, never moved to the thesis.
- On a settled thesis, evidence can be linked, confirmed and removed, and catalysts added and removed. The contract puts no Open condition on those.
- A merge of two confirmed links on one target keeps the survivor's polarity.
- Past due and Past settle by are still shown on a settled thesis's catalysts. They are computed labels and offer no action there.
- Frame lists records without a date as not choosable. They are left out of the forms, and the contract's "Needs a date" list is not shown, per open choice 5.

## Audit

Candidate: `c55dfe4` (tree `374fe02435a52923c5fb76def01735be09bf808a`, branch `proposal/catalyst-resolution`), audited from a `git archive` export. HEAD `eee7fae` differs only in `docs/proposals/claim-contract.md`: `src` (`5f16bd43`) and `tests` (`90551db9`) are the same trees at both commits, and the worktree is clean.

Independence: fresh-context — the auditor wrote none of the Frame, Proof or Build. It had seen the ledger, the two contract blobs, the repository and the git history, and its own first audit of this candidate. The only scratchpad contents it opened were in its own `audit-cc/` folder. It opened no ledger-cited log and reran the evidence instead. Because the code and witness are unchanged, the runtime evidence below is carried forward from that first audit. The scope comparison and tree checks are new.

Primary-claim verdict: PROVED — evidence (carried forward):
- The witness `tests/test_claim_contract.py` is blob `633d8a7a` at `c55dfe4` and at `eee7fae` (rechecked), the same as the protected revision. It was authored in Proof and is in its permanent owner.
- RED reproduced: that blob on an export of `3cb8502` gives 35 failed, 4 passed. GREEN on the candidate: 39 passed.
- Spool probe (`audit-cc/probe.py`): 172 bad payloads written straight to the spool, past submission checks. They covered every rule only the job can enforce, wrong types and missing fields, wrong-thesis targets, and retired kinds. None succeeded or changed a claim or ontology row. 171 failed as `invalid` or `not_found`, and one is the last residual risk. On a settled thesis, a spooled match, Did not occur, grade, regrade and second settle were also refused. A spooled catalyst add carrying `occurred`, `followed`, `event_id` and `created_at` stored a Waiting row.
- Eligibility probe: across all 30 nodes of one database, the records the page offers for match, link and grade are exactly the ones the job takes. This held on a Waiting, an occurred and a did-not-occur catalyst, and for links on the thesis itself.
- Form probe: 314 submissions covered every single-select option on the theme page and on an Open and a settled thesis page. Each multi-select was sent with all its options. All succeeded in the job. The company page has no forms.
- Mutants: 33 single-rule mutants of production code were run against the witness and five of Build's test files, and 30 were caught. Survivors are under residual risks.
- Source scan: only the worker's claim and suggestion jobs and merge repointing write claim rows.

Limit: offline with a fake LLM, through `TestClient`. `claims.js` was not run in a browser. Match and by-date days are the worker's UTC days.

Guardrail verdicts:
- A note's facts, matched event and evidence survive its file changing or disappearing, and later ingestion works: PROVED — evidence (carried forward): `test_a_notes_facts_match_and_evidence_survive_its_file_changing_or_disappearing` (2 cases) is RED on the base and green here. The note cases in `tests/test_catalyst_resolution.py` keep their assertions with claims in the new shape, and are green. Limit: one edit or one delete per note.
- A merge repoints matches and evidence without losing a confirmed link, and deleting a linked node is refused: PROVED — evidence (carried forward): `test_a_merge_repoints_matches_and_evidence_and_a_linked_node_cannot_be_deleted` is RED on the base and green here. The auditor's company merge kept grades and evidence, passed `foreign_key_check`, and allowed a later link. Removing the confirmed-wins rule is caught. Limit: a merge does not recheck whether the survivor event is still eligible.
- An empty Phase 1, main or prediction database opens in the new shape, which reopening keeps, and any claim row refuses and drops nothing: PROVED — evidence (carried forward): the three empty-shape cases and two prediction-row refusal cases are RED on the base and green here. The four Phase 1 and main row refusals are passing regression guards, as Proof says. Dropping the `settle_by` detection is caught. Limit: those three shapes, and the one-event shape with links in `tests/test_catalyst_resolution.py`.

Scope and duty verdict: scope HELD; duties HELD — evidence:
- Every changed file is in Frame's Include list. `docs/prototypes`, `docs/proposals/epics`, `AGENTS.md`, the registry, extraction and consensus are untouched, and nothing was added to the tables, kinds or history that Frame bars. The reuse Frame named is extended, with no unclaimed behavior.
- R1 is answered. Between `37da688` and `eee7fae` the Frame gained only the four missing `Invariants changed` entries. Each was compared with `git diff 49e4cf8 c55dfe4` and each listed change was made:
  - `README.md:183` Why: matches, and the rule text is unchanged.
  - `README.md:185` rule and `:187` guards: match, including the narrowed promise, which the entry states and explains.
  - `README.md:211` guards: match. Only the first guard moves to the witness file, and the rule and Why are unchanged.
  - `docs/architecture/README.md:135`-`:144`: matches in substance. The actual wording is "catalysts and evidence", where the entry says "matched events and evidence", and the old text names predictions and drivers but no links. The rule text is unchanged.
- All four qualify as overrides the approved Proposal clearly intends, so its approval covers them, and none needs a separate decision. `:183`, `:211` and the architecture entry only carry the replaced words and test names. `:185` qualifies too. The Proposal replaces the link model and says the job that writes an answer enforces eligibility, so the old target-and-role promise has no subject. In the new format every target and polarity combination is valid, and what the worker still drops depends on stored records. The old worker also dropped links to records or targets it had not offered.
- Every other change to an existing README invariant or test matches an entry that was already listed. `tests/test_web_research.py` only gains tests.
- Constraint capture is held. The "offer the model only the targets each record can take" entry has its Why and three existing guards. Every `::test_` name cited in README and `docs/architecture` exists.

Limit: the override judgment is textual, and the Proposal names the replacement rather than these lines. The ledger's report that Proof's author reconfirmed the witness was not checked independently beyond the blob and the auditor's own RED and GREEN runs.

Test homes:
- `tests/test_claim_contract.py`: the witness's permanent owner, unchanged from Proof.
- `tests/test_db.py`: closed sets, uniqueness, eligibility reads and merge at the store.
- `tests/test_worker.py`: job-only rules, spool bypass, suggestion rechecks and the clock.
- `tests/test_llm_router.py`: answer schema, prompt and fallback.
- `tests/test_claims.py`: theses and labels on the theme, company and thesis pages, and old shapes.
- `tests/test_i18n.py`: fixed words and six languages.
- `tests/test_web_research.py`: forms against jobs, and read-only pages.
- `tests/test_ontology_mutations.py`: operator and claim mutation cases.
- `tests/test_catalyst_resolution.py`: final notes and the linked one-event shape. Its listed claim cases were removed in favor of the witness.

Full gates: PASS — `uv run --frozen pytest -q` on the export of `c55dfe4`: 913 passed. `uv run --frozen ruff check .`: clean. All required decisive witnesses are valid. Limit: offline, and carried forward rather than rerun, since the candidate tree is identical.

Residual risks:
- Three mutants survive Build's tests: dropping `offered &` in `_run_suggest`, offering already linked records in the link form, and showing the by-hand form while a record is linked. The job refuses the last two, and the auditor's form probe passes on the real code. The first could only let a link through that became eligible during the call.
- A merge can leave a catalyst matched to a survivor that is undated or not eligible. An undated one takes no further evidence and can't be graded with records.
- A prediction whose only linked record later loses its date can't be graded with that record, or by hand until that New link is removed. If the link is Considered, it can't be removed, and another eligible record is needed.
- Regrading after "Back to waiting" with a Considered record changes that record's polarity. This follows the contract's "Records: Supports" and "Records: Contradicts", and Build tests it.
- On a settled thesis, adding and removing catalysts, linking, confirming and removing evidence stay allowed. The contract is silent, and Build disclosed it.
- Past due labels use the page's real day, while the job uses the worker's clock. The job refuses any early answer.
- Suggestion quality on a live model is unmeasured, and five translations are unreviewed.
- A spooled payload that isn't an object (a string) is retried as transient instead of refused as `invalid`. It writes nothing.

Recommendation: ACCEPT
Packet: no repair is needed. Merging or pushing `main`, deploying, and opening the real or server database stay human-owned, and this verdict does not authorize them. Any change to `src`, `tests`, `README.md` or `docs/architecture` after `c55dfe4` needs a re-audit, with the witness blob `633d8a7a` unchanged and `uv run pytest -q` and `uv run ruff check` rerun on the new tree.

## Revisions

### R1 — 2026-11-30 — Frame's `Invariants changed`, which omitted four documentation entries the Build changed
- Verdict: REVISE — claim and guardrails PROVED and gates pass; `README.md:183`, `:185` with its guards, `:211`'s guards and `docs/architecture/README.md:135`-`:144` changed with no listing.
- Changed: `docs/proposals/claim-contract.md` Frame — the four entries are listed, each following from the approved Proposal's replacement of predictions, drivers and links. No code, test or other document changed, so Build stands as returned, and Proof is reconfirmed by its author before re-audit.
- Re-audit: pending at the time of this entry; the next Audit section records it.
