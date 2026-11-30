---
proposal_id: "publish-date"
state: ACCEPTED
witness: independent
candidate: "e288db4 @ .claude/worktrees/publish-date"
---

# Proposal: Store Each Note's Publish Date

## Proposal

Status: approved by the requester on 2026-11-30, as drafted, with the recommended choice for each of the eight open choices and the contract amendment. This is change 5 of [Numbers, Dates and Memory for the Ontology and Claim Graph](ontology-and-claim-changes.md), which gives the terms, today's behavior and an example.

The plan's sequence put change 6, claim history, first. On 2026-11-30 the requester chose to do the ontology first, so this is now the first step and change 6 is on hold. Change 6's approved ledger and contract amendment are unmerged on the branch `proposal/claim-history`. The plan still shows the old order, and this ledger records the new one.

### Intent

Store one publish date for each note, so "What was public then?" and "What did we know then?" can be answered separately. Publish date answers the first. Ingestion time answers the second.

### Tentative primary claim

When a note gives the exact day it was published, we can tell when it became public separately from when our database had it.

### Why now

The requester chose on 2026-11-30 to do the ontology changes first. No deadline stated.

### Known constraints

- One publish date for each note.
- If the note doesn't give an exact day, it's empty. Don't guess.
- It doesn't fill in `event_date` or `as_of`. An undated record still can't resolve a catalyst or be evidence.
- Notes stay append-only.
- It says nothing about a source's reliability.
- The contract is updated before this is built. The amendment is below.

### Non-goals

None stated.

### Open choices

None open. The requester settled each on 2026-11-30 by taking its recommendation: 1A, 2A, 3A, 4A, 5A, 6A, 7A, 8A.

1. **Which stated dates count?** A note can state several.
   - A. Only a date given as the note's own: "Published", "Released" or "Dated", or a dateline or date under its title. "As of", the date of a source it quotes, and a date only in its file name don't count.
   - B. The same, and "As of" counts when there's nothing else.
   - C. The latest date in the note.

   Recommended: A. "As of" says when the contents held, which can be before the note was public. C is a guess. The cost is that a note headed only "As of 21 November 2026" has no publish date.
2. **A note that gives both an original and an updated date.**
   - A. The updated date.
   - B. The original date.

   Recommended: A. The text we hold wasn't public before the update. If two dates both claim to be the publish date and the note doesn't say why, it's empty.
3. **A dated note that was never public,** such as our PM's own note, an internal call write-up or a forwarded message.
   - A. Empty when the note says it's internal or private. Otherwise choice 1 applies.
   - B. The day it was written.

   Recommended: A. B would answer "What was public then?" with something that wasn't.
4. **Notes ingested earlier.**
   - A. They stay empty. Only notes ingested after this is built get a date.
   - B. A one-time job reads the date from each earlier note's text. It changes nothing else the note gave us.

   Recommended: A. All data is fake today, and B can be added later.
5. **Can a person set or correct it?**
   - A. No.
   - B. Yes. A person can set, change or clear it.

   Recommended: A for now. No rule or button uses the date yet, so a wrong one misleads only someone reading it. The cost is that it stays wrong, because the note is final. Add B before anything is decided by this date.
6. **Where is it shown?**
   - A. On the note's own page, as "Published", beside when it was ingested.
   - B. A, and in the list of notes.
   - C. B, and wherever a record shows its source.

   Recommended: A. It's the fewest places that let someone check it. Lists keep their own dates as they are. Empty shows nothing.
7. **A date later than the day we ingested the note.**
   - A. Keep what the note states.
   - B. Leave it empty.

   Recommended: A. The note states it, and showing both dates makes the mismatch visible. The demo's notes are dated in 2027 and ingested before that, so B would empty all of theirs.
8. **The free-form source date** that extraction sometimes puts on an event or view. It can differ from the publish date.
   - A. Leave it as it is.
   - B. Stop collecting it for new notes.
   - C. Stop using it anywhere.

   Recommended: A. Publish date doesn't depend on it, and B and C change something this request didn't ask to change. Decide it separately.

### Contract amendment

Wording for `demo-data-model.md`, approved with this proposal. Line numbers are from before the amendment, where `proposal/claim-history` isn't merged.

Lines that would contradict the change:

- **Process note (O1), line 87.** After "Notes are append-only: an append is a new note." add: "Ingestion stores the note's publish date when the note states the exact day it was published, and leaves it empty otherwise. It's set once, at ingestion."
- **Part 5, line 366.** "No other field or table is added, and nothing is added to the ontology." becomes: "No other field or table is added except a note's publish date, which belongs to the note and not to a node or edge. Nothing is added to the ontology." The plan's table lists this line for other changes and not for this one, but "No other field" contradicts it.
- **Decision 7, line 376.** "**No other new fields.** No suggestions table, processed date or history table." becomes: "**No other new fields in this version, except a note's publish date.** No suggestions table, processed date or history table." The publish date is when the source became public, not when we processed it.

