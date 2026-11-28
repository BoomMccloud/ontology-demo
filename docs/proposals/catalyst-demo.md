---
proposal_id: "catalyst-demo"
state: ACCEPTED
witness: independent
candidate: "6f45adf @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-demo)"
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

Candidate: `a66b7bd @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-demo); framed on 49a5f11, the code tree is unchanged`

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

Candidate: `d83e6df @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-demo)`. RED was observed in a scratch worktree at `d83e6df` that held the revised witness file below.

**Revision 1 (requested by the human).** The page-text checks now compare against `html.unescape(...)` of each response body. Jinja autoescape renders the apostrophe in `DETRACT[0]` as `&#39;`. Nothing else about what the witness asserts changed. Revised lines:
```python
thesis_page = html.unescape(page.text)
for text in (BULL, "NVIDIA", SUPPORT[0], SUPPORT[3], DETRACT[0], DETRACT[3]):
    assert text in thesis_page, text
theme_page = html.unescape(client.get(f"/theme/{THEME}").text)
entity_page = html.unescape(client.get(f"/entity/{WATCHED}").text)
...
assert f'href="/thesis/{nvda_bull}"' not in html.unescape(client.get(f"/entity/{WATCHED}").text)
```
The file also gains `import html`.

**Protected witness**
- Primary claim (per-company theses with catalysts, shown on all three pages): `tests/test_claims.py` / `test_analyst_records_per_company_theses_with_catalysts_and_teammates_see_them_everywhere`
  - Defect and boundary: `claim.thesis.add` takes no companies and stores one company-less thesis per theme. There is no catalyst job kind, no polarity, outcome or verdicts, and membership kinds still exist. Boundary: `ProcessingService.submit_claim` → `Worker.run_once` → stored `claim_*` rows → read-only view contexts and `GET /thesis`, `/theme`, `/entity` pages.
  - Assertion: one `claim.thesis.add` with `company_ids: [ent_nvda, ent_tsmc]` returns two `thesis_ids`, each with its own `company_id` and status. A second thesis for the same company under the same theme is allowed. `claim.thesis.edit` sets `in` with a reason and `out` with a reason. `claim.catalyst.add` with support and detract attaches catalysts only to the named thesis, and the shared-wording sibling gets none. The thesis, theme and company contexts each show company, status, and every catalyst's event, by_date, polarity, outcome, reason, `occurred == "open"` and `followed == "open"`. The unescaped page text contains the statement, company name, events, outcomes and `/thesis/{id}` links, and the company page shows only its own theses.
  - Refusals checked: these 13 writes are refused as `invalid` and change no shown value.
    - A catalyst with no `thesis_id`, or with an unknown one.
    - A catalyst with an empty outcome, polarity `neutral`, or a non-ISO `by_date`.
    - A catalyst add or edit that sets `occurred` or `followed` to anything but `open`.
    - Empty `company_ids`, or `company_ids` that include a non-company id (no thesis is created for the valid company).
    - Thesis status `out` with no reason.
    - Any `claim.membership.add`.
  - It also checks that catalyst edit and remove, and thesis remove, update every page. Removing a thesis cascades its catalysts, and `suggested` comes back once no thesis on the theme names the company. `nodes`, `edges` and `pending_edges` are unchanged, which covers guardrail 1.
  - Proves the primary claim and guardrail 1. Limit: no browser run, no `claims.js` or form rendering, no non-English locales, and HTML checks are substring checks on unescaped text.
- Guardrail 2 (merge and delete): `tests/test_claims.py` / `test_merging_companies_or_themes_moves_their_theses_and_catalysts_to_the_survivor`
  - Defect and boundary: `ClaimStore.repoint_node` repoints memberships, not per-company theses. Boundary: `OntologyDB.merge_node_into` → `claim_*` rows → read-only views.
  - Assertion: deleting a company a thesis points at raises `sqlite3.IntegrityError`. After merging `ent_nvda` into `ent_nvda_corp`, both theses (loser's and survivor's, same theme and wording) survive with `company_id = ent_nvda_corp`, and the loser's catalyst stays on its thesis. After merging `thm_power_dup` into `thm_power`, its thesis moves to the survivor theme. The survivor's company page lists both theses.
  - Proves guardrail 2. Limit: covers merges only through `merge_node_into` called directly, not through the registry-apply operator flow.
