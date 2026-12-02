---
proposal_id: "registry-typed-definitions"
state: ACCEPTED
witness: independent
candidate: "83c20f5 @ worktree/friendly-noether-ad48ca"
---

# Proposal: One Typed Definition per Concept, Flowing from the Registry

Status: written on 2026-12-02 at the requester's request, and approved by them the same day ("Approve, start Frame"). It came up while reopening dated relationships (draft on branch `proposal/dated-relationships`), which would add a fourth copy of "period". That work waits to reuse the `Period` defined here.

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
- Actions runs a static type checker as well as the tests (requester, 2026-12-02: "Add type checker"). The code has never been type-checked, so its first run will likely report problems unrelated to this.
- A period's two ends may be at different levels, such as `2019` to `2024-03` (requester, 2026-12-02: "also allow mixed levels").
- Keep it simple.

### Non-goals

- Database checks. They come later (requester, 2026-12-02).

### Open choices

None stated.

## Frame

Candidate: `1ac0980 @ worktree/friendly-noether-ad48ca` (branch `claude/friendly-noether-ad48ca`, rebased on `main` `0828878`). Paths below are under `src/stock_ontology/` unless they start with `tests/`, `docs/` or a root file.

### Verified reality
- `uv run pytest -q` on the candidate — proves the offline suite was green before this change: 1757 passed in 102s; limit: says nothing about type errors or CI.
- `uv run --with pyright pyright src/stock_ontology` — proves pyright in its default mode reports 24 errors in 11 files today, 8 of them in `pipeline.py`; limit: run once, with no config. `uv run --with mypy mypy src/stock_ontology --ignore-missing-imports` reports 93 errors in 16 files, so pyright is the cheaper checker.
- `pyproject.toml` dev dependencies, `uv.lock`, no `.github/` folder — prove no type checker and no CI exist; limit: none.
- `deploy.sh:221` and `deploy.sh:224-231` — prove deploy already refuses a commit that isn't on `origin/main`, and runs `pytest` on that exact commit unless `--skip-tests` is given (`deploy.sh:25`); limit: it asks GitHub nothing. `gh` is installed on this machine (`/opt/homebrew/bin/gh`), and the remote is `BoomMccloud/ontology-demo`.
- `registry.py:423`, `:427` — prove the registry is a Pydantic model (`OntologyRegistry`), but `facet_vocabularies` and `facet_schema` are untyped dicts; limit: the facet kinds are still checked at load, by `vocab.facet_schema_problems` (`vocab.py:513`).
- `vocab.py:448` `FacetKind` and `vocab.py:614` `coerce_facet_value` — prove facet kinds are one closed list with one dispatcher, and that money is already a structured kind (a dict, `_coerce_money` at `vocab.py:587`). This is the existing place a new kind plugs into; limit: `date` accepts a full timestamp (`vocab.py:649-659`).
- Period copies:
  - Event facets `period_start` and `period_end`: registry `facet_schema.node.event`, `vocab.py:472-473`, LLM fields at `models.py:259-266`, copied into facets at `pipeline.py:1349`, prompt `llm/prompts.py:132`.
  - Observation: `models.py:118-119`, built in `observations.py:191-213`.
  - Catalyst test: `services/processing.py:131`, `:161-170`, `:192-196`.
  - Read by `web/research/views.py:628-644`, which matches a test to observations by equal start and end strings, and by `db/storage.py:830` and `docs/prototypes/signal_data.py:71`.
  - Proves three definitions with different rules, as the Proposal says; limit: the DB columns (`db/schema.py:91-98`, `:313-316`) are out of scope.
- `tests/test_pipeline.py:1866-1897` — proves an event's period is two facets today, that a non-date (`"Q3 2026"`) breaks the schema and is retried, and that a period is not checked against the note's text ("notes name its quarter"); limit: nothing checks that the start is before the end.
- `tests/test_worker.py:1252-1256` — proves the catalyst test requires whole months today; limit: only on the claim path.
- `docs/prototypes/demo-data-model.md:47` — proves the contract names `period_start` / `period_end` as event facets on earnings.
- `git log main` and `grep '"ABOUT"\|"fact"' ontology_registry.json` — prove the parallel ontology cleanup (ABOUT into RELATES_TO, no `fact`) has not merged; limit: its branch may still change `vocab.py`, `models.py`, `llm/prompts.py` and the registry.

### Final primary claim
- One `Period` model is the only definition of a period. An event's period, an observation's period and a prediction test's period are each that model. A period's ends are dates at the note's level (`2024`, `2024-03` or `2024-03-15`), either end at any level, and the start is not after the end. A change that declares a period another way, or adds a registry facet kind with no shared type, fails the checks that GitHub Actions runs, and `./deploy.sh` refuses to deploy a commit whose checks didn't pass.