Lines to add, because a screen can show only what the contract lists:

- **Field-to-record map,** new row after "Evidence item & summary", line 240: "| Published, on a note | The note's publish date, stored once for the note | Ingestion |"
- **Field-to-record map,** next row: "| Ingested, on a note | `ingestion_log.ingested_at` | Ingestion |"
- **Screen-to-query table,** new row after "Thesis", line 259: "| **Note page** | One note's title and text, its publish date and when it was ingested | No reliability score. Empty publish date shows nothing |"
- **Part 5 table,** new first row: "| Publish date of a note | Not built | One date for each note, never on a node. Earlier notes stay empty |"

Lines to make clear, because they could be read to contradict it:

- **Which records can be chosen, line 196.** After 'is listed as "Needs a date".' add: "A note's publish date doesn't date its records."
- **Part 4, line 301.** "Source note (date)" stays. After the paragraph above it, line 299, add: "The date beside a source note is its record's date, not a stored publish date."

If choice 5 is B, add an action O5, change the O1 to O4 heading to include it, and drop "It's set once, at ingestion." If choice 4 is B, drop "Earlier notes stay empty".

Merging with `proposal/claim-history`, which edits O1, Part 5's line and decision 7 too. Whichever merges second uses this combined wording:

- **O1:** claim-history's wording for suggestions, with the sentences above at its end.
- **Part 5:** "No other field or table is added except the claim history and a note's publish date, which belongs to the note and not to a node or edge. Nothing is added to the ontology."
- **Decision 7:** "**No other new fields in this version, except a claim history and a note's publish date.** No suggestions table or processed date."

Claim-history changes none of the other lines above. Decision 6 is left alone because it sits next to decision 7, and line 196 makes the same point.

## Frame

Candidate: `cf5a6ec @ .claude/worktrees/publish-date (branch proposal/publish-date)`. Contract: `docs/prototypes/demo-data-model.md` blob `1b757118b906a7d505646aa4dc9aa59e68c8d857`.

### Verified reality
- Baseline, run by the orchestrator on the content committed as cf5a6ec: `uv run pytest -q` 919 passed, `uv run ruff check` clean, `uv run python docs/prototypes/validate_claim_connections.py` 0 failed. Proves the judging suites were green before the change; limit: offline, and not rerun in Frame.
- `src/stock_ontology/db/schema.py:67-72, 278-294`: `ingestion_log` has one row per note and no publish date, and `_ADDED_COLUMNS` adds columns by additive ALTER on a writable open. Proves one nullable column carries the date and earlier rows read NULL; limit: read.
- `src/stock_ontology/db/storage.py:127-138, 676-686`: a read-only open runs no schema step, and `get_note_state` substitutes columns an older database lacks. Proves the new column needs the same guard; limit: read. Its callers are `pipeline.py:865, 873, 905`, `services/corrections.py:116` and `web/notes/views.py:440, 956`, and all but the note page ignore extra keys.
- `src/stock_ontology/db/storage.py:732-764, 784-800`: `upsert_ingestion_log` overwrites an existing row by path, and `relink_document` changes only the path and stat. Proves a moved note keeps its row; limit: the overwrite must not become a way to change a logged date.
- `src/stock_ontology/pipeline.py:404-414, 416-465, 870-901, 1068-1161`: `process`, worker scan and `ingest` all reach `_process_document`, which logs through `_log_note` in the note's own transaction. A blank note is logged without a model call. A logged note is never passed to it, under `force` too, and `_check_note_state(rel_path, None)` refuses a concurrent one. Proves one write point covers every path; limit: read.
- `src/stock_ontology/pipeline.py:489-514, 516-545, 1201-1209`, `llm/base.py:256-298`, `models.py:353-382`: both the staged and the single-call path return `ExtractionResult`, which has no note-level field. `_namespace_temp_ids` and `_merge_stages` rebuild it from five named lists. Proves a new field is lost on the staged path unless both carry it.
- `src/stock_ontology/pipeline.py:393-399`, `llm/prompts.py:167-173`: the model is sent the note's path and `ingested_at`. Proves it can echo a day the text doesn't give, so code must check the text.
- `src/stock_ontology/dates.py:25-46`: `states_day` tests one given day. Over a whole note it accepts a day with a year from elsewhere, and either reading of `11/12/2026`. Ran `python3 -I` over `dates.py`, trying every day of each year named in a short string: "Published: 30 January 2027", "updated February 2, 2027", "发布日期：2026年11月20日", "le 1er novembre 2026" and "2027년 1월 30일" give one day each; "Dated 11/12/2026", "November 11–12, 2026" and "Published January 30, 2027, updated February 2, 2027" give two; "Published November 20" and "January 2027" give none. Proves `states_day` can read one exact day out of a quoted passage. Limit: it doesn't know "30-Jan-2027", and "Released Nov. 2, 2026 (FY2027)" gives two, so both would store nothing.
- `src/stock_ontology/web/notes/views.py:61-124` (`_extract_note_authors`): parses note headers by label, in English, in the web layer. Proves a header parse has a precedent; limit: it finds names, and the pipeline can't import it.
- `src/stock_ontology/pipeline.py:1286-1366`, `db/claims.py:21-26`, `search.py:66-71`: nodes take `facets.source` from `source_meta` and their own facets, claim eligibility reads `event_date` and `as_of`, and search falls back to the free-form `source.date`. Proves a date kept off `source_meta` and nodes reaches none of them; limit: choice 8A leaves the `source.date` fallback as it is.
- `src/stock_ontology/repair.py:114-121`, `db/storage.py:497-518, 564`, `services/corrections.py:108-225`, `pipeline.py:903-931`: orphan repair, `delete_document_artifacts`, merge and corrections never write or delete a log row, and no `DELETE FROM ingestion_log` exists in `src`. Proves a date lives as long as its note's log row; limit: read and grep.
- `src/stock_ontology/db/storage.py:242-248`, `worker.py:215, 226, 874, 886`: rollout digests include every `ingestion_log` column. Proves a `registry.apply` preview made before the upgrade is refused and must be previewed again; it's refused safely.
- `src/stock_ontology/web/notes/views.py:417-489, 501-607`, `templates/partials/note_reader.html:40-52`: the reader shows no date today. `NoteExtraction` is built from `get_note_state` for current, changed and missing notes, and a note with no log entry gets none. `tests/test_i18n.py:47` requires every key in all six locales.