- Guardrail 3 (empty Phase 1 tables): `tests/test_claims.py` / `test_opening_a_phase_1_database_with_empty_claim_tables_gives_the_new_shape`
  - Defect and boundary: schema creation is `CREATE TABLE IF NOT EXISTS`, so an existing Phase 1 database keeps the old shape. Boundary: writable `OntologyDB` open on a stored database.
  - Assertion: a writable open of a database holding the verbatim Phase 1 DDL with 0 rows drops `claim_memberships` and `claim_predictions`. `claim_theses` then has `company_id`, `status` and `reason`, and `claim_catalysts` has `thesis_id`, `polarity`, `reason`, `outcome`, `occurred`, `event_id` and `followed`. A thesis job then succeeds.
  - Limit: does not check the CHECK constraints or the read-only open of an old database.
- Guardrail 3 (Phase 1 tables with rows): `tests/test_claims.py` / `test_opening_a_phase_1_database_whose_claim_tables_hold_rows_refuses_and_keeps_them`
  - Same defect and boundary as above.
  - Assertion: a writable open of a Phase 1 database holding a thesis and a membership raises an exception whose message mentions "claim". Raw `sqlite3` then still reads both rows unchanged.
  - Limit: the exception type is left to Build, and how clear the message reads is checked only by the word "claim".
- Protected paths: `tests/test_claims.py`.
- Protected revision: uncommitted working-tree file in `.claude/worktrees/merge-catalysts`, git blob `0ff273547a54f96fcacbf2f2772421fb7343ebe3`, sha256 `7de972201211f816d8ae17321a66c8388ea76adcb8833ce24ef56b39bf0487cb`. It replaces the earlier proof blob `1680f47a11eb222b8c3bea642717a67da55f1623`, which is committed at `d83e6df`. The orchestrator should commit the revised file as the proof revision.

