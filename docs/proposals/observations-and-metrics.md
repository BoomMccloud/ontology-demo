---
proposal_id: "observations-and-metrics"
state: ACCEPTED
witness: independent
candidate: "git tree 97ac9074 @ .claude/worktrees/observations-and-metrics"
---

# Proposal: Observations and Metrics

Status: approved 2026-11-30, then simplified at the requester's word the same day: "we don't have any data yet, we're being too serious with all these labels, do something KISS", and "we need to know what the reporting currency is and populate it". (Typos in the quotes corrected.) This is the first half of step (c) of [Numbers, Dates and Memory for the Ontology and Claim Graph](ontology-and-claim-changes.md), changes 1 and 2. The second half is [measurable-predictions](measurable-predictions.md). Where this ledger is simpler than the plan, this ledger holds.

## First lists

The requester owns both lists. The agent drafted them.

| Metric | Definition | Unit |
| --- | --- | --- |
| Revenue | Total company revenue for the period | Money |
| EPS | Earnings per share | Money per share |
| Gross margin | Gross profit divided by revenue | Percent |
| Greater China revenue | Revenue the company reports for Greater China. Apple only, for now | Money |

| Company | Reporting currency |
| --- | --- |
| Apple, Microsoft, NVIDIA, Vertiv | USD |
| TSMC | TWD |

The currencies are the agent's general knowledge and fit the fake sample notes. They weren't checked against a filing.

## Proposal

Drafted under `proposal-intake`. The human owns and approves this section.

### Intent

Have an Observation type, with metric as metadata and one source for now. Store recurring metrics as dated values, so an analyst can compare what happened with what was expected. In the future, revisit claims so the team can make better predictions and do scenario planning.

### Tentative primary claim

An analyst can open a company and see, for the same metric and period, the actual value, the guidance and the market's estimate, each with its source.

### Why now

None stated.

### Known constraints

- Metric is metadata and not a type. Metrics come from a curated list that the requester owns.
- A single source per observation is enough for now.
- Start with revenue, EPS, gross margin and Greater China revenue, on the five covered companies.
- Financials are metrics on a company, not a separate model.
- A value records its metric, subject, unit, period, number or range, kind, source and as-of date. A revision adds a value instead of replacing one.
- Keep it simple. Few labels.
- A company's reporting currency is known and populated.
- No speaker is stored. If several people are quoted in one note, its author needs to make it clear.
- Inputs are typed and safe.
- An Observation never resolves a catalyst, grades a prediction, raises a question or counts as evidence.
- The contract is updated when this is built.
- This follows publish date. Claim history is on hold.

### Non-goals

- `STATED_IN` and `ASSERTED_BY`.
- Macro.
- The measurable test on a prediction, which is the second ledger.
- The team's own numbers, and one analyst's numbers.
- Numbers from notes already ingested.
- Removing or editing a wrong number.
- Stacking predictions by likelihood.
- Scenarios.
- Event supersession, and dates and scope on relationships.

### Open choices

None open. Settled on 2026-11-30:

1. **Kinds:** Actual, Guidance and Street estimate, as on 29 November. There is no perspective field.
2. **No GAAP or non-GAAP field.** Each value keeps the note's own words, such as "Non-GAAP **$2.68**", and shows them. Nothing is left out for lacking a label. This replaces the six-row list and the default basis.
3. **The words also carry** "approximate", "underlying" and "per ADR", so none of them is a field or a reason to leave a number out.
4. **Currency:** the one the note states, else the company's reporting currency. A plain `$` counts as unstated and means the reporting currency where that is USD. For TSMC a plain `$` isn't stored, since it isn't TWD. Nothing is converted.
5. **A wrong number** can't be removed or edited for now. Correcting a note's company still moves or removes its numbers.
6. **New notes only,** shown on the company page. The market's number is called "Street estimate" on screen, since the contract uses "market consensus" for `view:consensus`.
7. **Two ledgers,** this one first.
8. **No customer sign-off.** The requester is the customer.

### Contract amendment

Wording for `demo-data-model.md`, applied with Build.

