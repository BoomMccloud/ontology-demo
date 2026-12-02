---
proposal_id: "dated-relationships"
state: ACCEPTED
witness: independent
candidate: "a3bd190 @ worktree/observation-wrong-metric-a1bd45"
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

Candidate: `a844581 @ worktree/observation-wrong-metric-a1bd45 (branch claude/dated-relationships-9ad8d6)`. Amended after Audit R1 (REVISE): adds the `check_note_edge` test change to Invariants changed and two test files to Include. Claims, route and witnesses are unchanged.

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
- Include: `ontology_registry.json`; `vocab.py` only if the minimal registry needs it; `pipeline.py` edge write; `db/storage.py` `upsert_edge` and the two display merges; `registry.py` `check_note_edge`; `services/corrections.py` existing list; `repair.py` duplicate grouping; `llm/prompts.py` entity sections; `web/shared.py`, `web/ontology/views.py`, `partials/ontology_registry.html`, `web/static/editor.js`; locales only for a new label; tests named above, plus `tests/test_relationships.py` (display merges and `check_note_edge`) and `tests/test_vocab.py` (the period display test, next to the shared `Period` and `format_facet_value` tests).
- Exclude/protect: events, views and observations; any relation other than the four; working out which link is current; hiding ended links; any new page; `ontology.db` and production; `db/storage.py` beyond the edge identity and display merges (another session refactors it); the parallel `ABOUT`/`RELATES_TO` registry changes.

### Invariants changed
- `docs/prototypes/demo-data-model.md` Part 1 Edges, O2, Part 5 and decision 7 — today: no relationship period; after: the wording recorded in eeaa9ea, approved by the requester on 2026-12-02.
- `db/storage.py` `upsert_edge` docstring and `repair.py` `_delete_duplicate_edges` docstring — today: one edge per `(from, to, relation, source doc)`; after: plus the relation's text and period facets.
- `tests/test_relationships.py::test_check_note_edge_is_the_one_edge_rule_for_corrections` — today: `check_note_edge(existing=…)` takes the note's other `(from, to, relation)` triples; after: it takes the note's other edge rows with their `facets`, so identity can include the relation's text and period facets. The expected conflict (`conflict`, `service_error.relationship_exists`) is unchanged.

### Decisions required
- None.

## Proof

Candidate: `b3c975f @ worktree/observation-wrong-metric-a1bd45`, on branch `claude/dated-relationships-9ad8d6`. It contains the amended Frame. RED was observed earlier on `704e60c`, whose production code is the same as `1a51569`/`eeaa9ea`.

**Re-confirmation against the amended Frame**
- The Frame amendment changes only the ledger. It lists the `check_note_edge` test change in `tests/test_relationships.py` and adds `tests/test_relationships.py` and `tests/test_vocab.py` to Include. Claims, route and witnesses are unchanged, so these protected witnesses still answer them.
- Since `e2910da`, nothing in `src/` or `ontology_registry.json` has changed (`git diff --stat e2910da HEAD -- src ontology_registry.json` is empty). Only the ledger and the approved one-line witness correction changed.
- The protected blobs are unchanged. The working tree is clean and matches HEAD:
  - `tests/test_relation_facets.py` = `5c89743d7bf3e261cc862943524ed80fb31508cb`.
  - `tests/test_web_ontology.py` = `cab6cc2857fcc8d18db64d2e9e3bb049120ac868`.
- Comparing the two protected files with `704e60c` (`git diff 704e60c HEAD`), there are three hunks and the only removed line is the approved seed line:
  - Build's appended supporting tests at `test_relation_facets.py` @@397.
  - The approved `add-other-role` seed correction at `test_web_ontology.py` @@1065. It was committed in `33ebbc9`; the only change is that `"add-other-role"` was added to the dated-start set.
  - Build's appended editor test at `test_web_ontology.py` @@1101.

  Every Proof-authored witness line is otherwise byte-identical to what Proof wrote.

