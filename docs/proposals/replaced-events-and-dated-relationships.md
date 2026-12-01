---
proposal_id: "replaced-events-and-dated-relationships"
state: FRAMED
witness: independent
candidate: "36cfb5f @ worktree/replaced-events"
---

# Proposal: Replaced Events

Status: approved, 2026-12-01. Asked "Approve replaced events first, marked by a PM?", the requester answered "Yes, approve". That is recorded as approval of this proposal, its contract amendment and the recommendations below. The draft also covered dated relationships, change 4 of the plan. They're left to a later ledger, before the first real notes are ingested, and nothing here builds them. This is change 3 of [Numbers, Dates and Memory for the Ontology and Claim Graph](ontology-and-claim-changes.md), which explains it, and half of step 1.3 of the epic.

## What it's for

| | Today | After |
| --- | --- | --- |
| **Replaced event.** A March note says a launch is planned for September. A June note says November. | Two events. Nothing says which is newer information about the same thing. | The September event shows "Replaced by" the November one. Both keep their date, status and text. |

The example is made up.

## Proposal

Drafted under `proposal-intake`. The human owns and approves this section.

### Intent

Let newer information replace older information without rewriting what the earlier note said.

### Tentative primary claim

A PM can mark a newer event as replacing an older one, and a reader of either event sees it, while both events stay as their notes stated them.

### Why now

The requester put the ontology before the front end, and this is the next ontology step in the epic.

### Known constraints

From the approved plan:

- One event can supersede another. The edge goes from the newer event to the older one and changes neither.
- An event replaces only an event. A market consensus replaces a market consensus as it does now.
- A catalyst keeps the event a PM matched to it, even if another event replaces that event. Nothing asks about it again.
- The contract is updated before this is built.
- Keep it simple.

### Non-goals

- Merging duplicate reports of one event.
- Turning a rumored event into an occurred one, or a "failed" event status.
- Changing a catalyst's match, a grade, evidence or a question.
- `SUPPORTS` and `CONTRADICTS` endpoints.
- Dates and scope on relationships, and denied relationships.
- The LLM marking or suggesting a replacement.

### Open choices

None open. Settled by the requester on 2026-12-01: a PM marks a replacement by hand, and replaced events are built without dated relationships.

Taken as recommended, unless the requester overrules them:

1. The PM decides which event is newer. Event dates aren't compared, since a launch can move earlier. On 2026-12-01 the requester dropped a date-order rule: "yes, drop it, kiss". An event can't replace itself, and replacements can't form a loop.
2. A replaced event stays in every list, marked "Replaced by", with a link. Nothing is hidden.
3. A PM can remove the mark.

### Contract amendment

Wording for `demo-data-model.md`, approved with this proposal and applied just before building:

- **Edges:** `SUPERSEDES` also goes from a newer event to an older event. A pair is view to view or event to event, never mixed.
- **Structural limits 1 and 2:** still true. Add that an event marked as replaced keeps its status, date and text, and that marking isn't merging.
- **Relationship correction (O2):** a PM can add and remove the event `SUPERSEDES` mark.
- **Part 5, "nothing is added to the ontology":** add this.

## Frame

Candidate: `e89c80f @ worktree/replaced-events` (inspected at branch head `c6d717d`, whose only difference from `e89c80f` is this ledger; tree clean)

