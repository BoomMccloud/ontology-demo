---
proposal_id: "ontology-cleanup"
state: ACCEPTED
witness: independent
candidate: "c558025 @ main checkout, branch ontology-cleanup"
---

# Proposal: Ontology cleanup before the front end and MCP

## Proposal

Drafted under `proposal-intake` from the requester's decisions of 2026-12-02. The human approves and owns this section.

### Intent

Make the ontology say each thing once, before the front end and MCP are built on it ("is it KISS and scalable?"):

1. Combine `ABOUT` and `RELATES_TO`, keeping `RELATES_TO`. It links an event or view to the entity or theme it concerns.
2. `event_type` is a bucket for typed events; meeting, earnings and news "is probably enough, we don't need fact". `catalyst` goes too: catalysts already live in the claim tables, as a thesis's belief about an event.
3. Drop the view type `channel_check` ("too specific right now"). Information that "can be publicly confirmed", such as government data with a source, is an `event:news`. Private information, such as a private channel, is an `event:meeting`.
4. "Stance and sentiment should be the same, keep sentiment." Drop the view facet `stance`.
5. Restart the local mock database from scratch and re-ingest the mock notes. All data is fake.

### Tentative primary claim

A note ingested into a fresh database produces only `RELATES_TO` links from its events and views to entities and themes, only `news`, `earnings` and `meeting` events, no `channel_check` views, and views carrying `sentiment` without `stance`.

### Why now

The requester is finishing step 1 (the ontology works with the desired workflow) and step 2 (it can be maintained and is scalable) before step 3 (the front end and MCP).

### Known constraints

- `SUPERSEDES` stays one relation, for view to view and event to event.
- A consensus view keeps its `status`.
- `sentiment` stays everywhere it is: events, views and edges.
- All data is fake. Start the local database from scratch rather than converting stored records.
- The production database is deleted and started fresh when this ships, with no backup. That is a separate human action, outside this pipeline.

### Non-goals

- Keeping the entity registry up to date (later).
- Changes to `SUPERSEDES` or consensus `status`.
- Sector hierarchy.

### Open choices

None stated.

## Frame

Candidate: `638ecce @ /Users/jasonbxu/Documents/GitHub/stock_ontology (branch ontology-cleanup)`

### Verified reality
- `uv run pytest -q` at `638ecce` — proves the suite was green before this change: 1812 passed; limit: offline fakes only, no live LLM.
- `src/stock_ontology/vocab.py:28-30,110-121,133-145,155-175` (`EventType`, `EVENT_TYPE`, `ViewType`, `VIEW_TYPE`, `STANCE`) — proves code's copy of the vocabularies holds `fact`, `catalyst`, `channel_check` and `stance`, and that `EVENT_TYPE.fallback` is `fact`; limit: the registry file carries its own copy, checked equal at load.
- `src/stock_ontology/models.py:290-300` (`ExtractedEvent.event_type`, `default="fact"`) and `src/stock_ontology/pipeline.py:178-181` (`IngestionPipeline._required_subtype`) — prove an event the model leaves untyped fails the write today ("event node is missing required facet 'event_type'"), so the note is refused after 3 attempts; the model default is never stored. Corrected after Proof observed it; limit: how often the model omits it is unknown (all data is fake).
- `src/stock_ontology/db/claims.py:28` (`_TRIGGER`) — proves only `news`, `earnings` and `meeting` that occurred can resolve a catalyst, so `fact` and `catalyst` events never do; limit: none.
- `src/stock_ontology/db/claims.py:30` — proves `channel_check` is one of the view types that can be claim evidence; limit: none.
- `src/stock_ontology/vocab.py:155-175,338-348` (`STANCE.aliases`, `fold_cautious_conviction`) and `vocab.py:176-185` (`SENTIMENT`, no aliases) — proves rating words (`buy`, `hold`, `sell`, `cautious`) are read into `stance` only, with `cautious` also setting low conviction; limit: none.
- `ontology_registry.json` relations `ABOUT` (event|view → entity|theme, `core`) and `RELATES_TO` (event|view → theme, `core`, alias `RELATED_TO`) — proves the two overlap on themes and share a traversal group; limit: none.
- `src/stock_ontology/db/storage.py:100-103,711,1348`, `src/stock_ontology/search.py`, `src/stock_ontology/llm/prompts.py:81-82,147,167`, `src/stock_ontology/agent.py:33-34,51,147` — prove `ABOUT` is named in edge ranking, the consensus link, the overview query, per-company sentiment overrides, the prompts and the chat agent; limit: grep-level, the Build reads each.
- `README.md:28,30` and `docs/prototypes/demo-data-model.md` — prove the docs and contract name `ABOUT`, `stance`, `channel_check`, `fact` and `catalyst`; limit: none.
- Read-only query of local `ontology.db` (2026-12-02) — proves 0 `ABOUT` edges point at a theme and 129 `RELATES_TO` edges do; limit: fake data.