- **New section, Observations:** "An Observation is one note putting one value on one metric, for one company and period. It isn't a node. It holds the metric, company, period start and end, number or range, currency for money, kind, the note's words, as-of date if the note states an exact day, and `source_doc_id`. Two notes make two. A revision adds one. A number that isn't for a metric on the list isn't stored, and neither is the team's own or one analyst's. Nothing is converted."
- **Metrics and reporting currency:** the two lists above.
- **Fixed words:** Kind is Actual, Guidance or Street estimate.
- **Event types:** "empirical facts" in place of "empirical observations".
- **Process note (O1):** ingestion also extracts Observations.
- **Which records can be chosen:** "An Observation is never a choice for C4 or C6, and raises no question."
- **Field-to-record map and Company page:** a Numbers section by metric and period, read from Observations, each with its kind, words and source. Empty ones are left out.
- **Part 5:** "No other field or table is added except a note's publish date, Observations, the metric list and a company's reporting currency. No node type or relation is added."
- **Decision 7:** add Observations, the metric list and reporting currency to its exceptions.

## Frame

Candidate: `06ed232 @ .claude/worktrees/observations-and-metrics (branch proposal/observations-and-metrics, at the tip of proposal/publish-date, which is built and not merged)`. Contract: `docs/prototypes/demo-data-model.md` blob `4da96a467d8e988fa654f8912494391f3d3e7b56`.

### Verified reality
- `uv run pytest -q -p no:cacheprovider`: 1050 passed. `uv run ruff check .` clean, `uv run python docs/prototypes/validate_claim_connections.py` 0 failed. Proves the suites were green before the change; limit: offline.
- `src/stock_ontology/db/schema.py:28-38`: a node's type is a closed `CHECK` of four. Proves a fifth type needs the `nodes` table rebuilt and a separate table doesn't; limit: read.
- `db/claims.py:148`, `pipeline.py:791-824`, `db/storage.py:1278`: evidence candidates, consensus input and the company overview read `nodes` and `edges`. Proves a separate table reaches none of them unless code adds it; limit: the agent and search weren't traced line by line.
- `pipeline.py:378-470, 521, 1209`, `models.py:353-388`: every path writes one note in one transaction, and staged results are rebuilt field by field in two places, as `published_text` now is. Proves one write point, and that a new list is lost on the staged path unless both carry it.
- `registry.py:134-140, 374-400`, `db/storage.py:176, 199-204`, `tests/test_registry_governance.py:274-283`: the applied registry's revision is recomputed from its dump and checked on every write. A subclass with one added empty list changed the revision of `ontology_registry.json`. Proves a plain new field makes existing databases refuse writes, and that `fiscal_year` already avoids it by leaving an empty value out of the dump.
- `worker.py:195-230`, `README.md:170`: ingestion is pinned to the applied registry. Proves an existing database stores no Observation until a person publishes and applies the lists.
- `registry.py:112-148, 832-870`: companies resolve by name, ticker or alias, and each has a fiscal year-end month history. Proves the company check and fiscal months exist; limit: months and not exact days.
- `tests/test_pipeline.py:1899`: a fiscal period isn't checked against the note, because notes name its quarter. The plan's FY2027 Q1 runs 1 Oct to 31 Dec 2026. Proves whole-month periods match the plan; limit: Apple's sample Q4 FY2026 ended 26 Sept, so a stored end day can differ from the note's.
- `vocab.py:572-609`, run through `coerce_facet_value("money", ...)`: `$2.10`, `\$4.92` and a negative amount are refused, `US$46.72B` and `NT$29.43` accepted. Proves the money kind can't carry these numbers as it stands.
- `db/storage.py:497-543, 564-589, 721-731`, `repair.py:114-121`, `pipeline.py:952, 971`: artifact removal, the orphan list, merge, and a note's entity removal and relink name their tables one by one. Proves each must learn the new table; a company foreign key without that blocks a merge.
- `web/research/views.py:908-966`, `templates/entity.html:13-17`, `README.md:245`: the company page takes frozen rows, one partial per section, with sources from `SourceCitation`. Proves where the section goes.
- `dates.py:26, 53`: `states_day` checks a day, and `published_day` already checks a verbatim passage against a note after collapsing whitespace. Proves both checks have a precedent.

### Final primary claim
- An analyst who opens one of the five companies sees, for the same metric and period, each actual, guidance and street estimate that a note ingested after this stated, with the note's words and a link to the note.

### Routing
- Witness: `independent`
- Why: it adds a stored table, the extraction schema and prompts, the registry's shape, and merge, correction and repair paths.
- Human-owned irreversible action: merging or pushing, deploying, `registry-publish` and `registry-apply` on a real database, and opening or ingesting into the real or server database.

