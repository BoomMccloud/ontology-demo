"""Offline operator workflows spanning audit, publication, and database adoption."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

import pytest
from typer.testing import CliRunner

from stock_ontology.cli import app
from stock_ontology.db import OntologyDB
from stock_ontology.models import Edge, Node
from stock_ontology.registry import (
    CompanySpec,
    EdgeRuleError,
    FiscalYearEntry,
    FacetSchemaError,
    OntologyRegistry,
    RelationSpec,
    create_minimal_registry,
    fiscal_year_problems,
    load_registry,
    save_registry,
)


def _seed_workspace(tmp_path: Path) -> tuple[Path, Path, list[str]]:
    db_path = tmp_path / "test.db"
    registry_path = tmp_path / "ontology_registry.json"
    registry = create_minimal_registry()
    save_registry(registry, registry_path)

    with OntologyDB(db_path, registry=registry) as db:
        for name, ticker in [("Apple", "AAPL"), ("AMD", "AMD")]:
            db.upsert_node(Node(
                id=ticker,
                node_type="entity",
                name=name,
                summary=f"Research subject {name}.",
                facets={"entity_type": "company", "ticker": ticker, "sector": "Technology"},
            ))
        db.insert_pending_edge(Edge(
            id="pending-collaboration",
            from_id="AAPL",
            to_id="AMD",
            relation="COLLABORATES_WITH",
            facets={"basis": "extracted"},
        ))
    return db_path, registry_path, ["--db", str(db_path), "--registry", str(registry_path)]


def _graph_state(db_path: Path) -> tuple[list[str], str | None, str | None]:
    """Graph rows, the applied registry revision, and the facet stamp; job bookkeeping excluded."""
    with OntologyDB(db_path, read_only=True) as db:
        return (
            db.registry_rollout_rows(),
            db.get_metadata("applied_registry_revision"),
            db.get_metadata("registry_version"),
        )


def _registry_status(runner: CliRunner, options: list[str]) -> dict:
    result = runner.invoke(app, ["audit", *options, "--no-sync-suggestions", "--json"])
    assert result.exit_code == 0, result.output
    return json.loads(result.output)["registry"]


def test_audit_writes_proposals_without_changing_official_registry(tmp_path: Path) -> None:
    db_path, registry_path, options = _seed_workspace(tmp_path)
    original_registry = registry_path.read_bytes()
    original_database = db_path.read_bytes()

    result = CliRunner().invoke(app, ["audit", *options, "--sync-suggestions"])

    assert result.exit_code == 0, result.output
    assert registry_path.read_bytes() == original_registry
    assert db_path.read_bytes() == original_database
    proposals = json.loads(registry_path.with_suffix(".suggestions.json").read_text(encoding="utf-8"))
    assert "AMD" in json.dumps(proposals)
    assert "COLLABORATES_WITH" in json.dumps(proposals)


def test_publish_and_apply_require_separate_interactive_decisions(tmp_path: Path) -> None:
    db_path, registry_path, options = _seed_workspace(tmp_path)
    runner = CliRunner()
    initial = load_registry(registry_path)
    proposed = initial.model_copy(deep=True)
    proposed.version += 1
    proposed.companies.append(CompanySpec(name="AMD", ticker="AMD", fiscal_year=[FiscalYearEntry(year_end_month=12)]))
    proposed.relations.append(RelationSpec(
        name="COLLABORATES_WITH",
        from_types=["entity:company"],
        to_types=["entity:company"],
    ))
    assert proposed.schema_stamp() == initial.schema_stamp()
    proposal_path = tmp_path / "proposal.json"
    save_registry(proposed, proposal_path)

    bootstrap = runner.invoke(app, ["registry-apply", *options], input="y\n")
    assert bootstrap.exit_code == 0, bootstrap.output
    status = _registry_status(runner, options)
    assert status["applied_version"] == initial.version
    assert status["published_version"] == initial.version
    applied_database = db_path.read_bytes()
    official_bytes = registry_path.read_bytes()

    publication = ["registry-publish", str(proposal_path), *options]
    declined = runner.invoke(app, publication, input="n\n")
    assert "COLLABORATES_WITH" in declined.output
    assert registry_path.read_bytes() == official_bytes
    assert db_path.read_bytes() == applied_database

    applied_graph = _graph_state(db_path)
    accepted = runner.invoke(app, publication, input="y\n")
    assert accepted.exit_code == 0, accepted.output
    assert load_registry(registry_path).version == proposed.version
    # A confirmed publish runs as a worker job: only job bookkeeping may change in the database.
    assert _graph_state(db_path) == applied_graph
    with OntologyDB(db_path, read_only=True) as db:
        assert [job.state for job in db.jobs.list(kind="registry.publish")] == ["succeeded"]
    status = _registry_status(runner, options)
    assert status["published_version"] == proposed.version
    assert status["applied_version"] == initial.version
    with OntologyDB(db_path, registry=load_registry(registry_path)) as db:
        assert db.registry.resolve_company("AMD") is None

    declined = runner.invoke(app, ["registry-apply", *options], input="n\n")
    assert "COLLABORATES_WITH" in declined.output
    assert load_registry(registry_path).version == proposed.version
    assert _graph_state(db_path) == applied_graph
    assert _registry_status(runner, options)["applied_version"] == initial.version

    accepted = runner.invoke(app, ["registry-apply", *options], input="y\n")
    assert accepted.exit_code == 0, accepted.output
    assert _registry_status(runner, options)["applied_version"] == proposed.version
    with OntologyDB(db_path, read_only=True) as db:
        assert [edge["relation"] for edge in db.list_edges_with_endpoints()] == ["COLLABORATES_WITH"]
        assert db.list_pending_edges_with_endpoints() == []
    with OntologyDB(db_path, registry=load_registry(registry_path)) as db:
        assert db.registry.resolve_company("AMD") is not None


def test_writable_open_does_not_migrate_to_candidate_registry(tmp_path: Path) -> None:
    db_path, registry_path, _ = _seed_workspace(tmp_path)
    applied = load_registry(registry_path)
    candidate = applied.model_copy(deep=True)
    candidate.facet_schema["node"]["view"]["priority"] = {"kind": "number", "required": False}
    with OntologyDB(db_path, registry=applied) as db:
        db.upsert_node(Node(
            id="note-view",
            node_type="view",
            name="Analyst view",
            summary="Test fixture for a facet type change.",
            facets={"view_type": "analyst_report", "priority": "8"},
        ))
    try:
        with OntologyDB(db_path, registry=candidate):
            pass
    except FacetSchemaError:
        pass
    with OntologyDB(db_path, read_only=True) as db:
        view = db.get_node("note-view")
        assert view is not None
        assert view.facets["priority"] == "8"


def test_incompatible_rollout_preserves_applied_registry_and_graph(tmp_path: Path) -> None:
    db_path, registry_path, options = _seed_workspace(tmp_path)
    runner = CliRunner()
    bootstrap = runner.invoke(app, ["registry-apply", *options], input="y\n")
    assert bootstrap.exit_code == 0, bootstrap.output
    initial = load_registry(registry_path)
    proposed = initial.model_copy(deep=True)
    proposed.version += 1
    proposed.facet_schema["node"].setdefault("entity:company", {})["required_identifier"] = {
        "kind": "text",
        "required": True,
    }
    proposal_path = tmp_path / "proposal.json"
    save_registry(proposed, proposal_path)
    publication = runner.invoke(app, ["registry-publish", str(proposal_path), *options], input="y\n")
    assert publication.exit_code == 0, publication.output
    before = db_path.read_bytes()

    rollout = runner.invoke(app, ["registry-apply", *options], input="y\n")

    assert rollout.exit_code != 0, rollout.output
    assert "required_identifier" in rollout.output
    assert db_path.read_bytes() == before
    status = _registry_status(runner, options)
    assert status["published_version"] == proposed.version
    assert status["applied_version"] == initial.version


def test_registry_service_reads_the_applied_registry_not_the_published_file(tmp_path: Path) -> None:
    from stock_ontology.config import Settings
    from stock_ontology.services import RegistryService

    db_path, registry_path, options = _seed_workspace(tmp_path)
    applied = load_registry(registry_path)
    assert CliRunner().invoke(app, ["registry-apply", *options], input="y\n").exit_code == 0
    published = applied.model_copy(deep=True)
    published.version += 1
    published.companies.append(CompanySpec(name="AMD", ticker="AMD", fiscal_year=[FiscalYearEntry(year_end_month=12)]))
    save_registry(published, registry_path)

    service = RegistryService(Settings(db_path=db_path, registry_path=registry_path))
    with OntologyDB(db_path, read_only=True) as db:
        assert service.get_applied(db).revision() == applied.revision() != published.revision()
    fresh = tmp_path / "fresh.db"
    with OntologyDB(fresh) as db:
        assert service.get_applied(db).revision() == published.revision()


def test_record_edits_person_corrections_and_rollout_share_one_identity_rule() -> None:
    import ast
    import inspect
    import textwrap

    import pytest

    from stock_ontology import worker
    from stock_ontology.services import corrections
    from stock_ontology.services.errors import ServiceError
    from stock_ontology.services.registry import RegistryService, identity_aliases, identity_labels, labels_taken

    registry = create_minimal_registry()
    limit = registry.metadata_max_length["name"]
    assert identity_aliases(registry, "Old", "New", ["new", "Alt", "alt"], summary="",
                            keep_previous_name=True) == ["Alt", "Old"]
    assert identity_aliases(registry, "Old", "New", ["Alt"], summary="", keep_previous_name=False) == ["Alt"]
    with pytest.raises(ServiceError) as too_long:
        identity_aliases(registry, "Old", "New", ["x" * (limit + 1)], summary="", keep_previous_name=False)
    assert (too_long.value.code, too_long.value.key) == ("invalid", "service_error.alternate_name_too_long")
    with pytest.raises(FacetSchemaError):
        identity_aliases(registry, "Old", "x" * (limit + 1), [], summary="", keep_previous_name=False)
    assert identity_labels("Acme", None, "ACME", "") == {"acme"}
    assert labels_taken({"acme"}, [{"beta"}, {"acme", "acme corp"}])
    assert not labels_taken({"acme"}, [{"beta"}])

    def calls(function: object) -> set[str]:
        tree = ast.parse(textwrap.dedent(inspect.getsource(function)))  # type: ignore[arg-type]
        return {node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                for node in ast.walk(tree) if isinstance(node, ast.Call)}

    # A registry record edit and a person correction assemble names and check collisions the same way;
    # the rollout preview maps a registry diff onto nodes but checks collisions by the same rule.
    for function in (RegistryService.review_record_edit, corrections.review_note_correction):
        assert {"identity_aliases", "labels_taken"} <= calls(function), function
        assert "unique_labels" not in calls(function), function
    assert "labels_taken" in calls(worker._rollout_record_metadata)


def test_publish_refuses_a_company_without_a_fiscal_year(tmp_path: Path) -> None:
    _db_path, registry_path, options = _seed_workspace(tmp_path)
    runner = CliRunner()
    assert runner.invoke(app, ["registry-apply", *options], input="y\n").exit_code == 0
    proposed = load_registry(registry_path).model_copy(deep=True)
    proposed.version += 1
    proposed.companies.append(CompanySpec(name="AMD", ticker="AMD"))
    proposal_path = tmp_path / "proposal.json"
    save_registry(proposed, proposal_path)
    official_bytes = registry_path.read_bytes()

    result = runner.invoke(app, ["registry-publish", str(proposal_path), *options], input="y\n")

    assert result.exit_code != 0
    assert "AMD has no fiscal_year" in result.output
    assert registry_path.read_bytes() == official_bytes


def test_registry_stored_before_fiscal_year_keeps_its_revision() -> None:
    # The applied registry is stored in the database and its revision is rechecked on every write,
    # so a company stored without the field must hash exactly as it did before the field existed.
    legacy = create_minimal_registry().official_definitions()
    for company in legacy["companies"]:
        company.pop("fiscal_year")
    before = "sha256:" + hashlib.sha256(
        json.dumps(legacy, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    assert OntologyRegistry.model_validate(legacy).revision() == before


def test_registry_stored_before_metrics_and_reporting_currency_keeps_its_revision() -> None:
    shipped = load_registry(Path(__file__).resolve().parents[1] / "ontology_registry.json")
    legacy = shipped.official_definitions()
    legacy.pop("metrics")
    for company in legacy["companies"]:
        company.pop("reporting_currency")
    before = "sha256:" + hashlib.sha256(
        json.dumps(legacy, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    stored = OntologyRegistry.model_validate(legacy)
    assert stored.revision() == before != shipped.revision()
    assert stored.official_definitions() == legacy and "metrics" not in stored.model_dump(mode="json", exclude_none=True)
    assert stored.schema_stamp() == shipped.schema_stamp(), "neither list is part of what stored facets are checked against"


def test_shipped_registry_lists_the_metrics_and_reporting_currencies() -> None:
    """The requester owns both lists (proposal observations-and-metrics)."""
    shipped = load_registry(Path(__file__).resolve().parents[1] / "ontology_registry.json")
    assert [(m.name, m.definition, m.unit, m.companies) for m in shipped.metrics] == [
        ("Revenue", "Total company revenue for the period.", "money", []),
        ("EPS", "Earnings per share.", "money_per_share", []),
        ("Gross margin", "Gross profit divided by revenue.", "percent", []),
        ("Greater China revenue", "Revenue the company reports for Greater China.", "money", ["Apple"]),
    ]
    assert {c.name: c.reporting_currency for c in shipped.companies} == {
        "Apple": "USD", "Microsoft": "USD", "NVIDIA": "USD", "TSMC": "TWD", "Vertiv": "USD",
    }
    for refused in ("usd", "US", "US$"):
        with pytest.raises(ValueError, match="reporting_currency"):
            CompanySpec(name="Bad", reporting_currency=refused)


def test_fiscal_year_end_month_follows_the_dated_history() -> None:
    spec = CompanySpec(name="Switcher", fiscal_year=[
        FiscalYearEntry(year_end_month=6),
        FiscalYearEntry(year_end_month=12, effective_from=date(2024, 1, 1)),
    ])
    assert spec.fiscal_year_end_month(date(2023, 12, 31)) == 6
    assert spec.fiscal_year_end_month(date(2024, 1, 1)) == 12
    with pytest.raises(ValueError, match="oldest first"):
        CompanySpec(name="Bad", fiscal_year=[
            FiscalYearEntry(year_end_month=12, effective_from=date(2024, 1, 1)),
            FiscalYearEntry(year_end_month=6, effective_from=date(2020, 1, 1)),
        ])
    with pytest.raises(ValueError, match="earliest"):
        CompanySpec(name="Bad", fiscal_year=[
            FiscalYearEntry(year_end_month=6, effective_from=date(2020, 1, 1)),
            FiscalYearEntry(year_end_month=12),
        ])


def test_shipped_registry_gives_every_company_a_fiscal_year() -> None:
    shipped = load_registry(Path(__file__).resolve().parents[1] / "ontology_registry.json")
    assert fiscal_year_problems(shipped) == []
    assert fiscal_year_problems(create_minimal_registry()) == []


def test_the_event_pair_of_supersedes_is_open_to_a_correction_only_and_old_registries_keep_their_revision() -> None:
    for registry in (load_registry(Path(__file__).resolve().parents[1] / "ontology_registry.json"), create_minimal_registry()):
        specs = {spec.name: spec for spec in registry.relations}
        assert {name: spec.correction_types for name, spec in specs.items() if spec.correction_types} == {"SUPERSEDES": ["event"]}
        assert (specs["SUPERSEDES"].from_types, specs["SUPERSEDES"].to_types) == (["view"], ["view"])

        # An empty list is left out, so a registry stored before the field keeps its revision.
        legacy = registry.official_definitions()
        dumped = {relation["name"]: relation for relation in legacy["relations"]}
        assert [name for name, relation in dumped.items() if "correction_types" in relation] == ["SUPERSEDES"]
        dumped["SUPERSEDES"].pop("correction_types")
        before = "sha256:" + hashlib.sha256(
            json.dumps(legacy, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        stored = OntologyRegistry.model_validate(legacy)
        assert stored.revision() == before != registry.revision()
        assert stored.official_definitions() == legacy

        event, other, view = (Node(id=node_id, node_type=kind, name=node_id, summary="", facets={})
                              for node_id, kind in (("e1", "event"), ("e2", "event"), ("v1", "view")))

        def stored_ok(start: Node, end: Node, registry: OntologyRegistry = registry) -> bool:
            try:
                registry.check_endpoints("SUPERSEDES", from_type=start.node_type, from_entity_type=None,
                                         to_type=end.node_type, to_entity_type=None)
            except FacetSchemaError:
                return False
            return True

        def corrected(start: Node, end: Node, registry: OntologyRegistry = registry) -> bool:
            try:
                after = registry.check_note_edge("SUPERSEDES", from_node=start, to_node=end, base_facets=None)
            except EdgeRuleError as exc:
                assert exc.key == "service_error.relationship_not_allowed"
                return False
            assert (after["from_id"], after["to_id"]) == (start.id, end.id)
            return True

        for check in (stored_ok, corrected):
            assert [check(*pair) for pair in ((event, other), (event, view), (view, event))] == [True, False, False]
        assert registry.canonicalize_edge("SUPERSEDES", from_id="e1", from_type="event", to_id="e2", to_type="event").endpoints_ok is False
        before_field = [check(event, other, stored) for check in (stored_ok, corrected)]
        assert before_field == [False, False]


def test_database_with_an_older_definition_applied_still_opens_but_a_published_file_is_refused(tmp_path: Path) -> None:
    db_path, registry_path, options = _seed_workspace(tmp_path)
    bootstrap = CliRunner().invoke(app, ["registry-apply", *options], input="y\n")
    assert bootstrap.exit_code == 0, bootstrap.output
    with OntologyDB(db_path) as db:
        db.upsert_consensus_view("AAPL", Node(
            id="old-consensus", node_type="view", name="Old consensus", summary="Written before the rewording.",
            facets={"view_type": "consensus", "sentiment": "positive"},
        ), [0.1] * db.embedding_dim, [], [])
        # The applied registry as code with another wording recorded it.
        older = json.loads(db.get_metadata("applied_registry") or "")
        older["facet_vocabularies"]["node"]["view"]["view_type"]["members"]["consensus"] = "An older wording."
        # As `OntologyRegistry.revision`.
        payload = json.dumps(older, sort_keys=True, ensure_ascii=False)
        revision = "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()
        recorded = {"applied_registry": json.dumps(older, ensure_ascii=False), "applied_registry_revision": revision}
        with db.transaction():
            for key, value in recorded.items():
                db.set_metadata(key, value)

    published = json.loads(registry_path.read_text(encoding="utf-8"))
    published["facet_vocabularies"]["node"]["view"]["view_type"]["members"]["consensus"] = "An older wording."
    other_path = tmp_path / "older_registry.json"
    other_path.write_text(json.dumps(published), encoding="utf-8")
    with pytest.raises(ValueError, match="differ from code"):
        load_registry(other_path)

    for read_only in (True, False):
        with OntologyDB(db_path, read_only=read_only, registry=load_registry(registry_path)) as db:
            consensus = db.get_entity_consensus("AAPL")
            assert consensus is not None and consensus.id == "old-consensus"
            applied = db.applied_registry()
            assert applied is not None and applied.revision() == revision
            if not read_only:
                # A write is checked against the applied revision, so it must still match.
                with db.transaction():
                    db.set_metadata("witness", "written")
            assert {key: db.get_metadata(key) for key in recorded} == recorded


@pytest.mark.parametrize("change", ["member_added", "member_missing", "alias", "fallback", "vocabulary_missing"])
def test_database_with_an_applied_vocabulary_code_does_not_have_is_refused(tmp_path: Path, change: str) -> None:
    """Only a member's wording may be older: what it can be must still match code."""
    db_path, registry_path, options = _seed_workspace(tmp_path)
    bootstrap = CliRunner().invoke(app, ["registry-apply", *options], input="y\n")
    assert bootstrap.exit_code == 0, bootstrap.output
    with OntologyDB(db_path) as db:
        applied = json.loads(db.get_metadata("applied_registry") or "")
        view = applied["facet_vocabularies"]["node"]["view"]
        if change == "member_added":
            view["view_type"]["members"]["hunch"] = "A guess."
        elif change == "member_missing":
            del view["view_type"]["members"]["consensus"]
        elif change == "alias":
            del view["view_type"]["aliases"]["house_consensus"]
        elif change == "fallback":
            view["view_type"]["fallback"] = "rumor"
        else:
            del view["view_type"]
        with db.transaction():
            db.set_metadata("applied_registry", json.dumps(applied))

    for read_only in (True, False):
        with pytest.raises(ValueError, match="differ from code"):
            OntologyDB(db_path, read_only=read_only, registry=load_registry(registry_path))
