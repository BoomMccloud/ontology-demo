---
proposal_id: "home-page"
state: BUILT
witness: independent
candidate: "git tree eb64ceba @ worktree/home-page, uncommitted on 0621ab8"
---

# Proposal: Home Page

## Proposal

Status: approved by the requester on 2026-12-03, with the recommendation in both open choices: Home lists each question and the PM answers it on the thesis page, and all three sections ship now. This is the second half of Phase 2's start in [New Ontology and Front End](epics/new-ontology-and-front-end.md). The company page came first, in [company-and-home-pages](company-and-home-pages.md), whose choices 2 to 4 carry over here.

### Intent

Build the Home page in the real app on the new ontology. The requester asked to "start phase 2 with the company page and home page". The design is the Signal prototype.

### Tentative primary claim

A PM opens Home in the real app and sees what needs their judgment, what new evidence arrived, and what is coming up.

### Why now

The company page is merged. The requester's order is the company page, then Home.

### Known constraints

Settled by the requester on 2026-12-03:

- Built in the real app, on the new ontology.
- Home is built on today's rules while claim history is on hold, and revisited when claim history is decided.
- A date setting for demo and test data only, so demo records dated in 2027 can show as past due.
- Follow the contract: a catalyst's question is asked once for each linked event, not once per catalyst.

### Non-goals

- Updating the Signal prototype's loader and labels.
- Claim history.

### Open choices

Settled by the requester on 2026-12-03 by taking each recommendation.

1. **Where does a PM answer a question?** Example: Home asks "Is iOS 20.3 the event we watch for?" on the Apple Bull thesis.
   - A. On Home, with the same buttons and the same stored result as the thesis page. The PM clears the list without leaving it.
   - B. Home lists the question, and the PM answers it on the thesis page.

   Recommended: B first. Home stays read only, like the company page, and answering keeps one home on the thesis page. The cost is a click per question, which is slower than the design. A can follow.
2. **All three sections now, or Needs review first?** Recommended: all three. New evidence and Coming up only read and list what's already stored.

## Frame

Candidate: `076ad73 @ worktree/home-page` (branch `proposal/home-page`, clean tree)

### Verified reality
- `uv run pytest -q` at 076ad73: 1828 passed in 104.40s. `uv run pyright`: 0 errors. Proves the suites and the type gate that judge this change were green before it started. Limit: says nothing about the sections this change adds.
- `src/stock_ontology/web/research/routes.py:35-41` `home` opens the graph read-only, calls `build_home_context` and renders `home.html`. `views.py:147-165` `build_home_context` returns stats, companies, themes and search options. `templates/home.html` shows an intro, a Companies table and a Themes table. Proves Home is `/`, a read-only GET with no question, evidence or date list today. Limit: none.
- `views.py:899-914` `_catalyst_rows` computes `past_due` (Waiting and `by_date < today`) and `past_settle_by` (occurred, Waiting prediction, `settle_by < today`) from `today = datetime.now(UTC)` at :902. The thesis, theme and company pages all use it (`tests/test_claims.py:292` checks they agree). Proves the "date passed" rules exist once and read the real clock inline. Limit: no setting can change that day.
- `views.py:1066-1086` `_with_actions` gives each catalyst on the thesis page:
  - `matches` (`ClaimStore.match_events`, `db/claims.py:131`);
  - `did_not_occur` (Undecided and `past_due`);
  - `grades` and `grade_by_hand`;
  - `grade_again` (Undecided, graded, a `suggested` event link against `AGREES[followed]`).

  `thesis.html:202-243` renders these as forms only when `claim_actions` is on. Proves the thesis page already offers the answer to every question Home can raise (questions.md 2 to 7). Limit: the page shows no question wording, only the actions.