### Decisive witness
- Layer: worker-backed integration with a fake LLM, staged and single-call, read through the stored rows and `GET /entity/{id}`.
- Permanent owner: `tests/test_observations.py`, authored by Proof.
- Witness: an actual, guidance and street estimate for one metric and period, from separate notes, show together, each with its words and source, for `process`, worker scan and `ingest`, and after a second open. A second note's equal number is a second row. GAAP and non-GAAP EPS in one note are two rows. A plain `$` takes USD for Apple and isn't stored for TSMC; `US$` and `NT$` are kept as stated. Not stored: a metric off the list, a company outside the registry, Greater China revenue for another company, a kind outside the three, words not in the note, a number not in those words, and no period.
- Limit: a fake LLM can't prove that a live model picks the right kind or period, or skips the team's own and one analyst's numbers. Those rules live in the prompt. Code can't tell whose note it is.

### Guardrail claims
- An Observation is only shown. With or without them, a note gives the same nodes, edges, match and evidence eligibility, suggestions, questions, consensus input, search results and agent answers.
- A stored Observation isn't edited or replaced by a later note, reprocessing or a forced ingest. It goes only with its note's artifacts or a correction that removes its company from the note, and its company follows a merge or relink.
- An older database, and an applied registry without metrics, open, write and serve pages as before with their revision unchanged, and store no Observations until the lists are applied. Opened read-only without the table, the company page still works.

### Supporting obligations
- `registry.py`, `ontology_registry.json`: a `MetricSpec` list (name, definition, unit, optional companies) and a company's `reporting_currency`, each left out of the dump when empty, with the two lists populated. `schema_stamp` unchanged. Unit test beside `tests/test_registry_governance.py:274`.
- `models.py`, `llm/prompts.py`: one `observations` list on `EventStageResult` and `ExtractionResult`, owned by the event run. Each names metric, company reference, kind, period, low and high, currency or none, as-of or none, and the verbatim words. The official metric names come from the applied registry.
- One small module for the rules: the words are in the note after collapsing whitespace, each stored number is stated in them with its scale read exactly, currency as settled, as-of by `states_day`, negatives allowed. Unit tests.
- Periods: a fiscal quarter or year becomes whole months from the company's `fiscal_year`, and a named month or range its own months. No period, no Observation.
- `pipeline.py`: carry the list through both staged rebuilds and write in the note's transaction. A refused number is counted and dropped and repeats nothing.
- `db/schema.py`, `db/storage.py`, `repair.py`, `pipeline.py`: one `observations` table with `company_id` and `source_doc_id`, covered by artifact removal, the orphan list and counts, merge, `registry_rollout_rows`, and a note's entity removal and relink. Unit tests beside `tests/test_db.py` and `tests/test_repair.py`.
- `web/research/views.py`, one section partial, six locales: grouped by metric and period, newest first, every value shown, no difference calculated.

### Allowed scope
- Reuse: the event run, the note transaction, the `fiscal_year` dump rule, `resolve_company`, `states_day`, the passage check, `SourceCitation` and the section partials. The money kind isn't reused, since it refuses negatives and a plain `$`.
- Cheaper alternative: numbers as facets on earnings events. Rejected, because one event can't hold several values or an estimate beside an actual. A fifth node type was also rejected, because it rebuilds `nodes` and puts Observations into consensus, search and evidence.
- Include: the obligations above, their tests, the entries below, and the contract amendment.
- Exclude/protect: the measurable test, claim tables and jobs, old notes, editing Observations, the agent, search, audit suggestions and Registry pages, `tests/test_publish_date.py`, `proposal/claim-history`, live LLM calls, and the real and `.demo` databases.

