---
proposal_id: "catalyst-resolution"
state: REVISING
witness: independent
candidate: "00e955e @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)"
---

# Proposal: Theme Catalysts Phase 2, Resolve Catalysts From News

## Proposal

Status: approved by the requester on 2026-11-28.

### Intent

Make step 5 of the Apple hunch demo real: new data comes in, validating catalysts. As new headlines arrive, each piece of news is mapped directly to the underlying driver it confirms or breaks, gradually tipping the thesis one way or the other.

This is Phase 2 of [Theme Catalysts](epics/theme-catalysts.md), "establish the feedback loop":

- Link ontology events to the catalyst they resolve, and as evidence for its outcome.
- Mark whether the catalyst occurred and, separately, whether its outcome followed. Each can have a different date. Keep an item open when the evidence is insufficient.
- When a catalyst's window passes without the event, record it as did not occur and leave the thesis's status unchanged.
- When a catalyst's outcome follows, move the thesis's status as its polarity sets, and record the reasoning.
- Retain the original expectation and a dated history of evidence, decisions, and status changes.
- When the evidence warrants a new fact, record it as a proposed fact and review it before applying it through the existing write workflow.
- Count repeated coverage of the same underlying event as one piece of evidence, and corroborate material changes prompted by rumors.

For the demo, `.demo/simulate_news.py` feeds headlines through real ingestion today; after this change the same run should show catalysts resolving on Apple's thesis.

### Tentative primary claim

When a news note is ingested, the events it produces can be linked to the catalysts they resolve or bear on, and a teammate can see on the thesis each catalyst's occurred and followed verdicts change, with the linked evidence, the dates, and the thesis's resulting status.

### Why now

The claim graph and its verdict fields are merged on main (2026-11-28), but nothing can set them yet, so the demo's step 5 cannot run on the real app.

### Known constraints

- The claim graph stays separate from the ontology: claims point into it by ID, and the ontology never refers to a claim.
- Occurred and followed are separate verdicts, and followed is graded only after the catalyst occurred.
- A proposed fact is reviewed before it is applied through the existing write workflow.

### Non-goals