### Verified reality
- `uv run --offline pytest -q` at `c6d717d` proves the whole suite was green before this started: 1688 passed in 104 s. Limit: offline fakes, no browser, no real database.
- `ontology_registry.json:77`, `src/stock_ontology/registry.py:1187` (minimal registry), `docs/prototypes/demo-data-model.md:74` prove `SUPERSEDES` is view to view today. `RelationSpec` (`registry.py:86-97`) holds two separate type lists and no pair rule. Limit: adding `event` to both lists would also allow view to event and event to view.
- `src/stock_ontology/services/corrections.py:78-96`, `:188-212` prove a correction's two endpoints can be any nodes in the graph. Only the edge's source note is fixed. So an event in another note can already be the other end. Limit: any processed note can be the source, so one pair could be stored twice under two notes. The duplicate check reads one note only.
- `src/stock_ontology/web/notes/routes.py:161-191`, `src/stock_ontology/web/templates/partials/note_reader.html`, `src/stock_ontology/web/static/editor.js` prove the note reader already adds and deletes a relationship, finds any node by search and queues `note.ontology.correction`. Limit: the Ontology page form is anchored to a company, theme or person, so it doesn't reach an event.
- `src/stock_ontology/worker.py:607-619` proves the worker runs the same review again inside one immediate transaction and refuses if it differs. A loop check in the review is therefore safe when two opposite marks are queued.
- `src/stock_ontology/pipeline.py:917-933`, `:1115-1190`, `docs/architecture/pipeline.md:22-34` prove a logged note is never read again, a moved note keeps its doc ID, and a changed or missing note keeps its rows. So a mark lasts. `src/stock_ontology/db/storage.py:499-522` proves removing a note's artifacts deletes edges it sources and edges touching its nodes. A mark sourced to the newer event's note goes when either event goes, and nothing dangles. Limit: every correction refuses on a changed or missing note (`README.md:251`, `corrections.py:117-123`), so a mark on one can't be added or removed. O2 already has that limit.
- `pipeline.py:1053-1089` proves every relationship correction queues a consensus refresh for every company of its note, and the worker then calls the model. A mark would make a new market consensus version with no new evidence unless this is skipped.
- `pipeline.py:224-232` (catalog), `:757-769` (extraction), `src/stock_ontology/repair.py:282-314` (promotion, also run by `registry-apply`) prove all three read the registry's type lists. Adding `event` there would offer it to the model, store a model's event `SUPERSEDES`, and turn held ones into marks. Today the model is offered view to view, and an event pair is held in `pending_edges`.
- `pipeline.py:839-873`, `storage.py:1319-1500`, `:472-497` prove the consensus input and affected companies come from a company's own edges, its events' edges to themes, and companies that touch a note's rows. An event to event edge is in none of them.
- `src/stock_ontology/db/claims.py:20-31`, `:116-160`, `worker.py:234-259` prove C4 and C6 choices and suggestions read only `ABOUT` edges and the event's own fields. `src/stock_ontology/llm/prompts.py:225-300` proves the consensus and evidence prompts hold no edges. Limit: this is reading. No test covers an event `SUPERSEDES`.
- `src/stock_ontology/search.py:636-667` proves search expands only from entities and themes, so the edge adds no hit. Limit: choosing the `SUPERSEDES` relation filter now also finds marked events. That is asked for.
- `src/stock_ontology/agent.py:451-470`, `storage.py:1675` prove the chat tools return any stored edge of a node a user asks about, and traversal follows it. Limit: not consensus, extraction or suggestion input. It's left as is.
- `src/stock_ontology/web/templates/partials/section_events.html`, `theme.html:34-53,87`, `thesis.html:67-91,203`, `search.html:5-38` prove where event rows show. There is no event page. `src/stock_ontology/web/shared.py:111-124` (`resolve_result_href`) already links an event to its row on an entity or theme page. Limit: it returns `/` for an event with neither.
- `web/shared.py:20-25` proves the picker labels an event by name and type only. Two reports of one event can look the same.

### Final primary claim
- In the newer event's note, a PM can mark that event as replacing an event from another note, and later remove the mark. While it stands, the older event shows "Replaced by" and the newer shows "Replaces", each with a link, wherever either is listed. Both events keep their date, status, text and place in every list.

### Routing
- Witness: `independent`
- Why: it writes stored graph edges and widens what the registry, storage and worker accept, and a mistake could reach extraction or market consensus.
- Human-owned irreversible action: merging, pushing or deploying, `registry-publish` and `registry-apply` on a real database, and opening the real, `.demo` or server database. Until the registry is applied there, marks are refused.

### Decisive witness
- Layer: integration, through the note reader's HTTP routes, the real worker with fake LLM clients, and the rendered pages.
- Permanent owner: new `tests/test_replaced_events.py`
- Witness: ingest two notes, each with a launch event about one company. Post the mark from the newer note to `/api/notes/relationship/add` and run the worker. One `SUPERSEDES` row goes newer to older with the newer note's doc ID. Both node rows are unchanged byte for byte. The company page, theme page, thesis page (matched event and evidence) and search results still list both events, the older with "Replaced by" and a link to the newer, the newer with "Replaces" and a link to the older. This holds after a second scan and a fresh open. Post `/api/notes/relationship/delete`: the row and both marks are gone, and both nodes are still unchanged.

