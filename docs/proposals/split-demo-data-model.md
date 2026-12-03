# Proposal: Split the demo data model into the pages that own each part

Approved, 2026-12-03.

## Intent

`docs/prototypes/demo-data-model.md` mixes two things: rules (what a type means,
what can link to what, what a screen may offer) and data (DB counts, example
records, demo theses, validation results from one day). The data is fake and goes
stale. The rules are spread over four layers of the app.

After the split:

1. **No data lives in a document.** Counts, example records and dated results are
   removed. Each one stays where it is kept up to date: the database, the registry,
   the seed script or the tests.
2. **Each rule lives once, on the page of the module that enforces it**, next to the
   code it describes. When the code changes, the page beside it changes too.
3. **Lists the registry or code already holds are linked, not copied.** Examples
   are node subtypes, relation endpoints, enum members, metrics and reporting
   currencies.

## Where each section goes

### Top of the file

| Section | Goes to | How |
| --- | --- | --- |
| Rule 1: every choice comes from the graph contract | `docs/architecture/web.md`, intro | Move |
| Rule 2: everything on screen comes from stored records | `AGENTS.md` "Front end and prototypes" | Already there. Drop |
| Sources line, "362 nodes and 1,405 edges" | Nowhere | Drop. Counts come from the database (`get_stats`) |

### Part 1, Ontology layer → `docs/architecture/ontology.md`, new "Domain rules" section

| Section | Goes to | How |
| --- | --- | --- |
| Nodes table | `ontology.md` | Keep one line on what each node type is. Subtypes and required facets: link to `facet_schema` and `facet_vocabularies` in `ontology_registry.json`. Drop the counts |
| Event types and status | `ontology.md` | Keep the rules: public information is `news`, private is `meeting`; only an `occurred` event can resolve a catalyst; there is no `fact` or `catalyst` type. Drop the "Stored example" column. Definitions come from the registry |
| View types | `ontology.md` | Keep the rules: `consensus` is synthesis only, and `pm_view` is excluded from consensus and from C6. Drop the facet list (it's the registry's) |
| Edges table | `ontology.md` | Keep the rules: `SUPPORTS`/`CONTRADICTS` reach only `view` or `theme`; `SUPERSEDES` pairs are never mixed; `basis` meaning. Endpoints come from `relations` in the registry. Drop counts and the extracted/synthesized breakdown |
| Relationship `period` rules | `ontology.md`, Facet schema | Move |
| Observations | `ontology.md` (`observations.py` is in this module) | Keep what one is and isn't. The metric and currency tables are registry data: link |
| O1 Process note | `docs/architecture/pipeline.md` | Move. Drop "Status" |
| O2 Relationship correction, O3 Person accuracy | `docs/architecture/pipeline.md`, corrections | Move. Drop "Status" |
| O4 Theme stage and uncovered companies | `web.md` (stage is changed through Registry editing) and `claims.md` (Add thesis) | Split |
| "Nothing mutates status…" and Structural limits 1–7 | `ontology.md`, Domain rules | Move as a list |

### Part 2, Claim layer → new `docs/architecture/claims.md`

`storage.md` already describes the claim tables' columns and the `ClaimStore`
methods. `claims.md` holds the rules those tables serve, and links to `storage.md`
for columns. It's listed under the Storage row of `docs/architecture/README.md`.

| Section | Goes to | How |
| --- | --- | --- |
| Rules 1–6 | `claims.md` | Move |
| Fixed words | `claims.md` | Keep the stored value and its meaning. Labels: link `locales/en.json`, which `test_i18n.py` checks |
| Connections C1–C7 | `claims.md` | Move. Drop the "Built" column |
| Measurable test, one default user | `claims.md` | Move |
| Questions and answers | `claims.md` | Keep the rules. Link `docs/prototypes/questions.md`, which is generated |
| Actions on a thesis | `claims.md` | Move |
| Which records can be chosen | `claims.md` | Move, and name the code that applies the rules: `ClaimStore.trigger_events` and `evidence_records` |
| Templates, Record row, Needs review grouping, The component | `web.md`, thesis and Home | Move |
| Decisions 1–15 (Part 5) | `claims.md` rules | Fold in. Most already repeat Part 2. Drop the dates |

### Part 3, Where each screen reads from → `docs/architecture/web.md`, new "What each screen reads" section

| Section | Goes to | How |
| --- | --- | --- |
| Field-to-record map | `web.md` | Move |
| Screen-to-query table | `web.md` | Move, one row per page web.md already lists |

### Part 4, Demo records and traces → the seed and the tests

| Section | Goes to | How |
| --- | --- | --- |
| Theses and catalysts tables, source-note table | `docs/prototypes/workflow_seed.py` | It already writes these records. It becomes the only copy: to see them, run it and open the app with `ONTOLOGY_TODAY=2027-02-01`. Drop the tables |
| "Needs review opens with three items…" | `tests/test_workflow_traces.py` | An assertion, if not already one |
| Traces 1–5 | `tests/test_workflow_traces.py` | Each trace's steps become its test's docstring |
| `desktop-demo-journey.md` links to Part 4 | Same file | Point to `workflow_seed.py` |

### Part 5, Built today and still needed

| Section | Goes to | How |
| --- | --- | --- |
| Built today / needed table | `docs/proposals/epics/new-ontology-and-front-end.md` | Move. Status belongs to the epic that tracks it |
| Parked 1–6 | Same epic, "Parked" | Move |
| "No other field or table is added…" | `claims.md` | Move as a rule |
| Validation results (29 Nov) | Nowhere | Drop. Keep the command in `claims.md` Tests |

### What's left of `demo-data-model.md`

A short pointer page: one table that says where each former part now lives. About
20 accepted proposals link to it, and they are historical, so they're left as they
are.

## Other edits

- `AGENTS.md`: "Read `demo-data-model.md`…" becomes "Read `docs/architecture/ontology.md`
  Domain rules, `claims.md` and `web.md` 'What each screen reads' before any demo,
  page or proposal".
- Docstrings that say "Part 2" or "Part 4" of the demo file
  (`validate_claim_connections.py`, `workflow_seed.py`, `test_workflow_traces.py`,
  `test_claim_contract.py`) point to the new pages.
- No code changes. No file parses the demo doc. `validate_claim_connections.py`
  only writes `questions.md`.

## Before starting

These uncommitted changes should be settled first, so the move starts from the
wording you want:

- `docs/prototypes/demo-data-model.md`: "Considered" → "Acknowledged".
- `docs/architecture/ontology.md`: the vocabulary list no longer has `stance`. This
  change was made outside this proposal.

## Done when

- Every rule in `demo-data-model.md` appears in exactly one destination. A checklist
  of its sections, each with its destination, is ticked in the PR.
- No architecture page holds a DB count, a record name from the demo, or a dated
  result.
- `uv run pytest tests/test_workflow_traces.py tests/test_claim_contract.py tests/test_i18n.py`
  passes (only docstrings change).

## Decisions

- 2026-12-03: The requester chose option B, splitting by module, and a new
  `docs/architecture/claims.md` for the claim rules instead of `storage.md`.