- `db/claims.py:96` `open_theses(company_ids)` returns every Undecided thesis with its catalysts and evidence. `claims.py:61-80` `_whole` attaches the evidence rows (`basis`, `polarity`, `catalyst_id`). `views.py:877` `_claim_nodes` loads the linked nodes. `views.py:872` `_record_date` gives an event's `event_date` or a view's `as_of`. Proves every input to the three sections is already readable without a new query in `db/`. Limit: `claim_evidence` has no timestamp (`db/schema.py:214-221`), so "dated in the last 30 days" can only mean the record's own date.
- `db/storage.py:1195` `get_incident_edges` is used by `_consensus_evidence` (`views.py:1002`) to read incoming SUPPORTS and CONTRADICTS. Proves the rule "a rumor shows what backs or contradicts it" can be read the same way. Limit: none.
- `src/stock_ontology/worker.py:822-823`: `claim.event.did_not_occur` is refused unless `now[:10] > by_date`, where `now` is the worker clock. `worker.py:276` defaults that clock to `datetime.now(UTC)`. The clock also times leases and stamps `created_at` and `updated_at`. `cli.py:98-103` `_worker` passes no clock. `docs/prototypes/signal_mock.py:110-127` injects one only while it loads mock data. Proves that with demo records in 2027, the thesis page would offer Did not occur (once the page date is set) and the worker would refuse it. Limit: freezing the whole worker clock would break lease timing.
- `src/stock_ontology/config.py:132-175,255-410` `Settings` and `from_env` read `ONTOLOGY_DB`, `ONTOLOGY_DATA_DIR` and `APP_LANGUAGE` from the environment. A bad `APP_LANGUAGE` raises `ValueError` (`tests/test_i18n.py:169`). `.env.example` lists the settings. `web/app.py:110-158` `/api/health` reports settings such as `default_language`. Proves where a date setting belongs, how a bad value is refused, and where an operator can see it. Limit: the production server's `.env` wasn't read (no server access).
- Contract, `docs/prototypes/demo-data-model.md`:
  - :277-279 define Home's three sections:
    - Needs review: questions.md on Undecided theses, grouped by event, passed dates last;
    - New evidence: `suggested` C6 on an Undecided thesis or its outcome, record dated in the last 30 days, no question on that outcome, one row per record, a rumor shows what backs or contradicts it;
    - Coming up: the next 30 days of `by_date` of a Waiting event and `settle_by` of a Waiting prediction whose event occurred, on Undecided theses.
  - :168-186 say Event match is raised only for a suggested record, event-match suggestions aren't built, and each linked event is its own question.
  - :417 decision 15 says Home has these three sections and Recently changed is in the left nav.

  Proves the queries. Limit: it doesn't order event groups, so newest event first is taken as the cheapest.
- `docs/prototypes/questions.md` lists questions 1 to 7 with the state that asks each. Proves the fixed wording and the conditions. Limit: question 1 (Event match) needs a suggested C4 record, which nothing stores.
- Design, `docs/prototypes/ontolog-signal.html:510-562`:
  - `queue` shows event headings with one line per question, a right-hand answer card, and passed dates last;
  - `newEvidence` and `coming` have no buttons, and each row opens its thesis;
  - `coming` merges rows with the same company and text;
  - `home` has a date line, a filter bar and a Recently changed link.

  `desktop-demo-journey.md` Journey 1 has four questions, two of them Event match. Proves what the design shows. Limit: the answer card, toast and Undo belong to choice A, which wasn't chosen.
- `tests/test_web_research.py:156` caps `<a>` tags in Home's main area at 25 for a fixture with no theses. `:226` checks the Themes table. `tests/test_web.py:27` checks the Home shell. `tests/test_i18n.py:47` requires the same keys in `en, es, fr, ja, ko, zh`. Proves the existing Home and label guards. Limit: none.
- `tests/test_claim_contract.py:544-575` checks past due on the page, and that Did not occur is refused on the by date and allowed after it, through an injected worker clock. Proves the permanent owner of the worker date rule. Limit: it doesn't cover a setting.

### Final primary claim
- On `/`, read only, a PM sees three sections above what Home shows today:
  1. Needs review. These questions are asked only on Undecided theses, using questions.md's wording and states:
     - 2 and 3: Past due, with or without an eligible event from `match_events`.
     - 4: a new event is linked to the prediction. Asked once for each `suggested` event link on the catalyst.
     - 5: the settle by date has passed and no new event is linked.
     - 6 and 7: a new event disagrees with the grade. Asked once for each such event.

     Event-raised questions sit under a heading for their event node (companies, event type, date, name). Date questions come last, one row per catalyst. Each line shows its question, the catalyst's event or outcome, its polarity and thesis, and links to `/thesis/{id}`. A count of waiting questions sits beside the heading.
  2. New evidence: one row per record. Each row has the record's date, type and name, and every Undecided thesis or outcome it bears on, with its polarity and a link to that thesis. A rumor also lists the records that back or contradict it.
  3. Coming up: one row per catalyst for each `by_date` or `settle_by` in the next 30 days. Each row has the date, its label (By or Settle by), the company, the event or outcome text, polarity, and a link to the thesis.
  4. An empty state wherever a section has nothing.

  "Today" is the real UTC day unless a demo and test date setting is set. When it is, Home, the thesis, company and theme pages, and the worker's Did not occur check all use that day. Every value comes from a stored record or is computed from one, and keeps its record `id`.