### Invariants changed
- `tests/test_staged_extraction.py:132`: today: `EventStageResult` is exactly `events`, `edges` and `published_text`; after: also `observations`.
- `docs/prototypes/demo-data-model.md:372, 382`: today: no other field or table except a publish date, and nothing added to the ontology; after: as the amendment says.
- `docs/prototypes/demo-data-model.md:31, 38`: today: "empirical observations"; after: "empirical facts".
- `docs/prototypes/demo-data-model.md:87`: today: O1 extracts nodes and edges; after: also Observations.
- `docs/architecture/pipeline.md:61-65`, `llm.md:23-26`, `ontology.md:15, 33-40`: today: the event run returns events, edges and the publish passage, and the registry lists no metrics or currency; after: also Observations, the metric list and reporting currency.
- `docs/architecture/storage.md` (tables, merge and artifact removal) and `web.md` (entity page): today: without Observations; after: with them.
- `tests/test_architecture.py:24` and `docs/architecture/README.md:8, 36`: today: the module maps have no rules module; after: they list the one this adds. Missed by the first Frame and added during Build on the builder's request. The rule, that every file is mapped, is unchanged.
- Searched README, `docs/architecture` and tests. No README rule is overridden. `README.md:155, 161, 170, 182, 188, 245` are kept as guardrails.

### Decisions required
- None.

## Proof

Candidate: `06ed232 @ .claude/worktrees/observations-and-metrics`, plus the uncommitted `tests/test_observations.py`. No product code, registry, doc or existing test was changed.

**Protected witness**

A fake model answers through the real prompts, stage schemas and `BaseLLMProvider` calls. The worker ingests each note into a temporary database. "Stored and shown" means the exact set of rows in `observations`, joined to note and company. It also means `GET /entity/{id}` has one group per metric and period, whose heading has the metric and both ISO days. Each value there has the note's words, exactly one kind label and a link to its note, and newer periods come first within a metric. It's checked again after a second writable open, except where a limit says otherwise.

- Primary claim, shown together: `tests/test_observations.py` / `test_actual_guidance_and_street_estimate_show_together` (6 cases)
  - Defect and boundary: a number is lost or merged between the model's answer, the staged rebuilds, the note's transaction and the page; crosses LLM schema, pipeline, database and web.
  - Assertion: an actual, a guidance range and a street estimate from three notes, and a fourth note's equal actual, are four rows in one group, for `process`, scan and `ingest`, staged and single-call. A company without numbers has no section. The run that names numbers is given all four metric names. Proves the path. Limit: a fake model picks the kind and period.
- Primary claim, what is kept: `test_every_metric_and_the_sample_notes_number_forms_are_kept` (2), `test_a_number_takes_the_notes_currency_or_else_the_companys` (2), `test_a_stated_currency_is_never_stored_as_another` (4), `test_a_day_is_kept_only_when_the_note_states_it` (1)
  - Defect and boundary: a valid number is refused, misread or given the wrong currency, period or day; crosses model output into stored data.
  - Assertion: GAAP and non-GAAP EPS in one note are two rows. Table cells, escaped `\$`, bold, reflowed words, ranges, percents, a negative, and B, million, billion and trillion are kept. Periods for Apple, Microsoft, NVIDIA and TSMC fiscal years, a leap February and a month range give whole months. A plain `$` or no currency is USD for Apple. For TSMC no currency is TWD, a plain `$` isn't stored whatever the model calls it, and `US$` and `NT$` are kept. Limit: where the model's currency contradicts the words, the test allows refusing it or storing the words' currency.
- Primary claim, retries: `test_a_retried_run_stores_the_kept_extractions_numbers_once` (6)
  - Defect and boundary: a repeated run duplicates a number or keeps a refused answer's; crosses the retry loop and the job queue.
  - Assertion: a later run refused, the naming run refused after another number, and a retried job each leave one row, the kept extraction's. Limit: in single-call, the later run and the naming run are the same call.
- Primary claim, what isn't stored: `test_a_number_that_breaks_a_rule_is_dropped_alone` (48), `test_the_same_number_is_kept_when_it_breaks_no_rule` (1)
  - Defect and boundary: an unlisted, unstated or unreadable number is stored, or one costs the note; crosses model output into stored data.
  - Assertion: each case changes one thing about a number the control test keeps, beside a good number in the same answer. Only the good one is stored, and the extraction runs once. Cases: metric off the list or blank; a company outside the registry or none; Greater China revenue for Microsoft; a kind outside the three or null; words not in the note, blank or cut inside a number; a number not in the words, part of one, of the wrong or no scale, with an added sign, with a high not in the words, or null; no, blank or unreadable period, no such quarter, no such month. Limit: words cut after the digits and before " billion" aren't tested.
- Guardrail, not edited or replaced: `test_a_stored_number_outlives_what_happens_to_its_note` (9)
  - Defect and boundary: ingestion, correction or repair rewrites a stored number; crosses jobs into stored data.
  - Assertion: whole rows are unchanged after a rescan, a revising note (which adds one), a move, a changed file, a missing file, Process again, forced ingest, a person correction with removal of that person and an unrelated company, and a `repair` job, while the model would now answer differently. Limit: it can't prove no other route edits a row; Audit reads the diff for that.
