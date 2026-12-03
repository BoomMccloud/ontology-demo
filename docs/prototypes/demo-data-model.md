# Data Model for the Demo (moved)

This file used to hold the data contract. On 2026-12-03 it was split into the
pages that own each part, so each rule lives once, next to the code that enforces
it, and no document records data. See
[split-demo-data-model.md](../proposals/split-demo-data-model.md).

| Former part | Now in |
| --- | --- |
| Two rules at the top | [web.md](../architecture/web.md) intro and `AGENTS.md` |
| Part 1. Node, event and view types, edges, Observations, structural limits | [ontology.md](../architecture/ontology.md), Domain rules. The lists themselves are in `ontology_registry.json` |
| Part 1. O1 Process note, O2 and O3 corrections | [pipeline.md](../architecture/pipeline.md), Flow and Corrections |
| Part 1. O4 Theme stage and uncovered companies | [web.md](../architecture/web.md) Routes (stage, through Registry editing) and [claims.md](../architecture/claims.md) Actions |
| Part 2. Claim layer, and the decisions | [claims.md](../architecture/claims.md) |
| Part 2. Templates and the Needs review component, and Part 3 | [web.md](../architecture/web.md), What each screen reads |
| Part 4. Demo records | [workflow_seed.py](workflow_seed.py), their only copy |
| Part 4. Worked traces | `tests/test_workflow_traces.py`, one test per trace |
| Part 5. Built and needed, Parked | [new-ontology-and-front-end.md](../proposals/epics/new-ontology-and-front-end.md) |
| Part 5. Validation | [claims.md](../architecture/claims.md), Tests |

DB counts, example records and dated validation results were dropped. All data
is fake, so they showed only that a case can exist.