### Routing
- Witness: `independent`
- Why: it changes what extraction may store on events (stored data), the shape of the event facet in the registry, and the deploy gate. Each crosses a component boundary and reaches stored records and the release lifecycle.
- Human-owned irreversible action: pushing the branch and the workflow to GitHub, merging into `main`, deploying, and resetting or migrating the production `ontology.db`, where stored earnings events carry the old `period_start` / `period_end` facets.

### Decisive witness
- Layer: offline unit and pipeline tests, plus the Actions workflow file.
- Permanent owner: the offline suite (`tests/test_shared_types.py` new, `tests/test_pipeline.py`, `tests/test_vocab.py`), and `.github/workflows/` for the gate.
- Witness:
  - `Period` accepts `2019` to `2024-03` and rejects an end before its start or `2024-13`.
  - An extracted earnings event whose period ends before it starts is stored without a period. With a valid one, it is stored as the one `period` facet.
  - A test fails when the registry names a facet kind with no shared type, or when a Pydantic model outside the shared module declares a `period_start` / `period_end` field.
  - The workflow runs `pytest` and `pyright` on push and pull request.
  - `./deploy.sh --dry-run` refuses a commit with no successful check run.

### Guardrail claims
- An observation's and a prediction test's stored period is unchanged: still whole months written as their first and last days. A test still matches its observations (`web/research/views.py:628-644`), and still refuses part months (`tests/test_worker.py:1255-1256`).
- A note that gives a period's start but no end, or the reverse, stores no period. Only a whole period is kept.
- The offline suite stays green with no live LLM, and `pyright` reports no errors on the candidate.

### Supporting obligations
- A shared-types module, such as `types.py`, with `PartialDate` and `Period` as Pydantic models. A level-aware rule: the start's first day is not after the end's last day. Unit-test candidates: each level, mixed levels, an invalid month or day, start after end.
- A `period` facet kind in `vocab.py`:
  - add it to `FacetKind`;
  - `coerce_facet_value` delegates to `Period`;
  - `NODE_FACET_SCHEMA["event"]` uses `period` in place of the two facets;
  - the registry declares it the same way.
- The LLM event model gets one `period: Period | None`, and the prompt text follows. `pipeline.py:1349` copies `period` as its own facet.
- `Observation` and the catalyst test validate through `Period`. Their whole-month rule stays at their own use, as a check on a `Period`, and is not restated.
- The checks:
  - a `pyright` dev dependency and its config;
  - clear the 24 existing errors, or mark a line ignored with its reason where a fix is out of scope;
  - `.github/workflows/checks.yml` runs `uv sync --locked`, `pytest` and `pyright`;
  - `deploy.sh` asks `gh` for the commit's check runs and stops unless they succeeded.
- Update the contract (`docs/prototypes/demo-data-model.md:47`), `README.md` (Tests, Deploying), `docs/deploy.md` and `docs/prototypes/signal_data.py:71`.

### Allowed scope
- Reuse: the registry's facet-kind list and `coerce_facet_value` (`vocab.py:448`, `:614`), which already hold a structured kind (money). The existing deploy gate in `deploy.sh`. The existing test files as owners.
- Cheaper alternative:
  - Rejected: keep the two event facets and add only a pair check. That still leaves three definitions, and dated relationships would need a fourth pair.
  - Rejected: storing observation and test periods at month level (`2026-10`). That changes the thesis form, matching and stored values, which the claim doesn't need. Whole-month day pairs are already valid `Period`s at day level.
- Include: the shared-types module; the `period` kind; the event period facet and its LLM field and prompt; `Observation` and catalyst-test validation through `Period`; the two enforcement tests; pyright and its existing errors; the Actions workflow; the `deploy.sh` CI check; the docs above.
- Exclude/protect:
  - DB `CHECK`s and columns (a Proposal non-goal).
  - `Day`, `Money` and `Currency` (later, by the agreed order).
  - Relationship periods (dated relationships).
  - `event_date`, `as_of` and their `date` kind.
  - Thesis form inputs.
  - Production `ontology.db`.
  - No `--skip` for the CI check.

### Invariants changed
- `tests/test_pipeline.py:1866-1897` — today: an earnings event stores its period as two facets, `period_start` and `period_end`, each a separate ISO date. After: one `period` facet `{start, end}`, a `Period`. It is still not checked against the note's text.
- `tests/test_vocab.py:330-336`, `vocab.py:448` — today: facet kinds are `enum`, `number`, `date`, `text`, `list` and `money`. After: `period` is added, and every kind maps to a shared type.
- `docs/prototypes/demo-data-model.md:47` — today: optional `period_start` / `period_end` on earnings. After: an optional `period` on earnings.
- `README.md` "Tests (Offline)" and `docs/deploy.md:19` — today: deploy tests the commit locally. After: deploy also requires the commit's GitHub Actions checks, `pytest` and `pyright`, to have passed.

### Decisions required
- None.

## Proof