- Guardrail, goes or moves only with its note or company: `test_a_number_goes_with_its_notes_artifacts`, `test_repair_removes_a_number_whose_note_is_gone`, `test_removing_a_company_from_a_note_removes_only_that_notes_numbers_for_it`, `test_relinking_a_notes_company_moves_only_that_notes_numbers_for_it`, `test_a_merged_companys_numbers_follow_it`
  - Defect and boundary: a path that names its tables one by one leaves, loses or moves the wrong numbers; crosses storage, corrections and repair.
  - Assertion: only that note's, or that note's and company's, rows go or move. A move changes `company_id` and nothing else. Except for the orphan case, the pages agree. Limit: not repeated after a second open. Relinking a Greater China number, or a plain-`$` number to TSMC, isn't tested; both move unchanged.
- Guardrail, older databases and registries: `test_an_older_database_gains_the_table_and_its_notes_stay_without_numbers`, `test_an_older_database_opened_read_only_still_serves_its_pages`, `test_an_applied_registry_without_the_lists_works_as_before_until_they_are_applied`
  - Defect and boundary: the upgrade backfills, changes a revision or stamp, or a read needs the table; crosses schema, registry identity and reads.
  - Assertion: a writable open adds the table and leaves the registry metadata unchanged. Old notes stay without numbers after Process and forced ingest, and a new note gets its own. Read-only without the table, the company page, `/`, `/catalog`, `/search` and `/companies` answer 200. A registry applied before the lists accepts writes, keeps its revision and stores nothing, and still does after a publish. After apply, a new note's numbers are stored. Limit: the old database is a current one with the table dropped.
- Guardrail, only shown: `test_numbers_reach_nothing_but_their_section`
  - Defect and boundary: a number reaches a node, a claim rule, model input, search or the agent; crosses the table into the ontology and claim graph.
  - Assertion: two workspaces that differ only in whether the model names numbers have the same nodes, edges, match, thesis and outcome eligibility, evidence links, search, every model call's input, the agent's answer over all eight tools, and the `/`, companies, thesis, theme, search and note pages and other company sections. The words are in no ordinary table but `observations`. Limit: IDs and timestamps are normalized, search uses no embeddings, virtual tables aren't read, and page lines are compared sorted.
- Protected paths: `tests/test_observations.py`.
- Protected revision: git blob `68043e9c9b3b80498c2ddcb98b5c5b1e14c5f8b8`, in the object store. Uncommitted.

**Names fixed for Build** (top of the test file)
- Answer: each item of `observations` is an object with `metric`, `company_ref` (an ID or temp ID, as edges use), `kind`, `period`, `low`, `high`, `currency`, `as_of`, `words`. `period` is `FY2027`, `FY2027 Q1`, `2026-11` or `2026-10/2026-12`. Amounts are in whole units, and percents in percent points. A single number is both `low` and `high`. `currency` is a 3-letter code or null. One item with a null or out-of-list value must not fail the whole answer's validation.
- Columns: `id`, `company_id`, `source_doc_id`, `metric`, `kind`, `period_start`, `period_end`, `low`, `high`, `currency` (NULL for percent), `words`, `as_of`. `kind` is `actual`, `guidance` or `street_estimate`. `low` and `high` read back as the exact number.
- Registry JSON: top-level `metrics`, and `reporting_currency` on a company. Units and `MetricSpec` fields aren't fixed.
- Page: `<section id="sec-numbers"` first attribute; an element with `data-observation-group` per metric and period, whose heading (metric, ISO start and end) comes before its values; an element with `data-observation-id="<row id>"` per value, holding the words, `Actual`, `Guidance` or `Street estimate`, and `href="/catalog?file=<path>`. Order inside a group isn't fixed.
- Technical choices: as-of is checked against the whole note, and an unstated day is left empty while the number is kept. In `US$52.3B–$54.3B` the second `$` belongs to the first currency. Words cut inside a number aren't the note's words.