### Routing
- Witness: `independent`
- Why: the date setting changes when the worker accepts `claim.event.did_not_occur`, a write to stored claim rows, and it crosses config, web and worker. The Home sections alone would be contained.
- Human-owned irreversible action: merging the candidate into `main`, and any deploy to the production server. Setting the date in any server's environment is also the human's call.

### Decisive witness
- Layer: web view model and rendered page through FastAPI `TestClient` on a seeded test database, plus worker claim jobs through the `_Desk` harness. Offline, with a fake LLM.
- Permanent owner: `tests/test_web_research.py` (Home) and `tests/test_claim_contract.py` (the date rule).
- Witness:
  - Home test, with the date set to a fixed day `D`. Seed two companies with:
    - an Undecided thesis whose catalysts are in each state: past due with and without an eligible event; occurred with two `suggested` event links and one view link; past settle by with no link; graded with an event against the grade; Waiting with a `by_date` inside 30 days; occurred with a `settle_by` inside 30 days; one beyond 30 days;
    - a settled thesis with the same states;
    - thesis-level `suggested` links dated inside and outside 30 days, including a `view:rumor` with an incoming SUPPORTS edge.

    It asserts that:
    - Needs review lists exactly the expected questions, with two for the catalyst that has two linked events, under their event headings and with date questions last;
    - the settled thesis raises nothing, and no Event match question appears;
    - New evidence has one row per record, leaves out links on an outcome with a question and records older than 30 days, and shows the rumor's backer;
    - Coming up lists exactly the in-window dates on Undecided theses;
    - every row links `/thesis/{id}`, and the page holds no `data-claim-kind` form;
    - the same database with the setting unset uses the real day.
  - Date-rule test. With the setting at a day after a catalyst's `by_date`, the thesis page offers Did not occur and a worker built from those settings accepts it. With the setting unset, the same `by_date` in the future is refused, as today.

### Guardrail claims
- With the date setting unset, every page and every worker job behaves as it does at 076ad73. The existing suite, `test_claim_contract.py` and `test_claims.py:292` included, passes unchanged.
- Home keeps its intro, Companies and Themes tables, and the existing Home tests pass unchanged. `GET /` still opens the database read-only and changes no claim row and queues no job.
- The setting can't be set by accident:
  - it is read only from its own environment variable and is unset by default;
  - a value that isn't an ISO day fails `Settings.from_env`;
  - `/api/health` reports it (null when unset);
  - it appears in no deploy file, workflow or uncommented `.env.example` line.

### Supporting obligations
- `Settings` gets an optional day (proposed `ONTOLOGY_TODAY`, ISO `YYYY-MM-DD`, default unset) and one helper that returns that day or the real UTC day. Unit-test candidates: unset, set, and invalid.
- `_catalyst_rows` takes `today` from that helper instead of `datetime.now` at `views.py:902`. `build_home_context`, `build_thesis_context`, `build_entity_context` and `build_theme_context` get it from `shell.settings` through their routes.
- In the worker, only the Did not occur check at `worker.py:822` uses the helper's day. Timestamps and leases keep the worker clock. An injected clock still wins when the setting is unset, so `test_claim_contract.py` keeps working.
- Home's questions are derived from the same `CatalystRow` plus `_with_actions` fields the thesis page uses (`past_due`, `matches`, `past_settle_by`, evidence `basis` and `polarity`, `AGREES`), so a question on Home always has its answer on the thesis page. Unit-test candidate: one catalyst in each state gives its question number or none.
- New frozen dataclasses for a question line, an event group, a New evidence row with its targets and rumor backers, and a Coming up row. The Home context holds only these.
- Undecided theses are read with `ClaimStore.open_theses` over the company IDs Home already loads. Rumor backers come from `get_incident_edges`. No change to `db/`.
- The wording of questions 2 to 7, the section names, labels and empty states go into all six locale files.
- One line in `docs/architecture/web.md` names the Home models and the date setting. One line in `.env.example`, commented out and marked demo and test only, names the setting.

### Allowed scope
- Reuse:
  - `_catalyst_rows`, `_with_actions`, `_claim_nodes`, `_record_date`, `_source_citation` and `AGREES` (`web/research/views.py`, `services/processing.py`);
  - `ClaimStore.open_theses`, `match_events` and `GraphStore.get_incident_edges` as readers;
  - `home.html`, extended with new sections or partials;
  - `Settings.from_env` for the setting;
  - the `_Desk` harness and `tests/test_web_research.py` as owners.