### Final primary claim
- A note ingested into a fresh database produces only `RELATES_TO` links from its events and views to entities and themes, only `news`, `earnings` and `meeting` events, no `channel_check` views, and views carrying `sentiment` without `stance`.

### Routing
- Witness: `independent`
- Why: it changes which types and relations stored records may have, the extraction contract, and the claim graph's evidence and catalyst rules.
- Human-owned irreversible action: deleting and restarting the production `ontology.db` when this ships, and any merge or push.

### Decisive witness
- Layer: pipeline ingestion with the fake LLM client, plus registry load.
- Permanent owner: `tests/test_pipeline.py` and `tests/test_canonical_vocabulary.py`.
- Witness: a fake extraction naming `ABOUT`, `fact`, `catalyst`, `channel_check` and `stance: bullish` is ingested into a fresh database. The stored graph holds `RELATES_TO` edges to the entity and the theme, no `ABOUT` edge, no event outside `news|earnings|meeting` (an untyped event is stored as `news`), no `channel_check` view, and a view with `sentiment: positive` and no `stance`. Loading a registry file that still declares any removed member or relation is refused.

### Guardrail claims
- A rating word the model gives (`buy`, `hold`, `sell`, `cautious`) still lands, now in the view's `sentiment` (`cautious` still sets low conviction), instead of being lost.
- Per-company sentiment overrides, the consensus link and the overview keep working through `RELATES_TO` as they did through `ABOUT`.
- Only `news`, `earnings` and `meeting` events that occurred resolve a catalyst, as today.

### Supporting obligations
- `ontology_registry.json` and `vocab.py`: remove `fact`, `catalyst`, `channel_check`, `stance`, and the `ABOUT` relation; `RELATES_TO` goes to `entity|theme` with `ABOUT` as an alias; move the rating aliases to `sentiment`.
- `EVENT_TYPE.fallback` and `ExtractedEvent.event_type` default become `news`, the human's decision.
- `models.py`, `llm/prompts.py`, `agent.py`, `search.py`, `db/storage.py`, `db/claims.py`, `pipeline.py`, web views and templates, CLI, locales: follow the vocabulary.
- `docs/prototypes/demo-data-model.md`, `README.md`, `AGENTS.md`: update the contract and rules.
- Tests and `tests/fixtures/typed_registry_baseline_graph.json`: update to the new vocabulary.
- Restart the local mock `ontology.db` from scratch and re-ingest the mock notes through the worker (operator step after Audit; local only).

### Allowed scope
- Reuse: the registry and `Vocabulary` machinery in `vocab.py`, relation `aliases` in the registry (as `RELATED_TO` already uses), and the existing pipeline tests' fake LLM client.
- Cheaper alternative: removing the values from prompts only, leaving the vocabularies — rejected, because the claim is about what a fresh database can hold, and the registry would still accept them.
- Include: the paths under Supporting obligations; `README.md` (the required-facet entry, about line 176); the `suggestions.companies` review records in `ontology_registry.json`, whose `consensus_stance` follows the model field to `consensus_sentiment` (review records, not stored ontology rows).
- Exclude/protect: `SUPERSEDES` and consensus `status` (unchanged); dated relationship facets; the entity registry; production data; any data conversion of stored records; the prototype scripts and pages under `docs/prototypes/` other than `demo-data-model.md` (`theme_data.py`, `signal_data.py`, `validate_claim_connections.py` and the `.js`/`.html` files), left for the front-end step; unused CSS badge rules; a `stance` sent as a loose facet.

### Invariants changed
- `AGENTS.md` ("A catalyst's watched event … Facts, views and rumors are evidence and never do") — today: names facts as non-resolving evidence; after: facts are gone, views and rumors remain evidence.
- `README.md:28` — today: views include channel checks and carry `stance`; after: neither.
- `README.md:30` — today: lists `ABOUT` and per-company overrides on `ABOUT` edges; after: `RELATES_TO` carries them.
- `docs/prototypes/demo-data-model.md` (Nodes, Event types, View types, Relations) — today: `fact`, `catalyst`, `channel_check`, `stance`, `ABOUT`; after: removed, `RELATES_TO` to entity or theme.
- `tests/test_canonical_vocabulary.py`, `tests/test_vocab.py` — today: assert the old members and `stance` aliases; after: the new ones.
- `README.md:176` — today: never give a facet the registry requires an ingest fallback; after: the same, except an omitted `event_type`, stored as `news` (human decision 2026-12-03). An out-of-vocabulary `event_type` still regenerates.
- `docs/prototypes/demo-data-model.md` worked traces and `tests/test_claim_contract.py` records — today: a retail channel check is `view:channel_check`, and a consumer survey and a battery lab test are `event:fact`; after: the retail channel check is `event:meeting` (private), and the survey and the lab test are `event:news` (public, sourced), per the human's rule of 2026-12-03. As events they can be matched to a catalyst and raise questions, so the traces and their Needs review counts change to match.

