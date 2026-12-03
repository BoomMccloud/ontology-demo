---
proposal_id: "ontology-cleanup"
state: BUILT
witness: independent
candidate: "9561bb3 @ main checkout, branch ontology-cleanup"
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
- `src/stock_ontology/models.py:290-300` (`ExtractedEvent.event_type`, `default="fact"`) — proves an event the model leaves untyped is stored as `fact` today; limit: how often the model omits it is unknown (all data is fake).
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
- Include: the paths under Supporting obligations.
- Exclude/protect: `SUPERSEDES` and consensus `status` (unchanged); dated relationship facets; the entity registry; production data; any data conversion of stored records.

### Invariants changed
- `AGENTS.md` ("A catalyst's watched event … Facts, views and rumors are evidence and never do") — today: names facts as non-resolving evidence; after: facts are gone, views and rumors remain evidence.
- `README.md:28` — today: views include channel checks and carry `stance`; after: neither.
- `README.md:30` — today: lists `ABOUT` and per-company overrides on `ABOUT` edges; after: `RELATES_TO` carries them.
- `docs/prototypes/demo-data-model.md` (Nodes, Event types, View types, Relations) — today: `fact`, `catalyst`, `channel_check`, `stance`, `ABOUT`; after: removed, `RELATES_TO` to entity or theme.
- `tests/test_canonical_vocabulary.py`, `tests/test_vocab.py` — today: assert the old members and `stance` aliases; after: the new ones.

### Decisions required
- None. Settled by the human on 2026-12-03: an event the model gives no type becomes `news` (option a), so it can be matched to a catalyst once it occurred; a PM still picks the match.

## Proof

Candidate: `c8346d7 @ /Users/jasonbxu/Documents/GitHub/stock_ontology (branch ontology-cleanup)` (witness tests on top of source tree 666e8d5; RED observed on that tree)

**Protected witness**
- Primary claim (a fresh-database ingest of an old-vocabulary note stores only RELATES_TO, news|earnings|meeting, no channel_check, sentiment without stance) — `tests/test_pipeline.py` / `test_a_note_in_the_old_vocabulary_stores_only_the_cleaned_ontology`
  - Defect and boundary: the registry and vocab still accept `ABOUT`, `fact`, `catalyst`, `channel_check` and `stance`, so they reach stored records; boundary is model answer (raw JSON via `ExtractionResult.model_validate`) → `IngestionPipeline` with the shipped registry → `ontology.db` nodes and edges.
  - Assertion: the stored graph has no ABOUT edge (consensus link included); the news event and the rumor view each have RELATES_TO to the company and to the theme; no event type outside news|earnings|meeting; no channel_check view; no view (consensus included) has a `stance` facet; the rumor's sentiment is `positive`; `report.errors == []`. The fake answers again without the fact/catalyst/channel_check items if the pipeline regenerates, so Build may either refuse or coerce them. Proves the primary claim. Limit: one note, fake LLM, fake embeddings; does not prove prompts or web pages stopped naming the removed values.
- Primary claim, untyped event (human decision 2026-12-03) — `tests/test_pipeline.py` / `test_an_event_the_model_gives_no_type_is_stored_as_news`
  - Defect and boundary: `_required_subtype` treats an omitted `event_type` as missing and the note is refused after 3 attempts; pipeline → stored node.
  - Assertion: the note ingests with no error and the event is stored with `event_type == "news"`. Proves an untyped event becomes news. Limit: shipped registry only.
- Primary claim, registry refusal — `tests/test_canonical_vocabulary.py` / `test_loading_a_registry_that_still_declares_a_removed_member_or_relation_is_refused[event_type-fact|event_type-catalyst|view_type-channel_check|view-facet-stance|relation-ABOUT]`
  - Defect and boundary: `load_registry` accepts a registry that declares the removed members, the `stance` facet and the `ABOUT` relation; registry file → `load_registry`.
  - Assertion: loading a copy of the shipped registry with one removed item declared again raises `ValueError` (pydantic `ValidationError` included). Proves a registry with any removed member or relation is refused. Limit: it does not check the message, or that ABOUT is accepted as an alias of RELATES_TO.