Candidate: `1ac0980 @ worktree/friendly-noether-ad48ca` (RED observed at HEAD `a6560c1`, whose `src/`, `tests/`, `deploy.sh` and `ontology_registry.json` are identical to `1ac0980`: `git diff --quiet 1ac0980 HEAD -- src tests deploy.sh ontology_registry.json` succeeded). Nothing under `src/` was changed. The orchestrator committed the witness files as the proof revision that follows `a6560c1`.

**Protected witness**
- `Period` is the one definition: it accepts dates at the note's level, including mixed levels, and rejects reversed or invalid periods. Witness: `tests/test_shared_types.py` (new, the owner the Frame named) / `test_period_accepts_dates_at_the_notes_level` (7 cases) and `test_period_rejects_a_reversed_or_invalid_period` (10 cases).
  - Defect and boundary: there is no shared types module, so a period is restated three ways with different rules. Boundary: the public `stock_ontology.types.Period` that every other module must import.
  - Assertion: `Period.model_validate({"start", "end"})` round-trips `2019`→`2024-03`, `2024-03-15`→`2024-03`, `2024-03`→`2024` and `2026-07-01`→`2026-09-30` as strings through `model_dump(mode="json")`. It raises `ValidationError` for:
    - an end before the start, at the same or mixed levels (`2024-03`→`2019`, `2024-04`→`2024-03-31`);
    - `2024-13`;
    - `2024-02-30`;
    - `Q3 2026`;
    - `2024-3`;
    - a timestamp.
  - Proves: the level-aware rule (the start's first day is not after the end's last day).
  - Limit: it does not prove that other modules use `Period`. The witnesses below cover that.
- A registry facet kind with no shared type fails before deployment. Witness: `tests/test_vocab.py` / `test_every_facet_kind_maps_to_a_shared_type`.
  - Defect and boundary: facet kinds are a closed list (`vocab.FacetKind`) that is mapped to no type. Boundary: the registry's facet kinds against the shared types module.
  - Assertion: `vocab.FACET_KIND_TYPES` exists, its keys equal `vocab.FACET_KINDS`, and `["period"] is stock_ontology.types.Period`.
  - Proves: adding a kind without a shared type fails pytest, and so fails Actions.
  - Limit: it names a new public mapping, `vocab.FACET_KIND_TYPES`, that Build must provide. It does not check what the non-period kinds map to.
- The `period` facet kind delegates to `Period`. Witness: `tests/test_vocab.py` / `test_period_facet_kind_is_the_shared_period`.
  - Defect and boundary: there is no `period` kind. Boundary: `vocab.coerce_facet_value`, the registry's single facet dispatcher.
  - Assertion: `"period" in FACET_KINDS`, and valid periods (mixed level, and day level) come back as `{start, end}`. `ValueError` is raised for a reversed period, `2024-13`, a start or an end alone, and a string.
  - Limit: none beyond coercion.
- The event period is one `period` facet, in code and in the shipped registry. Witness: `tests/test_vocab.py` / `test_event_period_is_one_period_facet_in_code_and_shipped_registry`.
  - Defect and boundary: the event declares `period_start` and `period_end` as two `date` facets. Boundary: the `ontology_registry.json` registry and `vocab.NODE_FACET_SCHEMA`.
  - Assertion: `NODE_FACET_SCHEMA["event"]["period"] == FacetSpec("period")`, and the shipped registry has `{"kind": "period", "required": False}`. Neither has `period_start` or `period_end`.
  - Limit: it does not cover the contract docs.
- No Pydantic model outside the shared module restates a period. Witness: `tests/test_vocab.py` / `test_no_model_outside_the_shared_types_module_restates_a_period`.
  - Defect and boundary: `models.ExtractedEvent` and `models.Observation` declare `period_start` and `period_end`. Boundary: every `stock_ontology.*` module, all imported through `pkgutil`.
  - Assertion: no `BaseModel` subclass outside `stock_ontology.types` has a `period_start` or `period_end` field. Today it lists those 2 models.
  - Limit:
    - It covers only Pydantic fields with those two names. The catalyst-test dict (`processing.TEST_FIELDS`) and DB columns are not models and are not caught.
    - A period restated under other names is not caught either.
- An extracted earnings event stores one `period` facet, and drops a reversed or partial period without failing the note. Witnesses:
  - `tests/test_pipeline.py` / `test_pipeline_stores_earnings_release_date_and_fiscal_period` (amended);
  - `tests/test_pipeline.py` / `test_pipeline_stores_an_earnings_event_without_a_reversed_or_partial_period` (new, 4 cases);
  - `tests/test_pipeline.py` / `test_pipeline_drops_a_date_the_note_does_not_state` (amended).
  - Defect and boundary: the LLM's `period` is ignored, and only the two-date shape is stored. Boundary: the fake LLM's `ExtractionResult.model_validate`, which is what real clients parse, through `IngestionPipeline`, into stored nodes.
  - Assertion:
    - A valid `period` is stored as `facets["period"] == {"start", "end"}` with no `period_start` or `period_end`.
    - A label period (`Q3 2026`) regenerates once, as a bad date does today.
    - When every attempt has a reversed period (same level or mixed) or only one end, the event is still stored with no error and with no period facet.
    - A month-level whole period on the same note is kept.
  - Limit:
    - The reversed and partial assertions pass vacuously on the current code. They are decisive only together with the valid-period control in the same test, which is RED.
    - Because the fake goes through `model_validate`, Build cannot make `ExtractedEvent.period` reject the whole extraction: a reversed period must be dropped, not raise.
    - It does not check a period against the note's text, which is unchanged by design.
