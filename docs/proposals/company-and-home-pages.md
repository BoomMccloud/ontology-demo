---
proposal_id: "company-and-home-pages"
state: BUILT
witness: builder
candidate: "git tree 61f7546d @ worktree/company-and-home-pages, uncommitted on f6eb4cc"
---

# Proposal: Company Page and Home Page

## Proposal

Status: approved by the requester on 2026-12-03, with the recommendation in each open choice. This starts Phase 2 of [New Ontology and Front End](epics/new-ontology-and-front-end.md). By choice 1, this ledger now covers the company page only. Home gets its own ledger after this one, and choices 2 to 4 carry over to it.

### Intent

Start Phase 2 with the company page and the Home page. Build the front end in the real app to use the new ontology, as the requester put it: "build the FE to use this new ontology". The design is the Signal prototype. Updating the prototype itself for the cleaned ontology is skipped.

### Tentative primary claim

A PM opens a company or Home in the real app and sees what the new ontology and claim records hold for it.

### Why now

Phase 1, the ontology, is done with the cleanup merged on 2026-12-03. The requester's order is ontology first, then the front end.

### Known constraints

Stated by the requester:

- Built in the real app, on the new ontology.
- The company page first, read only. Said on 2026-11-30.

### Non-goals

- Updating the Signal prototype's loader and labels for the cleaned ontology.

### Open choices

Settled by the requester on 2026-12-03 by taking each recommendation.

1. **One proposal or two?** The company page and Home could ship separately. Recommended: two, company page first, since it only reads and Home asks questions.
2. **What does Home ask while claim history is on hold?** Claim history would lock a matched prediction and let a PM change the match. Building Home first means its questions may change later. Recommended: build Home on today's rules and revisit when claim history is decided.
3. **Today's date on demo data.** The app judges "past due" against the real date, and the demo records are dated in 2027, so Home on demo data shows nothing past due. Recommended: a date setting for demo and test data only.
4. **One question per catalyst, or per event?** The contract's Home asks a catalyst's question once for each linked event. The thesis page today asks once per catalyst. Recommended: follow the contract.

## Frame

Candidate: `3b6d63d @ worktree/company-and-home-pages` (branch `proposal/company-and-home-pages`, clean tree)

### Verified reality
- `uv run pytest -q` at 3b6d63d: 1826 passed in 94.57s. Proves the suites that judge this change were green before it started. Limit: says nothing about the sections this change adds.
- `src/stock_ontology/web/research/routes.py:59-74` `entity_page` opens the graph read-only, calls `build_entity_context`, adds `consensus_stale`, and renders `entity.html`. Proves the company page is `/entity/{id}`, a read-only GET whose only data step is the view model. Limit: `entity.html` is shared by every entity type, not only companies.
- `src/stock_ontology/web/templates/entity.html` includes, in order: header, company, person and consensus cards, generic facets, `section_theses`, `section_themes`, `section_numbers`, `section_events`, `section_views`, `section_related_entities`, and an Ask link. Proves what the page shows today. Limit: the page has no House view and no consensus evidence list.
- `partials/facet_consensus_card.html` shows the active consensus `sentiment`, `support_strength`, `conviction`, summary, `as_of`, pillars, a stale note, and earlier consensus versions. Proves the market consensus header, pillars and earlier versions in the design already exist. Limit: it doesn't list the records that SUPPORT or CONTRADICT the consensus.
- `src/stock_ontology/db/storage.py:1340` `get_entity_consensus` picks the active `view:consensus` through `RELATES_TO`. `storage.py:1390` `get_entity_overview` collects events and views from incident edges, with sentiment from `resolve_item_sentiment` (`models.py:54`: company edge override first, then the node). Proves the page already reads the cleaned ontology (`RELATES_TO` only, no `stance`). Limit: `storage.py:1195` `get_incident_edges` is the only existing reader of a consensus node's SUPPORTS and CONTRADICTS edges, and the entity page doesn't call it.
- `src/stock_ontology/db/claims.py:61,91` `company_theses` returns each thesis with its catalysts and its `claim_evidence` rows (`polarity` supports/contradicts; catalyst `polarity` support/detract, `schema.py:195,218`). `web/research/views.py:924` `_company_thesis_rows` maps them to `CompanyThesisRow` with `CatalystRow`s. Proves every input to the House view ring and grid is already loaded on the page. Limit: nothing counts evidence by record or by side today.
- `partials/section_theses.html` lists each thesis with its theme, status, sentiment, reason, New evidence and catalysts, and links to `/thesis/{id}`. It is included only by `entity.html`. Proves the House view grid can extend this table. Limit: it has no Evidence for, Evidence against or Predictions graded columns.
- `grep` for question, queue and waiting in `web/research/views.py` finds no question queue (only `past_due` labels on catalysts). Proves the design's To do section has no app code behind it. Limit: questions belong to Home (Proposal choices 2 to 4).
- Design, `docs/prototypes/ontolog-signal.html:725-737` `companies()`: Market consensus (sentiment chip, three lines, link to a consensus page `consPage` at :631 with a date line of SUPPORTS and CONTRADICTS records and each record's links to our theses), House view ring (`donut` at :676: distinct records linked to theses that aren't rejected, by stored sentiment) linking to a grid (`housePage` at :668: thesis, sentiment, status, evidence against, evidence for, predictions graded), To do, Theses with Add thesis, Events and views, Related companies by theme. Proves what the design shows. Limit: prototype styling and sub-page navigation aren't part of the contract.
- `docs/prototypes/demo-data-model.md` Part 3: the Company page reads the header, themes and peers, Market consensus, House view, Signals (`RELATES_TO` events and views, undated last, including `pm_view`) and Numbers. The House view ring counts records with a C6 link to theses that aren't rejected, once each, by `sentiment`. Evidence for and against counts C6 links by record ("a link that supports a detracting outcome counts against"). Predictions graded counts `followed != open`. The consensus page lists every SUPPORTS and CONTRADICTS record except `pm_view`, with its C6 links to our theses. Proves the counting rules. Limit: it doesn't say whether "sentiment" means the record's own or the company edge override.
- `tests/test_web_research.py:372` `test_entity_page_templates_only_see_presentation_models` and `docs/architecture/web.md:29-52` require the entity page context to hold only frozen dataclasses, with no template reading `facets`. Proves the permanent owner and the contract the new rows must follow. Limit: none.
- `tests/test_i18n.py:47` checks that every locale (`en, es, fr, ja, ko, zh`) has the same keys and placeholders. Proves new fixed labels must go into all six. Limit: none.