### Final primary claim
- A note ingested after this, on any path, whose text gives in one passage exactly one day that the model names as the note's own publish date, stores that day once for the note. Its page shows it as Published beside when it was ingested. Every other note has no publish date and shows none.

### Routing
- Witness: `independent`
- Why: it adds a stored field to the ingestion record, written once and not correctable, and changes the extraction schema and prompts of the core lifecycle.
- Human-owned irreversible action: merging into or pushing `main`, deploying, and opening the real or server database writable or ingesting into it.

### Decisive witness
- Layer: worker-backed integration with a fake LLM, staged and single-call, read back through `get_note_state`, a raw read of the row, and `GET /catalog?file=`.
- Permanent owner: `tests/test_publish_date.py`, authored by Proof.
- Witness: the fake names a passage and the note page shows that day, for `process`, worker scan and `ingest`, staged and single-call, including a retried run. Empty when the passage isn't in the text (a day only in the path, or the ingestion day), has no year, a month only, two days, an ambiguous `11/12/2026`, or is or directly follows "as of", and when the model names none or the note is blank. A day after ingestion is kept. An updated-date passage stores that day. A moved, changed, missing, reprocessed, force-ingested or corrected note keeps its date, as does one with a merged entity, after repair, or after its artifacts are removed. All of it holds through a second open.
- Limit: a fake LLM can't prove that a live model picks the right passage, prefers the updated date (2A), or names none for an internal or private note (3A) or for a quoted source's date (1A). Those rules live in the prompt, and tests can check only that each is stated. Code enforces that the passage is verbatim, that it gives one exact day, the "as of" refusal, and empty otherwise. A live check needs the human's word.

### Guardrail claims
- The publish date exists only on the note. No node, edge, facet or `facets.source` carries it, and with or without it a note's records get the same `event_date`, `as_of`, match and evidence eligibility, suggestions, consensus input and search results. The free-form `source_date` behaves as before.
- A logged note's publish date never changes, whatever happens to its file, entities or extraction, and no route, job or command can set it. Notes logged before this stay empty.
- An older database opened writable gains the column with every earlier row unchanged and empty, and opening again changes nothing. Opened read-only, it still serves the note page and everything else without the column.