**Red evidence**
- `uv run pytest tests/test_observations.py -q -rA --tb=short`: 88 failed, 0 passed, no collection, import or fixture error; log: `work/observations-and-metrics/proof/red.log` (gitignored). The orchestrator reran it on the same blob: 88 failed, no collection, import or fixture error.
  - 86 fail because no row is stored where one is required. Of these, 15 stop at their opening step, which needs three stored numbers.
  - 1, the older database opened writable, fails because no table is added.
  - 1, reaching nothing else, fails because the workspace with numbers has none.
- No witness passes today. The negative halves are true today because nothing is stored, and RED is seen at the positive number each test requires.
- Witness check, not proof and not product code: a throwaway implementation in a scratch copy passes 88 of 88; log: `proof/reference-green.log`. It isn't a design for Build. 53 defects were injected. The first run killed 50 of 52. One survivor was a badly written defect and one a real gap, using the published registry instead of the applied one. Both were fixed, a second form was added, and all three are then killed. Two dump defects were rerun against the final test and killed. The other 48 weren't rerun after that edit; logs: `proof/mutants.log`, `proof/mutants-2.log`.
- `uv run pytest -q -p no:cacheprovider --ignore=tests/test_observations.py`: 1050 passed, for the Proof author and again for the orchestrator. `uv run ruff check .` clean.

**Supporting test plan**
- `MetricSpec` and `reporting_currency` left out of the dump when empty, `schema_stamp` unchanged, and the two lists as the ledger has them: `tests/test_registry_governance.py`.
- `EventStageResult` gains `observations`, both staged rebuilds carry it, an answer without it validates, and the sent schema is one providers accept: `tests/test_staged_extraction.py:132`, `tests/test_llm_router.py`.
- Both prompts define the three kinds and say to skip the team's own and one analyst's numbers, and metric names come from the applied registry: `tests/test_staged_extraction.py`.
- The rules module's cases, including words that stop before their scale: its own unit test.
- A refused number is counted in `invalid_facets_dropped`: `tests/test_staged_extraction.py`.
- Counts, `registry_rollout_rows`, and merge with both companies holding numbers: `tests/test_db.py`, `tests/test_repair.py`.
- The section's labels in six locales: `tests/test_i18n.py`. The witness reads English only.
- Order inside a group and the no-calculation rule: `tests/test_web_research.py`.

## Build

Candidate: the uncommitted tree on `06ed232 @ .claude/worktrees/observations-and-metrics`. Git tree `00045bfde02fb8f25b662f532b2e03a4ffe882de` is the whole working tree with `docs/proposals/` left at HEAD.

### Files changed
- `src/stock_ontology/observations.py` (new): the rules. The model only points at words. The number, scale, currency and period are read exactly, or the number is refused.
- `registry.py`, `ontology_registry.json`: `MetricSpec`, `metrics` and `reporting_currency`, left out of the dump when empty, and the two lists. `version` stays 2.
- `models.py`, `llm/prompts.py`: `observations` on `EventStageResult` and `ExtractionResult`, and one rules block in the single-call and event prompts. A bad value reads as None, and an item that isn't an object is dropped.
- `pipeline.py`: the catalog lists the applied registry's metrics, both staged rebuilds carry the list, and rows are written in the note's transaction. A refused number is counted under `observations` and repeats nothing.
- `db/schema.py`, `db/storage.py`, `repair.py`: the `observations` table, covered by artifact removal, orphan list and counts, merge, rollout rows, and a note's entity removal and relink. Reading works without the table.
- `web/research/views.py`, `templates/entity.html`, `templates/partials/section_numbers.html` (new), six locales: the Numbers section, after Themes.
- `docs/prototypes/demo-data-model.md`: the amendment, with Kind's words in the Observations section and one "Built" row in Part 5. `README.md`: one new Ingestion constraint. `docs/architecture/pipeline.md`, `llm.md`, `ontology.md`, `storage.md`, `web.md`.
- `tests/test_staged_extraction.py:132` as Frame lists, `tests/test_observation_rules.py` (new), and new tests in `test_staged_extraction.py`, `test_registry_governance.py`, `test_llm_router.py`, `test_db.py`, `test_repair.py`, `test_i18n.py` and `test_web_research.py`. The builder reports existing assertions in those files unchanged, apart from line 132.

### Unit evidence
- RED, run after the code, with empty stubs on an export of HEAD: 102 failed, 237 passed. Refusal cases have no RED of their own. GREEN on the same eight files: 339 passed; logs: `work/observations-and-metrics/build/red.log`, `green.log` (gitignored).

