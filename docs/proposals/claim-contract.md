---
proposal_id: "claim-contract"
state: FRAMED
witness: independent
candidate: "49e4cf8 @ .claude/worktrees/merge-catalysts"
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
- `worker.py::_grade_outcome`/`_move` path — an outcome that happened moves the thesis, and `_run_window` closes a driver when its date passes; both break the contract's rules that only a PM settles a thesis and a date only asks.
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
- `catalyst-resolution`'s accepted claims on predictions, drivers, automatic status moves and dated history — overridden by the approved Proposal; its note claims stand.

### Decisions required
- None. The requester settled the five open choices on 2026-11-30.

## Proof

## Build

## Audit

## Revisions
