---
proposal_id: "catalyst-demo"
state: FRAMED
witness: independent
candidate: "49a5f11 + uncommitted ledger and epic edits @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-demo)"
---

# Proposal: Per-Company Theses and Two-Verdict Catalysts

## Proposal

Status: approved by the requester on 2026-11-28, with the open choices settled below.

### Intent

Reshape the claim graph that Theme Catalysts Phase 1 built into the model in [Theme Catalysts](epics/theme-catalysts.md), so it can carry the Apple hunch demo:

- Each company must have a unique thesis for being part of a theme. Even if the thesis is the same, it's unique to the company: two Android device makers can both benefit from on-device AI, but they must qualify separately, not jointly. The same wording can be applied to several companies under the same theme, and each company then has its own thesis with its own catalysts.
- The status is that of the company as it relates to the thesis: candidate, in, or out.
- A catalyst is something for a company and a thesis. It can't exist standalone. It holds the event to watch and its window, whether it supports or detracts from the thesis, the expected outcome, and why the event leads to it.
- Each catalyst is graded twice: did the event occur, and did its outcome follow. Both are required fields that start open. Separate prediction objects are not needed now; they can be added back for scenario planning.

The demo itself stays the simulated prototype (`docs/prototypes/ontolog.html`). The hunch "Apple Intelligence will drive an iPhone upgrade cycle" is the thesis for Apple, and each demo driver is one catalyst on it. Watch events are the catalysts, paired with an actual event on the ontology side.

### Tentative primary claim

An analyst can record a thesis for one company under a theme, or apply the same wording to several companies at once, add supporting and detracting catalysts to each, and a teammate can see, from the company, the theme, or the thesis, the company's status and each catalyst's event, window, expected outcome, and its occurred and followed verdicts.

### Why now

The Apple demo is being built on this model, and Phase 1 was merged into local main on 2026-11-27 but is not pushed or deployed, so its shape can still change without migrating real data.

### Known constraints

- One company per thesis. The same wording for two companies is two theses, qualified separately.
- A catalyst belongs to one thesis and cannot exist on its own.
- Occurred and followed are separate required fields, starting open.
- The baseline is a consensus from the ontology side.
- Credibility is a facet that can be added or adjusted later.
- The claim graph stays separate from the ontology: claims point into it by ID, and the ontology never refers to a claim.

### Non-goals

- Phase 2's resolution: linking an ingested event to a catalyst and marking occurred and followed. A later proposal.
- Updating the prototype to match the model. A separate proposal.
- What-if scenarios, probabilities, and separate prediction records, for now.
- Priced-in market expectations.

### Open choices

None. The requester settled them on 2026-11-28:

1. Sequence: reshape the records and pages and add the verdict fields in this proposal; Phase 2's event linking comes later.
2. Prototype: a separate proposal.

## Frame

Candidate: `49a5f11 + uncommitted docs/proposals edits @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-demo)`

### Verified reality
- `uv run pytest -q` at the candidate — proves the suite is green before this change: 653 passed; limit: only the offline suite, no browser run.
- `src/stock_ontology/db/schema.py` `claim_theses`, `claim_memberships` (`UNIQUE (thesis_id, company_id)`, status `in|candidate`), `claim_catalysts` (`membership_id`, `event`, `by_date`), `claim_predictions` (`direction entry|exit`, `expected_effect`) — proves the Phase 1 shape this proposal replaces, and that `claim_theses` has no company and no uniqueness on theme; limit: created with `CREATE TABLE IF NOT EXISTS`, so an existing database keeps the old shape on open.
- `src/stock_ontology/db/claims.py` `ClaimStore` (`add_membership`, `_set_entry_catalyst`, `_with_catalysts`, `covered_company_ids`, `repoint_node`) — proves one entry catalyst per membership is enforced in code, not schema, and that merges move theses and memberships and resolve membership collisions; limit: none beyond that.
- `src/stock_ontology/services/processing.py` `JOB_KINDS` (six `claim.*` kinds, submitter `claim`), `check_claim`, `check_membership`, `claim_date`, `ProcessingService.submit_claim` — proves the submit-time shape checks and the dated `catalyst_by` rule to reuse.
- `src/stock_ontology/worker.py` `Worker._run_claim`, `_apply_claim`, `_require_node`, `_membership_row` — proves claim jobs check referenced nodes and write only `claim_*` rows in one transaction.
- `src/stock_ontology/web/research/routes.py` `theme_page`, `thesis_page` (`?company=` preselect), `POST /api/claims`; `web/research/views.py` `_thesis_link_rows`, `_company_thesis_rows`, `build_thesis_context`, `ThesisMembershipRow`, `CatalystRow`, `ThemeCompanyRow.suggested`; `templates/thesis.html`, `theme.html`, `partials/section_theses.html`; `static/claims.js` — proves the pages and forms to reshape and that forms are gated on `note_actions`.
- `tests/test_claims.py`, `tests/test_db.py:1568-1655`, `tests/test_worker.py:1180-1260`, `tests/test_ontology_mutations.py` claim cases, `tests/test_i18n.py:306` — prove the current permanent owners of claim behavior.
- Read-only query of the main checkout's `ontology.db` — proves it already holds the four Phase 1 claim tables with 0 rows each and no `claim.*` jobs; limit: says nothing about other copies. `origin/main` does not contain Phase 1, so a database deployed from it has no claim tables.
- `README.md` "Add a job kind as one entry in `services/processing.JOB_KINDS` … Retire a kind by marking it `retired`, not by deleting it, while queued jobs may still hold it" — proves retirement is required only while a queued job can hold the kind.