**Red evidence**
- `uv run pytest tests/test_claims.py -v`, run in a scratch worktree at `d83e6df` (`git worktree add <scratchpad>/prove-red d83e6df`) holding the revised file → 4 failed in 1.98s. The reasons are the same missing-behavior reasons as the first RED:
  - Primary witness: `KeyError: 'thesis_ids'`.
  - Merge witness: the same `KeyError: 'thesis_ids'`.
  - Empty-tables witness: `AssertionError: the Phase 1-only tables are gone`.
  - Rows witness: `Failed: DID NOT RAISE Exception`.
  - Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-Srd2IS/99adb73d-1ffb-4b88-ba3f-13a991992434/scratchpad/catalyst-demo-prove-red-2.log`. The scratch worktree has been removed, and `uv run ruff check tests/test_claims.py` passes.
- The primary claim and the guardrail claims have no proof until this command is observed RED. It was observed RED at `d83e6df`.
- In the main worktree, the same command against Build's uncommitted implementation gives 4 passed in 1.88s. That run is Build and Audit evidence, not RED.

**Supporting test plan**
- Schema CHECKs (`followed` leaves `open` only when `occurred = 'occurred'`, and `event_id` is set exactly when occurred), status and polarity enums, cascade from thesis to catalysts → Build: `tests/test_db.py`. Catches a schema that accepts an inconsistent verdict pair written outside the job path. It replaces the membership-shaped round-trip, uniqueness and merge tests.
- One good and one bad mutation case per new kind (`claim.thesis.add|edit|remove`, `claim.catalyst.add|edit|remove`) and removal of the `claim.membership.*` cases → Build: `tests/test_ontology_mutations.py`. Catches a kind that writes ontology rows or accepts a malformed payload.
- `JOB_KINDS`, `Worker._executors` and `_DECLARED_KINDS` list exactly the new claim kinds → Build: `tests/test_worker.py`. Catches a declared kind with no executor, or a leftover membership kind.
- Thesis, theme and company pages render catalyst polarity and verdict labels in every language → Build: `tests/test_i18n.py:306`. Catches missing locale keys for the new fields.

## Build

Candidate: `uncommitted working tree on 279a88b @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-demo)`. Nothing is committed, pushed or merged, and the ledger is not edited.

### Files changed

- `src/stock_ontology/db/schema.py`: `claim_theses` gains `company_id` (FK to `nodes`), `status` (`candidate|in|out`, default `candidate`) and `reason`, with no uniqueness rule on theme and company. `claim_catalysts` keys on `thesis_id` (cascades on delete) and has `polarity` (`support|detract`), `reason`, `outcome` (must not be empty), `occurred` (`open|occurred|did_not_occur`, default `open`), `event_id` (FK to `nodes`) and `followed` (`open|followed|did_not_follow`, default `open`). Two CHECKs: `event_id` is set exactly when `occurred = 'occurred'`, and `followed` stays `open` until it has. `claim_memberships` and `claim_predictions` are gone. `_drop_empty_phase_1_claims` runs first in `init_schema`: it drops empty Phase 1 tables, and when any of them holds a row it raises `LegacyClaimRowsError` and drops nothing. Satisfies guardrail 3.
- `src/stock_ontology/db/storage.py`: human-approved scope expansion. `OntologyDB.__init__` now wraps `self._init_schema()` in `try/except Exception: self.close(); raise`, so a refused `LegacyClaimRowsError` open no longer leaks its connection. Nothing else in the file changed.
- `src/stock_ontology/db/claims.py`: `ClaimStore` is rebuilt for the new shape. Reads: `get_thesis`, `list_theses`, `company_theses` (each carries its `catalysts`), `get_catalyst`, and `covered_company_ids`, which now reads `claim_theses.company_id`. Writes: `add_theses` (one transaction for all companies), `edit_thesis`, `remove_thesis`, `add_catalyst`, `edit_catalyst`, `remove_catalyst`. `repoint_node` moves `theme_id`, `company_id` and catalyst `event_id`. Satisfies the primary claim and guardrail 2.
- `src/stock_ontology/services/processing.py`: `JOB_KINDS` adds `claim.catalyst.add|edit|remove` and deletes `claim.membership.*`. `check_claim` requires a non-empty `company_ids` list with no repeats, checks the status, and requires a reason for `in` and `out`. It checks catalyst fields with `claim_date` and the polarity list, and refuses `occurred` or `followed` set to anything but `open`. `check_membership` is replaced by `check_thesis`.
- `src/stock_ontology/worker.py`: `_apply_claim` handles the six claim kinds.
  - `thesis.add` checks the theme and every company before writing anything, and returns `thesis_ids`.
  - `thesis.edit` merges the change with the stored row and rechecks the whole thesis.
  - A `catalyst.add` for an unknown thesis fails as `invalid`.
  - The executors are still derived from `JOB_KINDS`.
- `src/stock_ontology/web/research/views.py`:
  - `CatalystRow` has the witness fields.
  - `ThesisLinkRow`, `ThesisHeader` and `CompanyThesisRow` are per company and carry catalysts. `ThesisMembershipRow` is removed.
  - The entity context key is now `theses`.
  - `build_theme_context` adds `company_options` and `selected_company`. `build_thesis_context` drops `company_id`.
- `src/stock_ontology/web/research/routes.py`: `/theme/{id}?company=` preselects a company in the thesis form, and `/thesis/{id}` drops `?company=`.
- `src/stock_ontology/web/templates/thesis.html`, `templates/theme.html`, `templates/partials/section_theses.html`: show each thesis's company, status and reason, and each catalyst's event, by-date, polarity, outcome, reason and both verdicts. The theme page adds theses for one or more companies. The thesis page edits the thesis's statement, status and reason and removes it, and adds, edits and removes catalysts. Forms render only when `claim_actions` is set.
- `src/stock_ontology/web/static/claims.js`: a multi-select submits a list. After a thesis add it opens the thesis when one was created, and reloads otherwise.
- `src/stock_ontology/locales/{en,es,fr,ja,ko,zh}.json`: membership and watching keys removed. Keys added for the `out` status, catalysts, polarity, outcome, verdicts and the catalyst forms. `page_context.thesis` now takes `{company}`.
- `tests/test_db.py`: the membership tests are replaced, `test_one_membership_per_company_and_thesis_and_many_predictions_per_catalyst` among them. The new tests cover:
  - the status and polarity CHECKs
  - all-or-none `add_theses`
  - a second thesis for the same company under one theme
  - verdict CHECKs, with 7 inconsistent pairs refused and 3 consistent ones accepted
  - the cascade from thesis to catalysts
  - merge repointing of theses, catalysts and `event_id`
  - the refused delete of a theme or company a thesis points at
- `tests/test_worker.py`: `_DECLARED_KINDS` updated. The refusal test now covers a missing theme, company, thesis or catalyst. `test_claim_thesis_edit_rechecks_the_whole_thesis` replaces the membership-edit test. The route test uses the new payloads.
- `tests/test_ontology_mutations.py`: one good and one bad case for each of the six claim kinds. The membership cases are removed.
- `tests/test_i18n.py`: renders a thesis with a support and a detract catalyst in all six languages and checks the status, polarity and verdict labels.
- `tests/test_web_navigation.py`: human-approved scope expansion. The `client` fixture's `claim_theses` INSERT gains `company_id` `"ent_nvda"`. Nothing else in the file changed.
- `README.md:29` (an Invariants changed entry): each thesis names one company under one theme, and its status is that company's standing. Catalysts carry two verdicts that start `open`.
- `README.md` constraint entry (rule 8): reshape `claim_*` tables only through the explicit `init_schema` step, which refuses when old rows exist. Guarded by both Phase 1 witnesses in `tests/test_claims.py`.
- `docs/architecture/README.md`: claim kinds, shape checks, and the repoint rule's renamed guards (an Invariants changed entry).
- `docs/architecture/storage.md`, `docs/architecture/web.md`: claim tables, the `ClaimStore` API, view models and forms.

Protected witness: `tests/test_claims.py` is unchanged from `279a88b`. `git hash-object` gives `0ff273547a54f96fcacbf2f2772421fb7343ebe3`, and `git diff --quiet 279a88b -- tests/test_claims.py` exits 0.

### Unit evidence

- `uv run pytest tests/test_db.py tests/test_worker.py tests/test_ontology_mutations.py tests/test_i18n.py -q` — GREEN: 146 passed; log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-Srd2IS/99adb73d-1ffb-4b88-ba3f-13a991992434/scratchpad/catalyst-demo-build-units.log`. That run was on the first pass. The full gate below reruns these files on the final tree.
- No unit RED was observed. I wrote the schema and store unit tests after the implementation, not test-first as rule 5 asks. Only the Proof's protected witness has RED evidence.