### Guardrail claims
- Refused, with nothing written: an event replacing itself, a loop of any length across notes (also when two opposite marks were both reviewed before either ran), view to event, event to view, a mark sourced to a note that isn't the newer event's, and a second copy of the same mark. A newer event may have the earlier date, or no date. View to view works as today.
- Only a PM's correction makes a mark. The extraction prompt is the same as before, a model's event to event `SUPERSEDES` stays out of `edges`, and `repair` and `registry-apply` promote none that is held. A marked edge survives `repair` and `registry-apply`, and audit doesn't report it as wrong.
- Adding or removing a mark queues no consensus refresh and calls no model. Consensus, suggestion and evidence inputs, thesis questions, C4 and C6 choices, matches, grades and unfiltered search hits are the same with the mark as without it. A catalyst keeps its matched event.

### Supporting obligations
- Registry: give `SUPERSEDES` its event pair as a separate declared field on `RelationSpec`, for types a PM may join by correction, both ends the same type. Leave `from_types` and `to_types` as `view`. Extraction, its catalog and promotion then need no change. Omit the field when empty, as `CompanySpec` does (`registry.py:136-143`), so a stored registry keeps its revision. Put it in `ontology_registry.json` and the minimal registry. Accept the pair in `check_endpoints`, `check_note_edge` and `audit.classify_edge_against_registry`, and not in `canonicalize_edge`.
- Review: the pair rule stays in `check_note_edge`. The own-note and loop checks go in `review_note_correction`, for add and change alike. The loop check walks stored event `SUPERSEDES` edges from all notes. Unit-test two-step and three-step loops.
- Apply: `apply_note_correction` returns no affected companies when every edge it adds, changes or removes is an event `SUPERSEDES`. Changing another relation into a mark, or a mark into another relation, still refreshes.
- Form: `relationship_editor_model` and `editor.js` offer event to event for `SUPERSEDES` and no mixed pair. Event labels in `editor_node` add the event's date and source note, empty parts left out. Offline tests cover the model and labels. Build checks the browser form by hand on a throwaway database.
- Read: one storage reader returns what replaces and is replaced by a set of event IDs, each pair once, and the view models map it. Templates read no raw edges. Links use `resolve_result_href`, with a plain name when that gives `/`. Several replacements are all shown.
- Text: new labels and errors in all six `locales/*.json`. The schema tab shows the event pair.
- Docs: apply the approved contract amendment first, then update the lines under `Invariants changed`.

### Allowed scope
- Reuse: the note reader's relationship form, routes and delete button; `review_note_correction`; `note.ontology.correction`; `apply_note_correction`; the `edges` table; `resolve_result_href`; `section_events.html`. No new table, column, job kind, route, form or page.
- Cheaper alternative: add `event` to the registry's two type lists and nothing else. The form would then store and delete the edge. Rejected: it allows mixed pairs, loops and copies, lets the model write marks, rebuilds market consensus, and shows nothing on a page. A new job kind with a note-free edge was also rejected. It could remove a mark on a changed note, but it needs its own form, kind and checks.
- Include: `ontology_registry.json`, `src/stock_ontology/{registry,audit,pipeline}.py`, `services/corrections.py`, one reader in `db/storage.py`, `web/shared.py`, `web/static/editor.js`, the research, search and Ontology schema view models and templates that show event rows or the relation's types, locales, `tests/test_replaced_events.py`, one good and one bad mark case in `tests/test_ontology_mutations.py`, the contract amendment and the docs below.
- Exclude/protect: claim tables and jobs, questions, suggestions, synthesis, prompts, the extraction catalog, search ranking, chat tools, view to view behavior, node fields, existing tests' assertions. Choices in dropdowns aren't marked, since an option can't hold a link. No date comparison, merging, status change or suggestion of a replacement. Removing a mark on a changed or missing note stays refused, as for every correction.

### Invariants changed
- `docs/prototypes/demo-data-model.md:74`. Today: `SUPERSEDES` goes view to view, newer consensus to older. After: also newer event to older event, never mixed.
- `docs/prototypes/demo-data-model.md:108` (O2). Today: no event `SUPERSEDES`. After: a PM can add and remove it.
- `docs/prototypes/demo-data-model.md:116-117` (structural limits 1 and 2). Today: nothing turns a rumored event into an occurred one, and duplicates stay separate. After: both still true, and a marked event keeps its status, date and text, since marking isn't merging.
- `docs/prototypes/demo-data-model.md:400` (Part 5). Today: no relation is added. After: except the event `SUPERSEDES`.
- `docs/architecture/pipeline.md:18-20`. Today: reader corrections refresh affected consensus. After: a correction that only adds, changes or removes an event replacement affects none.
- `docs/architecture/ontology.md:118-121`. Today: endpoints must be in `from_types` and `to_types`. After: also the declared correction pair, written only by a correction.
- `README.md:266`, `README.md:251` and the tests they name don't change.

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
