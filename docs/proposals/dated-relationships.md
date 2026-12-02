---
proposal_id: "dated-relationships"
state: BUILT
witness: independent
candidate: "b7f03b5 @ worktree/observation-wrong-metric-a1bd45"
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

Candidate: `1a51569 @ worktree/observation-wrong-metric-a1bd45` (branch `claude/dated-relationships-9ad8d6`). Production code is the same as `eeaa9ea`. The only changes are the uncommitted witness tests below.

**Protected witness**
- Primary: one note's relationships stay apart by period and scope, and a reader of either end sees each one with its period. Test: `tests/test_relation_facets.py` / `test_one_note_keeps_relationships_apart_by_period_and_scope_and_both_ends_show_them`
  - Defect and boundary: `upsert_edge` merges one note's edges with the same `(from, to, relation, doc)` and keeps the first facet value of each, so a second role, area or period is lost. The registry declares no relation `period`, and the record page shows facets raw. The test crosses extraction, then pipeline, then `ontology.db`, then the `/ontology` registry record page.
  - Assertion: a fake extraction holds `WORKS_AT` twice (CFO 2019–2024, CEO 2024–2026-11), `COMPETE` with areas "Etching", "lithography" and "  etching ", and `EXPOSED_TO` twice. The note ingests with no errors in one call. It stores exactly two `WORKS_AT` edges, each with its own `{start, end}` period. It stores two `COMPETE` edges, because the area that differs only in case and spacing is not a third. It stores one `EXPOSED_TO` edge, which is today's identity for the other relations. On both the person's record page (`kind=people`) and the company's (`kind=companies`, Acme added as a registry company), separate relationship rows show "CFO … 2019 – 2024" and "CEO … 2024 – 2026-11". Proves the primary claim. Limit: the display check is text in a table row; it does not test the entity/neighborhood display merges (`related_map`, `edges_by_key`) or edges across two notes.
- Primary, period only: `tests/test_relation_facets.py` / `test_same_scope_edges_that_differ_only_in_period_are_two_edges`
  - Defect and boundary: the same `upsert_edge` merge. Pipeline to `ontology.db`.
  - Assertion: two `WORKS_AT` "Director" edges whose periods start in 2015 and 2021-03 are stored as two edges. Proves that period alone separates edges. Limit: storage only.
- Primary, invalid period: `tests/test_relation_facets.py` / `test_period_is_not_stored_when_reversed_or_on_a_relation_without_one_and_the_note_still_ingests`
  - Defect and boundary: an undeclared edge facet passes through `check_facets` unchanged, so a reversed period, or a period on `EXPOSED_TO`, is stored. Pipeline to `ontology.db`.
  - Assertion: the note ingests (`errors == []`, 1 file processed). The `WORKS_AT` edge keeps role CFO and has no `period`. The `EXPOSED_TO` edge has no `period`. Proves an invalid or undeclared period is not stored and the note is kept. Limit: it does not count regeneration attempts. Note for the Build author: this means dropping `period` on undeclared relations, while other undeclared facets (e.g. `confidence` on `COMPETE`, which an existing test checks) stay free-form.
- Guardrail, repair: `tests/test_relation_facets.py` / `test_repair_does_not_merge_one_notes_edges_that_differ_in_period_or_scope`
  - Defect and boundary: `repair._delete_duplicate_edges` groups by `(from, to, relation, doc)`. The test runs `repair_ontology` over stored rows.
  - Assertion: six legacy rows in one note are three `WORKS_AT` rows (CFO 2019–2024, CEO 2024–2026, CEO 2010–2012) and three `COMPETE` rows (Etching, Lithography, "ETCHING "). After repair the edges kept are `e1` to `e5`, and `duplicate_edges_deleted == 1`. Proves repair does not re-merge edges this change keeps apart, and still merges a case or spacing variant. Limit: one note only.
