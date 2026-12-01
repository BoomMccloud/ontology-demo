---
proposal_id: "market-consensus"
state: ACCEPTED
witness: independent
candidate: "git tree 238dc638 @ worktree/market-consensus, uncommitted on 81ce618"
---

# Proposal: Market Consensus Without Our Own Views

Status: approved, 2026-12-01. Asked "Approve it, with the LLM no longer shown the previous consensus?", the requester answered: "1. approve, it's okay, we don't have production data, so we don't have to worry about it". That is recorded as approval of this proposal, its contract amendment and the recommendations below. On 2026-12-01 the requester also approved Build's deviations ("Yes, approve"): `synthesized_from_count` from 2 to 1 in `tests/fixtures/typed_registry_baseline_graph.json` under `view:Consensus: Bullish TSMC`, and the same wording change on `zh.json` lines 231, 682 and 712. Frame sets `witness`. This is step 1.5 of the epic. `demo-data-model.md` already requires it (Part 1's alignment note, Part 5 and decision 9).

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

Candidate: `5f56717 @ /Users/jasonbxu/Documents/GitHub/stock_ontology/.claude/worktrees/market-consensus`, branch `proposal/market-consensus`. Branch head `91731fb` adds only ledger lines. RED was observed on that product code plus the uncommitted witness edits named here.

**Protected witness**
- Primary claim, what the LLM is given — `tests/test_pipeline.py` / `test_consensus_is_written_without_pm_views_their_themes_or_the_previous_consensus`
  - Defect and boundary: `_rebuild_company_consensus` sends PM views, their themes and the previous consensus to the model; crosses stored records, the pipeline and the real prompt builder.
  - Assertion: the one captured request (system text plus prompt) has the ID, name and summary of the event, broker report, channel check and rumor. It has the same for the themes linked directly, through the event, through the report, and through both the report and the PM view. It has no ID, name or summary of the `pm_view`, its theme or the earlier consensus, and no earlier pillar. The event and `pm_view` share a note. A report that isn't about the company also links to the PM's theme, and the theme still stays out. After the rebuild the earlier consensus is `superseded`, a new one is active, and the `pm_view` is still stored. Proves the primary claim's input rule and the guardrail on what still reaches the LLM.
  - Limit: one prompt builder with an offline provider. It doesn't judge model output or prompt wording. Rumor author accuracy is covered by the existing `test_consensus_input_carries_rumor_author_accuracy_and_weighting_rule`.
- Primary claim, only a `pm_view` — `tests/test_pipeline.py` / `test_company_with_only_a_pm_view_ends_with_no_consensus_and_no_call`
  - Defect and boundary: a company with only our view still gets a consensus; crosses stored records, the pipeline and the LLM.
  - Assertion: no request is made, the earlier consensus becomes `superseded`, no consensus is active, and the overview still lists the `pm_view`. Proves the "has none" rule. Limit: doesn't cover when a rebuild is queued.
- Primary claim, the page — `tests/test_web.py` / `test_company_page_calls_the_consensus_market_consensus_and_still_lists_a_pm_view`
  - Defect and boundary: the page calls the market's view ours; crosses stored records, locale text and the rendered page.
  - Assertion: an `h2` reads "Market consensus", "House Consensus View" is absent, and the stored consensus text and the `pm_view` both show. Limit: English only.
  - The changed line 89 in `test_web_home_entity_theme_search_and_clippy_chat` now expects "Market consensus", as Frame's Invariants changed allows. Only that line of that function is protected.
- Guardrail, older applied wording — `tests/test_registry_governance.py` / `test_database_with_an_older_definition_applied_still_opens_but_a_published_file_is_refused`
  - Defect and boundary: rewording a definition stops an adopted database from opening; crosses the registry, vocabulary and storage.
  - Assertion: a database whose applied registry has another `consensus` definition opens read-only and writable and accepts a guarded write. Its stored registry and revision don't change, and its old consensus still shows. `load_registry` still refuses a published file with that definition. Limit: temporary database, one changed definition. It doesn't prove that members, aliases and fallback still must match.