- Guardrail 1 (a rating word lands in sentiment) — `tests/test_canonical_vocabulary.py` / `test_a_rating_word_the_model_gives_lands_in_the_views_sentiment[Buy|outperform|hold|SELL|cautious]`
  - Defect and boundary: rating aliases exist only on STANCE, and `fold_cautious_conviction` reads only `stance`, so a rating given as `sentiment` is lost (stored `neutral`); boundary is model answer → pipeline → stored view facets.
  - Assertion: stored `sentiment`/`conviction` is positive/medium, positive/medium, neutral/medium, negative/medium, negative/low. Proves rating words land in sentiment and `cautious` still sets low conviction. Limit: only for a rating given in the `sentiment` key; `hold` already passes today, so it guards against regression and is not RED.
- Guardrails 2 and 3 (overrides, consensus link, overview and catalyst matching through RELATES_TO) — `tests/test_pipeline.py` / `test_overrides_consensus_overview_and_catalyst_matching_work_through_relates_to`
  - Defect and boundary: RELATES_TO to an entity is parked in `pending_edges`, and the readers query `ABOUT` (`storage.py:100-103,711,1348`, `claims.py:24,157`); boundary is ingest → read APIs `get_entity_overview`, `query_entity_signals`, `search_ontology`, `get_entity_consensus`, `claims.trigger_events`.
  - Assertion: for a mixed event with RELATES_TO overrides (Acme positive, Beta negative), the overview's effective sentiment is (positive, negative); the agent signals and web search each find the event under each company's override; Acme's consensus is linked to Acme only by RELATES_TO; and `trigger_events(Acme, 2026-11-01..30)` returns the occurred news event. Proves these features follow RELATES_TO. Limit: no web-page rendering. That only news, earnings and meeting events resolve a catalyst stays guarded by the existing `tests/test_claim_contract.py::test_only_an_eligible_event_matches_a_waiting_catalyst` (still green; Build updates its FACT/WATCH_EVENT records); that "as today" part has no RED.
- Protected paths: `tests/test_pipeline.py` (the section headed "Ontology cleanup", from `_RawExtractionFakeLLM` to end of file) and `tests/test_canonical_vocabulary.py` (the section headed "Ontology cleanup", from `_SHIPPED_REGISTRY` to end of file).
- Protected revision: `c8346d7` (compare with `git diff c8346d7 -- tests/test_pipeline.py tests/test_canonical_vocabulary.py`, limited to those sections).

