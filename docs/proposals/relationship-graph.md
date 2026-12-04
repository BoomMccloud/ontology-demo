---
proposal_id: "relationship-graph"
state: ACCEPTED
witness: independent
candidate: "8db6f90 @ stock_ontology main, manifest 54f5b87768818cc6a2a8041796059747c130808ad664c722c2c2c7c2d96305db"
---

# Proposal: Reusable relationship graph

## Proposal

Approved to proceed on 2026-12-04 with the component and tool requirements below.

### Intent

A PM can ask Clippy a research question and see a graph alongside the answer. The graph shows the relevant records, how they connect, and the source notes the PM can open to check the answer. Other screens can display the same graph component independently of Ask Clippy.

### Tentative primary claim

A PM can see and inspect relationship paths in the same graph component both from an Ask Clippy answer and directly from another research screen.

### Why now

The “Ask the Graph” reference shows the answer and its relationship paths together. The requester wants that experience in Ask Clippy and wants the graph to be available elsewhere in Ontalpha.

### Known constraints

- Ask Clippy can generate a graph scoped to the question.
- The graph is an independent component that other screens can use without opening or invoking Ask Clippy.
- A shared component generates the graph. A Clippy tool calls that component, and the tool is registered so Clippy can invoke it.

### Non-goals

None stated.

### Open choices

The first standalone placement and layout were proposed as the company page and labeled paths. Release sequencing is open.

## Frame

Candidate: `8db6f90 @ stock_ontology main, tracked source and tests at HEAD`. Existing edits in architecture and prototypes are outside the candidate scope.

### Verified reality

- `.venv/bin/python -m pytest -q tests/test_agent.py tests/test_web_clippy.py tests/test_web_research.py tests/test_web_navigation.py` passed all 82 tests before implementation. Log at `/tmp/relationship-graph-baseline.log`. These tests establish the existing behavior of the affected entry points.
- `services/graph.py::GraphQueries` already owns shared read-only queries. `db/storage.py::OntologyDB.traverse_bfs` returns stored IDs and canonical edge directions. Its neighborhood is traversal data and does not supply the display component.
- `agent.py::TOOL_SCHEMAS`, `execute_tool`, and `_ontology_toolset` register and dispatch model tools. `chat` returns one public `ChatTurn`. The existing traversal tool supplies data to the model without producing a graph for the browser.
- `web/clippy/routes.py::chat_endpoint` returns the current turn's reply and tool names. The company page renders through `web/research/views.py::build_entity_context`. Each can pass a graph to the same renderer.

### Final primary claim

- A PM can view a question-scoped graph next to a Clippy answer and open the same graph component on the company page without a chat turn. Displayed paths use stored edge directions and provide source references when available.

### Routing

- Witness: `independent`.
- Why: the graph crosses the graph service, agent tool, public chat result, and browser boundaries.
- Human-owned irreversible action: merge or deploy the candidate.

### Decisive witness

- Layer: offline web integration, driving the registered tool with a fake model and opening the company page directly.
- Permanent owner: `tests/test_web_clippy.py`.
- Witness: seed a known relationship path and source. The model sees the registered tool and calls it. `/api/chat` returns the stored nodes and directed edges. A direct company request offers the same graph data to the shared renderer without calling the model. An ordinary reply or failed graph call does not redisplay a previous turn's graph.

### Guardrail claims

- A graph can only show stored nodes and relationships with their recorded directions. The browser's result carries source references from the records and cannot manufacture evidence from the assistant's prose.
- A normal chat reply still works without a graph, and opening the company page does not invoke Clippy.

### Supporting obligations

- Add a bounded graph query to `GraphQueries`, reusing `traverse_bfs`. Allow the tool to supply a root and the IDs that focus the question, and show only connected paths. Keep display data limited to IDs, names, types, directed relationships, and available source references.
- Register `generate_relationship_graph` with Clippy. Expose its successful output through the current public chat turn and the chat response while preserving the original reply, history and tool names.
- The tool takes `start_node_id` and can take `focus_node_ids`. The two browser entry points receive a `graph` with `root_id`, `nodes`, and `edges`. Each node carries its `id`, and each edge carries `from_id`, `to_id`, and `relation`. A node can carry a `source_href` when its source note can be opened. The company template supplies the graph as JSON to the shared renderer.
- Reuse one browser renderer for both hosts. Render user-facing labels through the locale catalog, and provide an empty state for a requested graph with no paths.

### Allowed scope