### Supporting obligations
- `models.py`: one `published_text: str | None` on `EventStageResult` and `ExtractionResult`, sent as required with null allowed through `_sent_as_required(nullable=...)`, defaulting to None so an answer without it still validates. The event run owns it because that run already asks for dates. Unit test beside `tests/test_llm_router.py:382`.
- `llm/prompts.py`: the single-call and event prompts ask for the shortest verbatim passage, with its label, giving the note's own publish date, and state 1A, 2A and 3A, with null when none or unsure. The `source_date` lines (39, 112) stay. Unit test that both prompts state each rule.
- `dates.py`: one function taking the note's text and the passage and returning the single day or None. The passage must occur in the text after collapsing whitespace, must not contain or directly follow "as of", and must state exactly one day by `states_day` over the years it names. Unit tests beside `tests/test_dates.py`.
- `pipeline.py`: `_namespace_temp_ids` and `_merge_stages` carry the field. `_process_document` reads the day from the text and passes it to `_log_note`, in the note's transaction. `source_meta` is unchanged. A named passage that yields no day is counted in `invalid_facets_dropped` as `publish_date` and doesn't regenerate the extraction. Unit test for a retried later run and a repeated event run.
- `db/schema.py`, `db/storage.py`: `("ingestion_log", "publish_date", "TEXT")` in `_ADDED_COLUMNS`, a keyword on `upsert_ingestion_log` written only on insert so its conflict update never touches it, and a guarded read in `get_note_state`. `get_ingestion_log`, note lists and `note list --json` don't gain it (6A). Unit tests beside `tests/test_db.py:889`.
- `web/notes/views.py`, `note_reader.html`: `NoteExtraction` carries the publish date and the ingestion time, shown in the extraction section below its changed or missing notice, so a changed file's text isn't presented as published then. Ingested shows for every logged note in the app's existing UTC format, and Published only when stored. Two new `note_reader` keys in six locales, checked in every language beside `tests/test_i18n.py:414`.

### Allowed scope
- Reuse: `_ADDED_COLUMNS`, `_log_note`, `get_note_state`, `dates.states_day`, `_sent_as_required`, the event extraction run, `NoteExtraction` and the `note_reader` locale group. No new table, job, model call or route.
- Cheaper alternative: a labeled-header parse with no model, which is fully provable offline. Rejected because 1A, 2A and 3A are about meaning. It can't tell the note's own date from a pasted source's, why two dates are given, or whether the note says it's internal, outside a fixed word list in each language, so it would store dates 3A forbids and miss stated ones. Also rejected, and smaller still: a model-supplied ISO date checked by `states_day` over the whole note, because that accepts a borrowed year and guesses `11/12/2026`.
- Include: the obligations above, their tests, the README and architecture lines under Invariants changed, and the contract's Part 5 row moved from "Not built" to built, in the same commit as Build.
- Exclude/protect: backfill, correction, lists and other screens, the free-form source date and its search fallback, `event_date`/`as_of` checks, claim tables and jobs, the registry file, existing retry rules, the plan and accepted ledgers, `proposal/claim-history`, live LLM calls, and the real and `.demo` databases.

### Invariants changed
- `README.md:188`: today: an event's or view's date is stored only when the note states that day, and both fields are required with null allowed; after: the same, plus a note's publish date is stored only from a passage of its text giving exactly one day, once, on its log row and never on a node or edge, with `published_text` required and nullable and a refused passage counted.
- `tests/test_staged_extraction.py:132`: today: `EventStageResult` has exactly `events` and `edges`; after: also `published_text`. Entity and view runs stay exact.
- `docs/prototypes/demo-data-model.md:364`: today: "Not built"; after: built in `ingestion_log`.
- `docs/architecture/pipeline.md:20-22, 57, 60-61`: today: the log entry is written with the note's rows, the event run returns events and their edges, and each run's schema allows only its own node types; after: the entry also holds the publish date, set once, and the event run also names its passage.
- `docs/architecture/storage.md:21`: today: names `ingestion_log` with no publish date; after: says it holds the date, empty for earlier notes.
- `docs/architecture/ontology.md:33-40`: today: describes the extraction shapes by node, edge and facet; after: names the one note-level field. `docs/architecture/README.md:8` lists `dates.py` and needs no change.
- `docs/architecture/llm.md:23-26`: today: a run returns an `ExtractionResult` for `entities`, `events` or `views`; after: the event run and the single call also name the passage.
- `docs/architecture/web.md:58-62`: today: the reader shows the extraction above the source and marks changed and missing notes; after: also Published and Ingested for a logged note.
- Searched and unchanged: `README.md:155, 158, 182, 185, 245, 248` (one transaction, final notes, kept `doc_id`, sent schema, presentation models, one extraction) are kept as guardrails. The rest of the README's Ingestion, Query Agent and Web UI constraints, the other `docs/architecture` files and `docs/proposals/README.md` hold no rule this overrides. `find` and grep found no other directory README and no cassette, snapshot or prompt golden. `tests/test_agent.py:595-615` and `tests/test_relation_facets.py:261-262` pin prompt phrases that stay.

### Decisions required
- None.

## Proof