**Red evidence**
- `uv run pytest -vv tests/test_pipeline.py tests/test_canonical_vocabulary.py -k "old_vocabulary or no_type or through_relates_to or removed_member or rating_word"` → 12 failed, 1 passed (`hold`). Failures:
  - decisive: ABOUT edges present, event types `['catalyst','fact']`, a channel_check view stored, `stance` on 3 views, note links are ABOUT;
  - untyped: `report.errors` = "event node is missing required facet 'event_type'";
  - guardrail 2/3: overview `(None, None)`, signals and search `(False, False)`, consensus link `None`, trigger events `[]`;
  - registry: 5× `DID NOT RAISE`;
  - ratings: stored `neutral` instead of positive/negative, conviction `medium` instead of `low`.
  - log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-pllycL/d1be9af4-e623-49ca-9abd-4c38d485f2f5/scratchpad/proof-red.log`.
- `uv run pytest -q` → 12 failed (exactly the new witnesses), 1813 passed; no import, setup or unrelated failure.
- Each claim has no proof until its command above is observed RED.

**Supporting test plan**
- `vocab.py` members, aliases and fallback (`EVENT_TYPE.fallback == "news"`, SENTIMENT carries the rating aliases, no STANCE) → Build: `tests/test_vocab.py`; catches a vocabulary that drifts from the registry.
- `models.py` extraction schema no longer offers `stance`, `fact`, `catalyst` or `channel_check`, and the prompt names RELATES_TO for entity and theme → Build: `tests/test_staged_extraction.py` / `tests/test_llm_router.py`; catches prompts or schema still naming the removed values.
- Existing tests that use the old vocabulary (`tests/test_claim_contract.py` FACT/WATCH_EVENT/VIEW_TYPES, `tests/test_catalyst_resolution.py`, `tests/test_canonical_vocabulary.py` signal-filter seed, `tests/fixtures/typed_registry_baseline_graph.json`) → Build updates them; catches stale fixtures that hide the removal.
- Frame discrepancy for triage: the Frame says an untyped event "is stored as `fact` today"; observed it is refused (`pipeline.py:178-181`, `_required_subtype`). Build must change that, not only the `ExtractedEvent.event_type` default.

## Build

Candidate: `9561bb3 @ /Users/jasonbxu/Documents/GitHub/stock_ontology, branch ontology-cleanup` (one commit on top of 11a50d8; nothing pushed or merged; ledger not edited; local `ontology.db` not touched or rebuilt)

### Files changed

- `ontology_registry.json`: removes the `ABOUT` relation. `RELATES_TO` now goes from `event|view` to `entity|theme`, with aliases `ABOUT` and `RELATED_TO`. Removes `fact`, `catalyst` and `channel_check`, and the view `stance` vocabulary and facet_schema entry. `event_type` fallback is now `news`. `sentiment` takes the rating aliases (`buy`, `outperform`, `overweight`, `bullish`, `sell`, `cautious`, `underperform`, `underweight`, `bearish`, `hold`). The definitions for `news`, `meeting` and `sentiment` now carry the public/private and rating wording. The suggestions records' `consensus_stance` is renamed to `consensus_sentiment` (bullish→positive, neutral→neutral, bearish→negative, 26 rows; see Deviations). Satisfies the primary claim and guardrail 1.
- `src/stock_ontology/vocab.py`: the same vocabulary changes. `STANCE`, `Stance` and `coerce_stance` are gone. `fold_cautious_conviction` reads `sentiment`. `SIGNAL_CATEGORIES` and its aliases drop fact, catalyst and channel_check. Satisfies the primary claim and guardrail 1.
- `src/stock_ontology/registry.py`: adds a `_relation_names_are_unique` validator, so a relation name or alias claimed twice is refused (this is what refuses a re-declared `ABOUT`). `create_minimal_registry` folds `ABOUT` into `RELATES_TO`. `CompanySuggestion.consensus_stance` becomes `consensus_sentiment`. Satisfies the registry-refusal part of the primary claim.
- `src/stock_ontology/models.py`: `ExtractedEvent.event_type` defaults to `news`. `ExtractedView.stance` is removed. `ConsensusSynthesis.stance` is replaced by `sentiment`, where an unknown value becomes `neutral`. The stance-derived sentiment fallback is removed (`derive_sentiment_from_stance`, `STANCE_TO_SENTIMENT`, and the `"stance"` sentiment source). Descriptions now name `RELATES_TO`. Satisfies the primary claim and the human's decision.
- `src/stock_ontology/pipeline.py`: an event's type is now `ev.event_type`. An omitted type becomes `news`; an unknown one stays None, so the write is refused and the extraction regenerates. This replaces `_required_subtype` for events, as Proof noted it must. Views no longer store `stance`. Consensus stores `sentiment`, and its name is now "Consensus: Positive X".
- `src/stock_ontology/db/storage.py`, `src/stock_ontology/db/claims.py`: the consensus link, `get_entity_consensus`, edge ranking, `_RECORD` and `about_pairs` now use `RELATES_TO`. `_EXTERNAL_VIEW` drops `channel_check`. The theme company map field becomes `consensus_sentiment`. Satisfies guardrails 2 and 3.
- `src/stock_ontology/search.py`, `web/search/{routes,views}.py`, `templates/search.html`, `templates/partials/search_bar.html`: the `stance` search filter, its select and its badge are removed.
- `src/stock_ontology/web/research/views.py`, `web/ontology/views.py`, `web/notes/views.py`, `services/graph.py`, `audit.py`, `cli.py`, and templates `home.html`, `companies.html`, `catalog.html`, `ontology.html`, `partials/facet_consensus_card.html`, `partials/section_views.html`: consensus and view badges show `sentiment`, `ABOUT` becomes `RELATES_TO`, and the stance column and badges are removed.
- `src/stock_ontology/llm/prompts.py`, `src/stock_ontology/agent.py`: the prompts and the agent's tool text name `RELATES_TO` for entity|theme, have no `stance`, list only three event types with the public→news and private→meeting guidance, and drop channel checks.
- `src/stock_ontology/locales/{en,es,fr,ja,ko,zh}.json`, changed the same way in all six:
  - removed: `enum.stance.*`, `enum.event_type.fact` and `.catalyst`, `enum.view_type.channel_check`, `enum.relation.ABOUT`, `search.stance_label`, `search.any_stance`, `search.filter_stance`
  - renamed: `section.views_col_stance` becomes `section.views_col_sentiment`; `cli.stance_line` becomes `cli.consensus_line`
  - reworded: the events and views headings and the ontology subtitles
- `docs/prototypes/demo-data-model.md`, as Frame's Invariants changed:
  - Nodes, Event types, View types and Relations sections updated.
  - Rule 10 replaced. Parked items 3 and 6 updated. Structural limit 7 updated.
  - In the traces, `ABOUT` became `RELATES_TO`, `stance` became `sentiment`, and channel_check and fact records were retyped (see Deviations).
- `README.md`: lines 27, 28 and 30 updated as listed in Invariants changed. One durable-constraint entry added after the canonical-relations rule: fold a duplicate relation in as an alias and never declare a relation name or alias twice. Its Why line names `ontology-cleanup`, 2026-12-03, and it is guarded by `test_loading_a_registry_that_still_declares_a_removed_member_or_relation_is_refused`.
- `AGENTS.md`: "Facts, views and rumors are evidence" becomes "Views and rumors are evidence".
- Tests changed only to follow the vocabulary. The protected sections are byte-identical to c8346d7; I checked this with a script.
  - Files: `tests/fixtures/typed_registry_baseline_graph.json` (regenerated: no `stance`, consensus named "Positive", `RELATES_TO`), `tests/test_vocab.py`, `test_canonical_vocabulary.py` (above the protected section only), `test_pipeline.py` (above the protected section only), `test_claim_contract.py`, `test_search_ontology_options.py`, `test_agent.py`, `test_db.py`, `test_search.py`, `test_staged_extraction.py`, `test_replaced_events.py`, `test_registry_audit.py`, `test_official_facets.py`, `test_i18n.py`, `test_web*.py`, `web_support.py`, `test_worker.py`, `test_llm_router.py`, `test_gemini.py`, `test_dashscope.py`, and the other files listed in the commit.
  - In `test_claim_contract.py`, FACT became a `meeting` and WATCH_EVENT a `news`, both now accepted match options. CHECK, V_CUT and CHECK_T became `analyst_report`. In the worked trace, SURVEY and BATTERY became `analyst_report`, so "a view can't resolve cat_battery".

### Unit evidence

- `uv run pytest -q tests/test_vocab.py`: GREEN, 142 passed. New or rewritten checks: the cleaned members and the `news` fallback; an omitted event type gives `news` and `fact` gives None; no `stance` in the ExtractedView or ConsensusSynthesis schema; rating aliases coerce into sentiment; `cautious` folds to negative with low conviction; an unknown consensus sentiment becomes `neutral`.
- `uv run pytest -q tests/test_search_ontology_options.py`: GREEN, 17 passed (the stance select is gone).
- `uv run pytest -q tests/test_claim_contract.py`: GREEN, 39 passed. `test_only_an_eligible_event_matches_a_waiting_catalyst` still guards "only occurred news, earnings and meeting events resolve".
- No separate RED log for new internal units. The Proof witnesses were the RED; see Proof's `proof-red.log`.

### Green evidence

- Decisive witnesses: `uv run pytest -vv tests/test_pipeline.py tests/test_canonical_vocabulary.py -k "old_vocabulary or no_type or through_relates_to or removed_member or rating_word"`: 12 passed, 1 failed (`test_overrides_consensus_overview_and_catalyst_matching_work_through_relates_to`, catalyst-match part only; see Deviations). Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-pllycL/d1be9af4-e623-49ca-9abd-4c38d485f2f5/scratchpad/build-witness.log`
- Diagnostic: the same guardrail witness, run unmodified with only the note text changed to state its day ("Acme note, 21 November 2026."), through a temporary monkeypatch test that was deleted afterwards. It passes, including `catalyst match events == [event]`. Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-pllycL/d1be9af4-e623-49ca-9abd-4c38d485f2f5/scratchpad/witness-dated-probe.log`
- Gate: `uv run pytest -q`: 1824 passed, 1 failed (the same witness). Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-pllycL/d1be9af4-e623-49ca-9abd-4c38d485f2f5/scratchpad/build-green.log`
- Gate: `uv run ruff check src tests`: passed. Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-pllycL/d1be9af4-e623-49ca-9abd-4c38d485f2f5/scratchpad/ruff.log`
- Not run (operator step after Audit, as instructed): rebuilding the local mock `ontology.db` and re-ingesting the mock notes. Production was not touched.

### Intervention record

- None. No user-facing outcome is measured by this ontology change, and the repository has no intervention ledger entry for it.

### Deviations

1. **Blocking: a protected witness can't pass as written.** `tests/test_pipeline.py::test_overrides_consensus_overview_and_catalyst_matching_work_through_relates_to` asserts `trigger_events(Acme, 2026-11-01..30) == [event]`. But `_ingest_clean` writes the note text `"Acme note."`, which never states 21 November 2026. The existing date rule (`dates.states_day` in `IngestionPipeline._write_extraction`) therefore drops `event_date` (`invalid_facets_dropped={'event_date': 1}`), and an undated event can't be matched to a catalyst.
   - This is independent of this change. Proof's recorded RED for this item (`[]`) had the same cause, not only the ABOUT query.
   - The other four parts of the witness pass. With a note text that states the day, the whole witness passes (probe log above).
   - I did not edit the witness. Proof needs to fix its fixture, for example `_CLEAN_NOTE` text that states "21 November 2026".
2. **Triage: README rule versus the human's decision.** `README.md:176` says "Never give a facet the registry requires an ingest fallback". The 2026-12-03 decision makes an omitted `event_type` `news`, while an unknown value still regenerates. That entry isn't listed under Invariants changed, so I left it, and code and README now disagree there. Scope request: `README.md` (the `facet_schema` / required-facet entry, about line 176), adding "except an omitted `event_type`, stored as `news` (decision 2026-12-03)".
3. **Data edit in the registry file.** In `ontology_registry.json` `suggestions.companies`, I renamed `consensus_stance` to `consensus_sentiment` with mapped values, because the model field was renamed. These are review records, not stored ontology rows. Frame's Exclude covers "data conversion of stored records". Confirm, or ask to replace this with nulls that the next suggestion refresh refills.
4. **Type choices for channel checks and facts in docs and tests need a human call.** The proposal says private channel information is `event:meeting` and publicly confirmable data is `event:news`. Applying that literally to the contract's worked traces would make the retail check, CIRP survey and battery test into events. Events can resolve catalysts and raise questions, which would change Traces 2 and 3 and the "Needs review opens with two items" counts.
   - To keep the traces intact, I retyped them as `view:analyst_report` in `demo-data-model.md` and in `test_claim_contract.py` (CHECK, V_CUT, CHECK_T, SURVEY, BATTERY). The doc IDs `ev_battery_test` and `ev_cirp_survey` are kept because out-of-scope prototype files use them.
   - FACT and WATCH_EVENT in `test_claim_contract.py` became `meeting` and `news`, so they now appear as match options.
5. **Out-of-scope files still use the old vocabulary.** I did not touch them; this asks for scope or triage. `docs/prototypes/theme_data.py`, `signal_data.py` and `validate_claim_connections.py` (they query `ABOUT`, `fact`, `channel_check` and `stance`, so they will break against a fresh database), plus `groq-run.json`, `signal-data.js`, `signal-scenario.js`, `theme-data*.js`, the `*.html` prototypes and `desktop-demo-journey.md`.
6. **Known limit, no code change.** If a model still sends `stance` as a free-form item in a view's `facets` list (not as a field), it is stored as an undeclared facet. Registry `facet_aliases` aren't applied at ingest. No witness covers this.
7. **Unused CSS left in place.** `.badge-bullish`, `-bearish`, `-buy`, `-sell` and `-cautious` in `web/static/library.css` are now unused. I left them, to stay within scope.

## Audit

## Revisions
