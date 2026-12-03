# Ontalpha agent instructions

See `README.md` for architecture, setup, and CLI usage.

## Commands

- Install dependencies: `uv sync`
- Offline test suite: `uv run pytest -v` (or one `tests/test_*.py`)

## Invariants

- Notes under `ONTOLOGY_DATA_DIR` are ingested into `ontology.db`, one way. Only
  the worker (`src/stock_ontology/worker.py`) writes to it. Everything else opens
  it read-only and submits jobs through `services.ProcessingService`. Operator
  commands queue their job and run the worker themselves.
- Tests run offline with fake LLM clients. Never call a live LLM provider from
  a test.
- Never commit `.env`, `ontology.db`, or other files listed in `.gitignore`.

## Data model

`ontology_registry.json` is the source of truth for types, facets and relations.
Before any demo, page or proposal, read the Domain rules in
`docs/architecture/ontology.md`, the claim rules in `docs/architecture/claims.md`
and What each screen reads in `docs/architecture/web.md`. The registry holds the
lists; these pages hold the rules. No page records data: the demo records are
only in `docs/prototypes/workflow_seed.py`.

Rules that are easy to get wrong:

- `SUPPORTS` and `CONTRADICTS` point only to a `view` or `theme`, never an `event`.
- Theses, catalysts and planned `claim_evidence` are claim tables, not nodes. No
  ontology edge reaches them.
- A catalyst's watched event is a discrete, falsifiable, dated action. Only an
  `event:news`, `event:earnings` or `event:meeting` that occurred can resolve it.
  Views and rumors are evidence and never do. A routine guaranteed event,
  like "reports quarterly earnings", isn't a catalyst.
- Only a PM settles or reopens a thesis. The app raises questions about
  predictions, never about theses, and never answers them.
- Market consensus leaves out `pm_view` by design.
- Notes are append-only. The same event in two notes is two nodes, and nothing
  turns a rumored event into an occurred one.
- Accuracy belongs to people, not sources. Never add a source reliability flag.

## Front end and prototypes

The front end is a display template over stored records and holds no facts of its own.

- Everything on screen is a record in `ontology.db` or computed from one, except
  fixed labels. Never add facts to the page from memory, the web or imagination.
- Load records with a script that reads the database (see
  `docs/prototypes/theme_data.py`) and keep each record's `id`. Don't type them
  into the HTML.
- Mock data is allowed in the database, never in the page. Write it to a local
  database through the worker (mock notes, thesis and catalyst jobs), then read it
  back. It must pass the registry and schema checks. Never write it to production.
- Leave out empty fields and show empty states. If the registry or schema has no
  type, field or relation for something, stop and say which.
- Current data is simulated. It shows a case can exist, never how common it is.

## Change process: proposal pipeline

This repository opts into the proposal pipeline under `.codex/skills/`. Use
`proposal-pipeline` for daily changes that need a durable process.

- No stage merges, pushes, deploys, migrates live data, or does anything else
  irreversible without separate human authorization.
- Its stages are the exception to the global delegation budget. Don't add another
  prove, audit or review chain unless the human asks. After two `REVISE` reruns it
  stops and waits for the human.
- `kiss`, `first-principle` and `test-strategy` run only when the human asks, and
  don't change the ledger or candidate.