### Final primary claim
- An analyst on a theme page submits a thesis statement for one or more companies; the worker stores one thesis per company with status candidate or in; the analyst adds supporting and detracting catalysts to a thesis; and the company page, the theme page, and `/thesis/{id}` each show that company's status and every catalyst's event, by-date, polarity, reason, outcome, and occurred and followed verdicts, both `open`. A company can hold several theses under the same theme, each with its own status.

### Routing
- Witness: `independent`
- Why: it replaces the stored shape of claim records, user data nothing can rebuild from notes, and the worker jobs that write them.
- Human-owned irreversible action: pushing `main` and deploying; reshaping any database whose Phase 1 claim tables hold rows.

### Decisive witness
- Layer: worker-backed integration, as `tests/test_claims.py` does today: `ProcessingService.submit_claim` → `Worker.run_once` → read-only view contexts and `GET` pages.
- Permanent owner: `tests/test_claims.py`, with per-kind cases in `tests/test_ontology_mutations.py`.
- Witness: one thesis submission naming two companies yields two theses, each with its own company and status; catalysts added to one appear only on it, with polarity, outcome and both verdicts `open`; all three pages show them; a catalyst with no thesis, a missing outcome, or a verdict other than `open` is refused; ontology rows are unchanged.

### Guardrail claims
- Claim jobs still write no `nodes`, `edges`, or `pending_edges` row.
- A merge of two companies or two themes moves their theses and catalysts to the survivor, and a node a claim points at still cannot be deleted.
- Opening a database that holds the empty Phase 1 claim tables gives the new shape; opening one whose Phase 1 tables hold rows refuses the writable open with a clear error rather than dropping them.

### Supporting obligations
- Schema: `claim_theses` gains `company_id` (FK to `nodes`), `status` `candidate|in|out`, `reason`; `claim_catalysts` keys on `thesis_id` and gains `polarity` `support|detract`, `reason`, `outcome`, `occurred` `open|occurred|did_not_occur` default `open`, `event_id` (FK to `nodes`, null unless occurred), `followed` `open|followed|did_not_follow` default `open`, with CHECKs that `followed` leaves `open` only when `occurred = 'occurred'` and `event_id` is set exactly when occurred. `claim_memberships` and `claim_predictions` are dropped. Unit candidates in `tests/test_db.py`.
- Job kinds: `claim.thesis.add` takes `company_ids` (one or more) and creates one thesis per company in one transaction; `claim.thesis.edit` changes statement, status and reason (`in` and `out` need a reason); add `claim.catalyst.add|edit|remove`; delete `claim.membership.*`, since no queued job can hold them. Update `JOB_KINDS`, `Worker._executors`, `tests/test_worker.py::_DECLARED_KINDS`, and give each kind a good and a bad mutation case.
- `ClaimStore` and `repoint_node` follow the new shape; `covered_company_ids` reads `claim_theses.company_id`.
- Views, templates, `claims.js` and locale keys show per-company theses and catalysts; `test_i18n.py:306` renders them in every language.
- Docs: `README.md:29`, `docs/architecture/README.md` claim lines, `storage.md`, `web.md`.

### Allowed scope
- Reuse: `ClaimStore`, `check_claim`/`claim_date`, `Worker._run_claim`, `POST /api/claims` with `claims.js` and `StockEditor`, the theme, thesis and company page view models, and `tests/test_claims.py` as the end-to-end owner.
- Cheaper alternative: keep `claim_memberships` and add polarity and verdict columns to catalysts; rejected because the approved Proposal requires one company per thesis with the status on it, and folds the prediction into the catalyst.
- Include: the schema, store, job kinds, worker executor, views, templates, `claims.js`, locales, tests, and docs listed above. Entry stays where Phase 1 put it: the theme page adds theses (one or more companies), and the thesis page adds, edits and removes its catalysts and edits its status.
- Exclude/protect: any uniqueness rule on theme and company; Phase 2 resolution (no route or job sets `occurred`, `event_id`, or `followed`); the prototype; `pipeline.py`, extraction prompts and every ontology write path; a thesis-entry form on the company page; horizon and success-test fields; `tests/test_architecture.py` rules.

### Invariants changed
- `README.md:29` — today: theses about a theme and "the companies it counts *in* or is *watching* for each" are claim records; after: each thesis names one company under one theme, and its status is that company's standing.
- `docs/architecture/README.md:108-115` — today: guarded by `test_merging_a_company_moves_its_thesis_membership_to_the_survivor` and `test_merge_node_into_moves_theses_and_resolves_membership_collisions`; after: the same repoint rule for theses and catalysts, guarded by their renamed successors.
- `tests/test_claims.py` (module interface and both tests) — today: membership kinds and `ctx["memberships"]`; after: per-company thesis and catalyst kinds and rows.
- `tests/test_db.py:1595::test_one_membership_per_company_and_thesis_and_many_predictions_per_catalyst` — today: one membership per pair and many predictions per catalyst; after: removed, replaced by catalyst verdict CHECK tests.
- `tests/test_worker.py:1180,1208` and `_DECLARED_KINDS` — today: membership kinds; after: thesis and catalyst kinds.
- `tests/test_ontology_mutations.py` claim cases — today: six claim kinds; after: the new kind set.

### Decisions required
- None. The requester settled the one decision on 2026-11-28: a company can have several theses under the same theme, such as a bull and a bear hunch. There is no uniqueness rule on theme and company, a merge of two companies just repoints their theses, and the theme page lists each thesis with its own status.

## Proof

## Build

## Audit

## Revisions