### Final primary claim
- On `/entity/{company_id}`, read only, a PM sees, beside what the page shows today:
  1. A House view summary: the distinct records linked through `claim_evidence` to the company's theses that aren't rejected, counted once each by sentiment (positive, negative, mixed, neutral, no sentiment stored).
  2. For each thesis: Evidence for, Evidence against and Predictions graded (n of m), counted by the contract's rules.
  3. Under Market consensus: every record that SUPPORTS or CONTRADICTS the active consensus (no `pm_view`), each with its date, its type, a link to its row, and any link it has to our theses or predictions.
  4. An empty state wherever a section has nothing.

  Every value comes from a stored record or is computed from one, and keeps its record `id`.

### Routing
- Witness: `builder`
- Why: it adds read-only view-model rows and template sections to one GET page. A mistake breaks only that page's rendering and reverts with the commit. It writes nothing, adds no job, and crosses no service, storage, auth or payment boundary.
- Human-owned irreversible action: merging the candidate into `main`, and any deploy to the production server.

### Decisive witness
- Layer: web view model plus rendered page, run offline through FastAPI `TestClient` and `build_entity_context` on a seeded read-only test database (no live LLM).
- Permanent owner: `tests/test_web_research.py`
- Witness: a new test seeds one company with:
  - an active consensus with a SUPPORTS edge from an event, a CONTRADICTS edge from a view, and a SUPPORTS edge from a `pm_view`;
  - two theses, one open and one rejected, with thesis-level evidence, a support catalyst and a detract catalyst carrying evidence (including a link that supports the detract catalyst), one graded catalyst, and one record linked to both theses.

  It asserts that:
  - the ring counts each record once, by sentiment, and counts no record that is reachable only through the rejected thesis;
  - each thesis row shows the expected for, against and graded counts, with the detract-catalyst support counted against;
  - the consensus evidence list shows the event and the view with their record ids and their links to our theses, and leaves out the `pm_view`;
  - a company with no thesis and no consensus shows the empty states;
  - `build_entity_context` still returns only dataclasses.

### Guardrail claims
- Everything the entity page shows today (header, consensus card, theses, themes, numbers, events, views, related entities) still renders as before for companies, people and other entities. The existing `test_entity_page_templates_only_see_presentation_models` and the theme and thesis page tests still pass unchanged.
- The page still opens the database read-only and issues no write or job. `GET /entity/{id}` leaves the claim tables and job queue unchanged.

