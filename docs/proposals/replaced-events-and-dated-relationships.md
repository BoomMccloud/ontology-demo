---
proposal_id: "replaced-events-and-dated-relationships"
state: ACCEPTED
witness: independent
candidate: "git tree 6eecc593 @ worktree/replaced-events, uncommitted on 90f3a4c"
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

Candidate: `36cfb5f @ worktree/replaced-events`. RED was observed at branch head `2af4d9f`, which differs only in this ledger. Product code was untouched. The new witness file is the only change in the tree.

**Protected witness**

All four tests are in `tests/test_replaced_events.py`. They run offline on temporary databases, with the note reader's routes, the real worker, a fake LLM and rendered pages.

- Primary claim: `test_a_pm_marks_a_replaced_event_and_removes_the_mark_and_both_events_stay_as_stated`
  - Defect and boundary: a PM can't mark a replaced event, and no page shows one; crosses route, worker, database and page.
  - Assertion: the mark is one `SUPERSEDES` row, newer to older, with the newer note's doc ID. "Replaced by" and "Replaces" show with working links in company, theme and thesis rows, and in search results. This holds after a second scan and a fresh writable open. Removal clears the row and both marks. Both node rows and every page's listing order never change. Proves the primary claim. Limit: one pair, English, no browser. It doesn't test several replacements of one event, or an event with no page to link to.
- Guardrail, refusals: `test_a_mark_that_isnt_a_plain_replacement_is_refused_and_nothing_is_written`
  - Defect and boundary: mixed pairs, loops, copies or marks from the wrong note get stored; crosses route, review, worker and database.
  - Assertion: a newer event with an earlier date, or no date, is accepted. Self, loops of two, three and four, both mixed pairs, wrong notes and copies are refused, for add and for change. The graph tables stay the same each time. Of two opposite marks reviewed before either ran, one is written. View to view works both ways from any note and still refreshes consensus. Proves the first guardrail. Limit: it doesn't fix the error wording or status, only that the refusal is a 4xx or a typed job failure.
- Guardrail, PM only: `test_only_a_pms_correction_makes_a_mark_and_repair_and_registry_apply_keep_it`
  - Defect and boundary: the model writes a mark, or repair or rollout promotes or drops one; crosses extraction, registry and rollout jobs.
  - Assertion: the model's event `SUPERSEDES` edges stay in `pending_edges` after extraction, `repair`, `registry.publish` and `registry.apply`. The PM's mark survives all of them. Audit reports no direction or unmapped issue. The extraction catalog's event and `SUPERSEDES` lines are exactly today's. Proves the second guardrail. Limit: it reads the catalog given to the model, not the fixed prompt text. Audit checks `prompts.py` is unchanged.
- Guardrail, nothing else moves: `test_a_mark_changes_no_consensus_suggestion_question_choice_grade_or_search_hit`
  - Defect and boundary: a mark rebuilds consensus, calls the model or changes claims; crosses correction, consensus, claims and search.
  - Assertion: adding, removing and adding a mark makes no model call. Nodes, other edges and claim rows don't change. A marked copy and an unmarked copy offer the same choices, questions, matches, grades and unfiltered search hits. After one more note and a full consensus rebuild, both copies give the model the same inputs. Proves the third guardrail. Limit: one company, one thesis, two catalysts, none graded. Chat tools aren't tested.
- Page contract, for Build: each link's text holds the other event's name. Its address ends in `#node-<event ID>` and leads to a page with that row. The matched event in a company page's thesis list is included, since Frame says "wherever either is listed". Frame's file list names the theme and thesis pages but not `partials/section_theses.html`, so Build must mark that list too.
- Protected paths: `tests/test_replaced_events.py`.
- Protected revision: git blob `b603c0bbb36628320b853cd83a584c8cd8842649`. The file isn't committed yet, so committing it unchanged makes the blob retrievable.

**Red evidence**

- `uv run --offline pytest -q tests/test_replaced_events.py` → 4 failed, 0 errors. Each stops at its first event mark (lines 397, 426, 488 and 545). The route answers 422, "The applied registry does not allow that relationship between these nodes." Everything before it passes, including the view to view assertions and the unmarked pages. Log: `work/replaced-events/proof/red.log`.
- Assertions past line 397, 426, 488 and 545 weren't reached on the candidate. They were checked on scratch copies by running `zsh mutants.sh <worktree root>` from `work/replaced-events/proof`. A throwaway implementation passes all 4. Each of seven one-line breaks fails at least one test: no own-note check, no loop check, consensus refreshed, view refresh skipped, no search mark, no matched-event mark, one direction only. The rejected cheaper alternative fails all 4. It shows no mark, accepts a loop of two, stores the model's marks and refreshes consensus. Log: `work/replaced-events/proof/mutants.log`. The throwaway code isn't a design for Build to copy.
- The full suite wasn't run in this stage. `uv run --offline ruff check tests/test_replaced_events.py` passes.