**Protected witness**
- **Primary claim:** one note keeps relationships apart by period and scope, and either end shows them.
  - Test: `tests/test_relation_facets.py` / `test_one_note_keeps_relationships_apart_by_period_and_scope_and_both_ends_show_them`
  - Defect and boundary: `upsert_edge` merged one note's edges that share `(from, to, relation, doc)` and kept the first value of each facet, and no relation declared `period`. The test runs from extraction through the pipeline into `ontology.db`, then the `/ontology` registry record page.
  - Assertion: from one note, in one call, the store holds:
    - two `WORKS_AT` edges: CFO with period 2019–2024 and CEO with period 2024–2026-11.
    - two `COMPETE` edges, "Etching" and "lithography"; "  etching " merges into "Etching".
    - one `EXPOSED_TO` edge.

    The person's page and the company's page each show separate rows "CFO … 2019 – 2024" and "CEO … 2024 – 2026-11". This proves the primary claim. Limit: the check reads table-row text. It does not test the entity and neighborhood display merges, or edges that come from two notes.
- **Period only:**
  - Test: `tests/test_relation_facets.py` / `test_same_scope_edges_that_differ_only_in_period_are_two_edges`
  - Defect and boundary: the same `upsert_edge` merge, from pipeline to `ontology.db`.
  - Assertion: two "Director" `WORKS_AT` edges, starting 2015 and 2021-03, are stored as two edges. Limit: it checks storage only.
- **Invalid period:**
  - Test: `tests/test_relation_facets.py` / `test_period_is_not_stored_when_reversed_or_on_a_relation_without_one_and_the_note_still_ingests`
  - Defect and boundary: an edge facet the registry didn't declare passed through unchanged, from pipeline to `ontology.db`.
  - Assertion: the note ingests, and no period is stored for either the reversed `WORKS_AT` period or the period on `EXPOSED_TO`. Limit: regeneration attempts are not counted.
- **Guardrail, repair:**
  - Test: `tests/test_relation_facets.py` / `test_repair_does_not_merge_one_notes_edges_that_differ_in_period_or_scope`
  - Defect and boundary: `_delete_duplicate_edges` grouped edges by `(from, to, relation, doc)`, reached through `repair_ontology`.
  - Assertion: repair keeps `e1`–`e5` and deletes exactly one edge, "ETCHING ". Limit: one note only.
- **Guardrail, O2 correction:**
  - Test: `tests/test_web_ontology.py` / `test_relationship_correction_sets_and_clears_a_period_and_adds_a_differently_dated_edge[set-period|clear-period|add-other-period|add-other-role|add-identical]`
  - Defect and boundary: `check_note_edge` refused `period`, and its existing-edge check used only `(from, to, relation)`. The path is HTTP preview, then confirm, then the worker, then `ontology.db`.
  - Assertion: a PM can set and clear a period. Adding an edge that differs from the dated CFO edge only in period, or only in role, is accepted and both are stored. Adding an identical edge returns 409. Limit: the browser-side `editor.js` is not tested here.
- Protected paths: `tests/test_relation_facets.py`, `tests/test_web_ontology.py`.
- Protected revision: the witness tests as of `b3c975f`, with blobs `5c89743d7bf3e261cc862943524ed80fb31508cb` (`test_relation_facets.py`) and `cab6cc2857fcc8d18db64d2e9e3bb049120ac868` (`test_web_ontology.py`). The witness portion equals `704e60c` plus the approved seed correction in `33ebbc9`.

**Red evidence (still holds; not re-run, because the witnesses are unchanged)**
- Original run on `704e60c`:
  - Command: `uv run pytest -q -p no:cacheprovider tests/test_relation_facets.py tests/test_web_ontology.py -k "period or one_note_keeps or repair_does_not_merge or differently_dated"`
  - Result: 9 failed, each on missing behaviour:
    - only the CFO `WORKS_AT` edge was stored;
    - `['2015'] != ['2015','2021-03']`;
    - a reversed period was stored;
    - repair kept `['e1','e4']`;
    - O2 returned 422 "Choose editable relationship fields".