### Supporting obligations
- New frozen dataclasses in `web/research/views.py`:
  - a House view summary (sentiment, count);
  - consensus evidence rows (id, name, date, node and view or event type, side, sentiment, source, links to our theses and catalysts);
  - for/against/graded fields on `CompanyThesisRow`.

  All are built from data `company_theses` and `get_incident_edges` already return, with no new query in `db/`.
- Record sentiment for the ring uses the same resolution the page's event and view rows use (`resolve_item_sentiment`: company `RELATES_TO` override, then the node), so one record shows one sentiment on the page.
- Evidence for and against are counted by distinct `node_id` per side:
  - thesis-level `supports` counts for and `contradicts` counts against;
  - on a `support` catalyst the same;
  - on a `detract` catalyst the sides flip.
- Unit-test candidate: the counting helper on a thesis with mixed thesis-level and catalyst-level links.
- New fixed labels go into all six locale files.
- One line in `docs/architecture/web.md` names the new presentation models.

### Allowed scope
- Reuse:
  - `build_entity_context` and `_company_thesis_rows` (`web/research/views.py`), `section_theses.html` and `facet_consensus_card.html` (or one new partial each, included from `entity.html`);
  - `ClaimStore.company_theses` and `GraphStore.get_incident_edges` as readers;
  - `tests/test_web_research.py` as owner.
- Cheaper alternative: the cheapest one is the one framed. These sections go on the existing page, in the app's current style:
  - House view as a sentiment count list in place of an SVG ring;
  - grid columns added to the existing theses table in place of a separate House view page;
  - consensus evidence as a list under the consensus card in place of a separate page with a date-line chart.

  Separate sub-pages would add navigation and routes that the claim doesn't need, and a Signal restyle would change the look and layout without an explicit yes.
- Include:
  - `src/stock_ontology/web/research/views.py`;
  - `src/stock_ontology/web/templates/entity.html`, `partials/section_theses.html`, `partials/facet_consensus_card.html`, or new partials for House view and consensus evidence;
  - `src/stock_ontology/locales/*.json`;
  - `tests/test_web_research.py`;
  - `docs/architecture/web.md` (one line).
- Exclude/protect:
  - Every write: Add thesis, answering, linking and status changes stay on the thesis and theme pages.
  - To do and question queues, which belong to the Home ledger under choices 2 to 4.
  - Favorites, which live in the browser and not in the ontology.
  - Buy or Sell, which nothing stores.
  - Signal styling, SVG ring, date-line chart, and separate consensus or House view routes.
  - The prototype's Related companies by theme with their theses: not in the contract's company page query, which the existing themes and peers sections already meet.
  - Merging Events and Views into one list.
  - The rumor author accuracy line.
  - Which pillar a record supports (edges point to the whole consensus).
  - What caused a consensus change (not stored).
  - Any change to `db/`, `ontology_registry.json`, the schema, the worker, consensus synthesis (step 1.5), the prototype files, `ontology.db`, or any server.
  - The existing test `test_entity_page_templates_only_see_presentation_models` must pass unchanged.

### Invariants changed
- None.

### Decisions required
- None.

## Proof

Builder route: the decisive witness Frame names in `tests/test_web_research.py` is deferred to Build, which writes it before the code and records its RED.

## Build

Candidate: git tree `61f7546d62a1582c13a977521dfce03f7809e7bf` = HEAD `f6eb4cc` plus the uncommitted `src/`, `tests/` and `docs/architecture/` changes @ worktree/company-and-home-pages (branch `proposal/company-and-home-pages`). Built with a throwaway index: `git read-tree HEAD`, `git add -A -- src tests docs/architecture`, `git write-tree`.

### Files changed

- `tests/test_web_research.py`:
  - Adds the decisive witness `test_the_company_page_counts_house_view_evidence_and_lists_consensus_evidence`, and the unit test `test_evidence_sides_count_each_record_once_per_side_and_flip_on_a_detracting_prediction` for the counting helper on a thesis with links at both the thesis and the catalyst level.
  - Audit R1 revision: the witness gives the open thesis unequal counts. It adds one record, `evt_guide` (positive news event, no company edge), linked to the open thesis as `supports`, so the open thesis is 3 for and 2 against. Assertions updated to match: House view positive 3 (was 2), open thesis counts `(3, 2, 1, 2)` (was `(2, 2, 1, 2)`), rendered cell `data-evidence-for>3` (was 2). The rendered `data-evidence-against>2` assertion is unchanged and now tells the two columns apart. No other assertion changed.
