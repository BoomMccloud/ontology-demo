---
proposal_id: "dated-relationships"
state: REVISING
witness: independent
candidate: "e6d8e4d @ worktree/observation-wrong-metric-a1bd45"
---

# Proposal: Dated Relationships

Status: set aside by the requester on 2026-12-01, reopened by the requester on 2026-12-02 and resumed the same day once one shared `Period` (`src/stock_ontology/types.py`, from [registry typed definitions](registry-typed-definitions.md)) was on `main`. The requester's answers on 2026-12-02 are under [Decisions recorded](#decisions-recorded-2026-12-02) and replace the draft's dates wording where they differ. This is change 4 of [Numbers, Dates and Memory for the Ontology and Claim Graph](ontology-and-claim-changes.md), which explains it, and the second half of step 1.3 of the epic. It follows [replaced events](replaced-events-and-dated-relationships.md).

## What it's for

| A note says | Today | After |
| --- | --- | --- |
| A person was CFO until 2024 and CEO after. | One job link. The second merges into the first, and the first role is kept. | Two links: CFO until 2024, and CEO from 2024. |
| Two companies compete in etching and lithography. | One `COMPETE` link, for the first area. | Two links, one for each area. |
| A supply deal ended in 2025. | A link with no end, so it looks current. | A link that says "until 2025". |
| A doesn't compete with B. | It can be stored as A competes with B. | Nothing is stored. The sentence stays in the note. |

The examples are made up.

## Proposal

Drafted under `proposal-intake`. The human owns and approves this section.

### Intent

Let a current and a former relationship both be true in their own periods. Never store "A doesn't compete with B" as "A competes with B".

### Tentative primary claim

When a note gives a relationship's dates or scope, a reader of either end's page sees them, and one note's relationships that differ in them are kept apart.

### Why now

It should come before the first real notes. A note is extracted once, so links merged before this can't be recovered from the stored graph. All current data is fake, so nothing is lost until then.

### Known constraints

From the approved plan, and from the requester's answers since:

- Dates and scope apply to `BUY`, `COMPETE`, `OWNS` and `WORKS_AT`. They are part of what makes two relationships different.
- A relationship with no dates or scope is unknown, and not "always". Existing ones stay valid.
- The same relationship from two notes is still two.
- A denied relationship isn't stored.
- `SUPPORTS` and `CONTRADICTS` endpoints, and what existing facets mean, stay the same.
- The contract is updated before this is built.
- Keep it simple.

### Non-goals

- Notes already ingested.
- Working out which relationship is current, or ending one because a later note says so.
- A new page, or hiding a relationship that ended.
- Dates and scope on any other relation.
- Storing what a denied relationship was.

### Open choices

1. **Include dates now, or only scope?** Recommended: include dates. Without them an ended deal still looks current. Scope alone is smaller, as it uses fields that exist and asks the LLM for nothing new. The risk in dates is a misread date. Only a date the note states is kept, and a PM can correct it.

Taken as recommended, unless the requester overrules them:

1. **Scope has no new field.** It's `role` on `WORKS_AT`, `area` on `COMPETE` and `product_type` on `BUY`, which exist. `OWNS` has dates only.
2. **The LLM reads the dates**, as the requester asked for publish dates. A date is a day, a month or a year, as the note states it. None is guessed.
3. **A PM can change or clear dates and scope** with the relationship form that exists.
4. **Scope is free text.** Two spellings of one area in one note make two links. Letter case and spaces don't count.
5. **A denied relationship is left out by the LLM's instructions.** Nothing in the code can tell that the LLM missed one.

### Decisions recorded (2026-12-02)

The requester's answers in the session that reopened this, in their words where short:

1. **A period, not a date.** "An event with a specific occurrence date and an event that covers a period are separate concepts." A relationship holds over a period. It never has an occurrence date.
2. **One definition.** A relationship's period is the shared `Period` from `src/stock_ontology/types.py`, declared as a registry facet of kind `period`, the same as an event's. No second definition of start and end.
3. **Dates at the note's level.** "[Year] Required [Month] Optional [Day] Optional, so we record at the level of the note." Each end is `YYYY`, `YYYY-MM` or `YYYY-MM-DD`, never guessed.
4. **No open "since" or "until".** "Skip since, until … it should be noted at ingestion and converted into actual time periods." A stored period always has both ends. "Since 2019" in a note that states its own date becomes `2019` to that date. A period whose other end the note doesn't give is not stored, and the link stays undated.
5. **Dates now.** Open choice 1 below is settled as recommended, with the requester's resume on 2026-12-02.
6. **`BUY` keeps a period.** It is the standing supply link, not a purchase. A one-off purchase or order stays an `event:news`.

