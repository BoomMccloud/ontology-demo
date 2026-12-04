"""Offline tests for the Clippy module and its public web result."""

from __future__ import annotations

import json
import re
from html import unescape
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo
from web_support import DIM, FakeWebLLM, seed_web_db

from stock_ontology.config import Settings
from stock_ontology.web import create_app


def test_web_chat_endpoint_uses_only_agent_chat() -> None:
    import ast

    import stock_ontology.web.clippy.routes as web_app

    tree = ast.parse(Path(web_app.__file__).read_text(encoding="utf-8"))
    handlers = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "chat_endpoint"
    ]
    assert len(handlers) == 1
    handler = handlers[0]

    agent_names = {
        target.id
        for node in ast.walk(handler)
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Name)
        and node.value.func.id == "OntologyAgent"
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    assert agent_names, "chat_endpoint must construct an OntologyAgent"

    attrs = {
        node.attr
        for node in ast.walk(handler)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id in agent_names
    }
    assert attrs == {"chat"}

    # The agent object is used only as the receiver of `.chat`, never passed or read otherwise.
    chat_receivers = {
        id(node.value)
        for node in ast.walk(handler)
        if isinstance(node, ast.Attribute) and node.attr == "chat"
    }
    other_uses = [
        node.lineno
        for node in ast.walk(handler)
        if isinstance(node, ast.Name)
        and node.id in agent_names
        and isinstance(node.ctx, ast.Load)
        and id(node) not in chat_receivers
    ]
    assert other_uses == []


_GRAPH_TOOL = "generate_relationship_graph"
_GRAPH_QUESTION = "How does the Blackwell rack ramp connect to TSMC?"
_GRAPH_REPLY = "The ramp relates to NVIDIA. An invented competitor appears only in this reply."
_SOURCE_FILE = "NVDA/2026-10-15_q3.md"
_SOURCE_TEXT = "Source note for the quarter's shipment plan."


class _RelationshipGraphModel(FakeWebLLM):
    def respond(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        self.seen_system_instructions.append(info.instructions or "")
        last = next(message for message in reversed(messages) if isinstance(message, ModelRequest)).parts[-1]
        if isinstance(last, UserPromptPart):
            if last.content == "Thanks":
                return ModelResponse(parts=[TextPart("You're welcome.")])
            if _GRAPH_TOOL not in {tool.name for tool in info.function_tools}:
                return ModelResponse(parts=[TextPart("The graph tool is unavailable.")])
            root = "ent_tsmc" if last.content == _GRAPH_QUESTION else "ent_missing"
            return ModelResponse(parts=[ToolCallPart(_GRAPH_TOOL, {
                "start_node_id": root,
                "focus_node_ids": ["evt_q3"],
            })])
        if isinstance(last, ToolReturnPart) and last.tool_name == _GRAPH_TOOL:
            reply = "There is no stored record for that company." if last.content.get("error") else _GRAPH_REPLY
            return ModelResponse(parts=[TextPart(reply)])
        return ModelResponse(parts=[TextPart("I couldn't retrieve a path.")])


@pytest.fixture
def relationship_graph_client(tmp_path: Path) -> tuple[TestClient, _RelationshipGraphModel]:
    db_path = tmp_path / "graph.db"
    seed_web_db(db_path)
    note = tmp_path / _SOURCE_FILE
    note.parent.mkdir()
    note.write_text(f"# Blackwell Rack Ramp\n\n{_SOURCE_TEXT}\n", encoding="utf-8")
    settings = Settings(db_path=db_path, embedding_dim=DIM, data_dir=tmp_path)
    llm = _RelationshipGraphModel()
    return TestClient(create_app(settings, llm=llm, agent_model=llm.model)), llm


def _graph_edges(graph: dict[str, Any]) -> set[tuple[str, str, str]]:
    return {(edge["from_id"], edge["relation"], edge["to_id"]) for edge in graph["edges"]}


def _assert_source_opens(client: TestClient, href: str) -> None:
    url = urlsplit(href)
    assert (url.scheme, url.netloc, url.path) == ("", "", "/catalog")
    assert parse_qs(url.query)["file"] == [_SOURCE_FILE]
    note = client.get(href)
    assert note.status_code == 200
    assert _SOURCE_TEXT in unescape(note.text)


def test_clippy_returns_only_the_current_questions_stored_relationship_path(
    relationship_graph_client: tuple[TestClient, _RelationshipGraphModel],
) -> None:
    client, _ = relationship_graph_client

    def chat(message: str, *, session_id: str | None = None) -> dict[str, Any]:
        response = client.post("/api/chat", json={"message": message, "session_id": session_id})
        assert response.status_code == 200, response.text
        return response.json()

    first = chat(_GRAPH_QUESTION)
    assert first["reply"] == _GRAPH_REPLY
    assert first["tools_used"] == [_GRAPH_TOOL]
    graph = first.get("graph")
    assert graph is not None, "Clippy's answer must carry the graph from the current tool call"
    assert graph["root_id"] == "ent_tsmc"
    assert {(node["id"], node["name"], node["node_type"]) for node in graph["nodes"]} == {
        ("ent_tsmc", "TSMC", "entity"),
        ("ent_nvda", "NVIDIA", "entity"),
        ("evt_q3", "Blackwell Rack Ramp", "event"),
    }
    assert _graph_edges(graph) == {
        ("ent_nvda", "BUY", "ent_tsmc"),
        ("evt_q3", "RELATES_TO", "ent_nvda"),
    }
    source_links = {node["id"]: node["source_href"] for node in graph["nodes"] if node.get("source_href")}
    assert set(source_links) == {"evt_q3"}
    _assert_source_opens(client, source_links["evt_q3"])

    session_id = first["session_id"]
    ordinary = chat("Thanks", session_id=session_id)
    assert ordinary["reply"] == "You're welcome."
    assert ordinary["tools_used"] == []
    assert ordinary.get("graph") is None

    assert chat(_GRAPH_QUESTION, session_id=session_id).get("graph") is not None
    failed = chat("Draw a path from the missing company.", session_id=session_id)
    assert failed["reply"] == "There is no stored record for that company."
    assert failed["tools_used"] == [_GRAPH_TOOL]
    assert failed.get("graph") is None


def test_company_relationship_graph_loads_without_clippy(
    relationship_graph_client: tuple[TestClient, _RelationshipGraphModel],
) -> None:
    client, llm = relationship_graph_client
    company = client.get("/entity/ent_nvda")
    assert company.status_code == 200
    assert llm.seen_system_instructions == []
    data = re.search(r'<script\b[^>]*\bid="company-relationship-graph-data"[^>]*>(.*?)</script>', company.text, re.DOTALL)
    assert data is not None, "A direct company request must carry data for the standalone graph"
    graph = json.loads(data[1])
    assert graph["root_id"] == "ent_nvda"
    assert _graph_edges(graph) >= {("evt_q3", "RELATES_TO", "ent_nvda"), ("ent_nvda", "BUY", "ent_tsmc")}
    event = next(node for node in graph["nodes"] if node["id"] == "evt_q3")
    assert event["name"] == "Blackwell Rack Ramp"
    _assert_source_opens(client, event["source_href"])

    ask = client.get("/ask")
    assert ask.status_code == 200
    shared_renderer = "/static/relationship_graph.js"
    assert f'src="{shared_renderer}"' in company.text
    assert f'src="{shared_renderer}"' in ask.text
    assert client.get(shared_renderer).status_code == 200