- Corrected `[add-other-role]` case, run against a `git archive` of `704e60c`:
  - Plain code: it fails with 422.
  - With only `period` declared on `WORKS_AT`: it fails at `409 == 200` "This note already records that relationship", while `set-period`, `clear-period` and `add-identical` pass.
  - So this case passes only once the registry-derived edge identity exists.
- Current tree `b3c975f`:
  - Witness command (above): 22 passed, 41 deselected.
  - Full suite `uv run pytest -q -p no:cacheprovider`: 1812 passed, 0 failed.

**Supporting test plan**
- Edge-identity helper → Build: `tests/test_relation_facets.py::test_edge_identity_is_the_relations_text_and_period_facets` and `::test_edge_identity_keeps_two_notes_apart`. Catches merges by period, role, letter case, missing facets and across notes.
- `check_note_edge` existing-edge rule → Build: `tests/test_relationships.py::test_check_note_edge_is_the_one_edge_rule_for_corrections`, now listed in the Frame's Invariants changed. Catches an `existing` check that ignores facets.
- Registry `period` only on `BUY`, `COMPETE`, `OWNS` and `WORKS_AT` → Build: `tests/test_relation_facets.py::test_period_is_a_relation_facet_only_on_buy_compete_owns_and_works_at`, plus the `tests/test_vocab.py` change now in Include.
- Prompts ask for a closed period at the note's level and never a denied relationship → Build: `tests/test_relation_facets.py::test_entity_prompts_ask_for_a_closed_period_at_the_notes_level_and_no_denied_relationship`.
- O2 editor parses and clears a period → Build: `tests/test_web_ontology.py::test_relationship_editor_reads_a_period_as_start_slash_end_and_clears_it_when_empty`.
- Not witnessed by Proof:
  - The entity and neighborhood display merges (`related_map`, `edges_by_key`); Audit should confirm Build's coverage.
  - The "start – end" rendering in `format_facet_value`, which is witnessed only through the primary test's page text.

## Build

Candidate: `a3bd190 @ worktree/observation-wrong-metric-a1bd45`. The code is the same as `b7f03b5`. Every commit since then changes only the ledger, except 33ebbc9, which is the Proof owner's one-line witness fix. I made no new commit.

### Files changed

- `ontology_registry.json`: adds an optional `period` facet (kind `period`) to `BUY`, `COMPETE`, `OWNS` and `WORKS_AT` only. This serves the primary claim.
- `src/stock_ontology/registry.py`: adds `OntologyRegistry.edge_identity`, the one helper that decides whether two edges are the same. It compares:
  - the ends, plus the source doc when the comparison is within one note;
  - the relation;
  - the relation's registry `text` and `period` facets, with text case-folded and spaces collapsed.

  `check_note_edge(existing=…)` now takes the note's edge rows and uses this identity. This serves the primary claim and the O2 guardrail.