- Actions runs the checks. Witness: `tests/test_deploy.py` / `test_actions_run_pytest_and_pyright_on_push_and_pull_request`.
  - Defect and boundary: there is no `.github/workflows`. Boundary: the GitHub Actions workflow file.
  - Assertion: some workflow under `.github/workflows/*.y*ml` triggers on `push` and `pull_request`, and runs `uv sync --locked`, `pytest` and `pyright`.
  - Limit: it is a text check, since PyYAML is not installed. It does not prove that GitHub runs it, or that it passes.
- Deploy refuses a commit whose checks did not pass. Witness: `tests/test_deploy.py` / `test_deploy_dry_run_refuses_a_commit_whose_checks_did_not_pass` (`[None]` and `[failure]`), plus the positive control `test_deploy_dry_run_accepts_a_commit_whose_checks_passed`.
  - Defect and boundary: `deploy.sh` asks GitHub nothing. Boundary: the `deploy.sh --dry-run --skip-tests` process. The test uses a local bare origin, and stand-in `gh` and `ssh` scripts on PATH.
  - Assertion: with no check run, or a `failure` conclusion, the exit is non-zero, no "would deploy" is printed, and `gh` was called. With `success`, the exit is 0 and "would deploy" is printed.
  - Limit:
    - The stand-in `gh` returns raw JSON for `gh api …/check-runs` (`{"total_count","check_runs":[{status,conclusion,head_sha}]}`) and for `gh run list` (`[{status,conclusion,headSha,…}]`). It ignores `--jq` and `--template`, so Build must parse that JSON itself.
    - It does not exercise the real GitHub API.
- Protected paths:
  - `tests/test_shared_types.py`
  - `tests/test_deploy.py`
  - in `tests/test_vocab.py`: the four tests above and `_shared_period`
  - in `tests/test_pipeline.py`: the three tests above
  - Existing guardrails that must stay green unchanged: `tests/test_worker.py:1252-1256` (part months are refused) and the observation and test-matching tests in `tests/test_observations.py` and `tests/test_web_research.py`.
- Protected revision: the proof commit that follows `a6560c1`, with these sha256 values:
  - `tests/test_shared_types.py` `85cf7b9b…10b7`
  - `tests/test_deploy.py` `abf28fbc…0655`
  - `tests/test_vocab.py` `d1da106b…a7`
  - `tests/test_pipeline.py` `e8b4ada0…316a`

**Red evidence**
- `uv run pytest -q -rfE tests/test_shared_types.py tests/test_deploy.py tests/test_vocab.py::test_every_facet_kind_maps_to_a_shared_type tests/test_vocab.py::test_period_facet_kind_is_the_shared_period tests/test_vocab.py::test_event_period_is_one_period_facet_in_code_and_shipped_registry tests/test_vocab.py::test_no_model_outside_the_shared_types_module_restates_a_period tests/test_pipeline.py::test_pipeline_stores_earnings_release_date_and_fiscal_period tests/test_pipeline.py::test_pipeline_stores_an_earnings_event_without_a_reversed_or_partial_period tests/test_pipeline.py::test_pipeline_drops_a_date_the_note_does_not_state -p no:cacheprovider` → 30 failed, 1 passed (the deploy positive control). Every failure is an `AssertionError` or `KeyError` for missing behavior, with no import or setup errors:
  - "no shared types module stock_ontology.types"
  - "vocab declares no FACET_KIND_TYPES"
  - `'period' not in FACET_KINDS`
  - restated models `models.ExtractedEvent` and `models.Observation`
  - stored `facets.get('period') is None` and `KeyError: 'period'`
  - "no GitHub Actions workflow"
  - deploy exit 0 with "would deploy 231cea0…" for a commit with no passing check run
- Collateral check: `uv run pytest -q tests/test_vocab.py tests/test_pipeline.py tests/test_architecture.py` → 10 failed, which are exactly the witnesses above, and 179 passed.
- The guardrail "`pyright` reports no errors" has no pytest witness. It is enforced by the workflow, and Build must show `uv run pyright` exiting 0. The baseline of 24 errors comes from the Frame and was not re-run here.

