---
proposal_id: "catalyst-resolution"
state: FRAMED
witness: independent
candidate: "1b24356 + uncommitted ledger edits @ .claude/worktrees/merge-catalysts (branch proposal/catalyst-resolution)"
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

<!-- Replaced only by proposal-prove, or by the orchestrator with the builder-route
deferred-witness status. Reference native witness path, exact command, concise RED
result, and candidate identity. -->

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