- `src/stock_ontology/db/storage.py`: changes are limited to edge identity and the display merges. `upsert_edge`, the `related_map`/`dup_rel` merge and the `traverse_bfs` `edges_by_key` merge use `edge_identity`; the display merges leave out the source doc. The docstring is updated. This serves the primary claim and the display obligation.
- `src/stock_ontology/repair.py`: `_delete_duplicate_edges` groups edges by `edge_identity`, and its docstring is updated. This serves the repair guardrail.
- `src/stock_ontology/services/corrections.py`: passes the note's edge rows as `existing`. This serves the O2 guardrail.
- `src/stock_ontology/pipeline.py`: drops `period` on a mapped relation that doesn't declare one. This serves the invalid-period case.
- `src/stock_ontology/llm/prompts.py`: both entity prompts get `_RELATIONSHIP_RULES`. They ask for a closed period at the note's level, with "since" ending at the note's own date. They say to leave the period out when an end is unknown, and to emit no relationship the note denies. This serves the prompt guardrail.
- `src/stock_ontology/web/shared.py`, `web/ontology/views.py`, `partials/ontology_registry.html`: a period is shown as `start – end` on the record page. This serves the display obligation.
- `src/stock_ontology/web/static/editor.js`: the O2 editor reads and writes a period as `start/end`, and an empty field clears it. This serves the O2 editor obligation.
- `src/stock_ontology/locales/*.json`: adds the `facet.period` label.
- `README.md`: adds one Ingestion Constraints entry for `edge_identity`.
- Tests, compared against `704e60c` with `git diff 704e60c HEAD -- tests/`:
  - `tests/test_relation_facets.py`: 52 lines appended; no existing lines changed.
  - `tests/test_web_ontology.py`:
    - one appended `editor.js` test;
    - the Proof owner's line 1068 fix from 33ebbc9.
  - `tests/test_relationships.py`:
    - one appended display-merge test;
    - one changed line: the `existing` argument in `test_check_note_edge_is_the_one_edge_rule_for_corrections` uses the new row shape and makes the same assertion. Frame now lists this under Invariants changed.
  - `tests/test_vocab.py`: one appended period-display test. Frame now lists this file under Include.
  - No other test file changed, and no other existing line was removed.

### Unit evidence

- `uv run pytest -q -p no:cacheprovider tests/test_relation_facets.py tests/test_web_ontology.py -k "period or one_note_keeps or repair_does_not_merge or differently_dated"` on `704e60c`: RED, 9 failed, matching Proof.
- The new supporting tests, run before implementation: RED, 17 failed, each on missing behaviour. After implementation they pass, inside the full suite below.

### Green evidence

- Decisive witness: `uv run pytest -q -p no:cacheprovider tests/test_relation_facets.py tests/test_web_ontology.py -k "period or one_note_keeps or repair_does_not_merge or differently_dated"`: pass, 22 passed and 41 deselected.
- Gate: `uv run pytest -q -p no:cacheprovider`: pass, 1812 passed.
- Gate: `uv run pyright`: pass, 0 errors and 0 warnings.
- Not verified:
  - the `editor.js` period field in a real browser; only a static check covers it;
  - live LLM behaviour under the new prompt rules; tests run offline with fake clients.

### Intervention record

- None. This change has no separate user-facing outcome to measure beyond what the witnesses check.

### Deviations

- None. Audit R1's scope finding is resolved by the Frame amendment in b3c975f and the re-recorded Proof in a3bd190.

## Audit

Candidate: `a3bd190 @ worktree/observation-wrong-metric-a1bd45` (branch `claude/dated-relationships-9ad8d6`). I audited the working tree at HEAD `f7bdd19`, which was clean. `git diff --stat e6d8e4d f7bdd19 -- . ':!docs/proposals/dated-relationships.md'` is empty, so the code and tests are byte-identical to the tree Audit R1 judged. HEAD adds only the ledger's Build section.

Independence: fresh-context — before this audit, this context had seen only the orchestrator's brief: the ledger path, the candidate identity, the repository, and a pointer to the R1 Audit at `a844581`. It took no part in Frame, Proof or Build.

Re-audit of R1: the ledger's `## Revisions` reads "None". The outgoing R1 verdict is recorded only at `a844581`, and the orchestrator still has to append it. R1 asked for two things:
- (a) List the `check_note_edge` test change under Frame `Invariants changed`. Answered: `b3c975f` lists `tests/test_relationships.py::test_check_note_edge_is_the_one_edge_rule_for_corrections`, changing its `existing` argument from triples to edge rows with `facets`, with the conflict expectation unchanged.
- (b) Add `tests/test_vocab.py` to Allowed scope, or move the test. Answered: Frame Include now names both `tests/test_relationships.py` and `tests/test_vocab.py`.

