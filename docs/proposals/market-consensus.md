---
proposal_id: "market-consensus"
state: FRAMED
witness: independent
candidate: "5f56717 @ worktree/market-consensus"
---

# Proposal: Market Consensus Without Our Own Views

Status: approved, 2026-12-01. Asked "Approve it, with the LLM no longer shown the previous consensus?", the requester answered: "1. approve, it's okay, we don't have production data, so we don't have to worry about it". That is recorded as approval of this proposal, its contract amendment and the recommendations below. Frame sets `witness`. This is step 1.5 of the epic. `demo-data-model.md` already requires it (Part 1's alignment note, Part 5 and decision 9).

## What it's for

A PM compares what the market thinks with what we think. Today the market's side is partly us: the app gives our PM views to the LLM that writes it, and the page calls it "House Consensus View".

| | Today | After |
| --- | --- | --- |
| Two broker reports are bearish on a company and one of our PMs is bullish. | The consensus is written from all three, and can read as mixed. | It's written from the two reports and the events. |
| A company has only our PM's view, and no event. | It gets a consensus. | It has none. The PM's view is still listed. |
| The card's heading | House Consensus View | Market consensus |

The examples are made up. Our own view stays in the theses.

## Proposal

Drafted under `proposal-intake`. The human owns and approves this section.

### Intent

Market consensus is the market's view only, so a PM can compare it with ours.

### Tentative primary claim

A company's market consensus is written without any `pm_view`, and the page calls it Market consensus.

### Why now

The contract requires it and the company page shows the mixed one today. The company page is the first page of the new front end.

### Known constraints

- The contract: market consensus reads external views and facts only, excluding `pm_view`. The House view is our theses.
- `pm_view` records stay stored and listed on the company page.
- Keep it simple.

### Non-goals

- Changing how a note's views are sorted into `pm_view` or another type. That's extraction, a separate workstream.
- Leaving out events and facts from our own notes.
- Showing the House view, or a page for market consensus.
- Rebuilding consensus on a real database, which needs its own authorization and an LLM.

### Open choices

None open. Settled by the requester on 2026-12-01: the LLM isn't shown the previous consensus. Stored consensus needs no care, since there is no production data.

Taken as recommended, unless the requester overrules them:

1. Stored consensus isn't edited. Each company's is replaced the next time it's rebuilt. Until then the page shows the old one.
2. A company left with no event and no outside view loses its active consensus on that rebuild, as a company with no evidence does today.
3. A note that gives a company only a `pm_view` may still trigger a rebuild. It just doesn't change what the LLM reads.

### Contract amendment

None of its rules change. Its notes that the code and registry don't match yet are removed (Part 1's alignment note and the Part 5 row), and the registry's description of `consensus` becomes "The market's view of a company, synthesized by the pipeline only."

## Frame

Candidate: `5f56717 @ worktree/market-consensus` (code and tests; branch head `0936d9e` adds only the ledger)

### Verified reality
- `python -m pytest -q` on a `git archive 5f56717` copy in the scratchpad, with the main checkout's venv: 1712 passed. Proves the suites were green before the change; limit: run on a copy of the tree, since the worktree has no venv.
- `src/stock_ontology/pipeline.py:848-871` (`_rebuild_company_consensus`): every event, view and theme from `get_entity_overview`, plus the previous consensus, goes to `synthesize_consensus`. Proves `pm_view` records reach the LLM. This is the only call that makes a consensus.
- `pipeline.py:854-863`: with no event and no view, the active consensus is marked `superseded` and the LLM isn't called. Proves the "has none" rule works once it checks the filtered views.
- `src/stock_ontology/db/storage.py:1458-1477`: the overview also adds themes one hop away through a view. Proves a theme linked only through a `pm_view` reaches the LLM today, against settled choice 3 ("doesn't change what the LLM reads").
- `pipeline.py:294, 367-376`: an existing company or theme keeps its stored summary. A new one takes it from the note. Limit: text an extraction put in a company, theme or event from our own note stays in the input. That's extraction, a non-goal.
- `storage.py:1344-1347`: consensus views never enter the overview's `views`. Proves the previous consensus reaches the LLM only as `prior_consensus` (`llm/prompts.py:253-268`).
- `pipeline.py:811-828` (`_with_rumor_authors`): adds only a person's name and our accuracy rating, only to a rumor. Proves this step carries no `pm_view`.
- `storage.py:650-653` links any cited ID that exists. `pipeline.py:104-105` ends a view's ID in six random hex characters. Proves a `pm_view` can't realistically be cited once its ID isn't in the prompt; limit: nothing rejects an invented ID.
- `llm/prompts.py:171, 268, 270` and `models.py:480-489` call the result the fund's, the house's or from PM views. The `models.py` docstring and field descriptions are part of the schema given to the provider. Proves the prompt text alone isn't enough.
- "House", "fund" or "our" labels: locale keys `consensus.heading` (43), `ontology.struct_view_lifecycle` (279), `ontology.struct_view_description` (280), `cli.house_consensus_label` (424), and `clippy.chip_meeting_prompt` (366, "our consensus view") in all six files. Also `zh.json:278` ("team consensus"), `web/ontology/views.py:70,72`, `agent.py:34,40,114,178`, `vocab.py:139`, `ontology_registry.json:432`, `README.md:28`. The company card reads only `consensus.heading` (`facet_consensus_card.html:2,4`), and the CLI label is at `cli.py:597`.
- Scratchpad run with the new registry wording in both `vocab.py` and `ontology_registry.json`: a database made before the change with a recorded applied registry fails to open, read-only and writable, with `ValidationError` ("definition of 'consensus' differs from code"). Cause: `vocab.py:395-397`, `registry.py:423-431`, `storage.py:219-221`. `registry-apply` opens the same database first (`worker.py:202-205`), so it can't repair it. With the definition comparison removed, the database opens. Limit: scratch databases only, no real one was opened.
- Same run: a database with no recorded applied registry opens read-only. A writable open asks for `registry-apply`, the existing rule (`storage.py:215-216`, `docs/architecture/storage.md:133`).