- Reuse: `GraphQueries`, `traverse_bfs`, the agent tool registry and chat turn, company presentation models, and the existing web Clippy and research tests.
- Cheaper alternative: rendering traversal from chat alone would leave the company page without independent graph generation and would make the graph depend on a chat turn.
- Include: `services/graph.py`, `agent.py`, `web/clippy/routes.py`, `web/research/views.py`, `web/shared.py`, the entity and base templates, one shared browser renderer, Clippy's browser adapter, shared styles and locale labels. Tests can extend `tests/test_web_clippy.py`, `tests/test_agent.py`, and `tests/test_web_research.py`. Agent documentation and the README may describe the public result and durable constraints.
- Exclude/protect: storage and registry schema, record writes, live feeds, causal scores, unrelated working-tree changes, and the existing boundary that the web route accesses only the public chat method and its result.

### Invariants changed

- `tests/test_agent.py` public `ChatTurn` field witness, and its field list in `README.md`. The original fields remain and the public result adds an optional graph for the current turn. The route's public-method-only boundary still applies.
- `tests/test_web.py::test_web_clean_reader_pages_no_db_ids_plumbing_or_italic_markers` strips HTML tags to approximate displayed text. Exclude inert script bodies too, so the assertion still checks what readers can see when the graph's stored IDs are embedded as JSON.

### Decisions required

None. The company page and labeled paths are the proposed first placements in the approved draft. Both are included in the reversible candidate. External release sequencing is outside this candidate.

## Proof

Candidate: `8db6f908691d04153e04bb68d2f75e04e8806968 @ stock_ontology main`, with unchanged production source and the witnesses below.

**Protected witness**

- Question-scoped Clippy graph and turn isolation in `tests/test_web_clippy.py` / `test_clippy_returns_only_the_current_questions_stored_relationship_path`.
  - Defect and boundary. The model cannot request a display graph through Clippy’s registered tools, and the chat response has no graph for the browser.
  - Assertion. The registered tool produces exactly the three stored records on the focused path and the two canonical directed relationships alongside the original reply. The only source link opens the seeded note. A plain reply and a failed graph request each omit the graph after a successful graph turn in the same session. This covers the public chat result for the seeded path and leaves browser rendering for Audit.
- Standalone company graph in `tests/test_web_clippy.py` / `test_company_relationship_graph_loads_without_clippy`.
  - Defect and boundary. A direct company request supplies no relationship graph to the browser.
  - Assertion. The company page opens without invoking the model and supplies graph JSON containing the stored relationships and a link that opens the source note. The company and Ask pages both load the same renderer asset. This covers page delivery and renderer wiring. It leaves JavaScript execution for Audit.
- Protected path is `tests/test_web_clippy.py`.
- Protected revision is Git blob `2ca1e51a1f41cb3586b68d156d112d6746e65f28`. Retrievable copy is `/tmp/relationship-graph-protected-test-web-clippy.py`.

**Red evidence**

- `.venv/bin/python -m pytest -q tests/test_web_clippy.py -k relationship` → two expected failures. The fake model reports that the graph tool is unavailable, and the direct company page lacks the graph JSON. Log is `/tmp/relationship-graph-proof-red.log`.
- The existing public-method-only route test passed separately. Ruff and `git diff --check` passed. The fixture check confirmed both canonical relationships and opened the source note through the existing catalog.

**Supporting test plan**

- Use `tests/test_agent.py` to verify that the public `ChatTurn` adds an optional graph and preserves its existing fields.
- Use the existing research and navigation tests to verify company-page presentation and shell behavior. Execute the shared renderer in a browser during Audit to verify both placements, displayed directions, source links, and the empty state.

## Build

Candidate: `8db6f90 @ stock_ontology main, manifest 54f5b87768818cc6a2a8041796059747c130808ad664c722c2c2c7c2d96305db`. The manifest is at `/tmp/relationship-graph-r1-candidate.sha256`.

### Files changed

- `src/stock_ontology/services/graph.py` builds bounded paths from stored relationships with optional focus IDs.
- `src/stock_ontology/agent.py` registers `generate_relationship_graph` when the caller supplies the generator and returns the current turn's graph through `ChatTurn`. `src/stock_ontology/web/clippy/routes.py` supplies the shared graph query. The agent retains its dependency boundary.
- `src/stock_ontology/web/shared.py` prepares the browser model and safe source links for chat and the company page. `web/research/views.py` supplies the company graph directly.
- `src/stock_ontology/web/static/relationship_graph.js`, `clippy.js`, `library.css`, the base and entity templates, and the six locale catalogs mount one shared renderer in both places.
- `tests/test_agent.py` pins the optional result field. `tests/test_web.py` keeps the reader assertion on visible text by excluding script data. `tests/test_web_clippy.py` is the protected Proof revision `2ca1e51a1f41cb3586b68d156d112d6746e65f28`.
- `README.md` and `docs/architecture/agent.md` document the public result and the shared-query and current-turn constraints.

