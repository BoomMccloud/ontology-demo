# Agent

The read-only portfolio manager (PM) query agent. It answers questions by
calling tools over the graph.

## Files

- `src/stock_ontology/agent.py`
- `src/stock_ontology/llm/agent_model.py` builds the agent's Pydantic AI
  models from the configured chat chain (`GoogleModel`, `OpenAIChatModel`,
  `AnthropicModel`) and the `AgentModelChain` that orders cooled providers last.

## How it works

`OntologyAgent(db, llm, *, model, model_settings=None, language, data_dir=None)`
refuses to start unless `db.read_only` is true. `model` is any Pydantic AI
`Model`; the agent runs it with `instructions=build_agent_system_prompt(language)`
and `model_settings` on every request. `llm` is only used to embed tool queries.
`data_dir` is the research notes directory that `search_notes` greps. There are
two ways to call it:

- `chat(message, history=())` returns a `ChatTurn`, a frozen dataclass with
  `reply`, `history`, `tools_used` (this turn only), `provider`, `model`,
  `fallback_used`, and an optional `graph` from the current turn. Use it when
  the caller keeps its own sessions. `history` is
  opaque: store it and pass it back to the next `chat()` call unchanged.
- `ask(message, max_rounds=8)` returns the reply text and keeps history inside
  the agent until `reset()`. The CLI uses this.

`provider` and `model` come from the run's last `ModelResponse`
(`provider_name`, `model_name`). `fallback_used` is true when a response came
from a model other than the configured primary (the first provider in the
chain), or carries failed attempts.

Other attributes (`messages`, `tool_trace`, `last_provider`, `last_model`,
`last_fallback_used`) are internal and may change.

Tools exposed to the model (`TOOL_SCHEMAS`):

- `search_nodes`: the shared entity-first search in [search.md](search.md),
  with a `match_reason` on each result.
- `search_notes`: greps the research notes for a literal phrase and returns
  `passages` (`file`, `line`, `text`). It needs `data_dir`.
- `get_entity_overview`: one company with its consensus, themes, and links.
- `query_entity_signals`: events and views for a company, filtered by category.
- `find_theme_companies`: companies exposed to a theme.
- `get_node_details`: one node by id.
- `traverse_graph`: breadth-first walk from a node.
- `list_catalog`: counts and top nodes, for orientation.

Clippy supplies `GraphQueries.relationship_graph` when it constructs the agent. The agent then
registers `generate_relationship_graph` as a tool, with optional focus on specific stored records.
A successful call supplies the current turn's `graph` alongside the reply. The company page uses
the same query and browser renderer.

Each tool calls an `OntologyDB` query, the shared graph query, or the shared search. The web chat
shows the names of the tools called during the turn.

`build_agent_system_prompt(language)` adds a reply-language instruction. The
graph's own text stays in its original language.

## Depends on

[storage.md](storage.md) (read-only), [ontology.md](ontology.md),
[llm.md](llm.md), [search.md](search.md), and i18n from [shared.md](shared.md).

## Used by

The CLI (`ask`, `chat`, through `ask()`/`reset()`) and the web app
(`/api/chat`, through `chat()`). Both build one `AgentModelChain` with
`build_agent_models(settings)` and pass `for_turn()` as each turn's `model`.

## Tests

`tests/test_agent.py`, `tests/test_i18n.py`, and parts of
`tests/test_llm_router.py` and `tests/test_dashscope.py`. Agent tests use
Pydantic AI `FunctionModel` fakes.
