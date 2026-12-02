---
proposal_id: "registry-typed-definitions"
state: PROPOSAL
witness: builder
candidate: "unassigned"
---

# Proposal: One Typed Definition per Concept, Flowing from the Registry

Status: draft, written on 2026-12-02 at the requester's request. Not approved. It came up while reopening dated relationships (draft on branch `proposal/dated-relationships`), which would add a fourth copy of "period". That work waits to reuse the `Period` defined here.

## Why this came up

The requester has used protocol buffers so that a concept like a period is written once and reused everywhere. Here, `ontology_registry.json` is meant to be the source of truth, but a shared concept is restated in several places, often with different rules. The registry itself is loaded as a Pydantic model (`OntologyRegistry`, `src/stock_ontology/registry.py:410`), but its `facet_vocabularies` and `facet_schema` are untyped dicts (`registry.py:423`, `:427`). Every DB `CHECK` in `db/schema.py` is written by hand, and so are the LLM schemas in `models.py`, which take their types from a copy in `vocab.py` rather than from the registry.

Examples, all paths under `src/stock_ontology/`:

| Concept | Where it is defined or checked | How the rules differ |
| --- | --- | --- |
| Period (`period_start`, `period_end`) | Event facet: registry `facet_schema.node.event`, `vocab.py:472`, `models.py:259`. Observation: `models.py:118`, `observations.py:191`, `db/schema.py:91-98`. Prediction test: `services/processing.py:192-196`, `db/schema.py:313-316` | An event's ends are any two dates, each optional, and the pair isn't checked. An observation's are whole months, both required, start before end. A test's are whole months, all or none |
| A day (`event_date`, `as_of`) | `dates.py:19`, facet kind `date` at `vocab.py:649`, `processing.py:161-170`, LLM fields at `models.py:254`, `:316`, `:419` | Four rules. The facet kind also takes a full timestamp. The claim form wants exactly `YYYY-MM-DD`. The LLM fields take any text |
| Currency | Money facet `vocab.py:585`, registry `reporting_currency` `registry.py:156`, `observations.py:27`, `processing.py:194`, `db/schema.py:318` | Any three capitals, a closed list, or any text, depending on the place |
| What `$` means | `vocab.py:578`, `observations.py:32`, `repair.py:127` | No `$`, "no currency stated", and US dollars |
| Fixed choices (sentiment, node type, observation kind, grades, operators) | Registry, then `vocab.py:25-35` and `:96`, `models.py:40-43`, `db/schema.py:30`, `:90`, `:199`, `:315`, `processing.py:128-136`, prompt prose at `llm/prompts.py:63`, `:152`, `thesis.html:131`, `:241`, and a label per member in each `locales/*.json` | Only registry against `vocab.py` is checked when loading. A thesis's sentiment has 2 members where the facet has 4 |

The data is all made up, so this shows the copies exist, not how often they cause a wrong record.

## Proposal

Drafted under `proposal-intake`. The human owns and approves this section.

### Intent

Enforce types and definitions: each shared concept, such as a period, is one Pydantic model that applies to the registry, and everything else flows from the registry. Not only a module: it is enforced, like protobufs, at compile or some other time before deployment.

### Tentative primary claim

A shared concept such as a period is defined once, every place that stores, checks, extracts or shows it follows that one definition, and a change that restates or breaks it is stopped before deployment.

### Why now

Dated relationships would add a fourth, different copy of "period", and the front end and an MCP server are next. Both would read these definitions too.

### Known constraints

- The registry is the source of truth. Everything else flows from it.
- A definition is a Pydantic model.
- One module of shared types (requester, 2026-12-02: "one module of shared types, and add database checks later").
- Enforced before deployment, not only when a record is written.
- A date is recorded at the level the note states it: year required, month optional, day optional. For example `2024`, `2024-03` or `2024-03-15`.
- Order: `Period` first, so dated relationships can follow, then the other shared types (`Day`, `Money`, `Currency`). Start after the parallel ontology cleanup merges (requester, 2026-12-02: "okay with order").
- The gate is GitHub Actions plus deploy (requester, 2026-12-02: "Deploy checks CI"). Actions runs the checks on every push and pull request. `./deploy.sh` refuses a commit whose Actions run didn't pass or hasn't finished. Merging locally into `main` stays as it is, so a failing commit can reach `main` but not production.
- Keep it simple.

### Non-goals

- Database checks. They come later (requester, 2026-12-02).

### Open choices

1. **Which checks does Actions run?** Today the only check is `pytest`.
   - **Simplest:** tests only. One fails when the registry names a kind with no shared type. Another fails when code outside the shared module declares a field such as `period_start` itself.
   - **Fuller:** also a static type checker, such as pyright. Closer to protobuf, since a wrong type fails without running anything. But the code has never been type-checked, so the first run likely reports many problems unrelated to this, which must be cleared or excluded first.
2. **Periods at different levels.** With dates at the note's level, a period can be "2019 to March 2024". Example: a person worked somewhere from `2019` to `2024-03`. Is that one valid period, or must both ends be at the same level?

## Frame

Not started.

## Proof

Not started.

## Build

Not started.

## Audit

Not started.

## Revisions

None.