**Supporting test plan**

- The registry omits the new field when empty, so a stored registry keeps its revision. `check_endpoints` and `check_note_edge` accept the event pair, and `canonicalize_edge` doesn't → Build: `tests/test_registry_governance.py`; catches a changed revision or a pair open to the model.
- Audit still reports a mixed `SUPERSEDES` pair as wrong → Build: `tests/test_registry_audit.py`; catches an audit rule that's too loose.
- Review finds two-step and three-step loops → Build: `tests/test_ontology_mutations.py`; catches a check that looks one step back.
- Changing another relation into a mark, or a mark into another relation, still refreshes consensus → Build: `tests/test_web_notes.py`; catches a skip that is too wide.
- The mark's good and bad `note.ontology.correction` cases → Build: `tests/test_ontology_mutations.py`; catches an unsound graph after a mark.
- The form model offers event to event for `SUPERSEDES` and no mixed pair. Event labels carry the date and source note, empty parts left out → Build: `tests/test_web_notes.py`; catches a form that can't make a mark or can't tell two reports apart.
- The storage reader returns each pair once and all of several replacements. An event with no page shows a plain name → Build: `tests/test_db.py` for the reader and `tests/test_web_research.py` for the page; catches repeats, a dropped replacement and a link to `/`.
- New labels and errors are in all six locales → Build: `tests/test_i18n.py`. The schema tab shows the event pair → Build: `tests/test_web_ontology.py`.
- Build adds a mark in a real browser on a throwaway database.

## Build

Candidate: git tree `6eecc593ffdab2354468a6ceba66f2b280a325e4`. It was made with a throwaway index from head `90f3a4c` plus the working tree. `docs/proposals` is as at HEAD. Nothing is committed. Protected witness `tests/test_replaced_events.py` is unchanged at blob `b603c0bbb36628320b853cd83a584c8cd8842649`, on disk and in the tree.

### Files changed

35 files. The contract amendment was applied first.

- `docs/prototypes/demo-data-model.md`: the approved amendment. Edges, O2, structural limits 1 and 2, Part 5.
- `docs/architecture/pipeline.md`, `docs/architecture/ontology.md`: the two lines under `Invariants changed`.
- `README.md`: one durable entry. A pair only a PM may make goes in `correction_types`, never in the from and to types.
- `ontology_registry.json`, `src/stock_ontology/registry.py`: new `RelationSpec.correction_types`, left out when empty. `SUPERSEDES` has `["event"]`, in the shipped and minimal registries. `check_endpoints` and `check_note_edge` accept the pair. `canonicalize_edge` is untouched, so extraction, its catalog and promotion are too.
- `src/stock_ontology/audit.py`: `classify_edge_against_registry` accepts the pair.
- `src/stock_ontology/db/storage.py`: one reader, `event_replacements`.
- `src/stock_ontology/services/corrections.py`: own-note and loop checks, for add and change. The loop walk ignores the mark being changed, so a mark can be swapped.
- `src/stock_ontology/pipeline.py`: a correction made only of event replacements affects no company.
- `src/stock_ontology/web/shared.py`: `event_marks`, event labels with date and source note, and `same` in the form model.
- `src/stock_ontology/web/static/editor.js`: offers event to event, and no mixed pair.
- `src/stock_ontology/web/research/views.py`, `web/search/views.py`: view models carry the marks.
- `web/templates/partials/section_events.html` (holds the one macro), `partials/section_theses.html`, `theme.html`, `thesis.html`, `search.html`: show the marks. No control moved.
- `web/ontology/views.py`, `web/templates/partials/ontology_schema.html`: the schema tab shows Event → Event.
- `src/stock_ontology/locales/*.json` (six): two labels and two errors.
- `tests/test_db.py`, `test_i18n.py`, `test_ontology_mutations.py`, `test_registry_audit.py`, `test_registry_governance.py`, `test_web_notes.py`, `test_web_ontology.py`, `test_web_research.py`: the supporting tests Proof names. They only add. No existing assertion changed.

### Unit evidence