**Supporting test plan**
- `Period` level parsing and the first-day/last-day rule → Build: `tests/test_shared_types.py` (extend only with new cases); catches month/day bounds and leap years.
- `Observation` and the catalyst test validate through `Period` and keep the whole-month rule → Build: `tests/test_observations.py`, `tests/test_worker.py`; catches part months or reversed periods slipping through the new path.
- `tests/test_architecture.py` `MODULE_OF` must place the new `types` module, as `shared` or `ontology` → Build; catches a layer violation or an unassigned file.
- Contract and docs updates (`demo-data-model.md:47`, `README.md`, `docs/deploy.md`, `docs/prototypes/signal_data.py:71`) → Build; no test owner.

## Build

Candidate: `83c20f5 @ worktree/friendly-noether-ad48ca` (built as an uncommitted working tree on `bf24c0d`, then committed by the orchestrator without change). Paths are under `src/stock_ontology/` unless they start with a root folder.

### Files changed

- `types.py` (new): the shared types module. `PartialDate` is a `RootModel[str]` that accepts `YYYY`, `YYYY-MM` or `YYYY-MM-DD` and must be a real date. `Period` holds `{start, end}`, is frozen with `extra="forbid"`, and applies the level-aware rule: the start's first day is not after the end's last day. Satisfies the primary claim, "one `Period` model".
- `vocab.py`:
  - `period` added to `FacetKind`.
  - New `FACET_KIND_TYPES` maps each kind to its type, with `period` → `Period`. The non-period kinds map to plain builtins until `Day` and `Money` arrive.
  - `coerce_facet_value("period", …)` delegates to `Period` and returns `{start, end}`.
  - `NODE_FACET_SCHEMA["event"]` uses `period` in place of `period_start` and `period_end`.
- `ontology_registry.json`: the event facets `period_start` and `period_end` are replaced by `"period": {"kind": "period", "required": false}`.
- `models.py`:
  - `ExtractedEvent` has one field, `period: Annotated[Period | None, WrapValidator(_period_or_raw)]`. A value that isn't a `Period` is kept as given, so the registry facet check regenerates it, then drops it on the last attempt. This is what the Proof requires: a bad period must not reject the whole extraction.
  - `Observation.period: Period` replaces its two fields. A `field_validator` keeps the whole-month rule there, as a check on a `Period`.
  - A `mode="before"` validator reads a stored row's `period_start` and `period_end` columns into `period`. `row()` writes them back out as those columns. See Deviations.
- `pipeline.py`:
  - The event node copies `period` as one facet (`model_dump(mode="json")` for a `Period`, the raw value otherwise).
  - `REGENERATE_KINDS` gains `period`.
  - The observation dedupe key uses `Observation.row()`.
  - Pyright fixes: a `for … else: raise AssertionError` for the possibly-unbound variables, `company_ref` guarded before `dict.get`, and `text or ""`. Behavior is unchanged.
- `observations.py`: builds the `Observation` with `period=Period.model_validate(...)`. Pyright fix: an `n.amount is not None` guard. Callers already filter out a `None` amount, so behavior is unchanged.
- `db/storage.py`:
  - `insert_observation` writes `observation.row()`, so the DB columns are unchanged.
  - Pyright fix: `prior is not None` narrowing in `upsert_consensus_view`.
- `services/processing.py`: `_claim_test` validates the test's period through `Period`, then applies the existing whole-month rule with the same message. `TEST_FIELDS` and the columns are unchanged. Pyright fix: `float(value)` is guarded by `value is not None`.
- `llm/prompts.py`: the earnings instruction now asks for one `period` with `start` and `end` at the document's level.
- Pyright-only fixes, no behavior change:
  - `config.py`: `list[ProviderName]` annotations.
  - `llm/agent_model.py`: `list[ProviderName]` annotation.
  - `llm/providers/gemini.py`: `emb.values or ()`. Empty values already raise just above.
  - `repair.py`: `match is None or currency is None`.
  - `search.py`: `relation and clean(relation)`.
  - `web/app.py`: `getattr(..., "describe", None)` instead of `hasattr`.
  - `worker.py`: a typed `NodeType` tuple.
  - No `# pyright: ignore` was needed.
- `pyproject.toml` and `uv.lock`:
  - `uv add --dev pyright` added `pyright>=1.1.414`.
  - New `[tool.pyright]` config with `include = ["src"]`, `pythonVersion = "3.12"`.
- `.github/workflows/checks.yml` (new): runs on `push` and `pull_request` with `uv sync --locked`, `uv run pytest -q` and `uv run pyright`. It is a file only; nothing was pushed or run on GitHub.
- `deploy.sh`:
  - After the `origin/main` check, it asks `gh api repos/{owner}/{repo}/commits/<sha>/check-runs` for the commit's checks and parses the JSON with `python3`.
  - It stops when there are none, any are unfinished, or any didn't pass. There is no skip option.
  - The help header says so (help range now `2,12p`).