- `src/stock_ontology/web/research/views.py` (unchanged in this revision):
  - Three frozen dataclasses: `HouseViewCount`, `ConsensusEvidenceLink` and `ConsensusEvidenceRow`.
  - Four fields on `CompanyThesisRow`: `evidence_for`, `evidence_against`, `graded` and `predictions`.
  - Four helpers: `_evidence_sides` counts distinct records per side and flips the sides on a `detract` catalyst; `_record_sentiments` takes the overview's `effective_sentiment` (company edge first, then the node); `_house_view` counts each record once, skipping theses with status `reject`, in the order positive, negative, mixed, neutral, none; `_consensus_evidence` lists incoming SUPPORTS and CONTRADICTS edges from events and views to the active consensus, leaves out `pm_view`, sorts newest first with undated records last, and attaches each record's `claim_evidence` links.
  - `_company_thesis_rows` now takes the theses and nodes that `build_entity_context` loads once.
  - Everything is read from `company_theses` and `get_incident_edges`, with no new query in `db/`. Primary claims 1 to 3.
- `src/stock_ontology/web/templates/partials/section_house_view.html` and `partials/section_consensus_evidence.html` (new): companies only, each with its own empty state. Primary claims 1, 3 and 4.
- `src/stock_ontology/web/templates/entity.html`: includes the two new partials after the overview and before the theses.
- `src/stock_ontology/web/templates/partials/section_theses.html`: adds Evidence for, Evidence against and Predictions graded ("n of m"). Primary claim 2.
- `src/stock_ontology/locales/{en,es,fr,ja,ko,zh}.json`: 14 fixed labels in every locale. Supports and contradicts reuse the existing `thesis.evidence_*` keys.
- `docs/architecture/web.md`: one line naming the new presentation models.
- No production code changed in this revision. No README constraint entry: no durable constraint beyond the tests.

### Unit evidence