`K` is `"correction_only or event_replacement or event-replacement or replacement or tells_two or schema_tab_shows or test_replaced_events"`. `FILES` is the eight test files above.

- `.venv/bin/python -m pytest -q FILES tests/test_replaced_events.py -k K`. RED: 16 failed, 12 new unit tests and the 4 witness tests. This is the final test text against HEAD's source in a throwaway export. They fail on the missing field, reader, labels, schema line or the refused event pair. Log: `work/replaced-events/build/red.log`.
- `.venv/bin/python -m pytest -q FILES`. GREEN: 300 passed. Log: `work/replaced-events/build/unit.log`.

The tests were written before the code. Three had wrong expectations in the test itself: an audit field name, the case of the schema text, and a fake LLM with no consensus. They were fixed afterward, so RED was rerun on the final text.

### Green evidence

- Decisive witness: `.venv/bin/python -m pytest -q tests/test_replaced_events.py`. 4 passed. Log: `work/replaced-events/build/witness.log`.
- Full suite: `.venv/bin/python -m pytest -q`. 1716 passed in 94 s. Log: `work/replaced-events/build/full.log`.
- Ruff: `.venv/bin/ruff check .`. All checks passed. Log: `work/replaced-events/build/ruff.log`.
- Contract: `PYTHONPATH=src .venv/bin/python docs/prototypes/validate_claim_connections.py`. 0 failed. Log: `work/replaced-events/build/validate.log`.
- `git diff --stat -- src/stock_ontology/llm` is empty, so `prompts.py` is unchanged.
- Form in headless Chrome: `.venv/bin/python work/replaced-events/build/browser.py`, on a temporary database with the witness's fake LLM. Pass. Log: `work/replaced-events/build/browser.log`. Pictures: `form.png`, `note_marked.png`, `company_marked.png` in that folder.
  - The picker shows "Rubin launch set for November (event, 2025-03-20, june.md)". From an event, `SUPERSEDES` found no view. From a view it found no event.
  - Saving stored one mark. The company page showed "Replaces" and "Replaced by" on both event rows, and "Replaced by" on the catalyst's matched event. Delete removed the row and the marks. The corrections made no model call.
  - The server and Chrome were stopped. Both ports are free.
- Rendered company page with a marked pair, stylesheet inlined: `work/replaced-events/build/company.html`.

### Intervention record

- None. The repository has no intervention ledger.

### Deviations

- None. Every path is in Frame's scope, except the README entry that Build rule 8 allows.

Doubts for Audit:

- The README entry is the only text outside Frame's docs list. Drop it if it isn't wanted.
- The contract's new Edges row says DB count 0. No database was opened to count. Until now the registry refused that pair.
- Deleting a held (pending) event `SUPERSEDES` from a note no longer refreshes consensus. That follows Frame's wording. Pending edges never reach consensus.
- The registry version stays 2, as in the last registry changes. The shipped revision changes, so marks are refused on a database until a person publishes and applies it.
- The relation's description still says only "newer consensus view". Frame doesn't ask to change it.
- The macro sits in `section_events.html` so no new template was needed. It takes `t` as an argument, because an imported macro sees no page context.
- The form offers any event as the newer one. Picking another note's event is refused on save, with "Mark a replacement in the newer event's note."
- In the browser check the delete confirm dialog was answered by script. Only the English labels were seen in a browser. The other five languages are checked by test and were written without a native reader.

## Audit

Candidate: git tree `6eecc593ffdab2354468a6ceba66f2b280a325e4`, the uncommitted working tree in `.claude/worktrees/replaced-events`, HEAD `95366c8`, with `docs/proposals` as at `90f3a4c`. Recomputed with a throwaway index before and after the audit. Both match.

Independence: fresh-context. The auditing context wrote none of the proposal, proof or code. It saw the ledger, the repository and the proof and build logs.

Primary-claim verdict: PROVED. Evidence:
- The decisive witness in `tests/test_replaced_events.py` is blob `b603c0bb`, the protected revision. It's the same on disk, at `90f3a4c` and at HEAD. Only `51aa76a`, the Proof commit, touches it.
- RED was re-run on a copy of `36cfb5f` plus the witness: 4 failed, each at the 422 "does not allow that relationship". On the candidate: 4 passed.
- Removing the mark from any one of seven places fails it: event rows, search, theme company evidence, theme catalyst, company catalyst, thesis evidence and thesis catalyst. Swapping the names in the marks also fails it (`work/replaced-events/audit/mutants.log`).
- `browser.py`, re-run in headless Chrome on a throwaway database, adds and removes a mark through the real form. `SUPERSEDES` finds no view from an event and no event from a view. The corrections made no model call (`work/replaced-events/audit/browser.log`).
- `work/replaced-events/audit/probe.py` shows five replacements of one event and an event that both replaces and is replaced. It also covers same-named events, an event with an author, an event with only a theme and one with no page. Every link leads to a page with that row. The event with no page is a plain, escaped name.