### Green evidence

- Decisive witness: `uv run pytest tests/test_claims.py -v` — pass, 4 passed in 1.79s; log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-Srd2IS/99adb73d-1ffb-4b88-ba3f-13a991992434/scratchpad/catalyst-demo-build2-witness.log`.
- Gate: `uv run pytest -q` — pass, 665 passed in 25.84s, against 653 before Proof; log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-Srd2IS/99adb73d-1ffb-4b88-ba3f-13a991992434/scratchpad/catalyst-demo-build2-gate.log`.
- Gate: `uv run ruff check src tests` — pass, "All checks passed!"; log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-Srd2IS/99adb73d-1ffb-4b88-ba3f-13a991992434/scratchpad/catalyst-demo-build2-ruff.log`.
- Not verified: no browser run of `claims.js` or the forms.

### Intervention record

- None: the change has no user-facing outcome to measure yet. The demo prototype is a separate proposal.

### Deviations

- None remaining. The three earlier deviations were settled by the human:
  1. The witness was revised by Proof at `279a88b`.
  2. The `tests/test_web_navigation.py` scope expansion was approved and applied.
  3. The `src/stock_ontology/db/storage.py` scope expansion was approved and applied.
- One process gap stays on record: the unit tests were not written test-first (see Unit evidence).

## Audit

Candidate: `c357131 @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-demo)`. The source tree is identical to implementation commit 6f45adf, and c357131 changes only `docs/proposals/catalyst-demo.md`.

Independence: fresh-context. This was a subagent that had not built, framed or proved the candidate. Before auditing it had seen only the orchestrator's prompt (ledger path, candidate identity, worktree) and this repository.

Primary-claim verdict: PROVED
- Evidence: `tests/test_claims.py::test_analyst_records_per_company_theses_with_catalysts_and_teammates_see_them_everywhere` is unchanged from the Proof revision. `git hash-object tests/test_claims.py` gives `0ff273547a54f96fcacbf2f2772421fb7343ebe3`, which matches `279a88b:tests/test_claims.py` and the Proof's recorded blob, and `git diff --quiet 279a88b c357131 -- tests/test_claims.py` exits 0.
- RED reproduced independently. `src` at 279a88b is identical to d83e6df. In a scratch worktree at 279a88b, `uv run pytest tests/test_claims.py -q` gave 4 failed, with `KeyError: 'thesis_ids'` twice, `AssertionError: the Phase 1-only tables are gone`, and `Failed: DID NOT RAISE Exception`, the same reasons Proof recorded. The scratch worktree was then removed.
- GREEN at the candidate: `uv run pytest tests/test_claims.py -v` gave 4 passed.
- Code inspection agrees with the claim:
  - `check_claim` requires a non-empty, non-repeating `company_ids` and refuses `occurred` or `followed` set to anything but `open`.
  - `Worker._apply_claim` checks the theme and every company before `add_theses` writes in one transaction.
  - The schema CHECKs `(occurred = 'occurred') = (event_id IS NOT NULL)` and `followed = 'open' OR occurred = 'occurred'`.
- Limit: no browser run of `claims.js` or the forms. HTML checks are substring checks on unescaped text. Non-English rendering is covered only by `tests/test_i18n.py`, which this candidate wrote.

Guardrail verdicts:
- Claim jobs write no `nodes`, `edges` or `pending_edges` row: PROVED.
  - Evidence: the primary witness asserts those three tables are unchanged, and it was RED then GREEN as above. `_apply_claim` calls only `db.claims` writes and `_require_node` reads.
  - Limit: checked only for the job sequence the witness runs.
- Merges move theses and catalysts, and a referenced node can't be deleted: PROVED.
  - Evidence: `tests/test_claims.py::test_merging_companies_or_themes_moves_their_theses_and_catalysts_to_the_survivor` is protected, was RED (`KeyError: 'thesis_ids'`) and is now GREEN. `ClaimStore.repoint_node` repoints `theme_id`, `company_id` and catalyst `event_id`.
  - Limit: covers merges through `merge_node_into` called directly, not through the registry-apply operator flow.
- Empty Phase 1 tables give the new shape, and Phase 1 tables with rows refuse the writable open and keep the rows: PROVED.
  - Evidence: `test_opening_a_phase_1_database_with_empty_claim_tables_gives_the_new_shape` and `test_opening_a_phase_1_database_whose_claim_tables_hold_rows_refuses_and_keeps_them` are both protected, were RED, and are now GREEN.
  - `schema._drop_empty_phase_1_claims` raises `LegacyClaimRowsError` naming the tables that hold rows and drops nothing. `OntologyDB.__init__` closes the connection on that error.
  - Limit: the witness checks the message only for the word "claim". A read-only open of an old-shape database is not covered.

Scope and duty verdict: scope HELD; duties HELD.
- Every changed file is in Frame's Include list with two exceptions. `src/stock_ontology/db/storage.py` (connection close on a failed schema init) and `tests/test_web_navigation.py` (fixture INSERT gains `company_id`) are each a few lines. Build records both as human-approved expansions. The approval is recorded in Build's Deviations, not in an amended Frame.
- The Invariants changed entries were all made:
  - `README.md:29` is rewritten.
  - The repoint guard in `docs/architecture/README.md` is renamed to the existing `test_merging_companies_or_themes_moves_their_theses_and_catalysts_to_the_survivor`.
  - `tests/test_db.py` membership tests are replaced, as Proof's supporting plan names.
  - `_DECLARED_KINDS` in `tests/test_worker.py` and the claim cases in `tests/test_ontology_mutations.py` are updated.
- Exclusions hold:
  - No route, `claims.js` call or store write sets `occurred`, `followed` or `event_id`. The only `event_id` write is the merge repoint.
  - `partials/section_theses.html` has no entry form.
  - There is no uniqueness rule on theme and company.
  - `pipeline.py`, `tests/test_architecture.py` and `docs/prototypes` are untouched (`git diff --stat 279a88b c357131` on those paths is empty).
- Reuse matches Frame: `ClaimStore`, `check_claim`/`claim_date`, `_apply_claim`, `POST /api/claims`, and `tests/test_claims.py` as owner.
- The constraint-capture duty is met. `README.md` gains a rule entry for reshaping `claim_*` tables only through `init_schema`'s explicit step, with `**Why:**` and `**Guarded by:**` naming the two Phase 1 tests, both of which exist.
- Limit: the scope check is by file list and targeted inspection, not a line-by-line review of the templates and locales.

Test homes:
- `tests/test_db.py`: schema CHECKs, all-or-none `add_theses`, cascade and merge repoint. This is the permanent owner of schema and store behavior, as Proof's supporting plan names.
- `tests/test_worker.py`: declared kinds and claim refusals. This is the owner of executor and kind registration.
- `tests/test_ontology_mutations.py`: one good and one bad case for each of the six claim kinds. This is the owner of per-kind mutation cases, as Frame names.
- `tests/test_i18n.py`: thesis rendering with polarity and verdict labels in six languages. This is the owner of locale coverage.
- `tests/test_web_navigation.py`: fixture INSERT only. It stays in its existing navigation owner and is human-approved.

Full gates: PASS.
- `uv run pytest -q`: 665 passed in 25.93s.
- `uv run pytest tests/test_claims.py -v`: 4 passed.
- `uv run ruff check src tests`: "All checks passed!".
- Limit: offline suite only, with no browser or deployed-database run.

Residual risks:
- The supporting unit tests in `tests/test_db.py`, `tests/test_worker.py`, `tests/test_ontology_mutations.py` and `tests/test_i18n.py` were written after the implementation and never observed RED. Build records this. The decisive claims rest on the protected witness, which was RED.
- A Phase 1 database that is opened only read-only (web app, CLI reads) before any writable worker open keeps the old shape, and the new views would fail against it. This is not covered by the witness.
- `claim.thesis.add` accepts only `candidate` or `in`, so `out` is reachable only through edit. This is consistent with the claim but not stated in Frame.
- Reshaping any deployed database whose Phase 1 tables hold rows, pushing `main`, and deploying stay human-owned.

Recommendation: ACCEPT
Packet: no further candidate work. The next action is the human's decision on merging, pushing and deploying, which this verdict does not authorize. If re-audit is needed after any change, rerun `uv run pytest tests/test_claims.py -v`, `uv run pytest -q` and `uv run ruff check src tests`, and confirm that `git hash-object tests/test_claims.py` still gives `0ff273547a54f96fcacbf2f2772421fb7343ebe3`.

## Revisions