### Green evidence
- `uv run pytest tests/test_observations.py -q`: 88 passed, for the builder and again for the orchestrator.
- `git hash-object tests/test_observations.py`: `68043e9c9b3b80498c2ddcb98b5c5b1e14c5f8b8`, unchanged. `tests/test_publish_date.py` matches HEAD.
- `uv run pytest -q -p no:cacheprovider`: 1295 passed, for the builder and again for the orchestrator. The builder's first run gave 2 failed and 1293 passed, both the unregistered module.
- `uv run ruff check .` clean. `uv run python docs/prototypes/validate_claim_connections.py`: 0 failed.
- Orchestrator check, not a test: the sample NVIDIA, Apple and TSMC earnings notes with a fake model naming 22 numbers stored 22 of 22. NVIDIA's company page was rendered to a static file and looked at in a browser at desktop and phone width, with no sideways scroll on the phone.
- Not run: a live model, the served app, and the real or `.demo` database.

### Repair after R1
- Candidate: git tree `97ac9074db19779a0866a1cc216f2267d9d27856`. Against `00045bfd` only `src/stock_ontology/observations.py` (174 to 204 lines) and `tests/test_observation_rules.py` (165 to 237) differ.
- Markdown emphasis and escapes are removed before numbers are read. Range ends joined by a spaced dash, "to" or "between A and B" are read, and ends that share a scale, percent sign or currency must be quoted together. A currency word other than "dollars" or "US dollars", or a symbol it doesn't know, is refused. A number alone in parentheses with no scale is refused. A number followed by a scale that isn't attached is unreadable.
- RED, new cases against the old code: `uv run pytest -q tests/test_observation_rules.py`, 115 failed, 300 passed. 16 cases added after have no RED run. GREEN: 431 passed.
- Builder and orchestrator: the witness 88 passed on the same blob, `uv run pytest -q -p no:cacheprovider` 1592 passed, ruff clean, contract validator 0 failed, 22 of 22 sample numbers stored. The orchestrator reran its probes: finding 1 stored right, 2 to 4 stored right or refused.
- Two of the builder's own unit cases changed: "46.2 billion New Taiwan dollars" is now refused for TSMC, and `US$**46.2 billion**` is now USD.
- Still unsure, from the builder: `EPS ($1.99)` and `(47.9%)` are refused. Euros, yen and yuan as words are refused. Currency words are a list, so `GBp 5` still reads as unstated. `$143.8&nbsp;B` quoted as `$143.8` stores 143.8, and `$1 432 million` quoted as `$1` stores 1. A range printed whole at both ends can be quoted by one end. `A $5B` is read as a plain `$`. "2026 – 5 billion" is read as a range, so "5 billion" is refused there.

### Intervention record
- `None`. The repository has no intervention ledger.

### Deviations
- `tests/test_architecture.py` and `docs/architecture/README.md:8, 36` register the new module. The orchestrator approved it mid-run as a Frame gap, and it's now in Invariants changed.

Points for Audit, where the builder chose or is unsure:
- Each row also shows the stored value, such as `USD 143,800,000,000`. As-of is stored and not shown. Words show their raw markdown, so `**` is visible, and $2.70 shows as `USD 2.7`.
- The same number named twice in one note with identical words, kind and period makes one row. Different words make two.
- An as-of day the note doesn't state is emptied and not counted.
- A number for a company in the catalog that the note neither extracted nor linked is stored, and the note's entity list isn't changed. To remove it, someone adds the company to the note and then removes it.
- A currency that contradicts the words refuses the number. A currency given only outside the words, such as a table header, isn't seen, so a TSMC "46.2 billion" under a "US$" header would be stored as TWD if the model answers null.
- Only English scales are read. `($0.12)` isn't read as negative. A percent metric needs a percent sign in the words. A bare number with no scale or currency is accepted for money.
- Words that quote one full end of a range are accepted as a single number.
- Renaming Apple in the registry would stop Greater China revenue, because the metric lists its company by name.
- All three extraction runs see the metric list in the shared catalog. Only the event run or single call asks for numbers.

## Audit

Candidate: `git tree 97ac9074db19779a0866a1cc216f2267d9d27856` (working tree on `06ed232 @ .claude/worktrees/observations-and-metrics`, `docs/proposals` left at HEAD). Recomputed before and after by the auditor: same tree.