### Decisions required
- None. Settled by the human on 2026-12-03:
  - An event the model gives no type becomes `news` (option a), so it can be matched to a catalyst once it occurred; a PM still picks the match.
  - After Build raised it: channel checks and data follow the Proposal's rule literally (option a). Private channel information is an `event:meeting`; publicly confirmable data, such as a survey or a lab test with a source, is an `event:news`. The worked traces change to match.
  - The other Build deviations were taken as the orchestrator proposed, without objection: fix the protected witness's note text in Proof, add the README exception, keep the suggestions rename, leave the prototype scripts for the front-end step.

## Proof

Candidate: `a561e38 @ /Users/jasonbxu/Documents/GitHub/stock_ontology (branch ontology-cleanup)`. This is one test-only commit on top of `1ba8bf2`, and its source tree is the first Build `9561bb3`. Every protected witness is GREEN on this tree. The RED for this proposal was observed earlier at `c8346d7` on source `666e8d5` (log `proof-red.log` below). This rerun observed RED again on the pre-Build source `666e8d5` for the fixed guardrail and the new witness.

**Protected witness**
- Primary claim: a fresh-database ingest of an old-vocabulary note stores only `RELATES_TO`, only `news|earnings|meeting` events, no `channel_check` view, and `sentiment` without `stance`. Owner: `tests/test_pipeline.py` / `test_a_note_in_the_old_vocabulary_stores_only_the_cleaned_ontology`. Unchanged from `c8346d7`.
  - Defect and boundary: the registry and vocab accepted `ABOUT`, `fact`, `catalyst`, `channel_check` and `stance`. Boundary: raw model JSON → `IngestionPipeline` with the shipped registry → stored nodes and edges.
  - Assertion: no `ABOUT` edge. Each note record has `RELATES_TO` to the company and the theme. No event type outside `news|earnings|meeting`. No `channel_check` view. No view has `stance`. The rumor's sentiment is `positive`. `report.errors == []`. Proves the primary claim.
  - Limit: one note with fake LLM and embeddings. It does not prove the prompts or pages stopped naming the removed values.
  - Status: GREEN on this tree. Was RED at `c8346d7`.
- Primary claim, untyped event (human decision 2026-12-03). Owner: `tests/test_pipeline.py` / `test_an_event_the_model_gives_no_type_is_stored_as_news`. Unchanged.
  - Defect and boundary: an omitted `event_type` made the note fail. Boundary: pipeline → stored node.
  - Assertion: the note ingests with no error, and the event is stored with `event_type == "news"`.
  - Limit: shipped registry only.
  - Status: GREEN on this tree. Was RED at `c8346d7`.
- Primary claim, registry refusal. Owner: `tests/test_canonical_vocabulary.py` / `test_loading_a_registry_that_still_declares_a_removed_member_or_relation_is_refused[event_type-fact|event_type-catalyst|view_type-channel_check|view-facet-stance|relation-ABOUT]`. Unchanged.
  - Defect and boundary: `load_registry` accepted a registry that declares removed items. Boundary: registry file → `load_registry`.
  - Assertion: a shipped-registry copy that declares one removed item again raises `ValueError`.
  - Limit: the error message is not checked.
  - Status: GREEN on this tree. Was RED (5× `DID NOT RAISE`) at `c8346d7`.
- Guardrail 1: a rating word lands in `sentiment`. Owner: `tests/test_canonical_vocabulary.py` / `test_a_rating_word_the_model_gives_lands_in_the_views_sentiment[Buy|outperform|hold|SELL|cautious]`. Unchanged.
  - Defect and boundary: rating aliases lived only on STANCE. Boundary: model answer → pipeline → stored view facets.
  - Assertion: the stored sentiment and conviction are positive/medium, positive/medium, neutral/medium, negative/medium and negative/low.
  - Limit: covers only a rating given in the `sentiment` key.
  - Status: GREEN on this tree. `hold` was never RED (it is a regression guard). The other four were RED at `c8346d7`.
