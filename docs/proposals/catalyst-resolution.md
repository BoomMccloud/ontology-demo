---
proposal_id: "catalyst-resolution"
state: PROVED
witness: independent
candidate: "fe11970 @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)"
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

<!-- Replaced only by proposal-build. Reference changed paths, protected witnesses,
exact GREEN command(s), concise result, candidate identity, and deviations. -->

## Audit

<!-- Replaced only by proposal-audit, and only after its outgoing verdict has been
appended to Revisions. Record primary/guardrail and scope/duty verdicts,
deterministic gate references, residual risks, and ACCEPT/REVISE/REJECT. -->

## Revisions

<!-- Append-only, written by the orchestrator. One entry per audit REVISE and the
work that answered it. Never delete an entry, never edit an earlier one, and never
move Frame, Proof, Build or Audit history into it. Empty until the first REVISE. -->
