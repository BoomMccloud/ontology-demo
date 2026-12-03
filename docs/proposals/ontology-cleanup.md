---
proposal_id: "ontology-cleanup"
state: FRAMED
witness: independent
candidate: "0233572 @ main checkout, branch ontology-cleanup"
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

## Build

## Audit

## Revisions