- Guardrails 2 and 3: overrides, consensus link, overview and catalyst matching through `RELATES_TO`. Owner: `tests/test_pipeline.py` / `test_overrides_consensus_overview_and_catalyst_matching_work_through_relates_to`.
  - **Fixture defect fixed in this rerun:** `_ingest_clean` now writes the note text `"Acme note, 21 November 2026."` instead of `"Acme note."`. Before, the date rule (`dates.states_day`) dropped `event_date`, so the catalyst-match assertion could never pass. No assertion changed.
  - Defect and boundary: `RELATES_TO` to an entity was parked as pending, and readers queried `ABOUT`. Boundary: ingest → `get_entity_overview`, `query_entity_signals`, `search_ontology`, `get_entity_consensus` and `claims.trigger_events`.
  - Assertion: overview sentiment is (positive, negative). Signals and search find the event under each company's override. The consensus link is `["RELATES_TO"]`. `trigger_events(Acme, 2026-11-01..30) == [event]`.
  - Limit: no web-page rendering. The rule that only occurred `news`, `earnings` or `meeting` events resolve a catalyst ("as today") stays guarded by the existing `tests/test_claim_contract.py::test_only_an_eligible_event_matches_a_waiting_catalyst`, which has no RED.
  - Status: GREEN on this tree. RED on pre-Build source `666e8d5` with the dated note. All five parts failed, including the catalyst match `[]`, which is now caused by the missing `RELATES_TO` handling and not the date.