- Guardrail, O2 correction: `tests/test_web_ontology.py` / `test_relationship_correction_sets_and_clears_a_period_and_adds_a_differently_dated_edge[set-period|clear-period|add-other-period|add-other-role|add-identical]`
  - Defect and boundary: `check_note_edge` refuses `period` as a field the registry doesn't list, and its `existing` check uses only `(from, to, relation)`. The test goes HTTP preview, then confirm, then the worker job, then `ontology.db`, using the shipped registry.
  - Assertion: a PM can set a period on an undated edge and clear one from a dated edge (the stored facets match). Adding a `WORKS_AT` that differs from the note's edge only in period, or only in role, is accepted, and the note then holds both edges. Adding an identical one returns 409 ("already records"). Proves the O2 guardrail. Limit: it does not cover the `editor.js` period field or `facetValue` parsing in the browser.
- Protected paths: `tests/test_relation_facets.py`, `tests/test_web_ontology.py`. This covers the new tests above and the `_FakeLLM(extra_entities=…)` helper extension, plus the `html` and `re` imports, in `tests/test_relation_facets.py`.
- Protected revision: uncommitted working tree on `1a51569`. Git blob `b34ff14a9192e7e7f99a88d0f85f29ca8d13c917` (`tests/test_relation_facets.py`) and `23317502b8d4162aefc8914de1d400c885a81162` (`tests/test_web_ontology.py`). Compare with `git hash-object`.

**Red evidence**
- `uv run pytest -q -p no:cacheprovider tests/test_relation_facets.py tests/test_web_ontology.py -k "period or one_note_keeps or repair_does_not_merge or differently_dated"` → 9 failed, 40 deselected. Every failure is an assertion on missing behaviour:
  - only one `WORKS_AT` edge is stored (the CFO edge; the CEO edge is merged away);
  - `['2015'] != ['2015', '2021-03']`;
  - a reversed `{"start":"2024","end":"2019"}` is stored;
  - repair keeps `['e1','e4']`;
  - O2 preview returns 422 "Choose editable relationship fields from the applied registry."
- Probes to rule out setup errors (run in scratchpad copies, then deleted):
  - With the storage assertions off, both record pages render and fail only for the missing period text and the missing second row (person page: `' Jo Lee WORKS_AT → Acme Role CFO note.md '`; the company page fails the same way).
  - With only `period` added to `WORKS_AT` in memory, `set-period`, `clear-period` and `add-identical` pass. `add-other-period` and `add-other-role` then fail with 409 "This note already records that relationship.", which is the missing edge identity.
- Full suite: `uv run pytest -q -p no:cacheprovider` → 9 failed (exactly the witnesses above), 1787 passed (equals the Frame baseline).
- The primary claim and the repair and O2 guardrails have no proof until the command above is observed RED.