`git diff 704e60c a3bd190 -- tests/` shows that no other test Proof didn't author changed. The only removed lines are:
- the listed `check_note_edge` line;
- the Proof-owned `add-other-role` seed fix from `33ebbc9`.

Primary-claim verdict: PROVED — evidence:
- The witness is `tests/test_relation_facets.py::test_one_note_keeps_relationships_apart_by_period_and_scope_and_both_ends_show_them`, in its permanent owner.
- The protected blob `5c89743d7bf3e261cc862943524ed80fb31508cb` matches Proof's recorded revision at both `a3bd190` and HEAD. Against `704e60c`, the only additions are supporting tests appended after line 397.
- RED, which I reproduced: I ran the current protected test files over a `git archive 704e60c` tree in the scratchpad, with `PYTHONPATH` set to that tree's `src`, using the witness `-k` command. The result was 22 failed, and this witness was among them.
- GREEN on the candidate: `uv run pytest -q -p no:cacheprovider tests/test_relation_facets.py tests/test_web_ontology.py -k "period or one_note_keeps or repair_does_not_merge or differently_dated"` → 22 passed, 41 deselected.

limit:
- The page check reads table-row text.
- The entity-overview and neighborhood display merges are covered only by Build's supporting test `tests/test_relationships.py::test_entity_page_and_neighborhood_keep_relationships_apart_by_period_and_scope`.
- No live LLM is run.

Guardrail verdicts:
- O2 correction (a PM can set or clear a period; an edge that differs only in period or role is accepted; an identical edge is refused): PROVED — evidence:
  - The witness is `tests/test_web_ontology.py::test_relationship_correction_sets_and_clears_a_period_and_adds_a_differently_dated_edge[set-period|clear-period|add-other-period|add-other-role|add-identical]`.
  - The blob is `cab6cc2857fcc8d18db64d2e9e3bb049120ac868`, as Proof recorded.
  - All 5 cases were RED in my replay on `704e60c` and are GREEN on the candidate.

  limit: `editor.js` is checked only as static script text, not in a browser.
- Undated and unscoped edges, edges from two notes, and other relations keep today's identity; repair doesn't re-merge kept-apart edges: PROVED — evidence:
  - The protected witnesses `test_repair_does_not_merge_one_notes_edges_that_differ_in_period_or_scope` and `test_same_scope_edges_that_differ_only_in_period_are_two_edges` were both RED in my replay and are GREEN now.
  - The primary witness keeps one `EXPOSED_TO` edge.
  - Build's `test_edge_identity_*` tests cover `EXPOSED_TO`, the no-facet case and edges from two notes. They were RED in replay and are GREEN now.

  limit: repair is witnessed for one note only. Across notes, the display split is covered only by Build's supporting test.
- The prompts ask for a closed period at the note's level and forbid denied relationships: PROVED, at the level of the prompt text — evidence:
  - `_RELATIONSHIP_RULES` is in both entity prompts.
  - Build's `test_entity_prompts_ask_for_a_closed_period_at_the_notes_level_and_no_denied_relationship` was RED in replay and is GREEN now.

  limit:
  - This is a text assertion, not an independent witness.
  - Model compliance can't be tested offline.
  - The Proposal accepts that no code detects a denied relationship the LLM emits anyway.