- Amended decision (human, 2026-12-03): a retail channel check is `event:meeting`, and a survey or lab test with a source is `event:news`. Either one, once occurred, can be matched to a catalyst. Owner: `tests/test_pipeline.py` / `test_a_channel_check_is_a_meeting_and_sourced_data_is_news_and_either_can_resolve_a_catalyst` (new).
  - Defect and boundary: the first Build typed these records as `view:analyst_report` in the contract traces, so they could not resolve a catalyst. Boundary: model answer → pipeline → stored event → `claims.trigger_events`.
  - Assertion: a dated retail check typed `meeting`, plus a sourced survey and a lab test typed `news`, all linked by `RELATES_TO` to Acme. All three are stored as event nodes with those types, and all three are returned by `trigger_events(Acme, 2026-11-01..30)`. Proves such records are catalyst-matchable events under the human's rule.
  - Limit: it does not prove the model chooses `meeting` or `news` for real text (prompt guidance for that exists at `llm/prompts.py:62,137`, but the fake LLM can't exercise it). It does not cover the contract doc or the trace records in `test_claim_contract.py`.
  - Status: **GREEN on arrival** on this tree. The first Build's types, prompt guidance and `RELATES_TO` matching already satisfy this rule at the production boundary. Its RED on `666e8d5` (`set() == {3 ids}`) comes from the `RELATES_TO` defect, not from the channel-check rule. So this witness is a regression guard for the decision, not RED proof of new behavior. The remaining work for the decision is in Build-owned fixtures and docs (see Supporting test plan).
- Protected paths:
  - `tests/test_pipeline.py`: the section headed "Ontology cleanup", from `_CLEAN_DAY` to the end of the file, including `_ingest_clean`.
  - `tests/test_canonical_vocabulary.py`: the section headed "Ontology cleanup", from `_SHIPPED_REGISTRY` to the end of the file.
- Protected revision: `a561e38`. Compare with `git diff a561e38 -- tests/test_pipeline.py tests/test_canonical_vocabulary.py`, limited to those sections. The only change from `c8346d7` is the note text above plus the new test.

**Red evidence**
- Original RED at `c8346d7` on source `666e8d5`:
  - Command: `uv run pytest -vv tests/test_pipeline.py tests/test_canonical_vocabulary.py -k "old_vocabulary or no_type or through_relates_to or removed_member or rating_word"`
  - Result: 12 failed, 1 passed (`hold`), all from missing behavior.
  - Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-pllycL/d1be9af4-e623-49ca-9abd-4c38d485f2f5/scratchpad/proof-red.log`
- This rerun, on pre-Build source `666e8d5`:
  - Setup: a temporary detached worktree, now removed, with `a561e38`'s `tests/test_pipeline.py` copied in. Run with `PYTHONPATH=<worktree>/src .venv/bin/python -m pytest -q tests/test_pipeline.py -k "through_relates_to or channel_check_is_a_meeting"`.
  - Result: 2 failed.
    - Guardrail: overview `(None, None)`, signals and search `(False, False)`, consensus link `None`, catalyst match `[]`.
    - New witness: `set() == {3 event ids}`.
  - Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-pllycL/d1be9af4-e623-49ca-9abd-4c38d485f2f5/scratchpad/proof2-prebuild-red.log`
- This rerun, on candidate `a561e38` (source = Build `9561bb3`):
  - Witness command: the `-k` command above plus `or channel_check_is_a_meeting`. Result: 14 passed. Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-pllycL/d1be9af4-e623-49ca-9abd-4c38d485f2f5/scratchpad/proof2-witness.log`
  - Full suite: `uv run pytest -q` → 1826 passed, 0 failed. Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-pllycL/d1be9af4-e623-49ca-9abd-4c38d485f2f5/scratchpad/proof2-full.log`
  - Lint: `uv run ruff check tests/test_pipeline.py` passed.
- The amended decision has no RED of its own at the production boundary. It is GREEN on arrival, as stated above. No other claim is proven unless its command above was observed RED.

**Supporting test plan**
- Contract trace records under the amended decision → Build: `tests/test_claim_contract.py`. Catches records still typed under the superseded choice.
  - `CHECK_T` becomes `meeting`, and `SURVEY` and `BATTERY` become `news`, replacing the first Build's `analyst_report`.
  - Trace 3 must be rewritten: the battery lab test is now an event that can be matched to `cat_battery`, not "a view can't resolve cat_battery".
  - Decide `CHECK`, `V_CUT` and `FACT` under the same rule.
  - The Trace 2 evidence and suggestion sets, and the Needs review counts, change to match.
- `docs/prototypes/demo-data-model.md` worked traces and their Needs review counts → Build (docs, no test owner). Same retyping. Catches the contract and the tests disagreeing.
- `README.md:176` exception ("except an omitted `event_type`, stored as `news`; an out-of-vocabulary `event_type` still regenerates") → Build (docs).
  - The behavior is testable and covered: omitted → `news` by `test_an_event_the_model_gives_no_type_is_stored_as_news`; unknown → None/regenerate by Build's `tests/test_vocab.py` checks.
  - The README wording itself is not testable, so it has no witness.
- Already done by the first Build, recorded so Audit can check them: vocab members, aliases and the `news` fallback (`tests/test_vocab.py`), and the schema and prompts naming only the new vocabulary (`tests/test_staged_extraction.py` / `tests/test_llm_router.py`).

## Build

Candidate: `c558025 @ /Users/jasonbxu/Documents/GitHub/stock_ontology, branch ontology-cleanup`

c558025 sits on top of `fd6e8fa`, and the source is the first Build `9561bb3` plus this rerun. Nothing was pushed or merged, the ledger was not edited, and `ontology.db` was not touched.

### Files changed

First Build, `9561bb3` (unchanged in this rerun):
- `ontology_registry.json`:
  - `ABOUT` is removed. `RELATES_TO` now links `event|view` to `entity|theme`, with aliases `ABOUT` and `RELATED_TO`.
  - `fact`, `catalyst`, `channel_check` and view `stance` are removed. The `event_type` fallback is `news`.
  - The rating aliases move to `sentiment`.
  - In the suggestion records, `consensus_stance` is renamed `consensus_sentiment`, as the human kept it.
  - Satisfies the primary claim and guardrail 1.
- `src/stock_ontology/vocab.py`: the same vocabulary changes. `STANCE` is gone, and `fold_cautious_conviction` now reads `sentiment`. Satisfies the primary claim and guardrail 1.
- `src/stock_ontology/registry.py`: a relation name or alias claimed twice is refused. The minimal registry folds `ABOUT` into `RELATES_TO`, and the suggestion field is renamed. Satisfies the registry-refusal claim.
- `src/stock_ontology/models.py`: `ExtractedEvent.event_type` defaults to `news`. There is no `stance` field, and `ConsensusSynthesis` carries `sentiment`. The stance-derived sentiment fallback is removed.
- `src/stock_ontology/pipeline.py`: an omitted event type is stored as `news`, and an unknown one still regenerates. Views and consensus no longer store `stance`.
- Readers now follow `RELATES_TO` and `sentiment`, and the `stance` search filter is removed (guardrails 2 and 3). Files: `src/stock_ontology/db/storage.py`, `db/claims.py`, `search.py`, `services/graph.py`, `audit.py`, `cli.py`, `agent.py`, `llm/prompts.py`, `web/{research,ontology,notes,search}/*.py`, and the templates.
- The six locale files changed consistently.
- `AGENTS.md` and `README.md` lines 27, 28 and 30 were updated. One README constraint was added: never declare a relation name or alias twice.
- `docs/prototypes/demo-data-model.md`: the Nodes, Event types, View types and Relations sections.
- Tests and `tests/fixtures/typed_registry_baseline_graph.json` follow the vocabulary.

This rerun, `c558025`:
- `tests/test_claim_contract.py`: the records are retyped under the human's rule of 2026-12-03, as listed under Invariants changed.
  - `CHECK_T`, `CHECK` and `V_CUT` (private channel or supplier information) become `meeting`.
  - `SURVEY` and `BATTERY` (sourced data) become `news`.
  - `FACT` stays `meeting` (a private measurement at a customer site).
  - Trace 3 is rewritten. The lab test is now offered in `cat_battery`'s match form and matched before the by date. After that it is never Past due, the prediction question is asked, and the thesis evidence is unchanged.
  - In `test_a_grade_is_asked_again_only_for_a_new_event_against_it`, the "new view against it, not asked" record is now `REPORT`. `CHECK` is an event now, so it would ask.
  - The Trace 2 evidence sets are unchanged and pass.
- `docs/prototypes/demo-data-model.md`, worked traces:
  - Records retyped: `ev_retail_check`, `ev_tsmc_ramp` and `ev_groq_channel` become `event:meeting`; `ev_cirp_survey` and `ev_battery_test` become `event:news`.
  - Needs review now opens with three items: Past due on `cat_battery`, plus a Prediction on `cat_holiday` under each of its two linked events. It becomes five once iOS event-match suggestions exist.
  - Trace 2: both events ask the prediction question, and neither asks again after one agreeing grade.
  - Trace 3: the lab test can resolve `cat_battery`. Eight events are eligible and three are already matched. The PM either matches it or chooses Did not occur.
- `README.md:176`: adds the exception the human approved. An omitted `event_type` is stored as `news`, and an out-of-vocabulary one still regenerates. `test_an_event_the_model_gives_no_type_is_stored_as_news` is added to the entry's Guarded by line.

### Unit evidence

- Builder-owned decisive witness: n/a. The route is `independent`, and RED is recorded in Proof (`proof-red.log` and `proof2-prebuild-red.log`).
- `uv run pytest -q tests/test_claim_contract.py tests/test_vocab.py`: GREEN, 181 passed. Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-pllycL/d1be9af4-e623-49ca-9abd-4c38d485f2f5/scratchpad/build2-unit.log`
  - After the records were first retyped, `test_claim_contract.py` failed 7 times, as expected: Trace 3's old "lab test can't be matched" refusal, and the re-ask test's `CHECK`, now an event. Both were then rewritten as described above.

### Green evidence

- Decisive witnesses: `uv run pytest -vv tests/test_pipeline.py tests/test_canonical_vocabulary.py -k "old_vocabulary or no_type or through_relates_to or removed_member or rating_word or channel_check_is_a_meeting"`: 14 passed. Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-pllycL/d1be9af4-e623-49ca-9abd-4c38d485f2f5/scratchpad/build2-witness.log`
- Protected witness integrity: `git diff --quiet a561e38 -- tests/test_pipeline.py tests/test_canonical_vocabulary.py` showed no difference.
- Gate: `uv run pytest -q`: 1826 passed. Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-pllycL/d1be9af4-e623-49ca-9abd-4c38d485f2f5/scratchpad/build2-green.log`
- Gate: `uv run ruff check src tests`: passed. Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-pllycL/d1be9af4-e623-49ca-9abd-4c38d485f2f5/scratchpad/build2-ruff.log`
- Not run, by instruction: rebuilding the local mock `ontology.db`. That is the operator step after Audit.

### Intervention record

- None. This is an ontology and contract cleanup with no user-facing outcome to measure.

### Deviations

- None blocking.
- Not verified:
  - The demo-data-model Needs review counts (three, then five) and "eight events eligible" were derived by hand from the contract's rules. No test counts them, and `validate_claim_connections.py` is out of scope and still uses the old types.
  - The doc renames `vw_retail_check`, `vw_tsmc_ramp` and `vw_groq_channel` to `ev_*`, because they are events now. The out-of-scope prototype files (`groq-run.json`, `*.js`, `*.html`) still use the old IDs and types, which the human left for the front-end step.

## Audit

Candidate: `c0d7a8e @ /Users/jasonbxu/Documents/GitHub/stock_ontology, branch ontology-cleanup` (code tree = `c558025`; `c0d7a8e` adds only the ledger's Build section; change = `git diff 1676e82...c0d7a8e`)

Independence: fresh-context — the auditing context had seen only the ledger, the repository, AGENTS.md/README.md and the candidate diff. It did not frame, prove or build this change.

Primary-claim verdict: PROVED — evidence: `tests/test_pipeline.py::test_a_note_in_the_old_vocabulary_stores_only_the_cleaned_ontology` takes raw model JSON that names `ABOUT`, `fact`, `catalyst`, `channel_check` and `stance` and runs it through `IngestionPipeline` with the shipped registry into a fresh DB. It asserts no `ABOUT` edge, `RELATES_TO` to both the entity and the theme, only `news|earnings|meeting` events, no `channel_check` view, no `stance`, and sentiment `positive`. `::test_an_event_the_model_gives_no_type_is_stored_as_news` covers the untyped-event decision. `tests/test_canonical_vocabulary.py::test_loading_a_registry_that_still_declares_a_removed_member_or_relation_is_refused[5 params]` covers the registry refusal. The RED is recorded in Proof at `c8346d7` on source `666e8d5` (12 failed, 1 passed). Protected sections: `git diff --stat a561e38 c0d7a8e -- tests/test_pipeline.py tests/test_canonical_vocabulary.py` is empty. I extracted the protected sections at `c8346d7` and at `a561e38` and diffed them. The only differences are the note text (`"Acme note."` → `"Acme note, 21 November 2026."`) and the added channel-check test, exactly as Proof states. No assertion was weakened. My witness run (command under Full gates) gave 15 passed. Limit: one fake-LLM note. The primary witness reaches a clean graph through regeneration: the second fake answer leaves out the removed-type items. So it proves what the store accepts, not what a real model emits. I did not re-run the RED myself; I relied on the Proof log paths and the protected-revision comparison.

Guardrail verdicts:
- A rating word lands in `sentiment` (`cautious` → low conviction): PROVED — evidence: `tests/test_canonical_vocabulary.py::test_a_rating_word_the_model_gives_lands_in_the_views_sentiment[Buy|outperform|hold|SELL|cautious]`, in a protected section that is unchanged since `c8346d7`. It was RED for 4 of the 5 params at `c8346d7`; `hold` is a regression guard. It passed in my run. Limit: only a rating given under the `sentiment` key. A rating the model puts in a `stance` key is ignored, not mapped (the primary witness shows `stance` is dropped).
- Overrides, consensus link and overview work through `RELATES_TO`: PROVED — evidence: `tests/test_pipeline.py::test_overrides_consensus_overview_and_catalyst_matching_work_through_relates_to` checks the overview sentiment, agent signals, web search, the consensus link `["RELATES_TO"]` and `trigger_events`. Proof records it RED on pre-Build `666e8d5` with the dated fixture (`proof2-prebuild-red.log`). It is unchanged since `a561e38` and passed in my run. Limit: no rendered web page is checked.
- Only occurred `news|earnings|meeting` events resolve a catalyst, as today: PROVED — evidence: `db/claims.py` `_TRIGGER` is unchanged; only `_RECORD`/`about_pairs` moved from `ABOUT` to `RELATES_TO`, and `_EXTERNAL_VIEW` dropped `channel_check`. Matching through `RELATES_TO` was RED, then GREEN, in the guardrail-2 test above and in `test_a_channel_check_is_a_meeting_and_sourced_data_is_news_and_either_can_resolve_a_catalyst`. The registry-refusal witness proves no other event type can exist. `tests/test_claim_contract.py::test_only_an_eligible_event_matches_a_waiting_catalyst` still refuses rumored, upcoming, undated, other-company and out-of-window events and views, and passed in my run. Limit: that contract test has no RED of its own, and Build amended it. `FACT` and `WATCH_EVENT` moved from refused to accepted because their types are now `meeting`/`news`, so the "wrong event type is refused" case is now vacuous rather than tested. This amendment is listed under Frame `Invariants changed` (line 105) and matches the human's 2026-12-03 decision. The channel-check witness was GREEN on arrival (a regression guard, as Proof says), not RED proof of new behaviour.

Scope and duty verdict: scope HELD; duties HELD — evidence:
- **Source changes:** limited to the Supporting-obligation paths: registry, vocab, models, pipeline, prompts, agent, search, storage, claims, CLI, web views and templates, locales.
- **`registry.py`:** its duplicate-name/alias refusal is needed for the `relation-ABOUT` refusal witness.
- **Prototype docs:** only `demo-data-model.md` changed under `docs/prototypes/`. `theme_data.py`, `signal_data.py`, `validate_claim_connections.py` and the `.js`/`.html` files are untouched, as Frame excluded.
- **`SUPERSEDES` and consensus `status`:** untouched.
- **`AGENTS.md`, `README.md:28/30/176`, `demo-data-model.md`, `test_vocab.py`, `test_canonical_vocabulary.py`, `test_claim_contract.py`:** all match `Invariants changed` entries.
- **`README.md:27` (event line):** not separately listed, but Supporting obligations ("README.md: update the contract and rules") cover it, and it follows the Proposal directly.
- **Other test edits** (e.g. `test_db.py`, `test_web_research.py`, `test_search_ontology_options.py`): spot-checked as vocabulary renames under the obligation "Tests … update to the new vocabulary". The two removed tests (`test_stance_canon_*`, `test_cautious_stance_*`) are `test_vocab.py` items listed under Invariants changed and are replaced by sentiment equivalents. Test count went from 612 to 618.
- **Constraint capture:** the new README entry ("never declare a relation name or alias twice") has **Why:** and **Guarded by:** `tests/test_canonical_vocabulary.py::test_loading_a_registry_that_still_declares_a_removed_member_or_relation_is_refused`, which exists. The README:176 exception adds the existing `test_an_event_the_model_gives_no_type_is_stored_as_news`.
- **Leftover vocabulary:** `git grep` for `stance|channel_check|'ABOUT'|fact` in `src` and the registry at `c558025` finds only the two `ABOUT` alias declarations.

Limit: the test diffs were spot-checked by pattern, not read line by line across all 34 files. The rule that `SUPPORTS` points only to a view or theme (AGENTS.md) is not respected by one fixture: `tests/test_search_ontology_options.py` now seeds `e_occ_a` as event→entity `SUPPORTS` (it was `RELATES_TO`) to keep a distinct second relation. This is a raw-seeded fixture and does not change behaviour.

Test homes:
- `tests/test_pipeline.py` — permanent owner for ingestion witnesses (primary claim, untyped event, guardrails 2/3, channel-check rule), as Frame named.
- `tests/test_canonical_vocabulary.py` — owner for registry/vocabulary load and rating aliases (registry refusal, guardrail 1), as Frame named.
- `tests/test_vocab.py` — vocabulary members and the `news` fallback.
- `tests/test_claim_contract.py` — the claim contract's records and traces, retyped per the human's rule.
- `tests/fixtures/typed_registry_baseline_graph.json` and the remaining amended test files — their existing owners, with vocabulary renames only.

Full gates: PASS
- `uv run pytest -q -p no:cacheprovider`: 1826 passed (log `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-pllycL/d1be9af4-e623-49ca-9abd-4c38d485f2f5/scratchpad/audit-full.log`).
- `uv run pytest -vv tests/test_pipeline.py tests/test_canonical_vocabulary.py tests/test_claim_contract.py -k "old_vocabulary or no_type or through_relates_to or removed_member or rating_word or channel_check_is_a_meeting or only_an_eligible_event"`: 15 passed (log `.../scratchpad/audit-witness.log`).
- `uv run ruff check src tests`: all checks passed (log `.../scratchpad/audit-ruff.log`).
- `git diff --stat a561e38 c0d7a8e -- tests/test_pipeline.py tests/test_canonical_vocabulary.py`: empty.

Limit: offline fake LLM only. No live provider, no `ontology.db` and no web rendering were exercised.

Residual risks:
- Prompt adherence is unproved. Nothing shows a real model now types channel checks as `meeting` and sourced data as `news`, or puts ratings in `sentiment` rather than a dropped `stance` key.
- The `demo-data-model.md` Needs review counts (three, then five) and "eight events eligible" were derived by hand. No test counts them.
- Out-of-scope prototype files (`validate_claim_connections.py`, `groq-run.json`, `*.js`, `*.html`) still use the old types and IDs (`vw_*`). They are left for the front-end step and will disagree with the contract until then.
- `git diff 1676e82...c0d7a8e` also carries `docs/proposals/claim-history.md` and `docs/proposals/epics/new-ontology-and-front-end.md` from `638ecce`, which predates Frame. This ledger does not cover them; a merge of the branch would ship them too.
- Two follow-ups after Audit remain human/operator actions: re-ingesting the local mock `ontology.db` from scratch, and deleting and restarting the production DB. Stored `ABOUT` edges in any existing DB are read as an alias, but stored `fact`/`catalyst`/`channel_check`/`stance` values are not converted, so an old DB would fail registry checks until it is rebuilt.

Recommendation: ACCEPT
Packet: No candidate change is required. Next are the human-owned steps, each needing its own authorization: merge/push of `ontology-cleanup`, then the local mock `ontology.db` rebuild through the worker, then the production DB reset. Before merging, the human should decide whether the pre-Frame drafts `docs/proposals/claim-history.md` and `docs/proposals/epics/new-ontology-and-front-end.md` belong on this branch.

## Revisions