### Final primary claim
- When a company's consensus is rebuilt, what the LLM is given holds no `pm_view`, no theme reached only through one, and no previous consensus. A company with no event and no other view ends with no active consensus and no LLM call. The company page calls the card Market consensus.

### Routing
- Witness: `independent`
- Why: it changes what the pipeline reads, writes and retires as stored consensus, and crosses the pipeline, LLM contract, registry and page.
- Human-owned irreversible action: merge, push, deploy, `registry-publish` and `registry-apply`, rebuilding consensus, or opening a real, `.demo` or server database.

### Decisive witness
- Layer: offline pipeline test through the real prompt builder and a temporary database, plus a page render.
- Permanent owner: `tests/test_pipeline.py`, with the page heading in `tests/test_web.py`.
- Witness: a company has an event, two outside reports, a `pm_view`, a theme linked only through the `pm_view`, a theme linked through a report, and an earlier active consensus. On rebuild, the captured system text and prompt hold the event, both reports and the report's theme. They hold no ID, name or summary of the `pm_view`, its theme or the earlier consensus. A company with only a `pm_view` and an earlier consensus makes no call, and that consensus becomes `superseded`. The page shows Market consensus, not House Consensus View, and still lists the `pm_view`.

### Guardrail claims
- Rumors, channel checks, analyst reports, every event (our own notes' included), and themes linked directly or through one of those still reach the LLM, with rumor author accuracy unchanged. A theme linked through both a `pm_view` and a kept record stays.
- A database whose recorded applied registry has the old wording still opens, read-only and writable, with its stored revision unchanged. Its old consensus shows until rebuilt. A published registry file whose definitions differ from code is still refused.
- `pm_view` records stay stored and listed. The `house_consensus` alias still reads as `consensus`.

### Supporting obligations
- Remove the `prior_consensus` argument and prompt block from `LLMClient`, `BaseLLMProvider`, `LLMRouter`, `build_consensus_prompt` and the pipeline call. `prior` stays in the pipeline for retiring only. Update fakes and calls in `test_pipeline.py:407,913`, `test_canonical_vocabulary.py:66`, `test_dashscope.py:226`, `test_gemini.py:204`, `test_llm_router.py:248,254,264,515,689`.
- Reword `CONSENSUS_SYSTEM_PROMPT`, the linked views label and `ConsensusSynthesis` as the market's view from outside views and events. Keep "under 900 characters" and the accuracy rule (`test_staged_extraction.py:258-262`).
- Reword the labels above in six locales. `test_i18n.py:47,293` check locale parity.
- Set the registry and `vocab.py` description to "The market's view of a company, synthesized by the pipeline only."
- Make only the applied-registry load in `OntologyDB.applied_registry` accept older member definitions. Members, aliases and fallback still must match. Unit test in `tests/test_registry_governance.py`.

### Allowed scope
- Reuse: filter inside `_rebuild_company_consensus` by stored `view_type != "pm_view"`. Keep a theme when its `via` is `direct` or one of its incident edges reaches a kept event or view. Use `get_incident_edges`, the existing retire path, and `_ConsensusWireProvider` (`tests/test_pipeline.py:2363`). Leave `get_entity_overview` alone, because the page uses it.
- Cheaper alternative: filter views only and pass `prior_consensus=None`. Rejected: it lets a `pm_view`'s theme in and leaves a dead argument that can carry the old mix back. Leaving the registry check alone was rejected: settled choice 1 has old stored consensus keep showing, and those databases wouldn't open. An ID filter on citations was rejected as not needed.
- Include: `pipeline.py`; `llm/base.py`, `llm/router.py`, `llm/prompts.py` (consensus parts only); `models.py` (`ConsensusSynthesis` text); `vocab.py`, `registry.py` and `db/storage.py` (wording and applied-registry load only); `ontology_registry.json:432`; `agent.py` label wording; `web/ontology/views.py:70,72`; the docstring at `web/research/views.py:299`; six locale files; `README.md:28`; `AGENTS.md:37`; `docs/prototypes/demo-data-model.md:61,396`; one line each in `docs/architecture/pipeline.md` and `docs/architecture/ontology.md`; tests.
- Exclude/protect: extraction prompts (`prompts.py:62,151`) and view sorting; `get_entity_overview`; `upsert_consensus_view`; when a rebuild is queued; stored consensus rows; evidence suggestions; the locale key name `cli.house_consensus_label`; "house themes" wording; prototypes' HTML and data; accepted ledgers; any schema, node type, relation or facet change.

### Invariants changed
- `tests/test_web.py:89` — today: the company page shows "House Consensus View"; after: it shows "Market consensus".
- `AGENTS.md:37` — today: "Today's synthesis still reads it."; after: that sentence is removed.
- `docs/prototypes/demo-data-model.md:61` — today: the registry and pipeline alignment note; after: removed.
- `docs/prototypes/demo-data-model.md:396` — today: the Part 5 Market consensus row says synthesis reads `pm_view`; after: removed.
- `README.md:28` — today: fund `consensus` views; after: market `consensus` views.

### Decisions required
- None.

## Proof

Not started.

## Build

Not started.

## Audit

Not started.

## Revisions

None.