- Protected paths: the four test functions above. In `tests/test_pipeline.py`, also the new `_seed_consensus_evidence`, `_traces`, `_VIEW` and `_THEME`, and the existing `_ConsensusWireProvider`. In `tests/test_web.py`, also line 89. Other parts of these three files stay open to Build for Frame's supporting work, such as the fakes at `test_pipeline.py:407,913`.
- Protected revision: patch `work/market-consensus/proof/witness.patch` (blob `c7f240f31538ded42c93eb29779ea14c47f5ca68`). Whole-file blobs at RED: `tests/test_pipeline.py` `c83035d341b1355bf3472110b032ea1cf36167a4`, `tests/test_web.py` `6859096b6e0528ed257e43ee1797c71a1d7336ba`, `tests/test_registry_governance.py` `568c5f3e2a286ec74bde980dd762a741609ab8c7`. Build may change other functions, so Audit compares the protected functions, not whole files. These edits are uncommitted and not yet stored in git. The orchestrator should commit them so the blobs can be retrieved.

**Red evidence**
- `sh work/market-consensus/proof/cmd.sh` runs this, from the worktree with the main checkout's venv and this worktree's `src`: `PYTHONPATH=$PWD/src PYTHONDONTWRITEBYTECODE=1 /Users/jasonbxu/Documents/GitHub/stock_ontology/.venv/bin/python -m pytest -q -p no:cacheprovider --tb=short tests/test_pipeline.py::test_consensus_is_written_without_pm_views_their_themes_or_the_previous_consensus tests/test_pipeline.py::test_company_with_only_a_pm_view_ends_with_no_consensus_and_no_call tests/test_web.py::test_company_page_calls_the_consensus_market_consensus_and_still_lists_a_pm_view tests/test_web.py::test_web_home_entity_theme_search_and_clippy_chat tests/test_registry_governance.py::test_database_with_an_older_definition_applied_still_opens_but_a_published_file_is_refused` → 5 failed; log: `work/market-consensus/proof/red.log`.
  - Input: the kept records passed. `vw_desk`, `thm_desk` (ID, name, summary) and `acmw_prior` (ID, summary) were found in what was sent.
  - Only a `pm_view`: one request was made, none expected.
  - Page: no "Market consensus" heading. The `pm_view` and consensus text assertions passed first. Line 89 failed for the same missing heading.
  - Older wording: the published file was refused as it should be. Then the read-only open raised `ValidationError`, "definition of 'consensus' differs from code". That is the framed defect, not a setup failure.
- `PYTHONPATH=$PWD/src PYTHONDONTWRITEBYTECODE=1 /Users/jasonbxu/Documents/GitHub/stock_ontology/.venv/bin/python -m pytest -q -p no:cacheprovider --tb=line tests` → 5 failed (the same five), 1711 passed; log: `work/market-consensus/proof/full.log`.
- Witness check, not proof: on a throwaway scratchpad copy with a rough implementation that removed `prior_consensus`, all five passed. Twenty other tests in those three files failed there, with fakes that still require that argument where the error is shown. Build updates the fakes. On the same copy, keeping a theme by its `via` label alone failed the first witness at `thm_shared`. Keeping one for any neighbor that isn't a `pm_view` failed it at `thm_desk`. No log was kept for these runs.

**Supporting test plan**
- The applied-registry load still refuses different members, aliases or fallback → Build: `tests/test_registry_governance.py`; catches dropping the whole vocabulary check.
- The consensus prompt, `ConsensusSynthesis` schema text and linked views label no longer say fund, house or PM views, and keep the length and accuracy rules → Build: `tests/test_staged_extraction.py`; catches the model being told to write our view.
- `prior_consensus` is gone from the interface, providers, router, fakes and calls → Build: `tests/test_llm_router.py`, `tests/test_dashscope.py`, `tests/test_gemini.py`, `tests/test_canonical_vocabulary.py`, `tests/test_pipeline.py`; catches a dead argument or a provider mismatch.
- All six locales carry the new labels → Build: `tests/test_i18n.py`; catches a missed or mismatched locale.
- The registry and `vocab.py` have the agreed description, and `house_consensus` still reads as `consensus` → Build: `tests/test_vocab.py` (alias case at line 25 is already there); catches wording drift or a lost alias.

## Build

Candidate: git tree `238dc6380cc61ffc91a1c85de4a4509aca950a10`, uncommitted on top of `81ce618` (code base `dee5802`) @ /Users/jasonbxu/Documents/GitHub/stock_ontology/.claude/worktrees/market-consensus, branch `proposal/market-consensus`. Made with a throwaway index, `docs/proposals` as at `e25529e`. Against the audited tree `3cf3da07`, the only difference is one new entry, three lines, in `README.md`.