Candidate: `cf5a6ec @ .claude/worktrees/publish-date` (HEAD `2aaa239`, which adds only the ledger's Frame), plus the uncommitted `tests/test_publish_date.py`. No product code, ledger or existing test was changed.

**Protected witness**

The fake model answers through the real prompts, stage schemas and `BaseLLMProvider` calls, and each note is ingested by the worker into a temporary database. Unless noted, "stored and shown" means the raw `ingestion_log.publish_date`, `get_note_state` and the extraction section of `GET /catalog?file=` agree. The page must say `Published` with the ISO day, or not say it, and `Ingested` with `YYYY-MM-DD HH:MM UTC`. All of it is checked again after a second writable open, except where a limit says otherwise.

- Primary claim, stored and shown — `tests/test_publish_date.py` / `test_the_day_a_passage_gives_is_stored_and_shown` (6 cases), `test_each_kind_of_stated_day_is_read_from_its_passage` (10 cases)
  - Defect and boundary: the day the model names is lost between the model's answer, the staged merge, the note's transaction and the reader; crosses LLM schema, pipeline, database and web.
  - Assertion: the named day is stored and shown for `process`, scan and `ingest`, staged and single-call, two dated notes and one the model names none for, in rendered and raw view. Labelled, dateline, header, reflowed, Chinese, French and Korean passages, an updated date, a day after ingestion, and an own date beside an "as of" date each give their day; proves the path and the reading of one exact day. Limit: a fake model picks the passage.
- Primary claim, retried runs — `test_a_retried_run_stores_the_day_of_the_extraction_that_was_kept` (6 cases)
  - Defect and boundary: a repeated run or job drops the day, or keeps a refused answer's day; crosses the retry loop and the job queue.
  - Assertion: a later run refused, the naming run refused after it named another passage, and a job retried after a provider failure each store the kept extraction's day; proves the date belongs to the extraction that committed. Limit: in single-call the later run and the naming run are the same call.
- Primary claim, every other note has none — `test_no_day_is_stored_without_one_exact_stated_day` (36 cases), `test_a_blank_note_has_no_publish_date` (3), `test_a_note_that_is_not_ingested_shows_neither_date` (1)
  - Defect and boundary: an echoed, guessed or borrowed day is stored as a stated one; crosses model output into stored data.
  - Assertion: empty for a day only in the path, the ingestion day, a passage not in the text, no year, a month, a quarter, no such day, two days, a day range, `11/12/2026`, "as of" in the passage or directly before it, none named, the field left out, a blank passage, a blank note and a note not ingested. A refused passage costs no extra extraction. Each test also ingests a note that must have a date, so storing nothing can't pass; proves empty otherwise. Limit: "directly before" includes "As of:" and "as of" split over a line, but not markdown around it. 3A and a quoted source's date (1A) are the model's choice and aren't tested here.
- Guardrail, a logged date never changes — `test_a_logged_publish_date_outlives_what_happens_to_its_note` (12 cases)
  - Defect and boundary: a write to the log row or the graph clears or replaces the date; crosses ingestion, corrections, repair and the log.
  - Assertion: the day is unchanged after a rescan, move, changed file, missing file, restored file, Process again, forced ingest, person correction and entity removal, entity merge, `repair` job, removed artifacts and a second `upsert_ingestion_log`, while the model would now answer differently. An undated note beside it keeps an empty row, and nothing is extracted again; proves set once. Limit: the undated note's page isn't re-read here. It can't prove no route, job or command sets the date; Audit reads the diff for that.
- Guardrail, older databases — `test_an_older_database_gains_the_column_once_and_its_notes_stay_empty`, `test_an_older_database_opened_read_only_still_serves_the_note_page`
  - Defect and boundary: the upgrade rewrites or backfills earlier rows, or a read-only open needs the column; crosses schema version and reads.
  - Assertion: a writable open adds the column, leaves every earlier value unchanged and the date NULL, and a second open changes nothing. Process, forced ingest and a move leave earlier notes empty while a new note gets its day. Read-only, the page of a present and a missing note says only when it was ingested, `/`, `/catalog` and `/search` answer 200, and the rows don't change. Limit: the older database is a current one with the column dropped. The read-only page check is followed by no writable read-only comparison beyond the rows.
- Guardrail, the date is only on the note — `test_the_date_reaches_nothing_but_its_note`, `test_lists_do_not_gain_the_date`
  - Defect and boundary: the date leaks to a node, a search, a claim rule, model input or a list; crosses the note into the ontology and claim graph.
  - Assertion: two workspaces that differ only in whether the model names the passage have the same nodes, edges, facets, `source.date`, match, thesis and outcome eligibility, evidence links, all model input and search results. Undated records stay ineligible, and the free-form `source_date` still reaches `source.date`. The ISO day is in no ordinary table but `ingestion_log`, in no prompt, and on none of `/`, `/catalog`, the author view, the company and theme pages, or search. `get_ingestion_log` and `note list --json` don't carry it. Limit: generated IDs and timestamps are normalized, search uses no embeddings, and virtual tables aren't read.
- Protected paths: `tests/test_publish_date.py`.
- Protected revision: git blob `e5ef0de08d89c282012acf876d07b188e39992bf`, written to the object store (`git cat-file -p e5ef0de0`). Uncommitted.

**Red evidence**
- `uv run pytest tests/test_publish_date.py -q -rA --tb=short` → 78 failed, 0 passed, no collection, import or fixture error; log: `work/publish-date/proof/red.log` (gitignored, in the worktree).
  - 75 fail because the row and the note state have no date where the day is expected (`(None, None) == ('2027-01-30', '2027-01-30')` or that case's day).
  - 1, the older database opened writable, fails because no `publish_date` column is added.
  - 1, the older database opened read-only, fails because the page shows no `Ingested`.
  - 1, the date reaching nothing else, fails because no table holds the day. Its equality and eligibility checks pass before that point.
- No witness passes today, so there is no passing guardrail to justify. In the empty-date and unchanged-date cases, RED is seen at the dated note each requires. Their negative halves are true today because nothing is stored, and the single-line defects below show they bite.
- Witness check, not proof and not product code: a throwaway implementation in a scratch copy passes 78 of 78; log: `work/publish-date/proof/reference-green.log`. Before that run, it exposed a setup error in the correction case, now fixed.
  - 33 defects injected into that copy, against the version of the test before its last edit: 30 killed, 3 survived; log: `work/publish-date/proof/mutants.log`.
  - Two survivors, a borrowed year, change nothing when applied alone. A working form fails both `no-year` cases; log: `work/publish-date/proof/mutant-borrowed-year.log`.
  - The third, backfill on Process, was a weak defect, and it also exposed a test gap: Process of an unchanged note returned the earlier job and never reached the note. Those notes are now ingested by scan first. A working form fails the older-database test, and a Process that overwrites the date fails `reprocessed`; log: `work/publish-date/proof/mutant-backfill.log`. The other mutants weren't rerun after that edit.
- `uv run pytest -q --ignore=tests/test_publish_date.py` → 919 passed, log: `work/publish-date/proof/existing-suite.log`. `uv run ruff check .` → clean.
- Each claim above has proof only through the RED recorded here.

**Supporting test plan**
- `published_text` is sent as required with null allowed on the event run and the single call, and an answer without it validates → Build: `tests/test_llm_router.py`, beside line 382; catches a provider schema that lets a model skip it. Amend `tests/test_staged_extraction.py:132` as Frame's `Invariants changed` lists.
- Both the single-call and event prompts ask for the shortest verbatim passage and state 1A, 2A and 3A, with null when none or unsure → Build: `tests/test_staged_extraction.py`; catches a rule missing from one prompt.
- The `dates.py` function's cases: whitespace, "as of" in and before the passage, no day, one, two, ambiguous → Build: `tests/test_dates.py`; catches a misread passage without a worker.
- `_namespace_temp_ids` and `_merge_stages` carry the field, and a refused passage is counted as `publish_date` in `invalid_facets_dropped` → Build: `tests/test_staged_extraction.py`; catches a lost field or an uncounted refusal.
- The `upsert_ingestion_log` keyword is written only on insert, even when a second call passes another day, and `get_note_state` reads NULL without the column → Build: `tests/test_db.py`, beside line 889; catches an overwrite by the keyword, which the witness can't call before it exists.
- The two new `note_reader` keys exist in six locales and show in every language → Build: `tests/test_i18n.py`, beside line 414; catches an untranslated label.

## Build

Candidate: `e288db4 @ .claude/worktrees/publish-date` (branch `proposal/publish-date`, parent `e992de0`)

### Files changed

- `src/stock_ontology/models.py`: `published_text: str | None` on `EventStageResult` and `ExtractionResult`, sent as required with null allowed. An answer without it still validates.
- `src/stock_ontology/llm/prompts.py`: one shared block in the single-call and event prompts asks for the shortest verbatim passage with its label and states 1A, 2A, 3A and null when none or unsure. The event prompt's "Extract ONLY" line also names the passage. The `source_date` lines are unchanged.
- `src/stock_ontology/dates.py`: `published_day(text, passage)` returns the one exact day or None.
  - Passage and "as of": a passage that starts or ends inside a number, or starts inside a hyphenated range ("21 January" read as "1 January"), doesn't count as occurring in the text. If the passage occurs more than once, one occurrence not directly after "as of" is enough. Markdown or punctuation between "as of" and the passage still counts as directly after.
  - Two-digit years: a year in a form like `20/11/26` is read as 20yy, because `states_day` accepts that form.
- `src/stock_ontology/pipeline.py`: `_namespace_temp_ids` and `_merge_stages` carry the field. `_process_document` reads the day for each attempt and passes it to `_log_note` in the note's transaction. A refused passage is counted as `publish_date` and repeats nothing.
- `src/stock_ontology/db/schema.py`, `src/stock_ontology/db/storage.py`: one nullable `ingestion_log.publish_date` column. The `upsert_ingestion_log` keyword is written on insert only, and `get_note_state` reads it behind a guard. `get_ingestion_log` doesn't gain it.
- `src/stock_ontology/web/notes/views.py`, `src/stock_ontology/web/templates/partials/note_reader.html`: Ingested (UTC) for every logged note and Published only when stored, below the changed or missing notice. An `ingested_at` with no timezone is read as UTC.
- `src/stock_ontology/locales/{en,zh,ko,ja,es,fr}.json`: `note_reader.published` and `note_reader.ingested`.
- `README.md`: the date constraint at line 188, its Why and its Guarded by, amended as `Invariants changed` states. This is the durable constraint; no separate entry was added.
- `docs/architecture/pipeline.md`, `storage.md`, `ontology.md`, `llm.md`, `web.md`: the lines `Invariants changed` lists.
- `docs/prototypes/demo-data-model.md`: Part 5 row moved from "Not built" to "Built in `ingestion_log`".
- `tests/test_staged_extraction.py`: the amended `EventStageResult` field set at line 132, plus new tests for prompt rules, carrying the field, counting a refused passage, and retries.
- `tests/test_dates.py`, `tests/test_llm_router.py`, `tests/test_db.py`, `tests/test_i18n.py`: the rest of Proof's supporting test plan.

### Unit evidence

- `uv run pytest -q tests/test_publish_date.py tests/test_dates.py tests/test_llm_router.py tests/test_staged_extraction.py tests/test_db.py tests/test_i18n.py --tb=line -rf`: RED, 103 failed (78 witness, 25 unit) and 193 passed. The only product code was a `published_day` stub returning None, so the new date tests could be collected. Missing behavior was the column, schema field, prompt rules, carried passage, count, labels and the day itself; log: `work/publish-date/build/red.log`.
- The refusal cases of `published_day` had no RED of their own, because the stub returns None for all of them. The accepting cases beside them failed.
- Same files, `-q`: GREEN, 295 passed; log: `work/publish-date/build/green.log`. One timing test for a long passage was in the RED run and removed. It failed at 85 s against the first version, so `published_day` now tries only days whose month is named or is the number beside the day's. A one-off run on a passage with 200 four-digit numbers then took 0.2 s, and the filter agreed with trying every day on 15 date forms (no log). After that run only `\d+` became one or two digits, and the unit tests and witness passed again.

### Green evidence

- Decisive witness: `uv run pytest -q tests/test_publish_date.py`: pass, 78 passed, on the tree before the last documentation-only edit (`README.md`, `docs/architecture/pipeline.md`); log: `work/publish-date/build/witness.log`. It passes again inside the full suite at e288db4.
- Protected revision: `git hash-object tests/test_publish_date.py`: `e5ef0de08d89c282012acf876d07b188e39992bf`, unchanged. The ledger is unchanged.
- Gate at e288db4: `uv run pytest -q`: pass, 1050 passed; log: `work/publish-date/build/suite.log`.
- Gate at e288db4: `uv run ruff check`: pass; log: `work/publish-date/build/ruff.log`.
- Gate at e288db4: `uv run python docs/prototypes/validate_claim_connections.py`: pass, 0 failed; log: `work/publish-date/build/contract.log`.
- The logs are gitignored, in the worktree. Not run: a live model, so 1A, 2A and 3A are checked only as stated in both prompts. `ontology.db`, `.demo` and server databases weren't opened. The note page was checked by tests, not in a browser.

### Intervention record

- `None`. The repository has no intervention ledger, and this local candidate has no live user outcome to measure.

### Deviations

- None.

## Audit

Candidate: `e288db4 @ .claude/worktrees/publish-date` (HEAD `4793c15` adds only the ledger's Build; working tree clean before and after)

Independence: fresh-context — `this context authored none of the proposal, proof or code. It saw the whole ledger, including Build's claims, then the diff, the witness and the proof logs, and ran its own checks. Throwaway copies and experiments stayed in its scratchpad.`

Primary-claim verdict: PROVED — evidence: `tests/test_publish_date.py` is git blob `e5ef0de08d89c282012acf876d07b188e39992bf` at `e992de0` and HEAD, the protected revision. I reran it RED against a copy of `e992de0` (78 failed). `work/publish-date/proof/red.log` shows each failure is a missing date, column or label, with no collection, import or fixture error. At the candidate, `uv run pytest -q tests/test_publish_date.py`: 78 passed. I put 15 single-point defects into a copy of `e288db4`. The witness killed 12, and the unit tests killed 2 more (the uncounted refusal and the passage cut inside a number). The last, taking years from the whole note, can't change a result, because `states_day` still requires the year in the passage. By reading, `pipeline._process_document` is the one caller that passes a date to `_log_note`, inside the note's transaction, for `process`, scan and `ingest`. A blank note passes none. Limit: a fake model picks the passage. 1A, 2A and 3A are checked only as stated in both prompts, so whether a live model follows them is unproved, as Frame says.

Guardrail verdicts:
- The publish date exists only on the note: PROVED — evidence: `test_the_date_reaches_nothing_but_its_note` and `test_lists_do_not_gain_the_date` pass, and both were RED. In `src`, `publish_date` is read only by `get_note_state` and the note page, `source_meta` is unchanged, and the `source_date` prompt lines are unchanged. Limit: search uses no embeddings and virtual tables aren't read. The diff adds no write to either.
- A logged note's date never changes, nothing can set it, and earlier notes stay empty: PROVED — evidence: the 12 `test_a_logged_publish_date_outlives_what_happens_to_its_note` cases and the older-database test pass, and all were RED. `upsert_ingestion_log` writes the column only in its INSERT, and adding it to the conflict update fails one witness case and one unit test. No `DELETE FROM ingestion_log` and no UPDATE of the column exists in `src`, and no route, job or command was added. Limit: "no route, job or command" rests on reading the diff and grep.
- An older database gains the column once, and serves read-only without it: PROVED — evidence: both older-database witness tests and `tests/test_db.py::test_a_log_from_before_publish_dates_reads_empty_and_gains_the_column_once` pass. Removing the read guard or the `_ADDED_COLUMNS` entry fails the witness. Limit: the older database is a current one with the column dropped, and no real, demo or server database was opened.

Scope and duty verdict: scope HELD; duties HELD — evidence: `git show --stat e288db4` touches 26 files, each under Frame's obligations, tests or `Invariants changed`. The build reuses `_ADDED_COLUMNS`, `_log_note`, `get_note_state`, `states_day`, `_sent_as_required` and `NoteExtraction`, and adds no table, job, model call or route. Every `Invariants changed` entry was made. The only existing assertion changed is the listed `EventStageResult` field set in `tests/test_staged_extraction.py`. The README date constraint carries its Why and Guarded by, and every test it names exists. The Part 5 row moved in the same commit. The day-matching filter and cut-number guard serve the framed `dates.py` function. Limit: judged by reading the diff. Counting one occurrence not after "as of" as enough is Build's reading of Frame's "directly follow", and a unit test pins it.

Test homes: `tests/test_publish_date.py` — worker-to-page witness, the owner Frame named; `tests/test_dates.py` — `published_day` cases beside `states_day`; `tests/test_db.py` — write once and the column upgrade, beside the ingestion-log migration test; `tests/test_llm_router.py` — sent schema, beside the event-date schema test; `tests/test_staged_extraction.py` — prompt rules, carrying, counting and retries; `tests/test_i18n.py` — labels in six languages, beside the changed and missing states. All match Frame and Proof's supporting test plan.

Full gates: PASS — `uv run pytest -q`: 1050 passed; `uv run ruff check`: all checks passed; `uv run python docs/prototypes/validate_claim_connections.py`: 0 failed; limit: offline, at HEAD `4793c15`, whose code and tests equal `e288db4`. No browser and no live model.

Residual risks:
- A live model may name the wrong passage, or name one for an internal note or a quoted source. The stored date can't be corrected (5A).
- The "as of" check covers only the English words directly before or inside the passage. Run on `published_day`, these still store the day: the passage `January 30, 2027` in "As of Friday, January 30, 2027", "As of the close on January 30, 2027", "Data as at January 30, 2027", or "as‑of" with a non-breaking hyphen; and `of January 30, 2027`, which starts inside "As of January 30, 2027". Frame's obligation names only "as of" in or directly before the passage, so none breaks it. Only the prompt covers these.
- A passage the model cuts from a longer date stores the part: `12 November 2026` from "11 and 12 November 2026" or "11 – 12 November 2026" with spaces. The unspaced range is refused.
- Within one passage, a second date with no month name or year isn't seen, so "2027-01-30, updated 02-02" gives 30 January. A dotted date is read day first, so "12.01.2027" gives 12 January. Both come from `states_day`.
- Some exact days store nothing, such as "30-Jan-2027" and "Nov. 2, 2026 (FY2027)", as Frame stated.
- `proposal/claim-history` edits the same contract lines. Whichever merges second needs the combined wording in Proposal.
- A `registry.apply` preview made before the upgrade is refused and must be made again.

Recommendation: ACCEPT
Packet: No rework. The orchestrator sets `state: ACCEPTED`. Merging, pushing, deploying, opening the real or server database writable, and any live-model check of 1A, 2A and 3A wait on the human. Re-audit only if `src`, `tests` or the README constraint changes, with the witness blob, the three gates and a new candidate identity as evidence.

## Revisions

None.