- What-if scenarios, probabilities, and calibration.
- Scoring whether the thesis was right against the world (the epic's "Later" phase).
- Updating the prototype.
- Proposed facts: a resolved catalyst proposing an ontology change for review. A later proposal.

### Open choices

None. The requester settled them on 2026-11-28:

1. Mapping: the agent suggests links from ingested events to catalysts, each with a short reason, and the analyst confirms or rejects each one.
2. A catalyst whose outcome is marked followed moves the thesis's status automatically, as its polarity sets, with the reason recorded. The analyst can still edit status directly.
3. A catalyst whose window passes without its event is marked did not occur automatically, and the thesis's status is unchanged.
4. Sequence: this proposal ships linking, the two verdicts, the automatic moves above, the dated history, and counting repeated coverage of one underlying event as one piece of evidence. Proposed facts come later.

## Frame

Candidate: `1b24356 + uncommitted ledger edits @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution); code tree identical to main 8589b10`

### Verified reality
- `uv run pytest -q` at the candidate — proves the suite is green before this change: 665 passed; limit: offline suite only.
- `src/stock_ontology/db/schema.py` `claim_catalysts` — proves `occurred` (`open|occurred|did_not_occur`), `event_id` (FK to `nodes`), `followed` (`open|followed|did_not_follow`) exist with CHECKs that `event_id` is set exactly when occurred and `followed` leaves `open` only after occurred; limit: no table holds suggestions, evidence or history.
- `src/stock_ontology/services/processing.py` `check_claim` and `tests/test_claims.py` refusals — prove no claim job can set a verdict today; `docs/architecture/storage.md:75` says "No write sets a verdict; Phase 2 resolution will."
- `src/stock_ontology/worker.py` `Worker._run_process` → `_finish_consensus`, `run_once`, `_queue_scan` — prove a processed note ends in this executor and that the worker already queues its own jobs (the scan `ingest`) directly into `jobs`; limit: nothing runs after a note's events are written other than consensus.
- `src/stock_ontology/llm/base.py` `LLMClient` (Protocol: `extract_document`, `synthesize_consensus`, `embed_texts`) and each provider's `generate_structured` (`llm/providers/gemini.py`, `anthropic.py`, `openai_compat.py`); `llm/router.py` `LLMRouter.synthesize_consensus` via `_execute` — prove the pattern for adding one structured LLM call with provider fallback; limit: test fakes (`tests/web_support.py::FakeWebLLM` and others) implement only the calls they need.
- `src/stock_ontology/db/claims.py` `ClaimStore.repoint_node` — proves merges already repoint catalyst `event_id`.
- `src/stock_ontology/web/research/views.py` `CatalystRow`, `build_thesis_context`; `templates/thesis.html`; `static/claims.js` — prove the thesis page already lists catalysts with both verdicts and posts claim jobs.
- `.demo/simulate_news.py` run on 2026-11-28 (local, untracked) — proves a news note becomes ontology `news` events `ABOUT` Apple through live extraction; limit: a demo run, not a test.

### Final primary claim
- After a news note is processed, the worker asks the LLM which of the new events resolve or bear on each open catalyst of the companies those events are about, and stores each answer as a pending suggestion with its role (occurred, followed, or did not follow), reason, and any earlier evidence it repeats. An analyst accepting a suggestion on the thesis page sets that catalyst's verdict and linked event; accepting a followed outcome moves the thesis's status as the catalyst's polarity sets; an open catalyst past its by-date becomes did not occur on the worker's next pass. The thesis page shows the pending suggestions, each catalyst's verdicts with dates and evidence counted once per underlying event, and the thesis's dated history of links, verdicts and status changes.

### Routing
- Witness: `independent`
- Why: it writes claim verdicts and thesis status, user data nothing can rebuild, from worker jobs, and adds an LLM call to the note-processing lifecycle.
- Human-owned irreversible action: pushing `main` and deploying.

### Decisive witness
- Layer: worker-backed integration with a fake LLM: a seeded thesis and catalysts, a `process` job for a note whose fake extraction yields events, the worker's suggestion job, claim accept and reject jobs through `ProcessingService.submit_claim`, a worker pass with a clock past a by-date, then read-only contexts and `GET /thesis/{id}`.
- Permanent owner: new `tests/test_catalyst_resolution.py`, with per-kind cases in `tests/test_ontology_mutations.py`.
- Witness: suggestions appear pending with role and reason; accepting an occurred suggestion sets `occurred` and `event_id`; accepting a followed suggestion before occurrence is refused; accepting it after sets `followed` and moves a support catalyst's candidate thesis to `in` (a detract one to `out`); rejecting leaves verdicts unchanged; two accepted links marked as the same underlying event count as one piece of evidence; the window pass marks only overdue open catalysts did not occur and leaves status unchanged; the history lists each change with its date; no `nodes`, `edges` or `pending_edges` row changes from any claim job.

### Guardrail claims
- Ingestion still succeeds and its consensus refresh is unchanged when the suggestion call fails or no open catalyst exists; a failed suggestion job never fails the note's `process` job.
- A suggestion is never applied without an analyst's accept: no verdict, link or status changes until then, except the window rule.
- Merging or deleting an event node keeps claim links consistent: merges repoint them, and a delete of a linked event is refused like other claim-referenced nodes.

### Supporting obligations
- Schema: `claim_links` (catalyst, ontology event FK, role `occurred|followed|did_not_follow`, state `suggested|accepted|rejected`, reason, optional same-as link, timestamps) and `claim_history` (thesis, optional catalyst, timestamp, change, detail). Unit candidates in `tests/test_db.py`.
- LLM: one structured call, `suggest_catalyst_links`, on `LLMClient`, the router (fallback like `synthesize_consensus`), and the providers via `generate_structured`, with a Pydantic result model in `models.py` and a prompt in `llm/prompts.py`. Only fakes in tests.
- Jobs: a suggestion kind the worker queues after a `process` job that wrote events about a company with an open catalyst; `claim.link.accept` and `claim.link.reject` from the thesis page; a window kind the worker queues when an open catalyst is past its by-date. Each in `JOB_KINDS` and `Worker._executors`, with a good and a bad mutation case and `_DECLARED_KINDS` updated.
- `ClaimStore` reads and writes for links and history; `repoint_node` covers `claim_links.event_id`.
- Thesis page: a pending-suggestions list with accept and reject through `claims.js`, verdict dates, evidence counts, and the history; locale keys in all six languages.
- Docs: `docs/architecture/storage.md`, `web.md`, `README.md` (architecture), and the epic's Phase 2 note once built.

### Allowed scope
- Reuse: `ClaimStore`, `check_claim`, `Worker._apply_claim` and `JOB_KINDS`, the `synthesize_consensus` router and provider pattern for one new structured call, `POST /api/claims` with `claims.js`, `build_thesis_context` and `thesis.html`, and the worker's own job queueing as `_queue_scan` does.
- Cheaper alternative: analyst-only manual linking with no LLM call; rejected because the approved Proposal has the agent suggest every link. A suggestion pass on demand instead of after each processed note was also rejected: the Proposal ties suggestions to news arriving.
- Include: the schema, store, LLM call, job kinds and executors, thesis page section, locales, tests and docs above.
- Exclude/protect: proposed facts; a manual link form (the approved flow is suggest then confirm); changes to extraction prompts, the `process` job's ingestion writes and consensus synthesis; any ontology write from claim jobs; the prototype; `.demo/`; `tests/test_claims.py` behavior (catalyst add and edit still refuse verdict fields).

### Invariants changed
- `docs/architecture/storage.md:75` — today: "No write sets a verdict; Phase 2 resolution will."; after: verdicts are set only by accepting a suggestion or by the window pass.
- `docs/architecture/README.md:78` — today: claim writes refuse `occurred` or `followed` other than `open`; after: catalyst add and edit still refuse them, and the link and window kinds set them.
- `tests/test_ontology_mutations.py` inventory and `tests/test_worker.py::_DECLARED_KINDS` — today: six claim kinds; after: the added kinds too.

### Decisions required
- None. The Proposal settled who maps news (agent suggests, analyst confirms), automatic status moves and window closing, and what ships. Where suggestions are reviewed takes the cheapest surface that satisfies the claim: the thesis page.

## Proof

Candidate: `850d16a @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)`, plus the new untracked witness `tests/test_catalyst_resolution.py`. No `src/` change.

**Protected witness**
- Primary claim (news suggests links, accept sets verdicts and moves status, window pass, dated history) — `tests/test_catalyst_resolution.py` / `test_news_suggests_catalyst_links_and_accepted_ones_set_verdicts_move_status_and_keep_a_history`
  - Defect and boundary: nothing after a `process` job asks which new events bear on open catalysts, and no claim job, store, or view sets or shows a verdict, link, or history. The boundary crossed is note ingestion in the worker, then the LLM, then the `claim_*` rows, then the read-only thesis context and `GET /thesis/{id}`.
  - Assertion: after a fake-LLM note is processed, the LLM is offered only the open catalysts of the company the events are `ABOUT` (a TSMC catalyst is excluded). Pending suggestions show role, reason, and event, and no verdict or status changes yet. The page lists the reasons plus `claim.link.accept` and `claim.link.reject` controls. Accepting `followed` before occurrence is refused `invalid`. Reject leaves verdicts open. Accepting an `occurred` link sets `occurred`, `event_id`, and `occurred_on`. Accepting `followed` sets it with `followed_on` and moves a support thesis to `in` (detract to `out`) with a reason, and the original event, outcome, and by_date stay. A second note suggests only its new events, and a `same_as_event_id` repeat keeps `evidence_count` at 2 and the verdict as first set. `run_once()` with the clock at 2027-02-15 marks only the overdue open catalyst `did_not_occur`, leaves an overdue occurred one and a future one alone, and moves no status. History rows come in order with worker-clock timestamps (`link_rejected`, `link_accepted`, `occurred`, `followed`, `status`, `did_not_occur`), and the refused accept writes none. `nodes`, `edges`, and `pending_edges` are unchanged across claim and window jobs. Proves the primary claim. Limit: one fake-LLM script. It does not prove prompt quality, provider fallback, the six locales, or rumor corroboration (Proposal only, not in the Frame claim).
- Guardrail (ingestion and consensus unchanged when the suggestion call fails or has nothing to ask) — `tests/test_catalyst_resolution.py` / `test_ingestion_and_consensus_are_unchanged_when_suggesting_fails_or_has_nothing_to_ask[suggestion call fails|no open catalyst]`
  - Defect and boundary: a suggestion step added to the note lifecycle could fail or slow the `process` job. The boundary is the worker's process executor and the LLM.
  - Assertion: in both cases the `process` job succeeds, its events are written, and the fake's consensus view is published. On failure the call was made, a separate non-`process` job exists, there are no suggestions, and the catalyst stays open. With no open catalyst on the company, there is no call, no extra job, and no suggestions. Proves the guardrail. Limit: it does not cover retry and backoff of the failed suggestion job.
- Guardrail (no suggestion applies without accept) — covered by the primary witness's checks that verdicts and status stay unchanged before accepting.
- Guardrail (merge repoints links, delete of a linked event refused) — `tests/test_catalyst_resolution.py` / `test_merging_or_deleting_a_linked_event_keeps_claim_links_consistent`
  - Defect and boundary: `claim_links.event_id` must reference `nodes` without cascade and be repointed by `merge_node_into`. The boundary is ontology maintenance and the claim graph.
  - Assertion: a raw `DELETE` of an event that only a pending suggestion references raises `sqlite3.IntegrityError`. Today it would succeed, because edges cascade. After `merge_node_into`, no `claim_links.event_id` names the loser, the survivor is linked, `foreign_key_check` is empty, and the context's pending rows name the survivor. Proves the guardrail. Limit: it does not cover `repair` or registry-apply merge paths beyond `merge_node_into`.
- Interface fixed in the module docstring:
  - `suggest_catalyst_links(*, catalysts, events, **context)` returns `models.CatalystLinkSuggestions(links=[CatalystLinkSuggestion(catalyst_id, event_id, role, reason, same_as_event_id)])`.
  - Claim kinds `claim.link.accept {link_id}` and `claim.link.reject {link_id}`.
  - The worker queues the suggestion job during `run_once(scan=False)` and the window job during `run_once()`.
  - `build_thesis_context` adds `suggestions`, `history` (`.at`, `.catalyst_id`, `.change`, `.detail`), and catalyst `.occurred_on`, `.followed_on`, `.evidence_count`.
  - The `claim_links.event_id` FK.
- Protected paths: `tests/test_catalyst_resolution.py`.
- Protected revision: git blob `07949916f70798ed6398969b5d17af92f0712381` (`git hash-object tests/test_catalyst_resolution.py`) on top of `850d16a`.

**Red evidence**
- `uv run pytest tests/test_catalyst_resolution.py -v` gives 4 failed, 0 errors. The seed note, theses, catalysts, and `process` jobs all succeed with the shipped registry adopted, so every failure is the missing behavior:
  - Primary: `a processed note about a company with open catalysts must ask for links` (`suggest_calls == []`).
  - `suggestion call fails`: `the worker asked for links and the call failed` (no call made).
  - `no open catalyst`: `build_thesis_context must list the thesis's pending suggestions` (no `suggestions` key). Its ingestion and consensus checks passed first.
  - Merge/delete: same missing `suggestions`.
  - Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-Srd2IS/99adb73d-1ffb-4b88-ba3f-13a991992434/scratchpad/logs/catalyst-resolution-red.log`.
- Each test's assertions after its first failing line were not run on this candidate, so they were not observed RED. Build must make the whole file GREEN without editing it.
- The primary claim and guardrails have no proof until this command is observed RED. That is recorded above.

**Supporting test plan**
- The new job kinds in `JOB_KINDS` and `Worker._executors` → Build: `tests/test_ontology_mutations.py` gets a good and a bad case per added kind. The existing `test_every_declared_job_kind_has_a_good_and_a_bad_case` already fails if one is missing. `tests/test_worker.py::_DECLARED_KINDS` is updated with each kind's priority and submitter. Build edits to these two files are limited to adding cases and kinds. This catches a kind added without a mutation case or a declared priority.
- `claim_links` and `claim_history` DDL, CHECKs, and opening an older database → Build: `tests/test_db.py`. Catches a missing table on an existing database, or a role or state outside its allowed set.
- `LLMRouter.suggest_catalyst_links` fallback and provider `generate_structured` wiring → Build: `tests/test_llm_router.py` with fakes only. Catches no fallback when the first provider fails.
- Locale keys for the new thesis-page strings in all six languages → Build: `tests/test_i18n.py`. Catches a missing translation.
- Catalyst add and edit still refuse verdict fields → existing `tests/test_claims.py`, unchanged. Catches verdicts being settable outside link accept and the window pass.

## Build

Candidate: `10ae407 + uncommitted working-tree changes @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)`. Nothing is committed, pushed or merged.

### Files changed

- `src/stock_ontology/db/schema.py`: adds `claim_links` and `claim_history` (DDL, CHECKs, FKs, indexes). `claim_links` has `event_id` and `same_as_event_id` referencing `nodes` with no cascade, a catalyst FK that cascades, and UNIQUE(catalyst, event, role). `claim_history` cascades with its thesis and is ordered by `at, seq`. Satisfies the schema obligation and the merge/delete guardrail.
- `src/stock_ontology/db/claims.py`: `ClaimStore` gains these reads: `company_catalysts`, `overdue_catalysts`, `get_link`, `thesis_links`, `catalyst_links`, `thesis_history`, `note_event_ids`, `about_pairs`. It gains these writes: `add_links` (`ON CONFLICT ... DO NOTHING`), `set_link_state`, `set_occurred`, `set_followed`, `move_thesis`, `record`. `repoint_node` now repoints `claim_links.event_id` and `same_as_event_id`. Where both nodes hold a link for one catalyst and role, the accepted row is kept.
- `src/stock_ontology/models.py`: `CatalystLinkSuggestion` and `CatalystLinkSuggestions`, matching the witness interface.
- `src/stock_ontology/llm/prompts.py`, `llm/base.py`, `llm/router.py`: one structured call, `suggest_catalyst_links`. It is added to the `LLMClient` Protocol and to `BaseLLMProvider` through `generate_structured`, so every provider inherits it. The router falls back the same way as `synthesize_consensus`. No provider file changed.
- `src/stock_ontology/services/processing.py`: `JOB_KINDS` adds `claim.link.accept` and `claim.link.reject` as (0, `claim`), `catalyst.suggest` as (20, `worker`) and `catalyst.window` as (0, `worker`). `check_claim` adds the link payload `{link_id}`. The `JobKind` docstring names the new `worker` submitter.
- `src/stock_ontology/worker.py`: changes in four places.
  - `_run_process` queues `job_suggest_<process job id>` when the note's events are ABOUT a company with a catalyst not closed as did_not_occur. That is a separate job, so a failure never fails the process job.
  - `_run_suggest` calls the LLM, keeps only links that join an offered catalyst to a new event about its company, and stores them as pending.
  - `run_once()` with scan queues `catalyst.window` when an open catalyst's by_date is before the clock's date. `_run_window` marks those catalysts did_not_occur and writes history only.
  - `_apply_link` handles accept and reject. It sets an open verdict, refuses an outcome before occurrence as `invalid`, moves a followed support catalyst's thesis to `in` and a detract one's to `out` with a reason, and writes worker-clock history. These satisfy the primary claim.
- `src/stock_ontology/web/research/views.py`: `CatalystRow` adds `occurred_on`, `followed_on`, `evidence_count` (accepted links counted once per underlying event) and `evidence`. New `EvidenceRow`, `SuggestionRow` and `HistoryRow`. `build_thesis_context` adds `suggestions` and `history`.
- `src/stock_ontology/web/templates/thesis.html`: verdict dates, an evidence list, a pending-suggestions table with `claim.link.accept` and `claim.link.reject` forms (shown only with claim actions), and a history table. All text is autoescaped, nothing is marked `|safe`, and `claims.js` is unchanged because its generic form handler already posts these forms.
- `src/stock_ontology/locales/{en,zh,ko,ja,es,fr}.json`: 26 new `thesis.*` keys in each language.
- `tests/test_ontology_mutations.py`: adds cases and kinds only. There is a good and a bad case for each of the four new kinds, plus their helpers and a `_LinkingLLM` fake.
- `tests/test_worker.py`: `_DECLARED_KINDS` adds the four kinds.
- `tests/test_db.py`: new tests for the round trip and older-database open, the closed role/state/change sets, and merge repointing with an accepted duplicate.
- `tests/test_llm_router.py`: a test that `suggest_catalyst_links` falls back through `generate_structured`.
- `tests/test_i18n.py`: a test that suggestions, evidence and history render in all six languages.
- `docs/architecture/storage.md`: the verdict invariant now says verdicts are set only by accepting a link or by the window pass. Also documents the new tables and methods.
- `docs/architecture/README.md`: catalyst add and edit still refuse verdicts, and the link and window kinds set them. Also documents the worker's suggestion and window flow.
- `docs/architecture/web.md`: the new thesis-page rows and actions.
- `README.md`: the architecture paragraph on resolution, plus one constraint entry: use `ON CONFLICT DO NOTHING`, never `INSERT OR IGNORE`, for `claim_*` duplicate rows. Why: the first `add_links` silently dropped a CHECK-violating role. Guarded by: `tests/test_db.py::test_claim_link_role_state_and_history_change_are_closed_sets`.
- `docs/proposals/epics/theme-catalysts.md`: a Phase 2 built note.

The ledger, `tests/test_claims.py`, `.demo/`, extraction prompts and consensus synthesis are untouched.

### Unit evidence

- Protected witness `tests/test_catalyst_resolution.py`: `git hash-object` gives `07949916f70798ed6398969b5d17af92f0712381`, the same as the Proof's protected revision. It was never edited.
- RED: the new unit tests were run against the pre-build source (HEAD exported to the scratchpad, using this worktree's venv with `PYTHONPATH` pointed at it). Log: `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-Srd2IS/99adb73d-1ffb-4b88-ba3f-13a991992434/scratchpad/logs/catalyst-resolution-build-unit-red.log`.
  - The three new `test_db.py` tests failed.
  - `test_worker.py::test_kind_table_declares_each_kind_once_with_its_priority_and_submitter` failed.
  - `test_i18n.py::test_thesis_suggestions_evidence_and_history_render_in_every_language` failed.
  - `test_llm_router.py` and `test_ontology_mutations.py` failed at collection with an ImportError, because `CatalystLinkSuggestion(s)` was missing.
- During build, `uv run pytest -q tests/test_db.py -k "claim_link or links"` went RED: `test_claim_link_role_state_and_history_change_are_closed_sets` reported DID NOT RAISE, because `INSERT OR IGNORE` swallowed the CHECK. After the `ON CONFLICT` fix it was GREEN with 3 passed.
- `uv run pytest -q tests/test_ontology_mutations.py tests/test_worker.py` — GREEN, 87 passed.
- `uv run pytest -q tests/test_llm_router.py -k catalyst` — GREEN, 1 passed.
- `uv run pytest -q tests/test_i18n.py -k resolution` — GREEN, 1 passed.

### Green evidence

All logs are in `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-Srd2IS/99adb73d-1ffb-4b88-ba3f-13a991992434/scratchpad/logs/`.

- Decisive witness: `uv run pytest tests/test_catalyst_resolution.py -v` — pass, 4 passed. Log: `catalyst-resolution-build-witness.log`.
- Gate: `uv run pytest -q` — pass, 682 passed (baseline 665, plus 4 witness tests and 13 new unit and mutation tests). Log: `catalyst-resolution-build-gate.log`.
- Gate: `uv run ruff check src tests` — pass, all checks passed. Log: `catalyst-resolution-build-ruff.log`.

### Intervention record

- `None`. There is no intervention ledger entry, because this is an offline build with no live user-facing outcome measured yet. The demo run against the real app is human-owned.

### Deviations

- None blocking. No path outside the Frame's scope was changed.
- Interpretation of "open catalyst" for the suggestion pass. The witness requires an already graded catalyst to still be offered, so a repeat report on note 2 can be suggested for `ship`, which is occurred and followed by then. The suggestion pass therefore offers every catalyst not closed as did_not_occur. The window pass uses the strict meaning, `occurred = 'open'`. The witness docstring's "open catalysts" wording is looser than this. Audit should confirm the reading.
- Choices Audit should review:
  - Accepting a link on a did_not_occur catalyst is refused as `invalid`.
  - A `did_not_follow` accept sets the verdict but never moves status.
  - A followed accept on a thesis already at the target status writes no status row.
  - A `catalyst.suggest` job whose events no longer exist fails `not_found`. That is its bad mutation case.
- Residual risks, all outside this Frame:
  - Suggestions are queued only after `process` jobs, not after scan or `ingest` batch ingestion. The demo's `simulate_news.py` uses `request_processing`, so it is covered.
  - Because links reference events without cascade, as the Frame requires, reprocessing a note whose events carry any link fails on delete, and so does `repair`'s orphan cleanup on such events. Catalyst `event_id` already had this property.
  - Prompt quality, live provider behavior and rumor corroboration are unproven.

## Audit

Candidate: `170cf9e @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)`. The implementation is `00e955e`, and `170cf9e` changes only the ledger's candidate line (`git diff 00e955e 170cf9e --stat`). The worktree was clean when audited.

Independence: fresh-context. The auditing context saw only the ledger, `.codex/skills/proposal-audit/`, the repository at the candidate, and its own probe runs. It did not build or prove the candidate.

Primary-claim verdict: PROVED. Evidence: `git hash-object tests/test_catalyst_resolution.py` gives `07949916f70798ed6398969b5d17af92f0712381`. That matches Proof's protected revision and `git show 10ae407:tests/test_catalyst_resolution.py`. The file's only commit is `fe11970`, so Build did not touch it. Proof records RED in `catalyst-resolution-red.log`: 4 failed on behavior, not on setup. `uv run pytest tests/test_catalyst_resolution.py -v` now gives 4 passed. I inspected the `00e955e` diff of `worker.py` (`_queue_suggestions`, `_run_suggest`, `_run_window`, `_apply_link`), `db/claims.py`, `db/schema.py` and `services/processing.py`. It matches the witnessed behavior: suggestions stay pending until accepted, an outcome before occurrence is refused, support moves the thesis to `in` and detract to `out`, the window closes only open overdue catalysts, history rows are dated, and claim jobs make no ontology writes. Limit: one fake-LLM script. It does not prove prompt quality, live provider behavior, or rumor corroboration. Proof says assertions after each test's first failing line were never observed RED. The suggestion pass offers every catalyst not closed as did not occur, while the Frame says "open". The witness requires the wider set, so I accept Build's reading.

Guardrail verdicts:
- Ingestion and consensus unchanged when the suggestion call fails or no open catalyst exists: PROVED. Evidence: both parametrized cases of `test_ingestion_and_consensus_are_unchanged_when_suggesting_fails_or_has_nothing_to_ask` pass, and the suggestion runs as a separate `catalyst.suggest` job. Limit: the claim covers only those two conditions. It does not cover reprocessing or removing a note whose events carry links, which fails (see duties).
- No suggestion applies without an analyst's accept: PROVED. Evidence: the primary witness checks verdicts and status before accepting, and `_run_suggest` only calls `add_links`. Limit: the window rule is the stated exception.
- Merge repoints links, delete of a linked event refused: PROVED. Evidence: `test_merging_or_deleting_a_linked_event_keeps_claim_links_consistent` passes, `repoint_node` repoints `claim_links.event_id` and `same_as_event_id`, and `tests/test_db.py` covers keeping the accepted duplicate. Limit: only `merge_node_into` is witnessed. The same refusal breaks note ingestion (see duties).

Scope and duty verdict: scope HELD; duties VIOLATED.
- Scope evidence: `git diff --stat 10ae407 00e955e` touches only Frame-listed paths. Removed test lines are import rewrites, so `tests/test_ontology_mutations.py` and `tests/test_worker.py` only gain cases and kinds. `tests/test_claims.py`, `.demo/`, extraction prompts and consensus synthesis are untouched.
- Invariant evidence: the `docs/architecture/storage.md` and `docs/architecture/README.md` changes match Frame's `Invariants changed`. The new `README.md` constraint entry has a `**Why:**`, and its `**Guarded by:**` test, `tests/test_db.py::test_claim_link_role_state_and_history_change_are_closed_sets`, exists.
- Duty evidence: Frame protects "the `process` job's ingestion writes", and the candidate breaks them. Every news note about a company with a catalyst now gets automatic suggestions. Those `claim_links` rows reference its event nodes without cascade, and that includes pending and rejected rows. `delete_document_artifacts` (`db/storage.py:497`, called from `pipeline.py:517` and `:1079` and from `repair.py:119`) then hits a foreign-key error. I reproduced this with offline probes in the scratchpad. The probe file is `/private/tmp/claude-502/-Users-jasonbxu--claude-spares-spare-Srd2IS/99adb73d-1ffb-4b88-ba3f-13a991992434/scratchpad/probe/test_probe_reprocess.py`, run with `PYTHONPATH=tests uv run pytest -q -s`.
  - Editing a processed note whose events have only pending suggestions leaves its `process` job `queued`, `transient`, "FOREIGN KEY constraint failed". It retries indefinitely.
  - Deleting such a note from disk makes the scan's `ingest` job fail the same way. A new unrelated note, `other.md`, was never ingested across three `run_once()` passes, so one removed note blocks every later note.
  - Build lists this as a residual risk "outside this Frame". It is a change to protected ingestion behavior, not an out-of-frame risk.
- Limit: the probes use the witness's fake-LLM desk, not a live database.

Test homes:
- `tests/test_catalyst_resolution.py`: the Proof-authored decisive witness in its Frame-named permanent owner, unchanged.
- `tests/test_ontology_mutations.py`: a good and a bad case per new job kind, owned by the existing kind inventory.
- `tests/test_worker.py`: `_DECLARED_KINDS`, which owns kind priorities and submitters.
- `tests/test_db.py`: DDL, closed sets, older-database open and merge repointing, owned by the schema and store tests.
- `tests/test_llm_router.py`: router fallback for the new call.
- `tests/test_i18n.py`: the new thesis-page strings in six languages.

Full gates: PASS. Commands, run by me at the candidate:
- `uv run pytest tests/test_catalyst_resolution.py -v`: 4 passed.
- `uv run pytest -q`: 682 passed.
- `uv run ruff check src tests`: all checks passed.

Limit: the gates are offline only. They pass because no test reprocesses or removes a note whose events carry claim links.

Residual risks:
- Suggestions are queued only after `process` jobs, not after scan or batch `ingest`.
- Prompt quality, provider fallback against live providers, and rumor corroboration are unproven.
- A merge through `repair` or registry-apply, beyond `merge_node_into`, is unwitnessed.

Recommendation: REVISE

Packet:
- The cause is upstream. Frame requires the no-cascade foreign key on `claim_links.event_id`. The protected witness asserts that a raw delete of an event referenced only by a pending suggestion raises `IntegrityError`. A Build-only fix would contradict both, so the fix starts at Frame.
- Frame: add a guardrail that reprocessing, removing or repairing a note whose events carry claim links still succeeds and does not block later scans. Decide what happens to that note's suggested, rejected and accepted links, and to a catalyst `event_id`, when the events are replaced.
- Proof: amend or add the decisive witness in `tests/test_catalyst_resolution.py` to show a note edit and a note removal succeeding with links present. Observe it RED on this candidate.
- Build: change `db/storage.py::delete_document_artifacts` and/or `db/claims.py` and `worker.py` to match, and leave the other witnesses intact.
- Re-audit needs: the new witness's RED and GREEN logs, the unchanged or Proof-amended witness hash, and `uv run pytest -q` and `uv run ruff check src tests` passing.

## Revisions

<!-- Append-only, written by the orchestrator. One entry per audit REVISE and the
work that answered it. Never delete an entry, never edit an earlier one, and never
move Frame, Proof, Build or Audit history into it. Empty until the first REVISE. -->