- `tests/test_architecture.py`: `MODULE_OF` places `types` in `ontology`, per the Proof's supporting test plan.
- `tests/test_observation_rules.py`: new unit test `test_an_observation_period_is_the_shared_period_in_whole_months`. It checks a row round-trip, and that a part month, a reversed period, month-level ends and a missing end are refused.
- `docs/prototypes/demo-data-model.md:47`: earnings now carries an optional `period` `{start, end}`.
- `README.md`:
  - The Deploying and Tests (Offline) sections cover pyright, Actions and the deploy check.
  - One constraint entry under Ingestion Constraints: declare a shared concept only in `stock_ontology.types`, with no model-level `period_start` / `period_end`, and every facet kind in `FACET_KIND_TYPES`. It has its Why and Guarded-by lines.
- `docs/deploy.md`: the everyday flow adds `pyright` and waiting for checks, and explains the `gh` check.
- `docs/prototypes/signal_data.py:71`: reads the event `period` dict and shows each end as a day, or as the stored year or month.

Protected witnesses: sha256 before and after Build are identical and match the Proof's prefixes. None were edited.
- `tests/test_shared_types.py` `85cf7b9b…10b7`
- `tests/test_deploy.py` `abf28fbc…0655`
- `tests/test_vocab.py` `d1da106b…a7`
- `tests/test_pipeline.py` `e8b4ada0…316a`

The orchestrator re-checked these after the commit.

### Unit evidence

- `uv run pytest -q -p no:cacheprovider tests/test_observation_rules.py::test_an_observation_period_is_the_shared_period_in_whole_months`, run against a `git archive bf24c0d src` copy — RED: `ModuleNotFoundError: No module named 'stock_ontology.types'`.
  - This test was written after the implementation. RED was observed afterwards, against the base source.
- `uv run pytest -q -p no:cacheprovider tests/test_observation_rules.py` — GREEN: 468 passed.

### Green evidence

- Decisive witness: the Proof's exact RED command — pass, 31 passed (the Proof had 30 failed, 1 passed).
- Guardrails: `uv run pytest -q -p no:cacheprovider tests/test_worker.py tests/test_observations.py tests/test_web_research.py tests/test_architecture.py` — pass, 259 passed.
- Gate: `uv run pytest -q -p no:cacheprovider` (whole suite) — pass, 1787 passed in 92s, exit 0.
- Gate: `uv run pyright` — exit 0, 0 errors (the baseline was 24).
- `uv run ruff check src tests docs/prototypes/signal_data.py` — all checks passed.

Not verified:
- The workflow running on GitHub.
- `deploy.sh` against the real GitHub API. It was exercised only through the offline witness with a stand-in `gh`.
- A live LLM's output for the new `period` schema.
- The production `ontology.db`, where stored earnings events still carry the old `period_start` / `period_end` facets. Resetting or migrating it is the human-owned step the Frame names.

### Intervention record

- None: no user-facing outcome to measure. This change adds definitions and gates.

### Deviations

- No scope expansion requested.
- For Audit to judge:
  1. `Observation` reads its stored row shape. The protected witness forbids `period_start` and `period_end` model fields. The protected guardrail `tests/test_web_research.py` must stay unchanged, and it constructs `Observation(period_start=…, period_end=…)`, as do `tests/test_db.py`, `tests/test_i18n.py` and `tests/test_repair.py`.
     - So `Observation` has a `mode="before"` validator that reads those row columns into `period`, and `row()` writes them back as the DB columns, which the Frame excludes from change.
     - It is a column mapping, not a second period definition. Validation goes only through `Period` plus the whole-month check.
  2. `ExtractedEvent.period` is annotated `Period | None` but keeps an invalid answer as given, through a `WrapValidator`.
     - The Proof requires that a reversed, partial or label period must not fail `ExtractionResult.model_validate`. It must regenerate through the registry's `period` facet check, then be dropped.
     - So the attribute can hold a raw value at runtime. The pipeline handles both cases.
  3. `FACET_KIND_TYPES` maps the non-period kinds to plain builtins (`str`, `float`, `list`, `dict`). `Day`, `Money` and `Currency` are excluded by the Frame. The witness checks only `period`.
  4. `[tool.pyright] include = ["src"]`. Without it, pyright also checks `tests/` and reports 460 errors, mostly structural test fakes. The Frame's baseline of 24 was `pyright src/stock_ontology`.

## Audit

Candidate: `83c20f5 @ worktree/friendly-noether-ad48ca` (branch `claude/friendly-noether-ad48ca`). HEAD `6561dc2` differs from it only in `docs/proposals/` (`git diff --quiet 83c20f5 HEAD -- . ':!docs/proposals'` succeeded), and the working tree was clean.

Independence: fresh-context. This context had seen only the ledger, the repository and the candidate diff. It did not frame, prove or build the candidate.