### Contract amendment

Proposed wording for `demo-data-model.md`, to be applied just before building:

- **Edges:** `BUY`, `COMPETE`, `OWNS` and `WORKS_AT` can carry a `period`: a start and an end, each a year, a month or a day as the note states it, and both always present. In one note, edges with the same ends and relation that differ in `period` or in `role`, `area` or `product_type` are separate edges. An edge with no period is unknown, and not "always". A denied relationship isn't stored.
- **Relationship correction (O2):** a PM can set or clear the period.
- **Part 5:** add this period to what may be added.

## Frame

Candidate: `eeaa9ea @ worktree/observation-wrong-metric-a1bd45 (branch claude/dated-relationships-9ad8d6)`

### Verified reality
- `src/stock_ontology/types.py` `Period`, `PartialDate` — prove one shared period with ends at `YYYY`, `YYYY-MM` or `YYYY-MM-DD` and a level-aware order check; limit: no relation uses it yet.
- `ontology_registry.json` `facet_schema.node.event.period` (`kind: period`) and `vocab.py` `FACET_KIND_TYPES["period"]`, `coerce_facet_value` (kind `period` → `Period.model_validate`) — prove a `period` facet kind already flows from the registry; limit: `facet_schema.relation` gives `WORKS_AT.role`, `BUY.confidence`/`product_type`, `COMPETE.area`, `OWNS.transaction_value` and no `period`.
- `models.py` `FacetKV`, `facets_list_to_dict` — an edge facet value that starts with `{` is parsed as JSON, so a `{"start","end"}` period can arrive through an extracted edge's `facets` with no new model field; limit: the prompt never asks for it.
- `pipeline.py` `_write_extraction` step 3 and `clean()` with `REGENERATE_KINDS = ("date", "money", "period")` — an invalid optional `period` regenerates the note, then is dropped on the last try; limit: event-side behaviour, shown by `tests/test_pipeline.py::test_pipeline_stores_an_earnings_event_without_a_reversed_or_partial_period`.
- `db/storage.py` `upsert_edge` — merges a new edge into an existing one with the same `(from_id, to_id, relation, source_doc_id)` via `merge_edge_facets`, keeping the first non-empty value of each facet; limit: this is the merge that loses a second role, area, product type or period.
- `registry.py` `check_note_edge(existing=…)` and `services/corrections.py:91` — the O2 correction refuses an edge whose `(from, to, relation)` the note already has, and lets a PM set or clear any registry-listed facet except `basis`; limit: identity ignores facets.
- `repair.py` `_delete_duplicate_edges` — merges edges with the same `(from, to, relation, source doc)`; limit: would re-merge edges this change keeps apart.
- `db/storage.py` entity relationships (`related_map`, around `dup_rel`) and the neighborhood walk (`edges_by_key`) — merge one neighbor's same-relation edges for display; limit: across notes, by design today.
- `web/shared.py` `format_facet_value` renders a dict that isn't money as JSON; `web/ontology/views.py` `editable_facets` and `partials/ontology_registry.html` show a relationship's facets raw; `web/static/editor.js` `relationshipEditor` builds one input per registry facet, and `facetValue` parses only list, number and money.
- `llm/prompts.py` lines 75-76 and 117-118 — the one-shot and staged entity prompts describe `BUY`, `COMPETE`, `OWNS`, `WORKS_AT` and say nothing about dates or denials.
- Baseline: `uv run pytest -q -p no:cacheprovider -x` on `2275b30` (this branch's base, same code as `eeaa9ea`) — 1787 passed.

### Final primary claim
- When a note states a period for a `BUY`, `COMPETE`, `OWNS` or `WORKS_AT` relationship, the stored edge carries it as the registry `period` facet (the shared `Period`), and a reader of either end's ontology page sees it; one note's same-ends, same-relation edges that differ in `period` or in `role`, `area` or `product_type` (ignoring case and spacing) are stored and shown as separate edges.

### Routing
- Witness: `independent`
- Why: it changes how ingestion identifies and merges stored edges in `ontology.db`, and what the PM correction accepts, so it reaches stored data and the ingest lifecycle.
- Human-owned irreversible action: merging into `main`, deploying, and restarting the mock database. No stage does these.

### Decisive witness
- Layer: offline pipeline and service tests with fake LLM clients over a temporary database.
- Permanent owner: `tests/test_relation_facets.py` (relation facets and edge identity), with the O2 path in `tests/test_relationships.py` or `tests/test_web_ontology.py`.
- Witness: a fake extraction for one note with `WORKS_AT` person→company twice (`role` CFO, `period` 2019–2024; `role` CEO, `period` 2024–2026) and `COMPETE` twice (`area` "Etching" and "lithography") stores four edges with those facets; the same two `WORKS_AT` edges differing only in `period` are two edges; two `COMPETE` edges whose `area` differs only in case or spacing are one; a period on a relation that doesn't declare it, or a reversed period, is not stored and the note still ingests.

### Guardrail claims
- A PM can set and clear a relationship's `period` through the existing O2 correction, and adding an edge that differs from an existing one in the same note only in `period` or scope is accepted, while an identical one is still refused as already recorded.
- Edges with no period and no scope, edges from two notes, and every other relation (`EXPOSED_TO`, `ABOUT`, `RELATES_TO`, `SUPPORTS`, `CONTRADICTS`, `AUTHORED_BY`, `SUPERSEDES`) keep today's identity and merge behaviour; repair doesn't re-merge edges this change keeps apart.
- The extraction prompts ask for a period only as the note states it, closed at the note's own date for "since", never open-ended or guessed, and tell the model not to emit a denied relationship.

### Supporting obligations
- Registry: add `period: {kind: period, required: false}` to `facet_schema.relation` for `BUY`, `COMPETE`, `OWNS`, `WORKS_AT` in `ontology_registry.json` (no new kind, no new model).
- One edge-identity helper, derived from the registry: an edge's identity is `(from, to, relation, source doc)` plus each of its relation's `text` and `period` facets, text compared after case-folding and collapsing spaces. Use it in `upsert_edge`, `check_note_edge`'s `existing`, repair's duplicate grouping, and the display merges, so one rule decides "same edge". Unit-test candidates: same ends differing in period; in role; in case only; no facets; two notes.
- Prompts: in both entity prompts, put `period` in the edge's `facets` as `{"start","end"}`, each `YYYY`, `YYYY-MM` or `YYYY-MM-DD` as the note states it; "since X" ends at the note's own date when the note states one; omit it when an end isn't known; never emit a relationship the note denies.
- Display: `format_facet_value` renders a period as `start – end`; the relationship list uses it. O2 editor: a period field the PM can fill as `start/end` or clear, parsed by `facetValue` for kind `period`.

### Allowed scope
- Reuse: the shared `Period` and registry `period` facet kind; `FacetKV` JSON parsing; `clean()` regenerate-then-drop; `check_note_edge` for O2; `format_facet_value` and `relationshipEditor` for display and editing.
- Cheaper alternative: put `period` on the four relations only and leave identity alone. Rejected: the claim needs same-note edges that differ in period or scope kept apart, and `upsert_edge` would merge them and keep only the first.
- Include: `ontology_registry.json`; `vocab.py` only if the minimal registry needs it; `pipeline.py` edge write; `db/storage.py` `upsert_edge` and the two display merges; `registry.py` `check_note_edge`; `services/corrections.py` existing list; `repair.py` duplicate grouping; `llm/prompts.py` entity sections; `web/shared.py`, `web/ontology/views.py`, `partials/ontology_registry.html`, `web/static/editor.js`; locales only for a new label; tests named above.
- Exclude/protect: events, views and observations; any relation other than the four; working out which link is current; hiding ended links; any new page; `ontology.db` and production; `db/storage.py` beyond the edge identity and display merges (another session refactors it); the parallel `ABOUT`/`RELATES_TO` registry changes.

### Invariants changed
- `docs/prototypes/demo-data-model.md` Part 1 Edges, O2, Part 5 and decision 7 — today: no relationship period; after: the wording recorded in eeaa9ea, approved by the requester on 2026-12-02.
- `db/storage.py` `upsert_edge` docstring and `repair.py` `_delete_duplicate_edges` docstring — today: one edge per `(from, to, relation, source doc)`; after: plus the relation's text and period facets.

### Decisions required
- None.

## Proof

Candidate: `e2910da @ worktree/observation-wrong-metric-a1bd45` (branch `claude/dated-relationships-9ad8d6`, code `b7f03b5`). RED was first observed on `704e60c`, whose production code is the same as `1a51569`/`eeaa9ea`.

**Witness correction (approved test-only fix; "Fix it and audit")**
- Build was right: `test_relationship_correction_sets_and_clears_a_period_and_adds_a_differently_dated_edge[add-other-role]` was my error. The case started from an undated CFO edge but expected `("CFO", 2019–2024)` afterwards, which no correct implementation can produce.
- Fix: one line in `tests/test_web_ontology.py`. `"add-other-role"` is added to the dated-start set (`start = dated if case in {"clear-period", "add-other-period", "add-other-role", "add-identical"} …`). The CFO edge now starts dated, and the case still tests what it meant to: a CEO edge that differs from it only in role is accepted.
- Nothing else changed. Build's diff to the protected files (704e60c → e2910da) only appends supporting tests. The witness tests themselves are byte-identical to what Proof wrote, apart from this line.

**Protected witness**
- Primary claim (one note keeps relationships apart by period and scope; either end shows them) — `tests/test_relation_facets.py` / `test_one_note_keeps_relationships_apart_by_period_and_scope_and_both_ends_show_them`
  - Defect and boundary: `upsert_edge` merged one note's edges with the same `(from, to, relation, doc)` and kept the first value of each facet. No relation declared `period`. The test runs from extraction through the pipeline into `ontology.db`, then reads the `/ontology` registry record page.
  - Assertion: one note, ingested in one call with no errors, stores:
    - two `WORKS_AT` edges, CFO 2019–2024 and CEO 2024–2026-11;
    - two `COMPETE` edges, "Etching" and "lithography". "  etching " merges into "Etching".
    - one `EXPOSED_TO` edge, so other relations keep today's identity.

    Both the person's page and the company's page show separate rows: "CFO … 2019 – 2024" and "CEO … 2024 – 2026-11". This proves the primary claim. Limits: the display check reads text in a table row. It does not cover the entity/neighborhood display merges or edges across two notes.
- Same scope, different period — `tests/test_relation_facets.py` / `test_same_scope_edges_that_differ_only_in_period_are_two_edges`
  - Defect and boundary: the same merge in `upsert_edge`; pipeline → `ontology.db`.
  - Assertion: two "Director" `WORKS_AT` edges, starting 2015 and 2021-03, are stored as two edges. This proves a period alone keeps edges apart. Limit: it checks storage only.
- Invalid period — `tests/test_relation_facets.py` / `test_period_is_not_stored_when_reversed_or_on_a_relation_without_one_and_the_note_still_ingests`
  - Defect and boundary: an edge facet the registry doesn't declare used to pass through unchanged. Pipeline → `ontology.db`.
  - Assertion: the note ingests. A reversed period on `WORKS_AT` is not stored, and a period on `EXPOSED_TO` is not stored. Limit: it does not count regeneration attempts.
- Guardrail, repair — `tests/test_relation_facets.py` / `test_repair_does_not_merge_one_notes_edges_that_differ_in_period_or_scope`
  - Defect and boundary: `_delete_duplicate_edges` grouped edges by `(from, to, relation, doc)`; checked through `repair_ontology`.
  - Assertion: of six same-note rows, repair keeps `e1`–`e5` and deletes exactly one, "ETCHING ". Limit: one note only.
- Guardrail, O2 correction — `tests/test_web_ontology.py` / `test_relationship_correction_sets_and_clears_a_period_and_adds_a_differently_dated_edge[set-period|clear-period|add-other-period|add-other-role|add-identical]`
  - Defect and boundary: `check_note_edge` refused `period`, and its `existing` check used only `(from, to, relation)`. The test runs HTTP preview → confirm → worker → `ontology.db`.
  - Assertion:
    - A PM can set a period on an edge and clear it; the stored facets match.
    - Adding an edge that differs from the note's dated CFO edge only in period, or only in role (CEO), is accepted, and both edges are stored.
    - An identical edge gets 409 ("already records").

    Limit: it does not cover the browser-side `editor.js` behaviour.
- Protected paths: `tests/test_relation_facets.py`, `tests/test_web_ontology.py`. This covers the witness tests above, the `_FakeLLM(extra_entities=…)` helper and the added imports.
- Protected revision: witness tests at commit `704e60c`, plus the one-line correction above, uncommitted in the working tree on `e2910da`.
  - New blob for `tests/test_web_ontology.py`: `cab6cc2857fcc8d18db64d2e9e3bb049120ac868`. It replaces `23317502…` at 704e60c and `93f52ab…` at e2910da.
  - `tests/test_relation_facets.py`: unchanged from e2910da, blob `5c89743d7bf3e261cc862943524ed80fb31508cb`. Its witness portion is identical to 704e60c's blob `b34ff14…`; Build only appended supporting tests.

**Red evidence**
- Original run on `704e60c` code: `uv run pytest -q -p no:cacheprovider tests/test_relation_facets.py tests/test_web_ontology.py -k "period or one_note_keeps or repair_does_not_merge or differently_dated"` → 9 failed, each on an assertion about missing behaviour:
  - only the CFO `WORKS_AT` edge was stored;
  - `['2015'] != ['2015','2021-03']`;
  - a reversed period was stored;
  - repair kept `['e1','e4']`;
  - O2 got 422 "Choose editable relationship fields".

  This evidence still holds for every case except the corrected one.
- The corrected `[add-other-role]` case was run against a `git archive` of `704e60c`'s source, using this tree's venv with that source first on `PYTHONPATH`:
  - Plain 704e60c code: 5 failed. `add-other-role` fails with 422 "Choose editable relationship fields from the applied registry."
  - 704e60c code plus only the registry half (`period` declared on `WORKS_AT`): 3 passed (`set-period`, `clear-period`, `add-identical`). 2 failed, and `add-other-role` is one of them, at `409 == 200` "This note already records that relationship."
  - So the case now tells "no period field" apart from "period field but no edge identity". It passes only with the registry-derived identity.
- Current tree (`e2910da` + correction):
  - Witness command → 22 passed, 41 deselected.
  - Full suite `uv run pytest -q -p no:cacheprovider` → 1812 passed, 0 failed.

**Supporting test plan**
- Edge-identity helper → Build: `tests/test_relation_facets.py` (`test_edge_identity_is_the_relations_text_and_period_facets`, `test_edge_identity_keeps_two_notes_apart`). Catches merges by period, role, case, missing facets, and across two notes.
- Registry `period` only on the four relations → Build: `tests/test_relation_facets.py::test_period_is_a_relation_facet_only_on_buy_compete_owns_and_works_at`.
- Extraction prompts: a closed period at the note's level, "since" closed at the note's own date, and no denied relationship → Build: `tests/test_relation_facets.py::test_entity_prompts_ask_for_a_closed_period_at_the_notes_level_and_no_denied_relationship`.
- O2 editor period parsing and clearing → Build: `tests/test_web_ontology.py::test_relationship_editor_reads_a_period_as_start_slash_end_and_clears_it_when_empty`.
- Still not witnessed:
  - The entity/neighborhood display merges (`related_map`, `edges_by_key`) are not witnessed in Proof. Audit should check whether Build covered them; changes to `tests/test_relationships.py` and `tests/test_vocab.py` exist in the Build diff.
  - The `format_facet_value` "start – end" rendering is witnessed only indirectly, through the primary test's page text.

## Build

Candidate: `e6d8e4d @ worktree/observation-wrong-metric-a1bd45` (branch `claude/dated-relationships-9ad8d6`). The code was built in `b7f03b5`. The commits after it change only `docs/proposals/dated-relationships.md` and one witness line in `tests/test_web_ontology.py` (33ebbc9 adds `"add-other-role"` to the dated-start set). Re-verification needed no code changes, so I made no new commit.

### Files changed

- `ontology_registry.json`: adds `period: {kind: period, required: false}` to `facet_schema.relation` for `BUY`, `COMPETE`, `OWNS` and `WORKS_AT` only. This serves the primary claim, where a stored edge carries the registry `period`.
- `src/stock_ontology/registry.py`:
  - New `OntologyRegistry.edge_identity(relation, facets, *ends)` is the one helper that decides whether two edges are the same edge. It compares:
    - the ends, plus the source doc when the comparison is inside one note;
    - the relation;
    - each of the relation's registry `text` and `period` facets, with text case-folded and spaces collapsed.
  - `check_note_edge(existing=…)` now takes the note's edge rows and refuses only a row with the same identity.
  - This serves the primary claim and the O2 guardrail.
- `src/stock_ontology/db/storage.py`: changes are limited to edge identity and the two display merges.
  - `upsert_edge` merges only into a same-note edge with the same identity. It computes the identity from `migrate_facets`, and the `check_facets` calls stay where they were. The docstring is updated.
  - The `related_map`/`dup_rel` merge and the `traverse_bfs` `edges_by_key` merge use `edge_identity` without the source doc, so the same edge from two notes still shows once.
  - This serves the primary claim and the display obligation.
- `src/stock_ontology/repair.py`: `_delete_duplicate_edges` takes the registry and groups duplicates by `edge_identity`. The docstring is updated. This serves the repair guardrail.
- `src/stock_ontology/services/corrections.py`: passes the note's other non-pending edge rows as `existing`. This serves the O2 guardrail.
- `src/stock_ontology/pipeline.py`: for a mapped relation that declares no `period`, the edge write drops `period`. A reversed period still goes through the existing regenerate-then-drop path. This serves the primary claim's invalid-period case.
- `src/stock_ontology/llm/prompts.py`: a new `_RELATIONSHIP_RULES` block is added to the one-shot prompt and the staged entity prompt. It asks the model to:
  - give `period` as `{"start","end"}`, each end `YYYY`, `YYYY-MM` or `YYYY-MM-DD`, at the level the note states;
  - close "since" at the note's own date;
  - omit `period` when an end is unknown;
  - emit a separate edge for each period or scope;
  - never emit a relationship the note denies.
  This serves the prompt guardrail.
- `src/stock_ontology/web/shared.py`: `format_facet_value` renders a period as `start – end`. This serves the display obligation.
- `src/stock_ontology/web/ontology/views.py` and `src/stock_ontology/web/templates/partials/ontology_registry.html`: each relationship gets formatted `shown_facets` for the table, and `editable_facets` stays raw for the editor. This serves "a reader of either end's page sees it".
- `src/stock_ontology/web/static/editor.js`: `facetValue` parses kind `period` from `start/end`, and an empty field returns null, which clears the period. A stored period is prefilled as `start/end`. This serves the O2 editor obligation.
- `src/stock_ontology/locales/{en,es,fr,ja,ko,zh}.json`: new `facet.period` label.
- `README.md`: one Ingestion Constraints entry saying to decide edge sameness only with `OntologyRegistry.edge_identity`, with its Why and Guarded-by lines.
- Tests, all following the supporting test plan:
  - `tests/test_relation_facets.py`: tests appended after the protected lines:
    - `edge_identity` cases: period, role, case only, no facets, an enum that is not part of identity, `EXPOSED_TO` unchanged;
    - two notes kept apart;
    - `period` declared only on the four relations;
    - prompt-text assertions.
  - `tests/test_relationships.py`:
    - New display-merge test, `test_entity_page_and_neighborhood_keep_relationships_apart_by_period_and_scope`.
    - One existing call is updated to the new `existing` row shape, with the same assertion.
  - `tests/test_vocab.py`: period display test.
  - `tests/test_web_ontology.py`: static `editor.js` period test, appended.

  Build appended to the protected witness files and changed none of their existing lines.

### Unit evidence

- `uv run pytest -q -p no:cacheprovider tests/test_relation_facets.py tests/test_web_ontology.py -k "period or one_note_keeps or repair_does_not_merge or differently_dated"` on `704e60c`: RED, 9 failed, matching Proof.
- The supporting tests, run before implementation: RED, 17 failed on missing behaviour.
- The same supporting tests after implementation: GREEN. They are included in the full-suite run below.

### Green evidence

All runs are on `e6d8e4d`.

- Decisive witness: `uv run pytest -q -p no:cacheprovider tests/test_relation_facets.py tests/test_web_ontology.py -k "period or one_note_keeps or repair_does_not_merge or differently_dated"`: pass, 22 passed and 41 deselected.
- Gate: `uv run pytest -q -p no:cacheprovider`: pass, 1812 passed.
- Gate: `uv run pyright`: pass, 0 errors and 0 warnings.
- Not verified:
  - the `editor.js` period field in a real browser (only a static script check);
  - live LLM behaviour under the new prompt rules (tests run offline with fakes).

### Intervention record

- `None`: this change has no separate user-facing outcome to measure beyond what the witnesses check.

### Deviations

- None. The earlier `[add-other-role]` witness deviation was resolved by the Proof rerun in `33ebbc9`, and that case now passes.

## Audit

Candidate: `e6d8e4d @ worktree/observation-wrong-metric-a1bd45` (branch `claude/dated-relationships-9ad8d6`). I audited the working tree at HEAD `74e9a89`. `git diff --quiet e6d8e4d HEAD -- . ':!docs/proposals/dated-relationships.md'` shows the two have identical code, and the working tree was clean.

Independence: fresh-context — before this audit, this context had seen only the orchestrator's brief: the ledger path, the candidate identity, the repository, and the note that HEAD adds only the Build section. It did not take part in Frame, Proof or Build.

Primary-claim verdict: PROVED
- Evidence:
  - The decisive witness is `tests/test_relation_facets.py::test_one_note_keeps_relationships_apart_by_period_and_scope_and_both_ends_show_them`. It sits in its permanent owner.
  - The protected blob at the candidate is `5c89743`. `git diff 704e60c e6d8e4d -- tests/test_relation_facets.py` shows only supporting tests appended after line 397, so the witness lines are byte-identical to Proof's `b34ff14`.
  - I confirmed RED myself. I extracted `git archive 704e60c` into the scratchpad and ran the witness `-k` command with that source first on `PYTHONPATH`. The witness failed with "a CFO and a later CEO link from one note must be two edges" (line 328).
  - GREEN on the candidate: `uv run pytest -q -p no:cacheprovider tests/test_relation_facets.py tests/test_web_ontology.py -k "period or one_note_keeps or repair_does_not_merge or differently_dated"` → 22 passed, 41 deselected.
  - The test runs a fake extraction through the pipeline into a temp `ontology.db`, then checks the `/ontology` record pages of both the person and the company.
- Limit:
  - The page check reads text in table rows.
  - The entity-overview and neighborhood display merges are covered only by Build's supporting test `tests/test_relationships.py::test_entity_page_and_neighborhood_keep_relationships_apart_by_period_and_scope`, not by a protected witness.
  - Live LLM extraction is not exercised.

Guardrail verdicts:
- O2 correction (a PM can set or clear a period; an edge that differs only in period or role is accepted; an identical edge is refused): PROVED
  - Evidence:
    - The witness is `tests/test_web_ontology.py::test_relationship_correction_sets_and_clears_a_period_and_adds_a_differently_dated_edge[set-period|clear-period|add-other-period|add-other-role|add-identical]`.
    - The blob is `cab6cc2`, which matches Proof's recorded protected revision. Against `704e60c` the only change is the Proof-approved one-line `add-other-role` seed correction (committed in `33ebbc9`) plus one appended editor test.
    - On `704e60c` code, all five cases were RED with 422 "Choose editable relationship fields…", as I reproduced. All are GREEN on the candidate.
  - Limit: the browser-side `editor.js` behaviour is checked only as static script text, by `test_relationship_editor_reads_a_period_as_start_slash_end_and_clears_it_when_empty`.
- Undated and unscoped edges, edges from two notes, and other relations keep today's identity; repair doesn't re-merge kept-apart edges: PROVED
  - Evidence:
    - Protected witnesses `test_repair_does_not_merge_one_notes_edges_that_differ_in_period_or_scope` (RED on 704e60c: "repair merges only the area that differs in case and spacing") and `test_same_scope_edges_that_differ_only_in_period_are_two_edges` (RED: `['2015'] != ['2015','2021-03']`).
    - The primary witness asserts that two `EXPOSED_TO` edges with the same ends stay one.
    - Build's `test_edge_identity_is_the_relations_text_and_period_facets` and `test_edge_identity_keeps_two_notes_apart`.
    - Inspection: the registry gives the base edge spec (`sentiment`, `basis`) and `EXPOSED_TO` only `enum` facets, so `edge_identity` adds nothing for relations other than the four.
  - Limit:
    - Repair is witnessed for one note only.
    - Across notes, the display merges now split rows by role, area or period. Frame's display obligation designed this, but no protected witness covers it.
- Extraction prompts ask for a closed period at the note's level, close "since" at the note's own date, and forbid denied relationships: PROVED, at the level of the prompt text
  - Evidence: `src/stock_ontology/llm/prompts.py` `_RELATIONSHIP_RULES` is included in both `EXTRACTION_SYSTEM_PROMPT` and `ENTITY_STAGE_PROMPT`. Build's `test_entity_prompts_ask_for_a_closed_period_at_the_notes_level_and_no_denied_relationship` asserts the wording and passes.
  - Limit: this is a text assertion and not an independent witness. Model compliance is untestable offline, and the ledger's Proposal accepts that nothing in code detects a denied relationship the LLM emits anyway.
- Invalid period (reversed, or on a relation that doesn't declare one) is not stored and the note still ingests: PROVED
  - Evidence: protected `test_period_is_not_stored_when_reversed_or_on_a_relation_without_one_and_the_note_still_ingests`. It was RED on 704e60c ("a reversed period is never stored") and is GREEN now.
  - Limit: regeneration attempts are not counted.

Scope and duty verdict: scope EXPANDED; duties HELD
- Evidence for EXPANDED:
  - `tests/test_relationships.py::test_check_note_edge_is_the_one_edge_rule_for_corrections` amends an existing assertion. `existing=[("a","b","BUY")]` becomes a row dict with `facets`, and the expected `("conflict", "service_error.relationship_exists")` is unchanged.
  - Proof didn't author this test, and Frame's `Invariants changed` doesn't list it. Under the audit rule, an unlisted change to a test Proof didn't author is EXPANDED.
  - The change follows mechanically from Frame's obligation that `check_note_edge`'s `existing` use the edge identity. It doesn't weaken the assertion, because `basis` is not part of identity and the conflict still fires.
  - `tests/test_vocab.py` gains `test_period_facet_displays_as_start_to_end`. Frame's Include list ("tests named above") doesn't name that file.
- Everything else is within Allowed scope:
  - Production changes are limited to `ontology_registry.json` (period on `BUY`, `COMPETE`, `OWNS`, `WORKS_AT` only), `registry.py`, `upsert_edge` plus the two display merges in `db/storage.py`, `repair.py`, `services/corrections.py`, the `pipeline.py` edge write, `prompts.py`, `web/shared.py`, `views.py`, `ontology_registry.html`, `editor.js` and the six locales.
  - Build implemented Frame's single registry-derived `edge_identity` and rejected nothing cheaper beyond what Frame justified.
- Duties are HELD:
  - The listed invariants were all made. `demo-data-model.md` was changed in `eeaa9ea`, and the `upsert_edge` and `_delete_duplicate_edges` docstrings are updated.
  - Constraint capture is met. `README.md` has a new Ingestion Constraints entry for `edge_identity`, with **Why:** and **Guarded by:** lines, and all four named tests exist and pass.
- Limit: the scope finding concerns where and how tests were recorded, not product behaviour.

Test homes:
- `tests/test_relation_facets.py` — this is the permanent owner Frame named for relation facets and edge identity. Supporting tests were appended after the protected lines.
- `tests/test_web_ontology.py` — this is the owner Frame named for O2. It received the Proof-approved one-line witness correction and an appended static `editor.js` test.
- `tests/test_relationships.py` — this owns the display merges and `check_note_edge`. It received a new display-merge test and the amended existing assertion that is out of scope above.
- `tests/test_vocab.py` — this owns the shared `Period` tests. It received a `format_facet_value` period display test. Frame didn't name this file, and a web display test would arguably fit `tests/test_web_*` better.

Full gates: PASS
- `uv sync --locked`: OK.
- `uv run pytest -q -p no:cacheprovider`: 1812 passed.
- `uv run pyright`: 0 errors, 0 warnings.
- Witness command: 22 passed.
- RED replay on a `git archive 704e60c` tree with the current `tests/test_web_ontology.py`: all protected witnesses fail on missing behaviour. The tenth failure is Build's appended editor test, which also matches `-k period`.
- Limit:
  - These are the CI gates from `.github/workflows/checks.yml`, run locally on macOS.
  - No browser run of `editor.js`.
  - No live LLM.

Residual risks:
- In one note, an undated edge and a dated edge with the same scope are now two edges. An LLM that sometimes omits the period could produce near-duplicates. This is consistent with the claim, but no PM-facing signal flags it.
- Across notes, the display merges now show separate rows for differing role, area or period, for example "CFO" from one note and "CFO 2019–2024" from another. Frame designed this, but no protected witness covers it.
- In `editor.js`, typing a period without "/" yields `{start, end: undefined}`. The server's `Period` check should reject it, but that path is not tested.
- `period` is not dropped for unmatched or pending relations (`pipeline.py` checks only `canon.matched`). A pending edge could carry a period into promotion. This is outside the claim.

Recommendation: REVISE
Packet:
- The smallest next action is a ledger-only Frame amendment, and no code change. Under `### Invariants changed`, record that `tests/test_relationships.py::test_check_note_edge_is_the_one_edge_rule_for_corrections` changes its `existing` argument from `(from, to, relation)` triples to edge rows with `facets`, with the same expected conflict.
- Add `tests/test_vocab.py` to Allowed scope, or have Build move `test_period_facet_displays_as_start_to_end` into a named owner such as `tests/test_web_ontology.py`.
- Re-audit evidence:
  - The amended Frame entry.
  - `git diff 704e60c <new-candidate> -- tests/` showing no other change to tests Proof didn't author.
  - The witness command and `uv run pytest -q -p no:cacheprovider` / `uv run pyright` still passing.
- No merge, push or deploy is authorized by this audit.

## Revisions

None.