- Cheaper alternative rejected: a date setting read by the web pages only. The thesis page would then offer Did not occur on a demo past-due question and the worker would refuse it, which breaks choice B (the PM answers on the thesis page) and Journey 1 step 4. Also rejected: freezing the whole worker clock, which would break leases and stamp every write with the demo day. Otherwise the sections are the cheapest form, in the app's current style: lists with links, no answer card, no Signal restyle.
- Include:
  - `src/stock_ontology/config.py`;
  - `src/stock_ontology/worker.py` (the Did not occur check only);
  - `src/stock_ontology/web/research/views.py` and `routes.py`;
  - `src/stock_ontology/web/app.py` (health field);
  - `src/stock_ontology/web/templates/home.html` and new partials;
  - `src/stock_ontology/locales/*.json`;
  - `tests/test_web_research.py`, `tests/test_claim_contract.py` (new tests only), and a settings test in `tests/test_i18n.py` or a new one beside it;
  - `docs/architecture/web.md`;
  - `.env.example`.
- Exclude/protect:
  - Every write on Home: answering stays on the thesis page (choice B). No answer card, buttons, hover states, toast, Undo or Next item.
  - Event match (question 1): no C4 suggestion is stored, so the design's two iOS questions don't appear.
  - Recently changed (left nav, decision 15, epic 2.6), the type filter bar, and the design's "Due in 30 days" and "We disagree" tabs.
  - The date line under the Home title.
  - The rumor author's accuracy line, which isn't in the contract's New evidence query.
  - Merging Coming up rows across theses as the design does. One row per catalyst keeps each thesis's link.
  - The views listed under a prediction question, which stay on the thesis page.
  - Signal styling, and removing the existing Home tables (no layout change without the requester's yes).
  - Any change to `db/`, `ontology_registry.json`, the schema, worker timestamps or leases, the prototype files or loaders (non-goal), `ontology.db`, or any server or deploy file.
  - Claim history (non-goal).

### Invariants changed
- `tests/test_claim_contract.py:6-7` (module docstring). Today: "Page dates use the real day". After: page dates use the real day unless the demo and test date setting is set, then that day.
- `tests/test_claim_contract.py:32-33` (module docstring). Today: days are the worker clock's, and a date has passed on the day after it. After: the same, except that Did not occur reads the date setting when set. Timestamps stay the worker clock's.

### Decisions required
- None.

Choices made inside the contract's rules, for the requester to override: questions 6 and 7 are also asked once per linked event; event groups are ordered newest event first; Coming up has one row per catalyst instead of merging rows across theses; and Home keeps its current intro and the Companies and Themes tables.

## Proof

Candidate: `157b601 @ worktree/home-page` (branch `proposal/home-page`). RED was observed on that commit's source tree with only the two witness files below changed. No product code was changed. The witnesses are committed in the commit after `157b601`, which adds only them and this section.

**Protected witness**
- Primary claim (Home's three sections, read only, on the demo or real day): `tests/test_web_research.py` / `test_home_lists_what_needs_review_new_evidence_and_what_is_coming_up`
  - Defect and boundary: `GET /` has no Needs review, New evidence or Coming up section, and nothing reads a day setting. Crosses environment, `Settings.from_env`, the app, `ClaimStore` reads and the rendered page.
  - Setup: seeds its own database with two companies and claim rows written through `ClaimStore`, as the company page test does, and starts the app through `Settings.from_env` with `ONTOLOGY_TODAY=2027-03-15`.
  - Assertions:
    - Before any thesis exists, the three sections (`id="home-needs-review"`, `"home-new-evidence"`, `"home-coming-up"`) appear in that order above the Companies and Themes tables, each with `data-home-empty`.
    - After seeding, `GET /` changes no claim row and queues no job. The main area has no `data-claim-kind` form. Nothing from the settled thesis appears, nor from the catalyst whose dates are beyond the window.
    - Needs review shows `data-question-count="7"` and no question 1. Event-raised questions: exactly two question 4 lines for the catalyst with two suggested events (its suggested view raises nothing), one question 6 and one question 7, each under its own `data-event-group`; one event raises two questions. Date questions: exactly 2, 3 and 5, after every event group. Every line holds questions.md's English wording and the thesis statement, and links `/thesis/{id}`.
    - New evidence has exactly one `data-new-evidence` row each for three records: the thesis-level link that is also on a second Undecided thesis, with both thesis links and no settled-thesis link; the rumor, with name and date and its SUPPORTS and CONTRADICTS records as `data-rumor-link` / `data-side`; and a view on an outcome that has no question. Records older than 30 days, confirmed links, links only on the settled thesis and links on an outcome with a question are left out.
    - Coming up has exactly the Waiting event's `by_date` (2027-03-25) and the occurred, Waiting prediction's `settle_by` (2027-04-01), each linking its thesis. A Waiting event's `settle_by`, a graded prediction's `settle_by` and dates beyond 30 days are left out.
    - With the setting unset, the sections equal those rendered with the setting at the real UTC day.
  - Limits: no check of polarity or record-type labels, event-group order, Coming up order, the exact 30-day boundary days, or any language but English.
- Guardrail and date rule (pages and the worker's Did not occur check use the setting; unset behaves as before): `tests/test_claim_contract.py` / `test_the_demo_day_dates_the_pages_and_the_did_not_occur_check`
  - Defect and boundary: `_catalyst_rows` reads `datetime.now` and `worker.py:822` reads the worker clock, so no setting reaches either. Crosses environment, config, web and worker through the `_Desk` harness, with a fake LLM and an injected clock.
  - Assertions: unset, with by date 2999-06-30, the row isn't past due, no Did not occur form is offered, and the job is refused with no claim row changed. With `ONTOLOGY_TODAY=2999-07-01`, the catalyst tag has `data-past-due`, the form is offered, the worker accepts the job, the row becomes `did_not_occur`, and `updated_at` is still the worker clock's day. With the setting equal to the by date, no form is offered and the job is refused.
  - Limit: leases aren't checked directly.
- Guardrail (the setting can't be set by accident): `tests/test_claim_contract.py` / `test_the_demo_day_is_set_only_on_purpose_and_health_reports_it`
  - Defect and boundary: `from_env` ignores the variable and `/api/health` has no field for it. Crosses environment, config and the health API.
  - Assertions: `/api/health` returns `"today": null` unset and `"2999-07-01"` set. `Settings.from_env` raises a `ValueError` naming `ONTOLOGY_TODAY` for `tomorrow`, `2999-13-01`, `2999-7-1`, `2999-07-01T00:00:00` and `07/01/2999`. `deploy.sh`, `.deploy.env.example` and `.github/workflows/*` never name it, and any `.env.example` line naming it is commented out.
  - Limit: the production server's `.env` isn't checked.
- Unchanged-behaviour guardrail: the existing suite, `test_claim_contract.py` and `tests/test_claims.py:292` must pass unchanged. Its witness is the full-suite run in Build and Audit, plus the unset branches above.
- Interface the witnesses fix:
  - `ONTOLOGY_TODAY`, an ISO `YYYY-MM-DD` day read by `Settings.from_env`. The tests don't depend on a `Settings` field name. `/api/health` reports it under `today`.
  - Home markup: section ids `home-needs-review`, `home-new-evidence`, `home-coming-up`, with `data-home-empty` in an empty section. Needs review: `data-question-count`; `data-event-group` on each event heading; question lines carry `data-question`, `data-catalyst-id` and, when raised by an event, `data-event-id`. New evidence rows carry `data-new-evidence`; a rumor's records carry `data-rumor-link` and `data-side`. Coming up rows carry `data-coming-up` and `data-date-kind` (`by_date` or `settle_by`).
- Protected paths: `tests/test_web_research.py` and `tests/test_claim_contract.py`. Build may edit only the `test_claim_contract.py` module docstring lines Frame lists under Invariants changed (6-7 and 32-33), and no assertion, fixture or helper.
- Protected revision: blob `e242c7bb56724c5cb0a8b172c5d0833b8723d33c` (`tests/test_web_research.py`) and blob `4c724246b9948508549be895120cd4ed0c4eb379` (`tests/test_claim_contract.py`).

**Red evidence**
- `uv run pytest tests/test_web_research.py::test_home_lists_what_needs_review_new_evidence_and_what_is_coming_up tests/test_claim_contract.py::test_the_demo_day_dates_the_pages_and_the_did_not_occur_check tests/test_claim_contract.py::test_the_demo_day_is_set_only_on_purpose_and_health_reports_it -q`: 3 failed.
  - Home: `AssertionError: Home has no home-needs-review section`.
  - Date rule: `assert 'data-past-due' in '<tr data-catalyst-id=... data-occurred="open" data-followed="open">'`. The unset branch passed first, including the refused job.
  - Health: `assert 'missing' == None` for `today`.
  - The orchestrator reran the same command and saw the same three failures.
- None is an import, setup or fixture error. A scratch run fixed the views clock at 2027-03-15 and confirmed each seeded catalyst was in its intended state. `uv run pytest tests/test_web_research.py tests/test_claim_contract.py -q`: 3 failed and 53 passed, so every existing test in both owners still passes. `uv run ruff check` on both files is clean.

**Supporting test plan**
- `Settings` day helper (unset gives the real UTC day; set gives that day; invalid fails) → Build: a settings test in `tests/test_i18n.py` or a new file beside it.
- Question derivation (one catalyst in each state gives question 2 to 7 or none, from the same `CatalystRow` and `_with_actions` fields as the thesis page) → Build: a new unit test in `tests/test_web_research.py`, without changing a protected test.
- Home context holds only the new frozen dataclasses (`raw_facet_paths(ctx) == []`) → Build: a new test in `tests/test_web_research.py`.
- New locale keys in `en, es, fr, ja, ko, zh` → the existing key-parity test `tests/test_i18n.py:47`, unchanged.
- The existing Home link cap (`tests/test_web_research.py:156`, 25 `<a>` tags on a fixture with no theses) stays green; empty sections add no links past it.

## Build

Candidate: git tree `eb64ceba89cce722149d8892170240b2e9114a7c` = HEAD `0621ab8` plus the uncommitted changes, from a throwaway index (`git read-tree HEAD`, `git add -A -- src tests docs .env.example README.md`, `git write-tree`) @ worktree/home-page (branch `proposal/home-page`). Against the audited tree `39cf5b4`, only `README.md`, `docs/proposals/home-page.md`, `tests/test_claim_contract.py` and `tests/test_web_research.py` differ, so no production code changed in this revision.

Revision R1 answers the Audit REVISE Packet: a test that the company and theme pages use the set day, a test that pins the 30-day window edges, and a README constraint entry for the shared-day rule.

### Files changed

- `src/stock_ontology/config.py`: `Settings.today`, an optional day, unset by default. `from_env` reads `ONTOLOGY_TODAY` as strict `YYYY-MM-DD`; blank counts as unset, and any other value raises `ValueError` naming `ONTOLOGY_TODAY`. `Settings.current_day(clock_day=None)` returns the setting when set, otherwise the clock day passed in, otherwise the real UTC day.
- `src/stock_ontology/worker.py`: only the Did not occur check changed, to `self.settings.current_day(now[:10])`. Timestamps and leases keep the worker clock, and with the setting unset an injected clock still decides.
- `src/stock_ontology/web/app.py`: `/api/health` reports `today` (null when unset).
- `src/stock_ontology/web/research/views.py`: `_catalyst_rows` takes `today` in place of `datetime.now`; the Home, thesis, entity and theme context builders take `today` (real UTC day by default); new frozen models `HomeQuestion`, `HomeEventGroup`, `NewEvidenceTarget`, `RumorLink`, `NewEvidenceRow`, `ComingUpRow`; `_home_questions` derives questions 2 to 7 from the thesis page's `CatalystRow` and `_with_actions` fields; `_home_claims` builds the three sections over `ClaimStore.open_theses`, with rumor backers from `get_incident_edges`. Nothing in `db/` changed.
- `src/stock_ontology/web/research/routes.py`: the Home, entity, theme and thesis routes pass `settings.current_day()`.
- `src/stock_ontology/web/templates/home.html` and new `partials/home_claims.html`: the three sections above the existing tables, each with an empty state, in the app's classes, with no forms or buttons and every row linking `/thesis/{id}`.
- `src/stock_ontology/locales/{en,es,fr,ja,ko,zh}.json`: 17 new `home.*` keys each.
- `tests/test_web_research.py`: three new tests after the protected one, with no existing line changed: `test_each_catalyst_state_raises_its_one_home_question_from_the_thesis_page_fields`, `test_home_context_holds_only_prepared_rows_and_keeps_the_page_on_an_empty_database`, and R1's `test_home_windows_hold_today_and_thirty_days_either_way_and_not_thirty_one`. The last, with `ONTOLOGY_TODAY=2027-03-15`, seeds by and settle by dates at today, plus 30 and plus 31, and records dated today, minus 30 and minus 31, and asserts Coming up holds exactly the today and plus-30 rows and New evidence exactly the today and minus-30 records.
- `tests/test_claim_contract.py`: the allowed docstring lines (6-7 and 33, now 33-34), plus R1's appended `test_the_demo_day_dates_the_company_and_theme_pages`. Unset, `/entity/{NVIDIA}` and `/theme/{theme}` show no "Waiting · Past due" for a by date of 2999-06-30; with `ONTOLOGY_TODAY=2999-07-01` each shows it once. No assertion, fixture or helper changed.
- `tests/test_i18n.py`: `test_settings_today_is_unset_by_default_and_only_an_iso_day`.
- `docs/architecture/web.md`: one entry naming the Home models, the partial, `Settings.current_day()` and `ONTOLOGY_TODAY`.
- `.env.example`: two commented lines, demo and test only, with `# ONTOLOGY_TODAY=2027-03-15`.
- `README.md` (R1): one Web UI Constraints entry. Decide whether a claim date has passed, on any page or in any worker check, only from `Settings.current_day()`, never `datetime.now` or the worker clock; timestamps and leases keep the worker clock. **Why:** names proposal `home-page`, 2026-12-03. **Guarded by:** `tests/test_claim_contract.py::test_the_demo_day_dates_the_pages_and_the_did_not_occur_check` and `::test_the_demo_day_dates_the_company_and_theme_pages`.

Protected witnesses: at HEAD `0621ab8` both blobs equal Proof's (`e242c7bb` and `4c724246`). Against Proof's blobs, `tests/test_web_research.py` is +133, -0, only after line 1284, and `tests/test_claim_contract.py` is +24, -3: the two allowed docstring passages and 20 lines appended after line 1498.

### Unit evidence

- First build's supporting tests were written after the implementation, so no RED was observed for them. GREEN: `uv run pytest tests/test_web_research.py tests/test_i18n.py -k "home_question or home_context or settings_today" -q`: 3 passed.
- R1 RED, in a scratch copy with its own venv (the real files were never edited), one mutation at a time with the file restored after each: `test_the_demo_day_dates_the_company_and_theme_pages` failed with `today=settings.current_day()` removed from the entity route, and again from the theme route. `test_home_windows_hold_today_and_thirty_days_either_way_and_not_thirty_one` failed for each of eight mutations: `HOME_WINDOW_DAYS` at 29 and at 31, and each of the six window comparisons made exclusive. Log: scratchpad `red.log`. After restoring, both passed.
- R1 GREEN on the candidate: `uv run pytest -q tests/test_claim_contract.py::test_the_demo_day_dates_the_company_and_theme_pages tests/test_web_research.py::test_home_windows_hold_today_and_thirty_days_either_way_and_not_thirty_one`: 2 passed.

### Green evidence

- Decisive witnesses and R1 tests: 5 passed.
- Gate: `uv run pytest -q`: 1836 passed (1834 plus the 2 R1 tests).
- Gate: `uv run ruff check .`: all checks passed.
- Gate: `uv run pyright`: 0 errors, 0 warnings.
- First build's render check still applies, since production code is unchanged: with `ONTOLOGY_TODAY=2027-03-15`, empty states above "Browse by Company" before any thesis, then question 4 under its event group and question 2 under "Dates passed", the rumor with its backer, and "2027-03-25 By".
- Orchestrator recheck: tree `eb64ceba`; `src`, `.env.example` and `docs/architecture` equal the audited tree; `uv run pytest -q tests/test_claim_contract.py tests/test_web_research.py`: 60 passed.
- Not verified: the production server's `.env`, other languages on screen, a real browser, and leases directly.

### Intervention record

- None. Merging, deploying and setting `ONTOLOGY_TODAY` on any server are the human's decisions.

### Deviations

- None. No new test exposed a production defect, so no production code changed in R1.
- Choices inside Frame, noted for Audit: a catalyst's link is left out of New evidence when that catalyst raises any Home question (in practice questions 4 to 7); New evidence covers today minus 30 through today and Coming up today through today plus 30, both inclusive and now pinned; event groups are newest first, and date questions and Coming up are ordered by date.

## Audit

Candidate: `git tree 39cf5b4cd4260ed20bfb41c94f2c6ec48bb19347 @ worktree/home-page` (branch `proposal/home-page`): HEAD `79817db` plus the uncommitted changes, from a throwaway index (`git read-tree HEAD`, `git add -A -- src tests docs .env.example`, `git write-tree`). `git diff --stat fb2e65af 39cf5b4` differs only in `docs/proposals/home-page.md`, so the source is Build's tree. `55330e7..79817db` changes only the ledger.

Independence: fresh-context. This context wrote none of the proposal, Proof, tests or code, and saw the orchestrator's brief (which named the probes to try), the ledger, the skills and the repository.

Primary-claim verdict: UNPROVED.
- Evidence: the protected Home witness passes. In a scratch copy, the tests caught Home using the real day instead of the setting, question 4 on a graded prediction, settled theses leaking in, links on an outcome with a question in New evidence, and question 6 or 7 raised by an agreeing event. A TestClient render of `/` with `ONTOLOGY_TODAY=2027-03-15` showed Needs review count 2, New evidence and Coming up filled, the Browse tables present and no `data-claim-kind` form, and the thesis page offered Did not occur. Unset, the count was 1 with empty states and no Did not occur form.
- Two parts of the claim have no witness:
  1. The company and theme pages using the set day. Removing `today=settings.current_day()` from the entity route or the theme route in `web/research/routes.py` fails no test.
  2. The 30-day windows. `HOME_WINDOW_DAYS` at 29 or 31, exclusive bounds on `by_date` or `settle_by`, and an exclusive New evidence start all pass every test. The tests only bound the window to between 17 and 76 days.
- Limit: reversed event-group order and `past_due` in place of `did_not_occur` also survive, but those are Proof's declared limits, not the claim.

Guardrail verdicts:
- Unset setting behaves as at 076ad73: PROVED. `uv run pytest -q` 1834 passed, `tests/test_claims.py` unchanged, and `tests/test_claim_contract.py` differs from Proof's blob only in its docstring. Making `current_day` ignore the worker clock while unset fails `test_a_passed_date_only_asks_and_did_not_occur_needs_it`. Making Did not occur ignore the setting, or stamping the demo day on Did not occur or every claim job, fails the date-rule witness. Limit: leases aren't checked directly.
- Home keeps its intro and tables, stays read only and queues no job: PROVED. The witness compares claim and job tables, checks the Browse tables and section order, and finds no `data-claim-kind` form. Limit: the intro is checked only by the unchanged template.
- The setting can't be set by accident: PROVED. The guard test fails if unset falls back to a default day, if health reports null, or if the strict format check is removed. `ONTOLOGY_TODAY` appears only in config, tests, docs and one commented `.env.example` line. Limit: the production server's `.env` wasn't read.

Scope and duty verdict: scope HELD; duties VIOLATED.
- Every changed path is in Frame's Include list. The worker diff is the one Did not occur line, nothing under `db/` changed, the six locales each add 17 `home.*` keys only, and the `web.md` and `.env.example` duties are met. `tests/test_web_research.py` only adds lines after 1284, and `tests/test_claim_contract.py` changes only the allowed docstring lines.
- VIOLATED: no constraint-capture entry for the durable rule behind Frame's rejected alternative: every past-date check on a page and in the worker reads `Settings.current_day()`, while timestamps and leases keep the worker clock. A later page or job using `datetime.now` or the worker clock would offer an answer the worker refuses under a demo day. Build recorded it only in `docs/architecture/web.md`, with no entry carrying **Why:** and **Guarded by:** in `README.md` or `docs/architecture/README.md`.

Test homes: `tests/test_web_research.py` (two new tests after the protected one), `tests/test_i18n.py` (`test_settings_today_is_unset_by_default_and_only_an_iso_day`), and `tests/test_claim_contract.py` (docstring only).

Full gates: PASS. `uv run pytest -q` 1834 passed; `uv run pyright` 0 errors; `uv run ruff check .` passed; `uv lock --check` consistent. Limit: CI itself didn't run.

Residual risks:
- Event-group and Coming up order are untested.
- Only English wording is checked on screen.
- Question 4 assumes every suggested link is one the thesis page can grade. A link seeded directly through `ClaimStore` could raise a question the thesis page can't answer.
- Leases under a set day weren't checked directly.

Recommendation: REVISE
Packet: rerun Build, keeping both protected blobs as they are apart from what's already allowed.
1. Add one new test (appended to `tests/test_claim_contract.py` or `tests/test_web_research.py`) that sets `ONTOLOGY_TODAY` to the day after a catalyst's by date and shows `/entity/{company}` and `/theme/{theme}` mark it past due, shows that unset they don't, and is seen RED when `today=settings.current_day()` is removed from the entity route and from the theme route.
2. Add one test fixing the window edges, seen RED with `HOME_WINDOW_DAYS` at 29 and at 31 and with each comparison made exclusive: Coming up includes today and today plus 30 and excludes today plus 31; New evidence includes today minus 30 and excludes today minus 31.
3. Add a constraint entry under `README.md` Web UI Constraints, or in `docs/architecture/README.md` beside the worker claim rules, stating the shared-day rule, with **Why:** naming proposal `home-page` and **Guarded by:** naming `tests/test_claim_contract.py::test_the_demo_day_dates_the_pages_and_the_did_not_occur_check` and the new test from step 1.

Re-audit needs: the new candidate tree, RED results for the new tests, both blob diffs against Proof, and `uv run pytest -q` plus `uv run pyright`.

## Revisions

None.