Primary-claim verdict: PROVED
- Evidence:
  - Protected witnesses are unchanged. sha256 of `tests/test_shared_types.py` (`85cf7b9b2a0c`), `tests/test_deploy.py` (`abf28fbc4021`), `tests/test_vocab.py` (`d1da106b7122`) and `tests/test_pipeline.py` (`e8b4ada0a068`) is the same at proof commit `bf24c0d` and candidate `83c20f5`, and matches the Proof's prefixes. `git diff --stat bf24c0d 83c20f5 -- tests` touches only `tests/test_architecture.py` (+1) and `tests/test_observation_rules.py` (+17).
  - RED, re-run by the auditor: the Proof's witness set run against a `git archive bf24c0d` copy (`PYTHONPATH=<copy>/src`, confirmed it imported the base source) gave 30 failed, 1 passed. That matches the Proof.
  - GREEN, re-run by the auditor: the same witness set on the candidate gave 31 passed.
  - The code matches the claim:
    - `src/stock_ontology/types.py` defines `PartialDate` (YYYY, YYYY-MM or YYYY-MM-DD, must be a real date) and a frozen `Period` with the rule that the start's first day is not after the end's last day.
    - `vocab.py` adds the `period` kind. `coerce_facet_value` delegates to `Period`, and `NODE_FACET_SCHEMA["event"]` and `ontology_registry.json` declare one `period` facet.
    - `ExtractedEvent.period`, `Observation.period` and `processing._claim_test` all validate through `Period`.
    - `.github/workflows/checks.yml` runs `uv sync --locked`, `pytest` and `pyright` on push and pull_request.
    - `deploy.sh` asks `gh api …/check-runs` and stops on none, pending or failed, with no skip option.
- Limit:
  - The enforcement test catches only Pydantic fields named `period_start` / `period_end`. The display dataclasses `ObservationGroup` and `PredictionTest` (`web/research/views.py:283`, `:427`) and the `TEST_FIELDS` dict still carry the two DB column names. They are not caught, and the Frame excludes DB columns.
  - "A kind with no shared type fails" is enforced only as "every kind has an entry in `FACET_KIND_TYPES`". Non-period kinds map to builtins (see Deviation 3).
  - `deploy.sh` was tested only against a stand-in `gh`. The workflow has never run on GitHub.

Guardrail verdicts:
- An observation's and a prediction test's stored period is unchanged (whole months as first and last days). Matching and the part-month refusal still hold. PROVED
  - Evidence:
    - The existing guardrails are byte-unchanged and green within the full suite: `tests/test_worker.py`, `tests/test_observations.py`, `tests/test_web_research.py`.
    - `Observation.row()` writes the same `period_start` / `period_end` columns, and `insert_observation` uses it.
    - `_claim_test` keeps the same message and the same `is_whole_months` check, now applied to a validated `Period`.
    - The new `tests/test_observation_rules.py::test_an_observation_period_is_the_shared_period_in_whole_months` covers the row round-trip and refusals.
  - Limit: no test checks rows already stored in a real database. The DB columns are unchanged by design.
- A note that gives only one end of a period stores no period. PROVED
  - Evidence: `tests/test_pipeline.py::test_pipeline_stores_an_earnings_event_without_a_reversed_or_partial_period` (protected, RED at base through its valid-period control, green now). `test_period_facet_kind_is_the_shared_period` covers a start or end alone raising `ValueError`.
  - Limit: the partial and reversed cases alone pass vacuously at base. They are decisive only together with the in-test control, as the Proof states.
- The offline suite stays green with no live LLM, and pyright reports no errors. PROVED
  - Evidence: `uv run pytest -q -p no:cacheprovider` gave 1787 passed in 92.46s, exit 0. `uv run pyright` gave 0 errors, 0 warnings, exit 0.
  - Limit: pyright checks `src/` only (Deviation 4). No pytest witness covers pyright; the workflow enforces it.

Scope and duty verdict: scope HELD; duties HELD
- Evidence on scope:
  - Every changed file is in Frame's Include list or Supporting obligations: the types module, the `period` kind, the registry, the LLM field and prompt, Observation and catalyst-test validation, pyright with its config and the 24 error fixes, the workflow, `deploy.sh`, `README.md`, `docs/deploy.md`, `demo-data-model.md:47`, `signal_data.py:71`, and `test_architecture.py` `MODULE_OF`.
  - The pyright-only edits (`config.py`, `agent_model.py`, `gemini.py`, `repair.py`, `search.py`, `web/app.py`, `worker.py`, `storage.py`, `pipeline.py`, `observations.py`, `processing.py`) are narrowings or annotations. The auditor read each diff: none changes behavior, except that `pipeline.py`'s `for … else` turns an unbound-name error on an unreachable path into an `AssertionError`.
  - Nothing touches the excluded items: DB `CHECK`s or columns, `Day` / `Money` / `Currency`, relationship periods, `event_date` / `as_of`, thesis form inputs, or `ontology.db`.