### Unit evidence

- `.venv/bin/python -m pytest -q tests/test_agent.py -k immutable_turn_contract` was RED for the missing `graph` field. Log at `/tmp/relationship-graph-unit-red.log`. The same witness passed as part of the full suite.

### Green evidence

- `.venv/bin/python -m pytest -q` passed all 1,846 tests. Log at `/tmp/relationship-graph-r1-full.log`.
- `.venv/bin/python -m pytest -q tests/test_web_clippy.py` passed both protected witnesses and the existing public chat boundary test. Log at `/tmp/relationship-graph-r1-witness.log`.
- `.venv/bin/pyright --pythonpath .venv/bin/python` passed with zero errors or warnings. Log at `/tmp/relationship-graph-r1-pyright.log`.
- `sh /tmp/relationship-graph-browser-smoke.sh` ran the real shared renderer and Clippy JavaScript in Chromium using local fixture responses. Both placements, directed arrows, the source link, and the empty state rendered. Log at `/tmp/relationship-graph-r1-browser.log`.
- `node --check src/stock_ontology/web/static/relationship_graph.js`, `node --check src/stock_ontology/web/static/clippy.js`, and `git diff --check` passed. Ruff passed for the touched graph modules and tests.

### Intervention record

- None. Verification used local fixtures and did not measure production use.

### Deviations

- None.

## Audit

Candidate: `8db6f90 @ stock_ontology main, manifest 54f5b87768818cc6a2a8041796059747c130808ad664c722c2c2c7c2d96305db`

Independence: fresh-context — the auditor reviewed the prior candidate and authored neither revision nor the protected witnesses.

Primary-claim verdict: PROVED — Both protected tests in `tests/test_web_clippy.py` passed on the revision. The prior audit independently reproduced their expected failures on base `8db6f90`. `sh /tmp/relationship-graph-browser-smoke.sh` rendered the shared component beside the Clippy reply and on the standalone company page, including the empty state. The browser check used local fixture responses.

Guardrail verdicts:

- Stored records, directions and source references: PROVED — The protected Clippy test matched exactly the seeded nodes and directed edges, excluded an invented record from the assistant’s prose, and opened the note. The company test also opened the note. Chromium rendered both arrow directions. The evidence covers the seeded relationship types.
- Ordinary replies and standalone company access: PROVED — The protected tests showed that ordinary replies and failed tool calls omitted the previous turn’s graph, and that a direct company request made no model calls. The evidence covers sequential turns with a fake model.

Scope and duty verdict: scope HELD, duties HELD — All 21 manifest entries verified. R1 changed only the `RelationshipPath` construction in `src/stock_ontology/services/graph.py` and clarified conditional tool registration in `docs/architecture/agent.md`. The README constraint and public chat boundary remain covered. The protected witness matched `2ca1e51a1f41cb3586b68d156d112d6746e65f28` byte for byte against the retrievable Proof copy. Unrelated working-tree edits were outside the audited snapshot.

Test homes: `tests/test_web_clippy.py` owns the protected web integration witnesses and public chat boundary. `tests/test_agent.py` owns the `ChatTurn` contract. `tests/test_web.py` owns the visible reader-text assertion.

Full gates: PASS — `.venv/bin/python -m pytest -q` passed all 1,846 tests on a clean base archive overlaid with the verified R1 manifest. `uv run --offline --no-sync pyright` passed with zero errors and warnings, and Pyright also passed against the isolated snapshot. The nine targeted regressions, Chromium smoke, both `node --check` commands, Ruff on the affected Python files, `uv lock --check --offline`, and `git diff --check` passed. The checks used local dependencies and offline fixtures.

Residual risks:

- The bounded traversal can omit focused records outside the inspected neighborhood. The witnesses exercise a small graph, and live-provider tool selection remains unverified.

Recommendation: ACCEPT

Packet: Record the accepted verdict for manifest `54f5b87768818cc6a2a8041796059747c130808ad664c722c2c2c7c2d96305db` in the proposal ledger and close R1 with the passing re-audit.

## Revisions

### R1 — 2026-12-04 — Required Pyright gate rejects the graph path type

- Verdict: REVISE. The sliced path comprehension inferred `list[dict[str, Unknown]]` instead of `list[RelationshipPath]` on candidate `92a1281b`.
- Changed: `src/stock_ontology/services/graph.py` uses the `RelationshipPath` constructor for the sliced list. `docs/architecture/agent.md` records conditional graph tool registration.
- Re-audit: ACCEPT for candidate `54f5b87`. Pyright reported zero errors, all 1,846 offline tests passed, and the Chromium smoke check passed.
