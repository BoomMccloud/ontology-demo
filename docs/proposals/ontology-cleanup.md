---
proposal_id: "ontology-cleanup"
state: PROVED
witness: independent
candidate: "c8346d7 @ main checkout, branch ontology-cleanup"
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

## Audit

## Revisions