- Evidence on Invariants changed: each listed change was made.
  - Earnings stores one `period` facet (Proof-authored `test_pipeline.py` amendment).
  - `FacetKind` gains `period`.
  - `demo-data-model.md:47` is updated.
  - `README.md` Tests and Deploying, and `docs/deploy.md`, now describe the CI gate.
  - No unlisted README invariant or non-Proof test was changed. The Build added one new test, in `test_observation_rules.py`, which is a supporting test.
- Evidence on constraint capture: `README.md` Ingestion Constraints has a new entry ("Declare a shared concept once, in `stock_ontology.types`…") with `**Why:**` and `**Guarded by:**`. The tests it names exist and pass.
- Evidence on smallest build: the change reuses `FacetKind` / `coerce_facet_value` and the existing `deploy.sh` gate, as the Frame named. Neither rejected cheaper alternative was rebuilt.
- Limit: the scope judgment comes from reading the diff, not from a behavioral comparison of every pyright fix.

Judgment on the Build's Deviations:
1. **Observation reads the `period_start` / `period_end` row columns in a `mode="before"` validator, and `row()` writes them back: ACCEPTED.**
   - The protected `tests/test_web_research.py`, plus `test_db.py`, `test_i18n.py` and `test_repair.py`, build `Observation` from those names, and the Frame keeps the DB columns.
   - The validator only renames the keys into `period`. Validation goes through `Period` plus the whole-month `field_validator`, so it is a column mapping, not a second definition.
   - Residual: the constructor still accepts the old keyword names.
2. **`ExtractedEvent.period` keeps an invalid answer as given through a `WrapValidator`: ACCEPTED.**
   - The Proof's limit requires it: a reversed, partial or label period must not fail `ExtractionResult.model_validate`. It must regenerate through the `period` facet check, then be dropped.
   - The only consumer is `pipeline._build_event_node`. It handles both cases with `isinstance(ev.period, Period)` (grep for `.period` in `src` confirms).
   - Residual: the static type `Period | None` understates the runtime type, so pyright will not warn a future consumer.
3. **`FACET_KIND_TYPES` maps the non-period kinds to builtins: ACCEPTED, with a limit.**
   - The Frame defers `Day`, `Money` and `Currency`, and the witness checks only `period`.
   - It does mean "every kind maps to a shared type" holds only for `period` today. A new kind mapped to `str` would pass.
4. **`[tool.pyright] include = ["src"]`: ACCEPTED.**
   - The Frame's baseline and guardrail were `pyright src/stock_ontology`.
   - Tests are not in the Frame's pyright scope, and the workflow runs `uv run pyright`, which uses this config.

Test homes:
- `tests/test_architecture.py`: its existing `MODULE_OF` layer map, which owns placing each module. `types` is placed in `ontology`, as the Proof's supporting plan asked.
- `tests/test_observation_rules.py`: the existing owner of `Observation` and `read_observation` rule tests. The Proof suggested `test_observations.py`, but the rule-level unit test fits here. The Build observed it RED against a `bf24c0d` source copy, after writing it.

Full gates: PASS
- `uv run pytest -q -p no:cacheprovider`: 1787 passed, exit 0.
- `uv run pyright`: 0 errors, exit 0.
- `uv run ruff check src tests docs/prototypes/signal_data.py`: all checks passed.
- `uv lock --check`: lock is consistent.
- Proof witness set: 31 passed on the candidate, and 30 failed, 1 passed on the `bf24c0d` source.
- Limit: none of these was run on GitHub Actions, or with `deploy.sh` against the real `gh` API or a live LLM.

Residual risks:
- Production `ontology.db` still holds earnings events with `period_start` / `period_end` facets, which the registry no longer declares. Audit (`audit.py:910`, `out_of_vocabulary_node_facets`) and any re-upsert may flag or refuse them until the human-owned reset or migration happens. Deploying before that step is unverified.
- The first real Actions run may fail on something local-only, such as a test that depends on machine state, or `setup-uv` / Python version resolution. That would block every deploy. It fails safe, but it is unverified.
- `deploy.sh` treats all check runs on the commit as the gate, counting `skipped` as passing only when at least one run succeeded. Any third-party check added to the repository later would also gate deploys.
- Restatements outside Pydantic models (the `views.py` dataclasses, `TEST_FIELDS`, and the DB columns) are not caught by the enforcement test. Dated relationships should reuse `Period` without relying on that test to catch a restatement.
- The test-to-observation matching in `views.py:628-644` still compares raw column strings. It is unchanged and correct for whole-month pairs, but it does not use `Period`.

Recommendation: ACCEPT
Packet: no revision is required. The human-owned next steps stay separate and each needs its own authorization: push the branch and workflow, confirm the first Actions run passes, merge, reset or migrate the `ontology.db` event facets, then deploy. ACCEPT authorizes none of these.

## Revisions

None.