### Files changed

- `src/stock_ontology/pipeline.py`: `_rebuild_company_consensus` leaves out `pm_view` by stored type. It keeps a theme that is linked directly, or whose own edges reach a kept event or view. The previous consensus is read only to retire it.
- `src/stock_ontology/llm/base.py`, `llm/router.py`, `llm/prompts.py`: `prior_consensus` and its prompt block are gone. The system prompt and linked views label ask for the market's view. The 900 character and accuracy rules are unchanged.
- `src/stock_ontology/models.py`: `ConsensusSynthesis` text says market, not fund.
- `src/stock_ontology/vocab.py`, `ontology_registry.json`: the agreed description of `consensus`.
- `src/stock_ontology/vocab.py`, `registry.py`, `db/storage.py`: `OntologyDB.applied_registry` alone loads with `older_wording`, which skips only the definition comparison. Files are still checked in full.
- `src/stock_ontology/agent.py`, `web/ontology/views.py`, `web/research/views.py` (docstring): market wording.
- Six files in `src/stock_ontology/locales/`: the five labels Frame names, in plain words. `zh.json` also drops "team consensus" on line 278, and on 231, 682 and 712 (approved deviation). No template changed.
- `AGENTS.md`, `docs/prototypes/demo-data-model.md`: the three stale notes Frame lists are removed.
- `docs/architecture/pipeline.md`, `docs/architecture/ontology.md`: one sentence and one line, as Frame allows.
- `README.md`: line 28 says market. Two constraint entries are added, each with its Why and Guarded by. One is on what consensus synthesis may be given. The other, which Audit's packet asked for, says the applied registry accepts an older member definition while members, aliases and fallback must match, and published files are still checked in full.
- `tests/fixtures/typed_registry_baseline_graph.json`: line 167, one number from 2 to 1 (approved deviation).
- `tests/test_pipeline.py` (two fakes), `test_canonical_vocabulary.py`, `test_dashscope.py`, `test_gemini.py`, `test_llm_router.py`: the removed argument only. No assertion changed.
- `tests/test_staged_extraction.py`, `test_vocab.py`, `test_i18n.py`, `test_registry_governance.py`: new unit tests, plus two imports in `test_staged_extraction.py`.

### Unit evidence

