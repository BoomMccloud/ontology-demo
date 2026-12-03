# Architecture

The app is twelve modules. Each has its own page, except services and the
worker, which are described below.

| Module | Files | Page |
| --- | --- | --- |
| Ontology | `models.py`, `registry.py`, `vocab.py`, `dates.py`, `observations.py` | [ontology.md](ontology.md) |
| Storage | `db/schema.py`, `db/storage.py`, `db/claims.py` | [storage.md](storage.md), and [claims.md](claims.md) for the claim rules |
| Data pipeline | `pipeline.py`, `llm/prompts.py` | [pipeline.md](pipeline.md) |
| LLM layer | `llm/` | [llm.md](llm.md) |
| Search | `search.py` | [search.md](search.md) |
| Agent | `agent.py`, `llm/agent_model.py` | [agent.md](agent.md) |
| Web app | `web/` | [web.md](web.md) |
| Governance | `audit.py`, `repair.py` | [governance.md](governance.md) |
| Services | `services/` | [Services and worker](#services-and-worker) |
| Worker | `worker.py` | [Services and worker](#services-and-worker) |
| CLI | `cli.py` | [cli.md](cli.md) |
| Shared | `config.py`, `i18n.py`, `locales/` | [shared.md](shared.md) |

## Data flow

```text
web app, CLI ──submit──► <db>.commands/ (spool) ──► worker ──writes──► ontology.db
                                                     │ pipeline, repair
data/**/*.md|.txt ───────────────────────────────────┘
ontology.db ──PRAGMA query_only = ON──► agent, web app, audit, CLI reads
```

## Dependency layers

Each layer may import from layers above it, never below.

```text
1. shared         config, i18n
2. ontology       models, registry, vocab, dates, observations
3. storage, llm   db/, llm/          (independent of each other)
4. search         search.py          (shared by agent and web app)
5. pipeline, agent, governance        (independent of each other)
6. services       services/          (notes, processing, registry, graph queries)
7. worker, web app                    (the worker is the only DB writer)
8. CLI            composition root, imports everything
```

The web app imports services, never storage. Services import storage and
search, never the pipeline or the LLM layer.

## Isolation

Editing a module's internals should stay inside that module. Changing its
interface touches its callers, and that's expected.

`tests/test_architecture.py` enforces this offline:

- Every source file maps to one module above.
- Imports follow the layers. The web app may not import the pipeline, and
  storage may not import governance, for example.
- Only `stock_ontology.db` touches SQLite (`.conn`, `sqlite3`, `sqlite_vec`),
  so a schema change can't silently break another module.
- Only `worker.py` (and storage itself) calls `OntologyDB(...)` without
  `read_only=True`.

The web-to-agent contract (`chat()` and `ChatTurn` only) is enforced by
`tests/test_web_clippy.py::test_web_chat_endpoint_uses_only_agent_chat` and
`tests/test_agent.py::test_agent_chat_returns_immutable_turn_contract`.

## Services and worker

`services/` is the contract the CLI and web app call. `NotesService` saves,
resolves, and lists notes and derives each note's status from the extraction
log. `ProcessingService` submits jobs as JSON files in the command spool next
to the database (`<db>.commands/`), reports job status, and reopens a failed
job. `submit_claim(kind, params)` queues a claim graph write
(`claim.thesis.add|reword|settle|reopen|remove`, `claim.catalyst.add|remove`,
`claim.event.match|did_not_occur`, `claim.prediction.grade`,
`claim.evidence.link|confirm|remove`). `check_claim` checks the write's shape
and refuses (`invalid`) a missing or blank field, a value outside its closed
set, a date that isn't `YYYY-MM-DD`, and a `settle_by` before its `by_date`. A
catalyst's optional measurable test is whole or absent, with a plain finite
threshold and a period of whole months; the job checks its metric and currency
against `get_applied` and the thesis's company (`observations.measurable`).
The job calls it again, since a spooled payload can skip the submission.
A note's processing job ID comes from its path and content revision, so
duplicate requests share a job. `RegistryService.get_applied(db)` is the one
registry read for graph writes. `GraphQueries` delegates to the `OntologyDB`
overview methods and adds the consensus status (`current`, `pending`,
`failed`, `unavailable`). Errors are `ServiceError` with a code from
`EXIT_CODES` (`not_found` 3, `conflict` 4, `invalid` 5, `unavailable` 6).

`worker.py` moves spooled submissions into the `jobs` table, claims the most
urgent due job under a lease (corrections and claim writes, then operator
jobs, then note extraction), and runs it. A claim job checks the rules no table
can, writes only the `claim_*` tables, and finishes in the same transaction:

- `event.match` takes a Waiting catalyst on an Undecided thesis and an event that
  `ClaimStore.match_events` lists: news, earnings or a meeting that occurred,
  about the thesis's company, dated from the day the catalyst was added to its
  by date. `event.did_not_occur` needs the by date to have passed.
- `evidence.link` takes a record `ClaimStore.target_records` lists: a dated
  event that occurred or a dated outside view, about the company, and on a
  catalyst dated on or after its event. `evidence.confirm` needs the link to
  agree with its catalyst's grade, and `evidence.remove` needs it to be New.
  A settled thesis still takes these.
- `prediction.grade` needs an Undecided thesis and an event that occurred. A Waiting
  prediction is graded with records or, with none linked, by hand. A graded one
  is answered again only while a New event is against it. Either takes in the
  catalyst's New evidence and moves no thesis.
- `thesis.settle` and `thesis.reopen` need a reason. Settling takes in the
  thesis's own New evidence; reopening takes in none.

Nothing else matches, grades or settles anything. A passed date is only shown.

When a `process` job, the worker's scan or an `ingest` job first logs a note with
a record that can be evidence on an Undecided thesis, the worker queues the note's one
`catalyst.suggest` job (`job_suggest_<doc_id>`) in the transaction that logs it
(`IngestionPipeline.note_logged`), so a run that dies later still gets the note
offered, and no later scan, `--force` or `process` offers it again. A note logged
earlier is never offered. The job asks the LLM (`suggest_evidence`) which records
are evidence on which of those theses and their occurred catalysts, offering each
target only the records it can take, and stores the answers as New evidence, so a
failed call never fails the note. Every graph commit for a job calls
`IngestionPipeline.commit_check`, which refuses a lost or expired claim and
records the consensus revisions the commit queued. A job that committed its
write and then died resumes at the consensus stage without re-extracting. A
change of the applied registry (`RegistryChangedError`) reopens the connection
and retries without using an attempt. Invalid input, conflicts, and missing
notes fail at once; other failures retry three times per job revision, 60 then
120 seconds apart. `watch` and `worker` run the loop; `worker --once` drains
due work and exits. It also holds the registry rollout preview, which writes a
disposable copy.

- Open `ontology.db` for writing only from `worker.py`. Adapters submit a job
  through `services.ProcessingService` instead, and operator commands run the
  worker in their own process.
  **Why:** the web app wrote through its own ingestion writer inside HTTP
  requests and operator commands opened their own writers, so writes raced and
  a killed request could not resume (proposal `modular-worker`, 2026-11-24).
  **Guarded by:** `tests/test_architecture.py::test_only_worker_job_executors_open_a_writable_database`
  and `tests/test_worker.py::test_operator_commands_write_only_through_claimed_jobs`.

- Repoint claims before deleting or merging a node: any code that removes a
  theme or company node calls `OntologyDB.claims.repoint_node` first, as
  `merge_node_into` does. The `claim_*` foreign keys refuse the delete otherwise.
  **Why:** claim records are user data nothing can rebuild from notes, and a
  merge that moved only edges would strand a thesis on a deleted company
  (proposal `theme-catalysts-phase-1`, 2026-11-26; reshaped per company by
  `catalyst-demo`, 2026-11-28, and to the data contract's catalysts and evidence
  by `claim-contract`, 2026-11-30).
  **Guarded by:** `tests/test_claims.py::test_merging_companies_or_themes_moves_their_theses_and_catalysts_to_the_survivor`
  and `tests/test_db.py::test_merge_node_into_moves_theses_and_catalysts_to_the_survivor`.

If the test fails on a dependency you actually want, update `ALLOWED` in the
test and the layer list here together.

These couplings remain and the test does not catch them:

1. `LLMClient` has `extract_document` and `synthesize_consensus`, which are
   pipeline tasks, and `llm/` holds the pipeline's prompts and the agent's
   Pydantic AI adapter. So pipeline prompt changes and agent loop changes both
   land in `llm/`. A generic structured-output call would let the pipeline own
   its prompts and schemas.
2. `OntologyDB` is one wide class shared by the pipeline, agent, web app, and
   governance. The graph queries (`get_entity_overview`,
   `find_theme_companies`, `traverse_bfs`) serve both the agent and the web
   app, so tuning one for the UI changes the agent's tool output too.