- An invalid period (reversed, or on a relation that doesn't declare one) is not stored and the note still ingests: PROVED — evidence: the protected `test_period_is_not_stored_when_reversed_or_on_a_relation_without_one_and_the_note_still_ingests` was RED in replay and is GREEN now. limit: regeneration attempts are not counted.

Scope and duty verdict: scope HELD; duties HELD — evidence:
- Every changed path since `2275b30` is in the amended Frame's Include: `ontology_registry.json`, `registry.py`, `db/storage.py`, `repair.py`, `services/corrections.py`, `pipeline.py`, `llm/prompts.py`, `web/shared.py`, `views.py`, `ontology_registry.html`, `editor.js`, the six locales, and the four test files.
- The `storage.py` hunks are limited to `upsert_edge` and the two display merges.
- Both test changes R1 flagged are now listed.
- The listed invariants were all made:
  - `demo-data-model.md`, in `eeaa9ea`;
  - the `upsert_edge` and `_delete_duplicate_edges` docstrings;
  - the `check_note_edge` test argument.
- Constraint capture is met. `README.md` adds one Ingestion Constraints entry for `edge_identity`, with **Why:** and **Guarded by:** lines. All four tests it names exist and pass.
- Build delivers the single registry-derived identity Frame chose over its rejected cheaper alternative, and nothing more.

limit: I relied on R1's line-level review of production hunks, plus a hunk-location check, because the code is byte-identical to the tree R1 reviewed.

Test homes:
- `tests/test_relation_facets.py` — the owner Frame named for relation facets and edge identity. It has protected witnesses, with supporting tests appended.
- `tests/test_web_ontology.py` — the owner Frame named for O2. It has the protected witness with Proof's seed fix, plus an appended static `editor.js` test.
- `tests/test_relationships.py` — the owner Frame now names for the display merges and `check_note_edge`. It has one appended display-merge test and the listed `existing`-argument change.
- `tests/test_vocab.py` — now in Frame Include, next to the shared `Period` tests. It has one appended `format_facet_value` period test.

Full gates: PASS
- `uv sync --locked`: OK.
- `uv run pytest -q -p no:cacheprovider`: 1812 passed.
- `uv run pyright`: 0 errors, 0 warnings.
- The witness command: 22 passed, 41 deselected.
- The RED replay on a `704e60c` archive with the current protected files: 22 failed. That is all 9 protected witness cases, plus 13 Build supporting cases matched by `-k`.

limit:
- These gates ran locally on macOS, not in CI.
- No browser run of `editor.js`.
- No live LLM.

Residual risks:
- In one note, an undated edge and a dated edge with the same scope are two edges. An LLM that sometimes omits the period could produce near-duplicates that no PM-facing signal flags.
- Across notes, the display shows separate rows for differing role, area or period. Only Build's supporting test covers this, not a protected witness.
- In `editor.js`, a period typed without "/" yields `{start, end: undefined}`. It relies on the server's `Period` check, which no test covers.
- `period` is dropped only for matched relations, in `pipeline.py`. A pending edge could carry a period into promotion. This is outside the claim.
- `## Revisions` still reads "None". The orchestrator must append the R1 REVISE verdict from `a844581`.

Recommendation: ACCEPT
Packet: no candidate change is needed. The orchestrator should append the R1 verdict (`a844581`) to `## Revisions` and record this Audit. Merging `claude/dated-relationships-9ad8d6` into `main`, deploying, and restarting the mock database stay human-owned. This audit authorizes none of them.

## Revisions

### R1 — 2026-12-02 — scope: two Build test changes not listed in Frame
- Verdict: REVISE — `tests/test_relationships.py::test_check_note_edge_is_the_one_edge_rule_for_corrections` changed its `existing` argument without an `Invariants changed` entry, and `tests/test_vocab.py` gained a test outside Frame's Include. Every claim was PROVED; full verdict at `a844581`.
- Changed: `docs/proposals/dated-relationships.md` — Frame amended in `b3c975f` to list the `check_note_edge` test change and add both test files to Include; Proof re-recorded in `a3bd190` and Build in `f7bdd19`, with no code change.
- Re-audit: ACCEPT — fresh-context audit, scope and duties HELD, 1812 passed, pyright clean; candidate `a3bd190 @ worktree/observation-wrong-metric-a1bd45`