**Supporting test plan**
- The edge-identity helper derived from the registry (relation's text and period facets, text case-folded and spaces collapsed) → Build: unit tests in `tests/test_relation_facets.py`. Catches: same ends differing in period, in role, in case only; no facets; two notes kept as two.
- Extraction prompts: ask for `period` as `{start, end}` at the note's level, "since X" closed at the note's own date, omitted when an end isn't known, and no denied relationship emitted → Build: a prompt-text assertion in `tests/test_relation_facets.py`, next to `test_product_is_no_longer_an_entity_type`. Catches a prompt that never asks for dates or invites open or denied links. This is a one-module check; fake LLMs can't witness model behaviour.
- `format_facet_value` renders a period as `start – end` → Build: a unit assertion in the existing web/shared tests. Catches raw JSON shown for a period.
- Entity-page and neighborhood display merges (`related_map`/`dup_rel`, `edges_by_key` in `db/storage.py`) keep same-note edges that differ in period or scope apart → Build: an assertion in the owner of those views. Catches the display merge hiding a second role or period.
- O2 editor `facetValue` parses kind `period` from `start/end` and clears it when empty → Build: extend the existing `editor.js` static-script test in `tests/test_web_ontology.py`. Catches a period field the browser can't submit.

## Build

Candidate: `b7f03b5 @ worktree/observation-wrong-metric-a1bd45` (branch `claude/dated-relationships-9ad8d6`, parent `704e60c`)

### Files changed

- `ontology_registry.json`: adds `period: {kind: period, required: false}` to `facet_schema.relation` for `BUY`, `COMPETE`, `OWNS` and `WORKS_AT` only. Serves the primary claim, where the stored edge carries the registry `period`.
- `src/stock_ontology/registry.py`:
  - New `OntologyRegistry.edge_identity(relation, facets, *ends)`. It is the one helper that decides "same edge": the ends the caller compares (and the source doc, when the comparison is inside one note), the relation, and each of the relation's registry `text` and `period` facets. Text is case-folded with spaces collapsed.
  - `check_note_edge(existing=…)` now takes the note's edge rows and refuses only a row with the same identity.
  - Serves the primary claim and the O2 guardrail.
- `src/stock_ontology/db/storage.py`: limited to edge identity and the display merges, as the Frame requires.
  - `upsert_edge` merges only into a same-note edge with the same `edge_identity`. It computes the identity from `migrate_facets`, and `check_facets` stays where it was. The docstring is updated (listed under Invariants changed).
  - The `related_map`/`dup_rel` merge and the `traverse_bfs` `edges_by_key` merge key on `edge_identity` without a source doc, so edges from two notes still merge for display.
  - Serves the primary claim and the display obligation.
- `src/stock_ontology/repair.py`: `_delete_duplicate_edges` takes the registry and groups by `edge_identity`. The docstring is updated. Serves the repair guardrail.
- `src/stock_ontology/services/corrections.py`: passes the note's other non-pending edge rows as `existing`. Serves the O2 guardrail.
- `src/stock_ontology/pipeline.py`: in the edge write, a mapped relation that declares no `period` has `period` dropped. Other undeclared facets stay free-form. A reversed period goes through the existing regenerate-then-drop path. Serves the primary claim's invalid-period case.
- `src/stock_ontology/llm/prompts.py`: a new `_RELATIONSHIP_RULES` block goes into the one-shot and the staged entity prompts. It asks for:
  - a `period` given as `{"start","end"}`, each end `YYYY`, `YYYY-MM` or `YYYY-MM-DD`, at the level the note states;
  - "since" closed at the note's own date;
  - `period` left out when an end is unknown;
  - separate edges for each different scope or period;
  - no relationship the note denies.
  This serves the prompt guardrail.
- `src/stock_ontology/web/shared.py`: `format_facet_value` renders `{start, end}` as `start – end`. Serves the display obligation.
- `src/stock_ontology/web/ontology/views.py` and `src/stock_ontology/web/templates/partials/ontology_registry.html`: each relationship gets `shown_facets` (formatted values), and the table renders those. `editable_facets` stays raw for the editor. Serves "a reader of either end sees it".
- `src/stock_ontology/web/static/editor.js`: `facetValue` parses kind `period` from `start/end`, and an empty field still returns null, which clears the period. The editor prefills a period as `start/end`. Serves the O2 editor obligation.
- `src/stock_ontology/locales/{en,es,fr,ja,ko,zh}.json`: new label `facet.period`.
- `README.md`: one Ingestion Constraints entry saying to decide edge sameness only with `OntologyRegistry.edge_identity`, with its Why and Guarded-by lines.
- `tests/test_relation_facets.py`: new tests appended after the protected lines:
  - `edge_identity` cases: period; role; case only; no facets; enum not in identity; `EXPOSED_TO` unchanged;
  - two notes kept apart;
  - `period` declared only on the four relations;
  - prompt-text assertions.
- `tests/test_relationships.py`:
  - New `test_entity_page_and_neighborhood_keep_relationships_apart_by_period_and_scope`.
  - In the existing `test_check_note_edge_is_the_one_edge_rule_for_corrections`, one call is updated to the new `existing` row shape. The assertion is the same.
- `tests/test_vocab.py`: new `test_period_facet_displays_as_start_to_end`.
- `tests/test_web_ontology.py`: new `test_relationship_editor_reads_a_period_as_start_slash_end_and_clears_it_when_empty` (a static script check), appended.
- Protected witness lines: the committed `704e60c` content of both witness files is a byte-for-byte prefix of the new files. Lines were only appended, none changed. Their blob hashes differ from Proof's because of the appended tests.

### Unit evidence

- `uv run pytest -q -p no:cacheprovider tests/test_relation_facets.py tests/test_web_ontology.py -k "period or one_note_keeps or repair_does_not_merge or differently_dated"` on `704e60c`: RED, 9 failed as Proof recorded.
- `uv run pytest -q -p no:cacheprovider tests/test_relation_facets.py tests/test_vocab.py tests/test_relationships.py tests/test_web_ontology.py -k "edge_identity or period_is_a_relation or entity_prompts or period_facet_displays or keep_relationships_apart_by_period or period_as_start_slash or one_edge_rule"` before implementation: RED, 17 failed. The failures were the missing `edge_identity`, the missing registry period, the missing prompt text, raw JSON for a period, the display merge collapsing CFO and CEO, and no period parsing in `editor.js`.
- `uv run pytest -q -p no:cacheprovider tests/test_relation_facets.py tests/test_vocab.py tests/test_relationships.py tests/test_web_ontology.py`: GREEN for every supporting test. The one failure is the disputed witness case below.

### Green evidence

- Decisive witness: `uv run pytest -q -p no:cacheprovider tests/test_relation_facets.py tests/test_web_ontology.py -k "period or one_note_keeps or repair_does_not_merge or differently_dated"`: 21 passed, 1 failed. The failure is `[add-other-role]`, the deviation below.
- Gate: `uv run pytest -q -p no:cacheprovider`: 1811 passed, 1 failed (the same `[add-other-role]` case).
- Gate: `uv run pyright`: 0 errors, 0 warnings.
- Not verified:
  - the `editor.js` period field in a real browser (only a static script check);
  - live LLM behaviour against the new prompt rules (tests are offline with fakes, by rule);
  - the `demo-data-model.md` contract wording, which was already applied in `eeaa9ea` and not touched.

### Intervention record

- None. The repository has no intervention ledger for this change, and the user-facing outcome is covered by the witnesses.

### Deviations

- The protected witness `tests/test_web_ontology.py::test_relationship_correction_sets_and_clears_a_period_and_adds_a_differently_dated_edge[add-other-role]` appears wrong. Build did not edit it.
  - At line 1068 it seeds `add-other-role` with an **undated** CFO edge, `{"basis": "extracted", "role": "CFO"}`, because `add-other-role` is not in `{"clear-period", "add-other-period", "add-identical"}`.
  - It then adds a CEO edge dated 2019–2024 and expects the note to hold `[("CEO", 2019–2024), ("CFO", 2019–2024)]`.
  - The add request never touches the CFO edge, so correct behaviour stores `[("CEO", 2019–2024), ("CFO", None)]`, and that is what the candidate stores.
  - The only way to pass would be to change an existing edge the request didn't name, which would be wrong.
  - Likely fix for the Proof owner: add `"add-other-role"` to the dated-start set on line 1068, or expect `("CFO", None)`.
  - Proof's RED evidence never reached this assertion: the probe stopped at the 409.
  - This blocks Audit-ready status until the Proof owner or the human resolves it. All other witness cases pass.
- Scope note, not an expansion request:
  - `tests/test_vocab.py` holds the existing `format_facet_value` test, which the Proof's supporting test plan names as "the existing web/shared tests". I added one test there.
  - `src/stock_ontology/locales/*.json` (a new label only) and `README.md` (the one constraint entry the skill allows) are both covered by the Frame or the skill.

## Audit

Not started.

## Revisions

None.
