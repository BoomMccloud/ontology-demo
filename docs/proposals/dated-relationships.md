---
proposal_id: "dated-relationships"
state: FRAMED
witness: independent
candidate: "a844581 @ worktree/observation-wrong-metric-a1bd45"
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

Cleared by the Frame rerun after Audit R1. Awaiting the Proof owner's re-confirmation.

## Build

Cleared by the Frame rerun after Audit R1.

## Audit

Cleared by the Frame rerun after Audit R1. The outgoing REVISE verdict is at commit `a844581` and goes into Revisions when the re-audit returns.

## Revisions

None.
