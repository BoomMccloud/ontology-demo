---
proposal_id: "publish-date"
state: FRAMED
witness: independent
candidate: "cf5a6ec @ .claude/worktrees/publish-date"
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

Not started.

## Build

Not started.

## Audit

Not started.

## Revisions

None.