Limit: English in the browser. The other five languages were seen only in rendered text.

Guardrail verdicts:
- Refusals, nothing written, view to view as today: PROVED. Evidence: the second witness test passes. It fails with no own-note check, no loop check, a loop check of one or two steps, a one-sided pair check, or a consensus skip that covers view to view. The worker repeats the review, so of two opposite marks one is written. Limit: loops to length four.
- Only a PM's correction makes a mark, and repair and registry-apply keep it: PROVED. Evidence: the third witness test passes, and fails when `canonicalize_edge` or audit is changed. `canonicalize_edge` and `src/stock_ontology/llm` have no diff. On a database set up with the registry from `36cfb5f`, the old revision is the same under old and new code. The mark is refused first. Publishing and applying the new registry promotes neither held edge, and then the mark is accepted. Limit: fake LLM and temporary databases.
- Nothing else moves: PROVED. Evidence: the fourth witness test passes, and fails when consensus is refreshed. `event_replacements` is read only by the loop check and the page marks. Claims, suggestions, prompts, search ranking and chat code have no diff. Limit: one company and one thesis, no graded catalyst. Those claim code paths are unchanged.

Scope and duty verdict: scope HELD; duties HELD. Evidence:
- All 35 files are in Frame's Include list or in Proof's supporting test plan. `partials/section_theses.html` is named in Proof's page contract.
- It reuses the note reader's form, the correction job, `review_note_correction`, `resolve_result_href` and the `edges` table. There's no new table, column, job kind, route, form or page.
- All seven entries under `Invariants changed` are made, and match the approved contract amendment.
- Existing tests only gain lines, apart from one widened import in `tests/test_web_notes.py`. No assertion changed.
- The new `README.md` entry records a durable rule with its why. Both guards it names exist and pass.
- Every supporting obligation has a test or a checked output.

Limit: the contract's new row says DB count 0, and no real database was opened to check it.

Test homes:
- `tests/test_replaced_events.py`: permanent owner of the witness, as Frame names.
- `tests/test_registry_governance.py`: registry field, revision and pair rules.
- `tests/test_registry_audit.py`: audit of a mixed pair.
- `tests/test_ontology_mutations.py`: good and bad correction cases, with loops of two and three.
- `tests/test_db.py`: the storage reader.
- `tests/test_web_notes.py`: consensus skip, refusal text, form model and labels.
- `tests/test_web_research.py`: several replacements and an event with no page.
- `tests/test_web_ontology.py`: schema tab.
- `tests/test_i18n.py`: six languages.
- Each already owns that behavior.

Full gates: PASS
- `.venv/bin/python -m pytest -q -p no:cacheprovider`: 1716 passed in 92 s (`work/replaced-events/audit/full.log`).
- `.venv/bin/ruff check .`: all checks passed.
- `PYTHONPATH=src .venv/bin/python docs/prototypes/validate_claim_connections.py`: 0 failed.
- `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_replaced_events.py`: 4 passed.
- Limit: offline fakes and no real, `.demo` or server database.

Residual risks:
- Marks are refused on every existing database until a person publishes and applies the registry. The registry version stays 2.
- A mark shows the other event's name only. Two events with the same name read alike, and the link tells them apart.
- `resolve_result_href` takes the newest linked entity first. A link can open the author's page instead of the company's. The row is there.
- A mark on a changed or missing note can't be added or removed. Frame accepts this.
- If the model already held the same event pair for that note, adding or removing the mark leaves the held row as it was. Deleting a held event pair also skips the consensus refresh. Pending edges never reach consensus.
- The form offers any event as the newer one. Another note's event is refused on save, with a plain reason.
- The relation's description still says only "newer consensus view", and it shows on the schema tab. Frame didn't ask to change it.
- Chat tools can return the mark and follow it. Frame leaves that as is.
- No native reader checked the five translations.

Recommendation: ACCEPT
Packet: Record this Audit and set `state: ACCEPTED`. A human then decides on commit, merge, push, deploy, `registry-publish` and `registry-apply`. If any source or test changes first, re-run the four witness tests, the full suite and ruff on the new tree.

## Revisions

None.