- `sh work/market-consensus/build/focused.sh` (nine test files, worktree venv, this worktree's `src`), before the product code changed. RED: 34 failed, 261 passed; log: `work/market-consensus/build/red.log`.
  - The new prompt, description and locale tests failed for the missing wording. Three protected witnesses in these files failed too. The rest failed because the fakes and calls no longer had `prior_consensus`.
  - The refusal test was already green, because the old code refused every difference. Its evidence is the next line.
- Mutation in a scratchpad copy, with `applied_registry` skipping the whole vocabulary check: all five cases of `test_database_with_an_applied_vocabulary_code_does_not_have_is_refused` failed; log: `work/market-consensus/build/mutation.log`.
- `sh work/market-consensus/build/focused.sh`, after the product change and before the fixture change. GREEN: 295 passed; log: `work/market-consensus/build/green.log`. The full suite below covers the same files on the final tree.

### Green evidence

Rerun on the final tree:
- The two tests the new `README.md` entry names: `PYTHONPATH=$PWD/src PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_registry_governance.py::test_database_with_an_older_definition_applied_still_opens_but_a_published_file_is_refused tests/test_registry_governance.py::test_database_with_an_applied_vocabulary_code_does_not_have_is_refused`: 6 passed; log: `work/market-consensus/build/readme_guards.log`.
- Full suite, which includes the decisive witness: `PYTHONPATH=$PWD/src PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -p no:cacheprovider tests`: 1740 passed; log: `work/market-consensus/build/full.log`.
- `.venv/bin/ruff check .`: passed; log: `work/market-consensus/build/ruff.log`.

Run on `3cf3da07`, not rerun, since only `README.md` changed after it:
- Decisive witness: `sh work/market-consensus/proof/cmd.sh`: 5 passed; log: `work/market-consensus/build/witness.log`.
- Protected functions: `.venv/bin/python work/market-consensus/build/protected.py` compares each protected function, constant and class with `f05fc68`. All are the same. `tests/test_web.py` is identical as a whole file, so line 89 is unchanged. Log: `work/market-consensus/build/protected.log`.
- `PYTHONPATH=src .venv/bin/python docs/prototypes/validate_claim_connections.py`: 0 failed; log: `work/market-consensus/build/validate.log`.

### Intervention record

- None. No measured user outcome was set.

### Deviations

Both were approved by the requester on 2026-12-01 ("Yes, approve"), recorded in the ledger's Status. None is open.

- Approved: `tests/fixtures/typed_registry_baseline_graph.json`, line 167, `synthesized_from_count` from 2 to 1 under `view:Consensus: Bullish TSMC`. `tests/test_official_facets.py::test_shipped_fixture_ingest_matches_baseline_graph` compares an ingest of the sample notes with this file. `FakePipelineLLM` stores how many events and views it was given. The sample notes give TSMC one event and one `pm_view`, so the count is now 1. Frame and Proof missed it. It was the only difference in 19 nodes and 28 edges; log: `work/market-consensus/build/baseline_diff.log`. Nothing else in the file changed.
- Approved: the same wording change on `zh.json` lines 231, 682 and 712, which also said "team consensus" and which Frame didn't list.

Doubts:
- Extraction prompts still say "fund consensus is synthesized separately" (`prompts.py:62,151`). Frame excludes them.
- "Thesis Pillars:" on the company card is unchanged, because Frame doesn't list it. `cli.house_consensus_label` keeps its key name.
- `README.md:31` still says only that loading fails if the vocabularies differ. The packet asked for the entry alone, so that line is unchanged.
- The shipped registry's revision changes with the new wording. Build didn't try `registry-publish` then `registry-apply` from an older applied wording. Audit did, and lists what it found under its residual risks.
- The five non-English labels haven't been checked by a native speaker.

## Audit

Candidate: git tree `238dc6380cc61ffc91a1c85de4a4509aca950a10`, uncommitted on `0f013a6` @ /Users/jasonbxu/Documents/GitHub/stock_ontology/.claude/worktrees/market-consensus, branch `proposal/market-consensus`, with `docs/proposals` as at `e25529e`. A throwaway index gave this tree before and after the re-audit. Its only difference from the audited `3cf3da07` is three added lines in `README.md`. `ontology_registry.json` is unchanged.

Independence: fresh-context. It had seen the ledger, both candidates, the repository, the proposal skills, the audit brief and its own R1 verdict. It wrote none of the proposal, proof or code. It did write the R1 packet that Build followed.

Primary-claim verdict: PROVED
- Evidence, rerun on `238dc638`: `sh work/market-consensus/proof/cmd.sh`: 5 passed. The protected functions match `f05fc68`.
- Evidence, carried forward from `3cf3da07`, whose code and tests are identical. The five witnesses failed on a copy of HEAD without the candidate, each for the framed defect (`work/market-consensus/audit/red.log`). On a copy of the tree the view filter was removed, the theme rule was loosened and narrowed four ways, and the retire test was pointed back at the unfiltered overview. A witness failed each time (`audit/mut.log`).
- Evidence, carried forward, separate probe (`audit/rebuild.py`, `audit/browser_probe2.log`): the one captured request held the broker view. It held neither `pm_view`, including one entered as `PM_View`, and not the old consensus. A company with only a `pm_view` made no request, and its consensus became `superseded`.
- Evidence, carried forward, page in headless Chromium on a temporary database: the card reads Market consensus in English and the matching label in the other five languages. The `pm_view` is still listed, "house" appears nowhere in the page, and the company with only a `pm_view` has no card.
- Limit: an offline provider. Nothing judges what a live model writes. Our own note's text inside a company, theme or event still reaches the LLM, as Frame allows.

Guardrail verdicts:
- External views, every event and the right themes still reach the LLM, with rumor author accuracy unchanged: PROVED. Evidence: the first witness, the carried-forward mutations, and the existing `test_consensus_input_carries_rumor_author_accuracy_and_weighting_rule` in the full suite. Limit: one seeded graph.
- A database with the old applied wording still opens, keeps its revision and shows its old consensus, and a differing published file is still refused: PROVED. Evidence: the protected registry witness and the five refusal cases, rerun: 6 passed. Carried forward: the witness fails when `older_wording` is removed. The base code adopted the real old shipped wording on a temporary database. The candidate code then opened it, served it, ran a writable rebuild, and refused the old file (`audit/registry_probe.log`, `audit/browser_probe2.log`). Limit: temporary databases.
- `pm_view` records stay stored and listed, and `house_consensus` still reads as `consensus`: PROVED. Evidence: the pipeline and page witnesses, the browser run, and the alias case in `tests/test_vocab.py`. Limit: test data only.

Scope and duty verdict: scope HELD; duties HELD
- Evidence, scope: every changed file is in Frame's scope or an approved deviation, and the new `README.md` entry is the one step 7 requires. The shipped registry differs from the base only in the one definition. `get_entity_overview`, `upsert_consensus_view`, the extraction prompts and the queueing of rebuilds are untouched. All five listed invariants changed as stated. The fixture number and three `zh.json` lines are the approved deviations. The edits to existing tests remove only the dead argument.
- Evidence, duties: R1 is answered. The new entry says the applied registry accepts an older member definition, that members, aliases and fallback must match, and that published files are checked in full. Each part matches the code and is covered by its two named tests, which exist and pass. Its Why matches Frame's finding. The consensus input entry and its two tests also hold.
- Limit: `README.md:31` still says only that loading fails if the vocabularies differ. That is true of published files, and the new entry states the exception.

Test homes: all are permanent owners.
- `tests/test_pipeline.py`, `tests/test_web.py`: Proof's witnesses, in the pipeline and page suites. Build changed only two fakes, in `test_pipeline.py`.
- `tests/test_registry_governance.py`: the older wording witness and the refusal cases, with the other adoption tests.
- `tests/test_staged_extraction.py`: prompt and schema wording, beside the existing consensus prompt test.
- `tests/test_vocab.py`: the agreed description. `tests/test_i18n.py`: the six locales.
- `tests/test_llm_router.py`, `test_dashscope.py`, `test_gemini.py`, `test_canonical_vocabulary.py`: the removed argument only.
- `tests/fixtures/typed_registry_baseline_graph.json`: the approved number.

Full gates: PASS. All were rerun on `238dc638` with the worktree venv and this worktree's `src`.
- `python -m pytest -q -p no:cacheprovider tests`: 1740 passed (`work/market-consensus/audit/full2.log`).
- `ruff check .`: passed.
- `docs/prototypes/validate_claim_connections.py`: 0 failed.
- Limit: offline only.

Residual risks:
- Adopting the new wording takes two steps. On a database that adopted the old wording, `registry-apply` refuses the shipped file and asks for `registry-publish`. Publish needs a higher version, and the shipped file is still version 2. Publishing the same content as version 3 and then applying it worked, with no graph rows changed. `docs/deploy.md` and the deploy notice name only `registry-apply`. Until adoption, `repair` refuses. Browser record edits should refuse too, from reading the code. These rules predate the candidate.
- After the new wording is adopted, rolling the code back to the base stops that database from opening. This was tried on a copy. Publish and apply only once no rollback is planned.
- An operator-kept registry file with the old wording is refused until replaced, as Frame intends.
- Superseded consensus written with our views still shows under Prior Superseded Consensus History. Settled choice 1 leaves stored rows alone.
- The extraction prompts still say "fund consensus", and the card still says "Thesis Pillars:". Frame excludes the first and doesn't list the second.
- The five non-English labels haven't been checked by a native speaker.

Recommendation: ACCEPT
Packet: no rerun is needed. The human decides whether to commit and merge tree `238dc638`. Push, deploy, `registry-publish`, `registry-apply` and rebuilding consensus on a real database each need their own authorization.

## Revisions

### R1: 2026-12-01: duty violated, a missing README entry
- Verdict: REVISE. At git tree `3cf3da07ed86cb1d4d9a5e05141d1dd6aeb4fba5` the primary claim and all guardrails were PROVED and scope HELD, but `README.md` has no constraint entry for the applied registry loading with an older member definition.
- Changed: `README.md`, one constraint entry with its Why and Guarded by, as the packet says.
- Re-audit: ACCEPT. The entry matches the code, duties HELD; candidate `238dc6380cc61ffc91a1c85de4a4509aca950a10`