- Builder-owned decisive witness: `uv run pytest -q tests/test_web_research.py::test_the_company_page_counts_house_view_evidence_and_lists_consensus_evidence`
  - RED (first build): 1 failed with `ImportError` (`HouseViewCount` and `ConsensusEvidenceLink` don't exist in `web/research/views.py`), the expected missing behavior. Log: scratchpad `build/red.log`.
  - RED (R1, swapped cells): in a scratch copy of the worktree with `{{ row.evidence_for }}` and `{{ row.evidence_against }}` swapped in `partials/section_theses.html`, the same command gives 1 failed at `assert '<td class="mono" data-evidence-for>3</td>' in open_row`. Log: scratchpad `build-r1/swap-red.log`.
- `uv run pytest -q tests/test_web_research.py::test_evidence_sides_count_each_record_once_per_side_and_flip_on_a_detracting_prediction`: GREEN. No separate RED, since it was written after `_evidence_sides` and the decisive witness's RED covered that behavior.

### Green evidence

- Decisive witness, same command, on the candidate: 1 passed. It asserts:
  - House view: positive 3, negative 1, no sentiment 1. A record on both theses counts once, a record reachable only through the rejected thesis isn't counted, and a company edge override wins over the node's sentiment.
  - Per thesis: open thesis for 3, against 2, graded 1 of 2 (support on the detract catalyst counts against); rejected thesis 1, 1, 0 of 0. The rendered open row shows for 3, against 2 and "1 of 2".
  - Consensus evidence lists the event and the view with ids, dates, kinds and thesis links, and leaves out the `pm_view`.
  - A company with no thesis and no consensus shows both empty states; a person shows neither section.
  - Every list is dataclasses and `raw_facet_paths` is empty.
  - `GET /entity/{id}` leaves `claim_theses`, `claim_catalysts`, `claim_evidence` and `jobs` unchanged.
- Gate: `uv run pytest -q`: 1828 passed.
- Gate: `uv run ruff check .`: all checks passed.
- Gate: `uv run pyright`, as in `.github/workflows/checks.yml`: 0 errors.
- `git diff --stat HEAD -- tests`: additions only, so no existing line of `tests/test_web_research.py` was removed.
- Earlier render check, TestClient on `seed_web_db`: `/entity/ent_nvda` and `/entity/ent_tsmc` in en and ja returned 200. On that seed `ent_nvda` has no theses, so it shows the House view empty state and no theses table; the witness's own fixture covers the populated cases. Not rerun in R1, since no production code changed.
- Orchestrator recheck: the `src` and `docs/architecture` trees equal the first build's tree `d862ba16`, so only `tests/test_web_research.py` changed (7 insertions, 3 deletions). `uv run pytest -q tests/test_web_research.py`: 14 passed.

### Intervention record

- None: a read-only display change with no user-facing outcome to measure.

### Deviations

- None.
- Note: the existing theses table is still hidden for a company with no theses, as before. For that company the empty state appears in the House view section.
- Not addressed, outside the Packet and left for triage: the Audit's residual risks, including the unwitnessed `direction != "incoming"` filter in `_consensus_evidence`.

## Audit

Candidate: `git tree 4cf42452139ed383933e3af3a679182495fa9e27` = HEAD `8ae4524` plus the uncommitted `src/`, `tests/` and `docs/architecture/` changes @ worktree/company-and-home-pages (branch `proposal/company-and-home-pages`). The same code over `0bfddcb` gives tree `d862ba163a5443f1c750fc964b77425a2234ad18`, Build's candidate. `git diff 0bfddcb HEAD` touches only the ledger.

Independence: fresh-context. A subagent that wrote none of the proposal, tests or code, and saw only the orchestrator's brief, the ledger, the skills and the repository.

Primary-claim verdict: UNPROVED for part 2 as rendered. Parts 1, 3 and 4 are PROVED.
- Evidence: the decisive witness passes on the candidate, and the candidate tests run against HEAD's source fail RED (2 failed, 12 passed). In a scratch copy these single-point defects each turned the tests red: dropping the detract flip, counting the rejected thesis, keeping `pm_view`, node sentiment in place of the edge override, counting every prediction as graded, no dedupe in the House view, SUPPORTS only, dropping thesis links, a null date, removing either empty state, the House view on every entity, and removing the row anchor.
- Limit: swapping `{{ row.evidence_against }}` and `{{ row.evidence_for }}` in `partials/section_theses.html` survived. The rendered check uses theses with equal for and against counts (2 and 2, 1 and 1), so the PM-facing for and against cells aren't proved. The view-model counts are.

Guardrail verdicts:
- Existing entity page content still renders for companies, people and other entities: PROVED. The test diff only adds lines, `test_entity_page_templates_only_see_presentation_models` and the theme and thesis page tests are unchanged and pass, the full suite passes, the new partials are gated on `is_company`, and the witness asserts a person page shows neither section. Limit: the theses table gains three columns by design.
- The page stays read-only and issues no write or job: PROVED. The witness compares `claim_theses`, `claim_catalysts`, `claim_evidence` and `jobs` before and after `GET /entity/ent_nvda`. `routes.py` is unchanged, and the helpers call only `company_theses` and `get_incident_edges`.

Scope and duty verdict: scope HELD; duties HELD. Every changed file is in Frame's Include list. Nothing changed in `db/`, the registry, schema, worker, prototypes or `routes.py`. No new routes, SVG or Signal styling. No README invariant or existing test changed. 14 labels are in all six locales and `tests/test_i18n.py` passes. No README constraint is needed, since the detract rule lives in the contract (`docs/prototypes/demo-data-model.md:146,256`) and the unit test guards it. Limit: reuse and smallest scope judged by reading.

Test homes: `tests/test_web_research.py`, the permanent owner Frame named, holds the decisive witness and `test_evidence_sides_count_each_record_once_per_side_and_flip_on_a_detracting_prediction`.

Full gates: PASS. `uv sync --locked` ok; `uv run pytest -q` 1828 passed; `uv run pyright` 0 errors; `uv run ruff check .` passed. TestClient on `seed_web_db`: `/entity/ent_nvda` in en and ja returned 200 with two consensus evidence rows; `/entity/ent_tsmc` returned 200 with both empty states. Limit: no browser screenshot, and all data is simulated.

Residual risks:
- `_consensus_evidence`'s `item["direction"] != "incoming"` filter is unwitnessed. An outgoing SUPPORTS or CONTRADICTS edge from a consensus to another view would be listed as evidence.
- Build's render note overstates its check: on `seed_web_db`, `ent_nvda` has no theses, so it shows the House view empty state, no theses table and "-" for thesis links. The witness's own fixture covers those cases.
- English enum labels render raw (`view`, `analyst_report`, `news`), as in the existing events and views sections.
- On the consensus list, a link to a detracting prediction shows the raw link polarity with "Prediction: <outcome>", not the flipped side. It matches the stored record but could be misread.
- `#node-<id>` anchors resolve only if the record also appears in the page's events or views.

Recommendation: REVISE
Packet: make the witness tell Evidence for from Evidence against in the rendered theses row. In `tests/test_web_research.py::test_the_company_page_counts_house_view_evidence_and_lists_consensus_evidence`, give the open thesis unequal for and against counts, and update the view-model and rendered assertions to match. Change no production code. Re-audit evidence: the witness goes red when the two cells in `partials/section_theses.html` are swapped and green on the candidate; `uv run pytest -q` and `uv run pyright` still pass; a refreshed candidate tree identity.

## Revisions

None.