Independence: the first Audit's context, which authored none of the proposal, proof, code or repair.

Primary-claim verdict: PROVED.
- Witness: blob `68043e9c9b3b80498c2ddcb98b5c5b1e14c5f8b8`, unchanged. 88 failed on an export of HEAD in the first Audit. It passes at this candidate.
- Finding 1, answered. Through the worker the five range forms are stored right. One end alone, or an unscaled end, is refused.
- Finding 2, answered. Every currency word in it is refused or stored as itself, except `GBp 5`, an exotic code that also needs the model to miss it.
- Finding 3, answered. `($0.12)`, `(0.12)` and `$(0.12)` are refused as 0.12.
- Finding 4, answered for every form it named.
- About 95 more ordinary forms were read right through `read_observation`. 11 defects put into a copy of the module, 10 killed by the unit tests. The survivor removes the null for an unattached scale, which a probe shows is refused.
- Limit: a fake model answers. No live model was run, and no real, `.demo` or server database was opened.

Guardrail verdicts: all three PROVED, by the same tests as the first Audit, which pass. The repair touches no reader or writer of the table, and `schema.py`, `storage.py`, `registry.py`, `pipeline.py` and `repair.py` are unchanged since. Limits as in the first Audit: search uses no embeddings, virtual tables aren't read, "no other path" rests on reading the diff and grep, and the old database is a current one with the table dropped.

Scope and duty verdict: scope HELD; duties HELD. Only `src/stock_ontology/observations.py` and `tests/test_observation_rules.py` differ from `00045bfd`. `README.md:191` holds as a rule. `tests/test_publish_date.py` matches HEAD.

Test homes: `tests/test_observations.py`, `tests/test_observation_rules.py`, and the files Proof's supporting plan names.

Full gates: PASS. `uv run pytest -q -p no:cacheprovider` 1592 passed. `tests/test_observations.py` and `tests/test_publish_date.py` 166 passed. `uv run ruff check . --no-cache` clean. `validate_claim_connections.py` 0 failed. The "A.A" run takes 0.01 s.

Residual risks, dropped although the note states it:
- A number alone in parentheses with no scale: `($1.99)`, `(47.9%)`, `(45%–46%)`. The ranges were kept before the repair. It's the most likely real loss.
- A currency word close after a number, including the verb "won" (`$143.8B and won share`), and a word starting "mil" or "bil" right after one (`$143.8B billings`).
- Two capitals before a `$`, "between about A and B", `NT$980–$990 billion`, NT dollars, euros, yen and yuan in words, and unmarked numbers after a year and a dash.
- A refused number is only counted. No page shows that one was missed.

Residual risks, a wrong number possible, each needing a model error:
- The second end of `HK$5B–$6B` quoted alone, `GBp 5`, `A $5B`, `$143.8&nbsp;B` quoted as `$143.8`, and `$1 432 million` quoted in part.
- Words that leave out a currency or scale they don't touch, such as a table header.
- `loss of $0.12` answered 0.12 is stored as a positive. Any bare number can pass as money, such as a year.
- The kind, the period, and whose number it is rest on the prompt alone.

Other residual risks: renaming Apple stops Greater China revenue without a warning; a relink moves numbers unchanged, even to a person or another company; a number for a company not linked to the note can be removed only after adding that company; a registry preview made before notes store numbers must be made again.

Recommendation: ACCEPT
Packet: no rework. Committing, merging, pushing, deploying, `registry-publish` and `registry-apply` on a real database, and any live-model check wait on the human. Keeping parenthesized EPS or percent ranges would be a small follow-up. Re-audit only if `src`, `tests` or `README.md:191` changes.

## Revisions

### R1: 2026-11-30: primary claim unproved, and exact scale and settled currency violated
- Verdict: REVISE. Four number-reading bugs in `src/stock_ontology/observations.py` at git tree `00045bfde02fb8f25b662f532b2e03a4ffe882de`: correctly answered ranges dropped, a currency stated in the words stored as another, a parenthesized negative stored as a positive, and a number stored without its scale. The guardrails were PROVED and scope HELD.
- Changed: `src/stock_ontology/observations.py`, `tests/test_observation_rules.py`. The range forms are read, and the other three are read right or refused.
- Re-audit: ACCEPT. All four findings answered, guardrails PROVED, scope and duties HELD; candidate `97ac9074db19779a0866a1cc216f2267d9d27856`
