"""Offline worker integration tests: an agent drives notes, jobs, and reads through CLI JSON."""

from __future__ import annotations

import json
import time
from html import unescape
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

import stock_ontology.cli as cli_module
from stock_ontology.config import Settings
from stock_ontology.models import (
    ConsensusSynthesis,
    Edge,
    ExtractedEdge,
    ExtractedEntity,
    ExtractedEvent,
    ExtractionResult,
    Node,
)
from stock_ontology.web import create_app

DIM = 8
COMPANY = "Acme Robotics"
EVENT = "Acme Q3 orders up 40%"
CONSENSUS_SUMMARY = "Acme demand is accelerating on Q3 orders."
LIVE_KEY_VARS = (
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "DASHSCOPE_API_KEY",
    "DASHSCOPE_AP_SOUTHEAST_1_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENAI_COMPAT_API_KEY",
)


class _WorkerKilled(BaseException):
    """Stands in for the worker process dying; nothing in the worker may catch it."""


class _JourneyLLM:
    """Offline fake: one company and event per note; the first consensus call kills the worker."""

    def __init__(self) -> None:
        self.extract_calls: list[str] = []
        self.consensus_calls: list[str] = []

    def format_chain_summary(self) -> str:
        return "fake"

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[1.0] + [0.0] * (DIM - 1) for _ in texts]

    def extract_document(self, *, source_meta: dict[str, Any], **_: Any) -> ExtractionResult:
        self.extract_calls.append(str(source_meta["file_path"]))
        return ExtractionResult(
            entities=[
                ExtractedEntity(
                    temp_id="e_acme", name=COMPANY, summary="Warehouse robots.", entity_type="company"
                )
            ],
            events=[
                ExtractedEvent(
                    temp_id="ev_q3",
                    name=EVENT,
                    summary="Acme reported Q3 orders up 40% year over year.",
                    event_type="news",
                    event_date="2026-11-20",
                )
            ],
            edges=[ExtractedEdge(from_ref="ev_q3", to_ref="e_acme", relation="RELATES_TO")],
        )

    def synthesize_consensus(self, *, company: Node, events: list[Node], **_: Any) -> ConsensusSynthesis:
        self.consensus_calls.append(company.name)
        if len(self.consensus_calls) == 1:
            raise _WorkerKilled
        return ConsensusSynthesis(
            sentiment="positive",
            support_strength="strong",
            conviction="high",
            summary=CONSENSUS_SUMMARY,
            pillars=["Orders growth"],
            supporting_node_ids=[ev.id for ev in events],
        )


def _json(result: Any) -> dict[str, Any]:
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


def test_agent_journey_through_cli_json_survives_worker_kill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    db_path = tmp_path / "ontology.db"
    for var in LIVE_KEY_VARS:
        monkeypatch.setenv(var, "")
    monkeypatch.setenv("EMBEDDING_DIM", str(DIM))
    monkeypatch.setenv("ONTOLOGY_DB", str(db_path))
    monkeypatch.setenv("ONTOLOGY_DATA_DIR", str(data_dir))
    monkeypatch.setenv("ONTOLOGY_REGISTRY", str(tmp_path / "missing_registry.json"))
    llm = _JourneyLLM()
    monkeypatch.setattr(cli_module, "create_llm_client", lambda _settings: llm)
    runner = CliRunner()

    saved = _json(
        runner.invoke(
            cli_module.app,
            ["note", "save", "--title", "Acme Q3 check", "--text", "Acme Q3 orders rose 40%.", "--json"],
        )
    )
    note_file = saved["file"]
    assert (data_dir / note_file).is_file()

    job_id = _json(runner.invoke(cli_module.app, ["process", note_file, "--json"]))["job_id"]
    assert job_id

    # First worker run extracts, then dies inside consensus while holding its claim.
    with pytest.raises(_WorkerKilled):
        runner.invoke(
            cli_module.app, ["worker", "--once", "--lease-seconds", "2"], catch_exceptions=False
        )
    time.sleep(2.5)  # Let the dead worker's lease expire.

    restarted = runner.invoke(cli_module.app, ["worker", "--once", "--lease-seconds", "60"])
    assert restarted.exit_code == 0, restarted.output

    status = _json(runner.invoke(cli_module.app, ["status", job_id, "--json"]))
    assert status["state"] == "succeeded"
    assert llm.extract_calls == [note_file]
    assert llm.consensus_calls == [COMPANY, COMPANY]

    overview = _json(runner.invoke(cli_module.app, ["entity", COMPANY, "--json"]))
    assert overview["entity"]["name"] == COMPANY
    assert overview["consensus"]["summary"] == CONSENSUS_SUMMARY
    assert overview["consensus"]["stale"] is False
    cited = {(ev["name"], ev["source"]["file"]) for ev in overview["events"]}
    assert cited == {(EVENT, note_file)}

    settings = Settings(
        db_path=db_path, embedding_dim=DIM, data_dir=data_dir, registry_path=tmp_path / "missing_registry.json"
    )
    page = TestClient(create_app(settings, llm=llm)).get(f"/entity/{overview['entity']['id']}")
    assert page.status_code == 200
    html = unescape(page.text)
    assert CONSENSUS_SUMMARY in html
    assert EVENT in html
    assert note_file in html


# ---------------------------------------------------------------------------
# Builder-owned supporting tests (proposal `modular-worker`). The protected witness above
# is unchanged; everything below exercises the job store, worker, and CLI contract directly.
# ---------------------------------------------------------------------------

import sqlite3  # noqa: E402
import sys  # noqa: E402
from collections.abc import Callable, Iterator  # noqa: E402
from contextlib import contextmanager  # noqa: E402
from datetime import UTC, datetime, timedelta  # noqa: E402

from stock_ontology.db import LeaseLostError, OntologyDB  # noqa: E402
from stock_ontology.registry import create_minimal_registry, save_registry  # noqa: E402
from stock_ontology.services import ProcessingService  # noqa: E402
from stock_ontology.worker import Worker  # noqa: E402


class _Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 11, 24, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


class _ScriptLLM:
    """Offline fake whose extraction and synthesis can run a hook first."""

    def __init__(
        self,
        *,
        on_extract: Callable[[int], None] | None = None,
        on_consensus: Callable[[int, Node], None] | None = None,
        summary: str = CONSENSUS_SUMMARY,
    ) -> None:
        self.on_extract = on_extract
        self.on_consensus = on_consensus
        self.summary = summary
        self.extract_calls: list[str] = []
        self.consensus_calls: list[str] = []

    def format_chain_summary(self) -> str:
        return "fake"

    def close(self) -> None:
        return None

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[1.0] + [0.0] * (DIM - 1) for _ in texts]

    def extract_document(self, *, source_meta: dict[str, Any], text: str, **_: Any) -> ExtractionResult:
        self.extract_calls.append(str(source_meta["file_path"]))
        if self.on_extract is not None:
            self.on_extract(len(self.extract_calls))
        return ExtractionResult(
            entities=[ExtractedEntity(temp_id="e_acme", name=COMPANY, summary="Robots.", entity_type="company")],
            events=[
                ExtractedEvent(
                    temp_id="ev", name=text.strip().splitlines()[0][:80], summary="Evidence.",
                    event_type="news", event_date="2026-11-20",
                )
            ],
            edges=[ExtractedEdge(from_ref="ev", to_ref="e_acme", relation="RELATES_TO")],
        )

    def synthesize_consensus(self, *, company: Node, events: list[Node], **_: Any) -> ConsensusSynthesis:
        self.consensus_calls.append(company.name)
        if self.on_consensus is not None:
            self.on_consensus(len(self.consensus_calls), company)
        return ConsensusSynthesis(
            sentiment="positive", support_strength="strong", conviction="high", summary=self.summary,
            pillars=["Orders growth"], supporting_node_ids=[ev.id for ev in events],
        )


def _workspace(tmp_path: Path) -> Settings:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    return Settings(
        db_path=tmp_path / "ontology.db", embedding_dim=DIM, data_dir=data_dir,
        registry_path=tmp_path / "missing_registry.json",
    )


def _note(settings: Settings, name: str, text: str) -> Path:
    path = settings.data_dir / name
    path.write_text(text, encoding="utf-8")
    return path


def _worker(settings: Settings, llm: Any, clock: _Clock, lease: int = 30) -> Worker:
    return Worker(settings, llm_factory=lambda _settings: llm, lease_seconds=lease, clock=clock)


def _read(settings: Settings) -> OntologyDB:
    return OntologyDB(settings.db_path, embedding_dim=DIM, read_only=True)


def test_job_claim_holds_a_lease_and_is_reclaimed_after_expiry(tmp_path: Path) -> None:
    settings = _workspace(tmp_path)
    _note(settings, "a.md", "Alpha note\n")
    clock = _Clock()
    ref = ProcessingService(settings).request_processing("a.md")
    worker = _worker(settings, _ScriptLLM(), clock)
    with worker.open_store() as db:
        worker.intake(db)
        first = db.jobs.claim(clock(), 30)
        assert first is not None and first.job_id == ref.job_id and first.claim_id
        assert db.jobs.claim(clock(), 30) is None, "a live lease must not be claimed twice"
        db.jobs.check_claim(first.job_id, first.claim_id, clock(), 30)

        clock.advance(31)
        with pytest.raises(LeaseLostError):
            db.jobs.check_claim(first.job_id, first.claim_id, clock(), 30)
        second = db.jobs.claim(clock(), 30)
        assert second is not None and second.job_id == ref.job_id
        assert second.claim_id != first.claim_id and second.attempts == 2
        with pytest.raises(LeaseLostError):
            db.jobs.check_claim(first.job_id, first.claim_id, clock(), 30)
        db.jobs.check_claim(second.job_id, second.claim_id, clock(), 30)


def test_attempt_whose_lease_expired_cannot_commit_extraction(tmp_path: Path) -> None:
    settings = _workspace(tmp_path)
    _note(settings, "a.md", "Alpha note\n")
    clock = _Clock()
    llm = _ScriptLLM(on_extract=lambda _n: clock.advance(31))
    ref = ProcessingService(settings).request_processing("a.md")

    _worker(settings, llm, clock).run_once(scan=False)

    with _read(settings) as db:
        assert db.get_note_state("a.md") is None, "an expired attempt committed its extraction"
        assert db.jobs.list_consensus_refresh() == []
    assert llm.extract_calls == ["a.md"] * 3
    assert ProcessingService(settings).get_status(ref.job_id)["state"] == "failed"


def test_late_consensus_attempt_cannot_publish_over_newer_evidence(tmp_path: Path) -> None:
    settings = _workspace(tmp_path)
    _note(settings, "a.md", "Alpha note\n")
    clock = _Clock()

    def newer_evidence(call: int, company: Node) -> None:
        if call == 1:
            with OntologyDB(settings.db_path, embedding_dim=DIM) as other, other.transaction():
                other.jobs.mark_consensus_pending([company.id])

    llm = _ScriptLLM(on_consensus=newer_evidence)
    ref = ProcessingService(settings).request_processing("a.md")
    _worker(settings, llm, clock).run_once(scan=False)

    with _read(settings) as db:
        company = db.find_by_name_or_alias(COMPANY, node_type="entity")
        assert company is not None
        assert db.get_entity_consensus(company.id) is None, "a late attempt published consensus"
        refresh = db.jobs.consensus_state(company.id)
        assert refresh is not None
        assert (refresh["target_revision"], refresh["completed_revision"], refresh["state"]) == (2, 0, "pending")
    assert ProcessingService(settings).get_status(ref.job_id)["state"] == "queued"

    clock.advance(61)
    _worker(settings, llm, clock).run_once(scan=False)
    with _read(settings) as db:
        assert db.get_entity_consensus(company.id) is not None
        refresh = db.jobs.consensus_state(company.id)
        assert (refresh["completed_revision"], refresh["state"]) == (2, "current")
    assert llm.extract_calls == ["a.md"]
    assert ProcessingService(settings).get_status(ref.job_id)["state"] == "succeeded"


def test_registry_change_during_a_job_reopens_and_retries(tmp_path: Path) -> None:
    settings = _workspace(tmp_path)
    _note(settings, "a.md", "Alpha note\n")
    clock = _Clock()
    adopted = create_minimal_registry()
    adopted.version += 1

    def adopt_registry(call: int) -> None:
        if call == 1:
            with OntologyDB(settings.db_path, embedding_dim=DIM) as other:
                other.record_registry_adoption(adopted, None, "test")

    llm = _ScriptLLM(on_extract=adopt_registry)
    ref = ProcessingService(settings).request_processing("a.md")
    _worker(settings, llm, clock).run_once(scan=False)

    status = ProcessingService(settings).get_status(ref.job_id)
    assert status["state"] == "succeeded", status
    assert status["attempts"] == 1, "a registry change must not consume the retry budget"
    with _read(settings) as db:
        assert db.get_note_state("a.md") is not None
        assert db.registry.revision() == adopted.revision()


def test_consensus_refresh_rows_commit_with_extraction_and_roll_back_with_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _workspace(tmp_path)
    _note(settings, "a.md", "Alpha note\n")
    clock = _Clock()
    original = OntologyDB.upsert_ingestion_log
    calls: list[int] = []

    def fail_once(self: OntologyDB, *args: Any, **kwargs: Any) -> None:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("disk full")
        original(self, *args, **kwargs)

    monkeypatch.setattr(OntologyDB, "upsert_ingestion_log", fail_once)
    llm = _ScriptLLM()
    ref = ProcessingService(settings).request_processing("a.md")
    _worker(settings, llm, clock).run_once(scan=False)

    with _read(settings) as db:
        assert db.get_note_state("a.md") is None
        assert db.jobs.list_consensus_refresh() == [], "a rolled-back extraction left refresh rows"
        assert db.jobs.get(ref.job_id).companies == {}
    assert ProcessingService(settings).get_status(ref.job_id)["state"] == "queued"

    clock.advance(61)
    _worker(settings, llm, clock).run_once(scan=False)
    with _read(settings) as db:
        rows = db.jobs.list_consensus_refresh()
        assert [(row["target_revision"], row["completed_revision"], row["state"]) for row in rows] == [
            (1, 1, "current")
        ]
    assert ProcessingService(settings).get_status(ref.job_id)["state"] == "succeeded"


def test_corrections_are_claimed_ahead_of_earlier_extraction(tmp_path: Path) -> None:
    settings = _workspace(tmp_path)
    _note(settings, "a.md", "Alpha note\n")
    _note(settings, "b.md", "Beta note\n")
    clock = _Clock()
    service = ProcessingService(settings)
    extraction = service.request_processing("a.md")
    correction = service.submit_correction(
        "note.entity.delete", "b.md", {"entity_id": "entity_x", "expected_hash": None}
    )
    worker = _worker(settings, _ScriptLLM(), clock)
    with worker.open_store() as db:
        worker.intake(db)
        first = db.jobs.claim(clock(), 30)
        second = db.jobs.claim(clock(), 30)
    assert first is not None and second is not None
    assert (first.job_id, second.job_id) == (correction.job_id, extraction.job_id)


# --- proposal `job-kind-registry`: one table of job kinds

_DECLARED_KINDS = {
    **{kind: (0, "correction") for kind in (
        "note.relink", "note.entity.add", "note.entity.delete", "note.ontology.correction",
    )},
    **{kind: (10, "operator") for kind in (
        "ingest", "reembed", "repair", "registry.publish", "registry.apply", "registry.apply.preview",
    )},
    **{kind: (0, "claim") for kind in (
        "claim.thesis.add", "claim.thesis.reword", "claim.thesis.settle", "claim.thesis.reopen", "claim.thesis.remove",
        "claim.catalyst.add", "claim.catalyst.remove", "claim.event.match", "claim.event.did_not_occur",
        "claim.prediction.grade", "claim.evidence.link", "claim.evidence.confirm", "claim.evidence.remove",
    )},
    "process": (20, "process"),
    "catalyst.suggest": (20, "worker"),
}


def _job_kinds() -> dict[str, Any]:
    from stock_ontology.services import processing

    table = getattr(processing, "JOB_KINDS", None)
    assert isinstance(table, dict), "services.processing.JOB_KINDS must be the one table of job kinds"
    return table


def test_spooled_job_of_an_undeclared_kind_fails_invalid_at_intake_and_is_never_claimed(tmp_path: Path) -> None:
    settings = _workspace(tmp_path)
    clock = _Clock()
    service = ProcessingService(settings)
    service.spool.mkdir(parents=True)
    (service.spool / "00000000000000000001-enqueue-job_unknown.json").write_text(json.dumps({
        "op": "enqueue", "job_id": "job_unknown", "kind": "note.unknown", "target": "a.md", "revision": "",
        "payload": {"file": "a.md"}, "created_at": clock().isoformat(),
    }), encoding="utf-8")

    worker = _worker(settings, _ScriptLLM(), clock)
    with worker.open_store() as db:
        worker.intake(db)
        claimed = db.jobs.claim(clock(), 30)
    assert claimed is None, f"an undeclared kind must never be claimed, got {claimed and claimed.kind}"
    assert not service.has_submissions()
    status = service.get_status("job_unknown")
    assert (status["state"], status["error_code"]) == ("failed", "invalid")
    assert "note.unknown" in (status["error"] or "")


def test_worker_construction_fails_when_executors_and_the_kind_table_disagree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _workspace(tmp_path)
    table = _job_kinds()
    _worker(settings, _ScriptLLM(), _Clock())  # the shipped table and executors agree

    monkeypatch.setitem(table, "note.undeclared.executor", table["note.relink"])
    with pytest.raises(Exception, match="note.undeclared.executor"):
        _worker(settings, _ScriptLLM(), _Clock())
    monkeypatch.delitem(table, "note.undeclared.executor")

    monkeypatch.delitem(table, "reembed")
    with pytest.raises(Exception, match="reembed"):
        _worker(settings, _ScriptLLM(), _Clock())


def test_kind_table_declares_each_kind_once_with_its_priority_and_submitter(tmp_path: Path) -> None:
    from stock_ontology.services import ServiceError
    from stock_ontology.services.processing import job_priority

    settings = _workspace(tmp_path)
    _note(settings, "a.md", "Alpha note\n")
    service = ProcessingService(settings)
    for kind in ("note.relationship.add", "note.unknown"):
        with pytest.raises(ServiceError) as refused:
            service.submit_correction(kind, "a.md", {"expected_hash": None})
        assert (refused.value.code, refused.value.message) == ("invalid", f"Unknown correction: {kind}")
    with pytest.raises(ServiceError) as refused:
        service.submit_operator("note.relink", {})
    assert (refused.value.code, refused.value.message) == ("invalid", "Unknown operator job: note.relink")

    table = _job_kinds()
    assert {kind: (entry.priority, entry.submit) for kind, entry in table.items()} == _DECLARED_KINDS
    assert {kind: job_priority(kind) for kind in table} == {kind: entry.priority for kind, entry in table.items()}


def test_three_attempts_with_exponential_backoff_and_a_new_revision_resets_the_budget(
    tmp_path: Path,
) -> None:
    settings = _workspace(tmp_path)
    note = _note(settings, "a.md", "Alpha note\n")
    clock = _Clock()

    def provider_down(_call: int) -> None:
        raise RuntimeError("provider down")

    llm = _ScriptLLM(on_extract=provider_down)
    service = ProcessingService(settings)
    ref = service.request_processing("a.md")
    worker = _worker(settings, llm, clock)

    worker.run_once(scan=False)
    status = service.get_status(ref.job_id)
    assert (status["state"], status["attempts"]) == ("queued", 1)
    assert status["next_attempt_at"] == (clock() + timedelta(seconds=60)).isoformat()
    assert "provider down" in status["error"]

    clock.advance(59)
    worker.run_once(scan=False)
    assert len(llm.extract_calls) == 1, "a job ran before its backoff elapsed"
    clock.advance(1)
    worker.run_once(scan=False)
    status = service.get_status(ref.job_id)
    assert (status["state"], status["attempts"]) == ("queued", 2)
    assert status["next_attempt_at"] == (clock() + timedelta(seconds=120)).isoformat()

    clock.advance(120)
    worker.run_once(scan=False)
    assert service.get_status(ref.job_id)["state"] == "failed"
    clock.advance(10_000)
    worker.run_once(scan=False)
    assert len(llm.extract_calls) == 3

    assert service.retry(ref.job_id).job_id == ref.job_id
    worker.run_once(scan=False)
    status = service.get_status(ref.job_id)
    assert (status["state"], status["attempts"]) == ("queued", 1), "retry reopens with a fresh budget"

    note.write_text("Alpha note, revised\n", encoding="utf-8")
    newer = service.request_processing("a.md")
    assert newer.job_id != ref.job_id
    assert service.get_status(newer.job_id)["attempts"] == 0
    assert service.request_processing("a.md").job_id == newer.job_id, "duplicate requests share a job"


def test_processing_an_unchanged_note_again_reopens_its_failed_job(tmp_path: Path) -> None:
    settings = _workspace(tmp_path)
    _note(settings, "a.md", "Alpha note\n")
    clock = _Clock()

    def provider_down(_call: int) -> None:
        raise RuntimeError("provider down")

    llm = _ScriptLLM(on_extract=provider_down)
    service = ProcessingService(settings)
    ref = service.request_processing("a.md")
    worker = _worker(settings, llm, clock)
    for _ in range(3):
        worker.run_once(scan=False)
        clock.advance(10_000)
    assert service.get_status(ref.job_id)["state"] == "failed"

    again = service.request_processing("a.md")
    assert (again.job_id, again.state) == (ref.job_id, "queued")
    pending = service.get_status(ref.job_id)
    assert (pending["state"], pending["attempts"], pending["error"]) == ("queued", 0, None), (
        "a pending retry must not look like a failed attempt, or the page shows the old error"
    )
    worker.run_once(scan=False)
    status = service.get_status(ref.job_id)
    assert len(llm.extract_calls) == 4, "the reopened job did not run"
    assert (status["state"], status["attempts"]) == ("queued", 1), "a fresh attempt budget"


def test_a_pending_retry_reports_the_status_the_reopen_stores(tmp_path: Path) -> None:
    """Guards `_recorded_status` against drifting from what `JobStore.reopen` writes."""
    settings = _workspace(tmp_path)
    _note(settings, "a.md", "Alpha note\n")
    clock = _Clock()

    def provider_down(_call: int) -> None:
        raise RuntimeError("provider down")

    service = ProcessingService(settings)
    ref = service.request_processing("a.md")
    worker = _worker(settings, _ScriptLLM(on_extract=provider_down), clock)
    for _ in range(3):
        worker.run_once(scan=False)
        clock.advance(10_000)
    assert service.get_status(ref.job_id)["state"] == "failed"

    service.request_processing("a.md")
    pending = service.get_status(ref.job_id)
    assert service.latest_for_note("a.md") == pending
    with worker.open_store() as db:
        worker.intake(db)
    stored = service.get_status(ref.job_id)

    # `reopen` restamps these two with the worker's clock; every other field must already match.
    restamped = {"next_attempt_at", "updated_at"}
    assert {k: v for k, v in pending.items() if k not in restamped} == {
        k: v for k, v in stored.items() if k not in restamped
    }


def test_stale_consensus_keeps_its_date_and_citations_until_replaced(tmp_path: Path) -> None:
    settings = _workspace(tmp_path)
    _note(settings, "a.md", "Alpha note\n")
    clock = _Clock()
    failing = {"on": False}

    def maybe_fail(_call: int, _company: Node) -> None:
        if failing["on"]:
            raise RuntimeError("synthesis unavailable")

    llm = _ScriptLLM(on_consensus=maybe_fail)
    service = ProcessingService(settings)
    service.request_processing("a.md")
    _worker(settings, llm, clock).run_once(scan=False)
    runner = CliRunner()
    env = {
        "ONTOLOGY_DB": str(settings.db_path), "ONTOLOGY_DATA_DIR": str(settings.data_dir),
        "ONTOLOGY_REGISTRY": str(settings.registry_path), "EMBEDDING_DIM": str(DIM),
    }
    before = _json(runner.invoke(cli_module.app, ["entity", COMPANY, "--json"], env=env))
    assert before["consensus"]["stale"] is False

    failing["on"] = True
    _note(settings, "b.md", "Beta note\n")
    service.request_processing("b.md")
    _worker(settings, llm, clock).run_once(scan=False)

    after = _json(runner.invoke(cli_module.app, ["entity", COMPANY, "--json"], env=env))
    assert after["consensus"]["stale"] is True
    assert after["consensus"]["summary"] == before["consensus"]["summary"]
    assert after["consensus"]["as_of"] == before["consensus"]["as_of"]
    assert after["consensus"]["citations"] == before["consensus"]["citations"]
    assert {ev["source"]["file"] for ev in after["events"]} == {"a.md", "b.md"}

    page = TestClient(create_app(settings, llm=llm)).get(f"/entity/{after['entity']['id']}", params={"lang": "en"})
    assert page.status_code == 200
    assert 'data-consensus-stale' in page.text
    assert CONSENSUS_SUMMARY in unescape(page.text)


@contextmanager
def _writable_opens(monkeypatch: pytest.MonkeyPatch, db_path: Path) -> Iterator[list[tuple[str, bool]]]:
    """Record (calling module, read_only) for every OntologyDB opened on `db_path`."""
    seen: list[tuple[str, bool]] = []
    original = OntologyDB.__init__

    def record(self: OntologyDB, path: Any, *args: Any, **kwargs: Any) -> None:
        if str(path) != ":memory:" and Path(path).resolve() == db_path.resolve():
            caller = sys._getframe(1).f_globals.get("__name__", "?")
            seen.append((caller, bool(kwargs.get("read_only", args[1] if len(args) > 1 else False))))
        original(self, path, *args, **kwargs)

    monkeypatch.setattr(OntologyDB, "__init__", record)
    yield seen


def _cli_env(settings: Settings, registry_path: Path) -> dict[str, str]:
    return {
        "ONTOLOGY_DB": str(settings.db_path), "ONTOLOGY_DATA_DIR": str(settings.data_dir),
        "ONTOLOGY_REGISTRY": str(registry_path), "EMBEDDING_DIM": str(DIM),
        **{var: "" for var in LIVE_KEY_VARS},
    }


def test_operator_commands_write_only_through_claimed_jobs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _workspace(tmp_path)
    _note(settings, "a.md", "Alpha note\n")
    registry_path = tmp_path / "ontology_registry.json"
    save_registry(create_minimal_registry(), registry_path)
    proposal = create_minimal_registry()
    proposal.version += 1
    proposal_path = tmp_path / "proposal.json"
    save_registry(proposal, proposal_path)
    llm = _ScriptLLM()
    monkeypatch.setattr(cli_module, "create_llm_client", lambda _settings: llm)
    env = _cli_env(settings, registry_path)
    runner = CliRunner()
    db_options = ["--db", str(settings.db_path)]
    reg_options = [*db_options, "--registry", str(registry_path)]

    def latest(kind: str) -> Any:
        with _read(settings) as db:
            jobs = db.jobs.list(kind=kind)
        assert jobs, f"no {kind} job recorded"
        return jobs[-1]

    commands: list[tuple[str, list[str], str | None]] = [
        ("ingest", ["ingest", *db_options, "--data-dir", str(settings.data_dir)], None),
        ("ingest", ["ingest", *db_options, "--rebuild-consensus"], None),
        ("reembed", ["reembed", *db_options], None),
        ("registry.apply", ["registry-apply", *reg_options], "y\n"),
        ("repair", ["repair", *reg_options, "--json"], "y\n"),
        ("registry.publish", ["registry-publish", str(proposal_path), *reg_options], "y\n"),
        ("registry.apply", ["registry-apply", *reg_options], "y\n"),
    ]
    for kind, args, answer in commands:
        with _writable_opens(monkeypatch, settings.db_path) as opens:
            result = runner.invoke(cli_module.app, args, input=answer, env=env)
        monkeypatch.undo()
        monkeypatch.setattr(cli_module, "create_llm_client", lambda _settings: llm)
        assert result.exit_code == 0, (args, result.output)
        writers = {caller for caller, read_only in opens if not read_only}
        assert writers == {"stock_ontology.worker"}, (args, opens)
        assert latest(kind).state == "succeeded", args

    assert llm.consensus_calls == [COMPANY, COMPANY], "rebuild-consensus re-synthesized every company"
    with _read(settings) as db:
        assert db.registry.version == proposal.version

    _note(settings, "b.md", "Beta note\n")
    with _writable_opens(monkeypatch, settings.db_path) as opens:
        queued = runner.invoke(cli_module.app, ["ingest", *db_options, "--no-wait", "--json"], env=env)
    monkeypatch.undo()
    assert queued.exit_code == 0, queued.output
    assert [read_only for _, read_only in opens if not read_only] == []
    job_id = json.loads(queued.stdout)["job_id"]
    assert _json(runner.invoke(cli_module.app, ["status", job_id, "--json"], env=env))["state"] == "queued"


def test_cli_reads_are_read_only_and_errors_are_typed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _workspace(tmp_path)
    llm = _ScriptLLM()
    monkeypatch.setattr(cli_module, "create_llm_client", lambda _settings: llm)
    env = _cli_env(settings, settings.registry_path)
    runner = CliRunner()
    saved = _json(runner.invoke(
        cli_module.app, ["note", "save", "--title", "Alpha", "--text", "Alpha note", "--json"], env=env
    ))
    assert saved["job_id"]
    assert runner.invoke(cli_module.app, ["worker", "--once"], env=env).exit_code == 0

    with _writable_opens(monkeypatch, settings.db_path) as opens:
        listed = _json(runner.invoke(cli_module.app, ["note", "list", "--json"], env=env))
        status = _json(runner.invoke(cli_module.app, ["status", saved["job_id"], "--json"], env=env))
        overview = _json(runner.invoke(cli_module.app, ["entity", COMPANY, "--json"], env=env))
        missing = runner.invoke(cli_module.app, ["status", "job_missing", "--json"], env=env)
        unknown = runner.invoke(cli_module.app, ["entity", "Nobody Inc", "--json"], env=env)
        bad_note = runner.invoke(cli_module.app, ["process", "../escape.md", "--json"], env=env)
        inspect = runner.invoke(cli_module.app, ["inspect", COMPANY], env=env)
    monkeypatch.undo()
    assert opens and all(read_only for _, read_only in opens), opens
    assert inspect.exit_code == 0, inspect.output
    assert [(note["file"], note["status"]) for note in listed["notes"]] == [(saved["file"], "ingested")]
    assert status["state"] == "succeeded" and status["kind"] == "process"
    assert overview["entity"]["name"] == COMPANY
    for result, code, exit_code in ((missing, "not_found", 3), (unknown, "not_found", 3), (bad_note, "not_found", 3)):
        assert result.exit_code == exit_code, result.output
        assert json.loads(result.stdout)["error"]["code"] == code


def test_consensus_attempt_whose_lease_expired_during_synthesis_cannot_publish(tmp_path: Path) -> None:
    settings = _workspace(tmp_path)
    _note(settings, "a.md", "Alpha note\n")
    clock = _Clock()
    late_summary = "Late attempt summary that must never publish."

    def slow_first_synthesis(call: int, _company: Node) -> None:
        if call == 1:
            llm.summary = late_summary
            clock.advance(31)  # The lease (30 s) expires while the first attempt synthesizes.
        else:
            llm.summary = CONSENSUS_SUMMARY

    llm = _ScriptLLM(on_consensus=slow_first_synthesis)
    ref = ProcessingService(settings).request_processing("a.md")
    _worker(settings, llm, clock).run_once(scan=False)

    with _read(settings) as db:
        company = db.find_by_name_or_alias(COMPANY, node_type="entity")
        assert company is not None
        views = [node.summary for node in db.list_nodes(node_type="view", limit=-1)]
        assert late_summary not in views, "the expired attempt published its consensus"
        consensus = db.get_entity_consensus(company.id)
        assert consensus is not None and consensus.summary == CONSENSUS_SUMMARY
        refresh = db.jobs.consensus_state(company.id)
        assert (refresh["target_revision"], refresh["completed_revision"], refresh["state"]) == (1, 1, "current")
    assert llm.consensus_calls == [COMPANY, COMPANY], "the reclaiming attempt must synthesize again"
    assert llm.extract_calls == ["a.md"]
    status = ProcessingService(settings).get_status(ref.job_id)
    assert (status["state"], status["attempts"]) == ("succeeded", 2)


def test_registry_edit_refuses_a_ticker_another_record_stores_with_an_exchange_prefix(tmp_path: Path) -> None:
    from stock_ontology.registry import OntologyRegistry
    from stock_ontology.services import ServiceError
    from stock_ontology.services.registry import RegistryService

    settings = _workspace(tmp_path)
    official = create_minimal_registry().official_definitions()
    official["companies"].append({"name": "Arista Networks", "ticker": "NYSE: ANET", "sector": "Networking", "aliases": []})
    registry = OntologyRegistry.model_validate(official)
    save_registry(registry, settings.registry_path)
    with OntologyDB(settings.db_path, embedding_dim=DIM, registry=registry) as db:
        db.record_registry_adoption(registry, from_revision=None, plan="fixture")

    with _read(settings) as db, pytest.raises(ServiceError) as refused:
        RegistryService(settings).review_record_edit(db, "companies", "NVIDIA", {"ticker": "anet"})
    assert (refused.value.code, refused.value.key) == ("conflict", "service_error.identifier_taken")


@pytest.mark.parametrize(("graph_matches", "outcome"), [(0, "registry_only"), (2, "ambiguous")])
def test_browser_registry_edit_rollout_preserves_unmatched_graph(
    tmp_path: Path, graph_matches: int, outcome: str,
) -> None:
    from stock_ontology.services.registry import RegistryService

    settings = _workspace(tmp_path)
    registry = create_minimal_registry()
    save_registry(registry, settings.registry_path)
    with OntologyDB(settings.db_path, embedding_dim=DIM, registry=registry) as db:
        for index in range(graph_matches):
            db.upsert_node(Node(
                id=f"nvda-{index}", name="NVIDIA", summary=f"Research {index}", node_type="entity",
                facets={"entity_type": "company", "ticker": "NVDA", "sector": "Semiconductors"},
            ))
        db.record_registry_adoption(registry, from_revision=None, plan="fixture")
        expected_rows = db.registry_rollout_rows()

    jobs = ProcessingService(settings)
    service = RegistryService(settings)
    with _read(settings) as db:
        review = service.review_record_edit(db, "companies", "NVIDIA", {"sector": "Compute Systems"})
    submitted = jobs.submit_operator("registry.publish", review["payload"])
    worker = Worker(settings, llm_factory=lambda _settings: _ScriptLLM())
    worker.run_once(scan=False)
    assert jobs.get_status(submitted.job_id)["state"] == "succeeded"
    preview = jobs.submit_operator("registry.apply.preview", {"confirmation": "fixture-confirmation"})
    worker.run_once(scan=False)
    reviewed = jobs.get_status(preview.job_id)
    assert reviewed["state"] == "succeeded", reviewed
    assert reviewed["result"]["diff"][0]["effect"] == outcome
    assert "_plan" not in reviewed["result"]
    job = jobs.submit_reviewed_rollout(preview.job_id, "fixture-confirmation")
    worker.run_once(scan=False)
    assert jobs.get_status(job.job_id)["state"] == "succeeded"
    with _read(settings) as db:
        assert db.registry_rollout_rows() == expected_rows
        assert db.applied_registry().resolve_company("NVIDIA").spec.sector == "Compute Systems"


def test_browser_registry_preview_does_not_adopt_cli_publication(tmp_path: Path) -> None:
    settings = _workspace(tmp_path)
    registry = create_minimal_registry()
    save_registry(registry, settings.registry_path)
    with OntologyDB(settings.db_path, embedding_dim=DIM, registry=registry) as db:
        db.record_registry_adoption(registry, from_revision=None, plan="fixture")
    proposal = settings.registry_path.with_name("cli-proposal.json")
    update = registry.model_copy(update={"version": registry.version + 1})
    save_registry(update, proposal)
    jobs = ProcessingService(settings)
    publication = jobs.submit_operator("registry.publish", {
        "registry_path": str(settings.registry_path), "proposal_path": str(proposal),
        "proposed_revision": update.revision(), "current_revision": registry.revision(),
    })
    worker = Worker(settings, llm_factory=lambda _settings: _ScriptLLM())
    worker.run_once(scan=False)
    assert jobs.get_status(publication.job_id)["state"] == "succeeded"
    preview = jobs.submit_operator("registry.apply.preview", {"confirmation": "unrelated"})
    worker.run_once(scan=False)
    assert jobs.get_status(preview.job_id)["state"] == "failed"
    with _read(settings) as db:
        assert db.applied_registry().revision() == registry.revision()


def test_serve_registry_actions_require_loopback_and_disable_proxy_headers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import uvicorn

    settings = _workspace(tmp_path)
    with OntologyDB(settings.db_path, embedding_dim=DIM):
        pass
    monkeypatch.setattr(cli_module, "_load_settings", lambda **_kwargs: settings)
    monkeypatch.setattr(cli_module, "create_llm_client", lambda _settings: _JourneyLLM())
    calls = []
    monkeypatch.setattr(uvicorn, "run", lambda _app, **options: calls.append(options))
    runner = CliRunner()
    denied = runner.invoke(cli_module.app, ["serve", "--registry-actions", "--host", "0.0.0.0"])
    assert denied.exit_code != 0 and "literal loopback" in denied.output
    assert not calls
    enabled = runner.invoke(cli_module.app, ["serve", "--registry-actions", "--host", "127.0.0.1"])
    assert enabled.exit_code == 0, enabled.output
    assert calls == [{"host": "127.0.0.1", "port": 8000, "proxy_headers": False}]


def test_browser_registry_relationship_sources_include_theme_provenance(tmp_path: Path) -> None:
    import hashlib
    import re

    from stock_ontology.models import Edge

    settings = _workspace(tmp_path)
    registry = create_minimal_registry()
    save_registry(registry, settings.registry_path)
    name = registry.themes[0].name
    with OntologyDB(settings.db_path, embedding_dim=DIM, registry=registry) as db:
        db.upsert_node(Node(id="theme", name=name, summary="", node_type="theme",
                            source_doc_id="direct", facets={"stage": "accelerating"}))
        for key in ("anchor", "peer"):
            db.upsert_node(Node(id=key, name=key.title(), summary="", node_type="entity",
                                facets={"entity_type": "company"}))
        for key in ("direct", "evidence", "membership", "synthetic", "unrelated"):
            note = _note(settings, f"{key}.md", f"Source: {key}.\n")
            db.upsert_ingestion_log(note.name, key, hashlib.sha256(note.read_bytes()).hexdigest(),
                                    entity_ids=("theme",) if key == "membership" else ())
        for doc, basis in (("evidence", "extracted"), ("synthetic", "synthesized")):
            db.upsert_edge(Edge(id=doc, from_id="peer", to_id="theme", relation="EXPOSED_TO",
                                source_doc_id=doc, facets={"basis": basis, "sentiment": "positive"}))
        db.record_registry_adoption(registry, from_revision=None, plan="fixture")

    client = TestClient(create_app(settings, llm=_ScriptLLM(), note_actions=True))
    page = client.get("/ontology", params={"tab": "registry", "kind": "themes", "record": name})
    form = re.search(r'<form\b[^>]*\bdata-kind="relationship_add"[^>]*>(.*?)</form>', page.text, re.S)
    assert form is not None, page.text
    assert re.findall(r'<option\b[^>]*\bvalue="([^"]+)"', form[1]) == [
        "direct.md", "evidence.md", "membership.md",
    ]
    for doc in ("direct", "evidence", "membership", "synthetic", "unrelated"):
        review = client.post("/api/ontology/corrections/preview", json={
            "kind": "relationship_add", "record": "theme", "file": f"{doc}.md",
            "changes": {"from_id": "anchor", "to_id": "theme", "relation": "EXPOSED_TO",
                        "facets": {"sentiment": "positive"}},
        })
        assert review.status_code == (200 if doc in {"direct", "evidence", "membership"} else 409), review.text


class _StopWorker(BaseException):
    pass


def test_run_forever_continues_after_a_tick_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import stock_ontology.worker as worker_module

    worker = Worker(_workspace(tmp_path), llm_factory=lambda _settings: _ScriptLLM())
    calls: list[int] = []

    def flaky_run_once(*_args: Any, **_kwargs: Any) -> int:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("transient failure in tick 1")  # noqa: TRY003
        raise _StopWorker

    monkeypatch.setattr(worker, "run_once", flaky_run_once)
    monkeypatch.setattr(worker_module.time, "sleep", lambda _s: None)
    with pytest.raises(_StopWorker):
        worker.run_forever(0)
    assert len(calls) == 2


def test_worker_applies_graph_changes_only_through_public_pipeline_methods() -> None:
    """The worker claims and runs jobs; graph edits and consensus rules belong to `IngestionPipeline`."""
    import ast
    import inspect

    import stock_ontology.worker as worker_module

    tree = ast.parse(inspect.getsource(worker_module))
    worker_class, = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Worker"]

    def is_pipeline_annotation(annotation: ast.expr | None) -> bool:
        return isinstance(annotation, ast.Name) and annotation.id == "IngestionPipeline"

    pipeline_names: set[str] = set()
    for node in ast.walk(worker_class):
        if isinstance(node, ast.arg) and is_pipeline_annotation(node.annotation):
            pipeline_names.add(node.arg)
        elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            func = node.value.func
            built = (isinstance(func, ast.Name) and func.id == "IngestionPipeline") or (
                isinstance(func, ast.Attribute) and func.attr == "_pipeline"
            )
            if built:
                pipeline_names.update(target.id for target in node.targets if isinstance(target, ast.Name))
    assert "pipeline" in pipeline_names

    private_uses = sorted(
        f"line {node.lineno}: {node.value.id}.{node.attr}" for node in ast.walk(worker_class)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
        and node.value.id in pipeline_names and node.attr.startswith("_")
    )
    graph_writes = sorted(
        f"line {node.lineno}: {node.func.attr}" for node in ast.walk(worker_class)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"upsert_node", "update_edge", "upsert_edge", "add_note_entities"}
    )
    assert {"private pipeline members": private_uses, "graph row writes": graph_writes} == {
        "private pipeline members": [], "graph row writes": [],
    }


class _LoopTime:
    """Fake `time` for `run_forever`: sleeping advances a monotonic clock and runs scheduled hooks."""

    def __init__(self, hooks: dict[float, Callable[[], None]], stop_at: float) -> None:
        self.now = 0.0
        self.hooks = dict(sorted(hooks.items()))
        self.stop_at = stop_at

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        for at in [at for at in self.hooks if at <= self.now]:
            self.hooks.pop(at)()
        if self.now >= self.stop_at:
            raise _StopWorker


def _run_service(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, hooks: dict[float, Callable[[], None]],
) -> tuple[_LoopTime, list[float], list[float]]:
    """Run the worker service loop on fake time; return it, the open times, and the job start times."""
    import stock_ontology.worker as worker_module

    loop = _LoopTime(hooks, stop_at=30)
    opens: list[float] = []
    starts: list[float] = []

    class CountingDB(OntologyDB):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            opens.append(loop.now)
            super().__init__(*args, **kwargs)

    worker = Worker(settings, llm_factory=lambda _settings: _ScriptLLM())
    execute = worker._execute

    def timed_execute(job: Any) -> None:
        starts.append(loop.now)
        execute(job)

    monkeypatch.setattr(worker_module, "OntologyDB", CountingDB)
    monkeypatch.setattr(worker_module, "time", loop)
    monkeypatch.setattr(worker, "_execute", timed_execute)
    with pytest.raises(_StopWorker):
        worker.run_forever(60)
    return loop, opens, starts


def test_idle_worker_opens_once_and_starts_a_spooled_job_within_two_seconds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _workspace(tmp_path)
    refs: list[Any] = []

    def submit() -> None:
        _note(settings, "a.md", "Alpha note\n")
        refs.append(ProcessingService(settings).request_processing("a.md"))

    _loop, opens, starts = _run_service(monkeypatch, settings, {10: submit})

    assert [t for t in opens if t < 10] == [0], "an idle worker must open the database once, not per tick"
    assert len(starts) == 1 and 10 <= starts[0] <= 12, f"a spooled job must start within 2 s, started at {starts}"
    assert len(opens) == 2, "the job attempt adds exactly one open"
    assert ProcessingService(settings).get_status(refs[0].job_id)["state"] == "succeeded"


def test_reused_worker_connection_detects_a_registry_change_between_ticks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    settings = _workspace(tmp_path)
    adopted = create_minimal_registry()
    adopted.version += 1
    refs: list[Any] = []

    def adopt() -> None:
        with OntologyDB(settings.db_path, embedding_dim=DIM) as other:
            other.record_registry_adoption(adopted, None, "test")

    def submit() -> None:
        _note(settings, "a.md", "Alpha note\n")
        refs.append(ProcessingService(settings).request_processing("a.md"))

    _loop, opens, starts = _run_service(monkeypatch, settings, {4: adopt, 10: submit})

    assert "Worker tick failed" not in caplog.text
    assert len(starts) == 1 and 10 <= starts[0] <= 12
    assert len([t for t in opens if t >= 10]) == 2, "the stale queue connection reopens once, then the attempt opens"
    status = ProcessingService(settings).get_status(refs[0].job_id)
    assert (status["state"], status["attempts"]) == ("succeeded", 1), status
    with _read(settings) as db:
        assert db.registry.revision() == adopted.revision()


def test_job_status_reads_skip_the_full_store_and_stay_read_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from stock_ontology.db import read_jobs
    from stock_ontology.services import ServiceError

    settings = _workspace(tmp_path)
    service = ProcessingService(settings)
    with pytest.raises(ServiceError):
        service.get_status("job_missing")  # no database yet
    _note(settings, "a.md", "Alpha note\n")
    done = service.request_processing("a.md")
    _worker(settings, _ScriptLLM(), _Clock()).run_once(scan=False)
    _note(settings, "a.md", "Alpha note, revised\n")
    spooled = service.request_processing("a.md")
    expected = {done.job_id: service.get_status(done.job_id), spooled.job_id: service.get_status(spooled.job_id)}
    latest = service.latest_for_note("a.md")

    def no_full_store(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("a status read must not open a full OntologyDB")

    monkeypatch.setattr(OntologyDB, "__init__", no_full_store)
    assert {job_id: service.get_status(job_id) for job_id in expected} == expected
    assert expected[done.job_id]["state"] == "succeeded" and expected[spooled.job_id]["state"] == "queued"
    assert service.latest_for_note("a.md") == latest
    with pytest.raises(ServiceError):
        service.get_status("job_missing")
    with read_jobs(settings.db_path) as jobs:
        assert jobs is not None
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            jobs._conn.execute("DELETE FROM jobs")


def test_corrupt_spool_submission_is_moved_aside_so_the_idle_loop_stays_idle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _workspace(tmp_path)
    service = ProcessingService(settings)
    service.spool.mkdir(parents=True)
    (service.spool / "00000000000000000001-enqueue-job_bad.json").write_text("{not json", encoding="utf-8")
    (service.spool / "00000000000000000002-enqueue-job_list.json").write_text("[1]", encoding="utf-8")
    # Reading it raises OSError (IsADirectoryError), like a file the worker may not read.
    (service.spool / "00000000000000000003-enqueue-job_unreadable.json").mkdir()
    assert service.has_submissions()
    assert service.read_spool() == [], "a reader skips corrupt submissions"
    assert service.has_submissions(), "only the worker's intake moves them aside"

    runs: list[bool] = []
    run_once = Worker.run_once

    def counted_run_once(self: Worker, *, scan: bool = True) -> int:
        runs.append(scan)
        return run_once(self, scan=scan)

    monkeypatch.setattr(Worker, "run_once", counted_run_once)
    _run_service(monkeypatch, settings, {})

    assert runs == [True], f"a corrupt submission must not wake the loop every 2 s: {runs}"
    assert not service.has_submissions()
    assert sorted(p.name for p in service.spool.iterdir()) == [
        "00000000000000000001-enqueue-job_bad.bad", "00000000000000000002-enqueue-job_list.bad",
        "00000000000000000003-enqueue-job_unreadable.bad",
    ]


# ---------------------------------------------------------------------------
# Claim jobs (proposals theme-catalysts-phase-1, claim-contract)
# ---------------------------------------------------------------------------


def _claim_settings(tmp_path: Path) -> Settings:
    from web_support import DIM as WEB_DIM
    from web_support import seed_web_db

    db_path = tmp_path / "claims.db"
    seed_web_db(db_path)
    return Settings(db_path=db_path, embedding_dim=WEB_DIM, data_dir=tmp_path, registry_path=tmp_path / "none.json")


def _claim_job(settings: Settings, kind: str, params: dict[str, Any]) -> dict[str, Any]:
    from stock_ontology.services import ProcessingService
    from stock_ontology.worker import Worker

    ref = ProcessingService(settings).submit_claim(kind, params)
    Worker(settings, llm_factory=lambda _s: None).run_once(scan=False)
    return ProcessingService(settings).get_status(ref.job_id)


_CATALYST = {"event": "E", "by_date": "2027-03-31", "polarity": "support", "outcome": "O", "settle_by": "2027-06-30",
             "reason": "R"}
_LINK = {"thesis_id": "ths_missing", "catalyst_id": None, "node_id": "evt_q3"}
_MEASURED = {"metric": "Revenue", "period_start": "2027-01-01", "period_end": "2027-03-31", "operator": "at_least",
             "threshold": "138000000000", "currency": "USD"}


def test_claim_jobs_refuse_a_missing_theme_company_thesis_catalyst_or_link(tmp_path: Path) -> None:
    from stock_ontology.services import job_priority

    settings = _claim_settings(tmp_path)
    assert job_priority("claim.catalyst.add") == job_priority("claim.event.match") == job_priority("note.relink") == 0

    def refused(kind: str, params: dict[str, Any]) -> str:
        status = _claim_job(settings, kind, params)
        assert status["state"] == "failed", status
        return str(status["error_code"])

    def thesis(**params: Any) -> dict[str, Any]:
        return {"theme_id": "thm_power", "company_ids": ["ent_nvda"], "statement": "S", "sentiment": "positive", **params}

    assert refused("claim.thesis.add", thesis(theme_id="thm_missing")) == "invalid"
    assert refused("claim.thesis.add", thesis(theme_id="ent_nvda")) == "invalid", "not a theme"
    assert refused("claim.thesis.add", thesis(company_ids=["ent_missing"])) == "invalid"
    assert refused("claim.thesis.add", thesis(company_ids=["ent_kenji"])) == "invalid", "a person is not a company"
    (thesis_id,) = _claim_job(settings, "claim.thesis.add", thesis())["result"]["thesis_ids"]
    for kind, params in (
        ("claim.thesis.reword", {"thesis_id": "ths_missing", "statement": "S"}),
        ("claim.thesis.settle", {"thesis_id": "ths_missing", "status": "accept", "reason": "R"}),
        ("claim.thesis.reopen", {"thesis_id": "ths_missing", "reason": "R"}),
        ("claim.thesis.remove", {"thesis_id": "ths_missing"}),
        ("claim.catalyst.add", {"thesis_id": "ths_missing", **_CATALYST}),
        ("claim.catalyst.remove", {"catalyst_id": "cat_missing"}),
        ("claim.event.match", {"catalyst_id": "cat_missing", "event_id": "evt_q3"}),
        ("claim.event.did_not_occur", {"catalyst_id": "cat_missing"}),
        ("claim.prediction.grade", {"catalyst_id": "cat_missing", "followed": "followed", "node_ids": []}),
        ("claim.evidence.link", {**_LINK, "polarity": "supports"}),
        ("claim.evidence.link", {**_LINK, "thesis_id": thesis_id, "catalyst_id": "cat_missing", "polarity": "supports"}),
        ("claim.evidence.confirm", {**_LINK, "thesis_id": thesis_id}),
        ("claim.evidence.remove", {**_LINK, "thesis_id": thesis_id}),
    ):
        assert refused(kind, params) == "not_found", (kind, params)
    added = _claim_job(settings, "claim.catalyst.add", {"thesis_id": thesis_id, **_CATALYST})
    assert added["state"] == "succeeded"
    assert refused("claim.event.match", {"catalyst_id": added["result"]["catalyst_id"], "event_id": "evt_missing"}) == "invalid"


_SHAPES = [
    ("claim.thesis.add", {"theme_id": "t", "company_ids": ["a"], "statement": "S"}, "positive or negative"),
    ("claim.thesis.add", {"theme_id": "t", "company_ids": ["a"], "statement": "S", "sentiment": "neutral"}, "positive or negative"),
    ("claim.thesis.add", {"theme_id": "t", "company_ids": [], "statement": "S", "sentiment": "positive"}, "one or more companies"),
    ("claim.thesis.add", {"theme_id": "t", "company_ids": ["a", "a"], "statement": "S", "sentiment": "positive"}, "twice"),
    ("claim.thesis.add", {"theme_id": "t", "company_ids": ["a"], "statement": "S", "status": "accept", "sentiment": "positive"}, "starts Undecided"),
    ("claim.thesis.reword", {"thesis_id": "t", "statement": " "}, "statement is required"),
    ("claim.thesis.settle", {"thesis_id": "t", "status": "accept", "reason": " "}, "reason is required"),
    ("claim.thesis.settle", {"thesis_id": "t", "status": "reject"}, "reason is required"),
    ("claim.thesis.settle", {"thesis_id": "t", "status": "open", "reason": "R"}, "accept or reject"),
    ("claim.thesis.settle", {"thesis_id": "t", "status": "in", "reason": "R"}, "accept or reject"),
    ("claim.thesis.reopen", {"thesis_id": "t", "reason": ""}, "reason is required"),
    ("claim.catalyst.add", {"thesis_id": "", **_CATALYST}, "thesis_id is required"),
    ("claim.catalyst.add", {"thesis_id": "t", **_CATALYST, "event": "  "}, "event is required"),
    ("claim.catalyst.add", {"thesis_id": "t", **_CATALYST, "outcome": ""}, "outcome is required"),
    ("claim.catalyst.add", {"thesis_id": "t", **_CATALYST, "reason": ""}, "reason is required"),
    ("claim.catalyst.add", {"thesis_id": "t", **_CATALYST, "polarity": "supports"}, "support or detract"),
    ("claim.catalyst.add", {"thesis_id": "t", **_CATALYST, "by_date": "2027-02-30"}, "by_date must be a real date"),
    ("claim.catalyst.add", {"thesis_id": "t", **_CATALYST, "settle_by": "soon"}, "settle_by must be a date"),
    ("claim.catalyst.add", {"thesis_id": "t", **_CATALYST, "settle_by": "2027-03-30"}, "before by_date"),
    *(("claim.catalyst.add", {"thesis_id": "t", **_CATALYST, **_MEASURED, **bad}, because) for bad, because in (
        ({"metric": ""}, "metric is required"), ({"threshold": " "}, "threshold must be one plain number"),
        ({"operator": ""}, "above, at_least, below or at_most"), ({"period_end": ""}, "period_end is required"),
        ({"threshold": "46%"}, "one plain number"), ({"threshold": "1e11"}, "one plain number"),
        ({"threshold": "9" * 400}, "one plain number"), ({"threshold": 10**400}, "one plain number"),
        ({"threshold": True}, "one plain number"), ({"period_start": "2027-01-02"}, "whole months"),
        ({"period_start": "2027-04-01"}, "whole months"), ({"currency": 3}, "currency must be text"),
        (dict.fromkeys(_MEASURED, "") | {"currency": "USD"}, "metric is required"))),
    ("claim.event.match", {"catalyst_id": "c"}, "event_id is required"),
    ("claim.prediction.grade", {"catalyst_id": "c", "followed": "occurred"}, "followed, did_not_follow or open"),
    ("claim.prediction.grade", {"catalyst_id": "c", "followed": "followed", "node_ids": "evt"}, "node_ids must be a list"),
    ("claim.prediction.grade", {"catalyst_id": "c", "followed": "followed", "node_ids": ["a", "a"]}, "twice"),
    ("claim.prediction.grade", {"catalyst_id": "c", "followed": "followed", "node_ids": [""]}, "required"),
    ("claim.evidence.link", {**_LINK, "polarity": "support"}, "supports or contradicts"),
    ("claim.evidence.link", {**_LINK, "node_id": "", "polarity": "supports"}, "node_id is required"),
    ("claim.evidence.confirm", {"thesis_id": "t", "catalyst_id": 3, "node_id": "n"}, "catalyst_id must be text"),
]


@pytest.mark.parametrize(("kind", "params", "because"), [
    *_SHAPES,
    *((kind, {"thesis_id": "t", "catalyst_id": "c"}, "Unknown claim write") for kind in (
        "claim.thesis.edit", "claim.catalyst.edit", "claim.prediction.add", "claim.driver.add", "claim.link.accept",
        "claim.outcome.decide")),
])
def test_claim_writes_are_checked_at_submission(tmp_path: Path, kind: str, params: dict[str, Any], because: str) -> None:
    from stock_ontology.services import ProcessingService, ServiceError

    with pytest.raises(ServiceError, match=because) as refused:
        ProcessingService(_claim_settings(tmp_path)).submit_claim(kind, params)
    assert refused.value.code == "invalid"


def test_an_added_catalyst_takes_a_whole_typed_test_or_none() -> None:
    from stock_ontology.services.processing import check_claim

    plain = {"thesis_id": "t", **_CATALYST}
    for blank in ({}, dict.fromkeys(_MEASURED, ""), dict.fromkeys(_MEASURED, " "), dict.fromkeys(_MEASURED)):
        assert check_claim("claim.catalyst.add", {**plain, **blank}) == plain
    for given, stored in (("138000000000", 138e9), (" -0.12 ", -0.12), (".5", 0.5), (0, 0.0), (4.85, 4.85), (1e22, 1e22)):
        checked = check_claim("claim.catalyst.add", {**plain, **_MEASURED, "threshold": given})
        assert checked == {**plain, **_MEASURED, "threshold": stored}
        assert check_claim("claim.catalyst.add", json.loads(json.dumps(checked))) == checked, "the job checks it again"
    assert check_claim("claim.catalyst.add", {**plain, **_MEASURED, "currency": ""})["currency"] is None


def test_what_a_companys_test_may_name_comes_from_its_registry() -> None:
    from stock_ontology.models import Node
    from stock_ontology.dates import is_whole_months
    from stock_ontology.observations import CURRENCIES, measurable
    from stock_ontology.registry import load_registry

    registry = load_registry(Path(__file__).resolve().parents[1] / "ontology_registry.json")

    def company(name: str, **more: Any) -> Node:
        return Node(id="ent_c", node_type="entity", name=name, summary="s", facets={"entity_type": "company"}, **more)

    general = ["Revenue", "EPS", "Gross margin"]
    for node, names in ((company("Apple"), [*general, "Greater China revenue"]), (company("NVIDIA"), general),
                        (company("Renamed", aliases=["Apple"]), [*general, "Greater China revenue"]),
                        (company("Not in the registry"), general), (None, general)):
        metrics, currencies = measurable(registry, node)
        assert ([m.name for m in metrics], currencies) == (names, CURRENCIES)
    # A reporting currency off the list is still allowed for its own company.
    (apple,) = [c for c in registry.companies if c.name == "Apple"]
    apple.reporting_currency = "PLN"
    assert measurable(registry, company("Apple"))[1] == ("PLN", *CURRENCIES)
    assert measurable(registry, company("NVIDIA"))[1] == CURRENCIES

    for start, end in (("2027-01-01", "2027-03-31"), ("2028-02-01", "2028-02-29"), ("2026-07-01", "2027-06-30")):
        assert is_whole_months(start, end)
    for start, end in (("2027-01-02", "2027-03-31"), ("2027-01-01", "2027-03-30"), ("2028-02-01", "2028-02-28"),
                       ("2027-04-01", "2027-03-31"), ("2026-09-27", "2026-12-26")):
        assert not is_whole_months(start, end)


class _Desk:
    """A thesis on NVIDIA with one Waiting catalyst, a fixed-clock worker, and a scripted LLM.

    `thm_power`, `ent_nvda` and the fact `evt_q3` (RELATES_TO `ent_nvda`, 2026-10-15) come from `seed_web_db`."""

    def __init__(self, tmp_path: Path) -> None:
        from stock_ontology.services import ProcessingService

        self.settings = _claim_settings(tmp_path)
        self.jobs = ProcessingService(self.settings)
        self.clock = _Clock()
        self.links: list[dict[str, Any]] = []
        self.during: Callable[[], None] = lambda: None  # runs while the suggestion call is out
        self.calls: list[tuple[list[Any], list[Any]]] = []
        self.thesis = self.add_thesis()
        self.catalyst = self.add_catalyst(self.thesis)

    def suggest_evidence(self, *, theses: list[Any], records: list[Any], **_: Any) -> Any:
        from stock_ontology.models import EvidenceSuggestions

        self.calls.append((theses, records))
        self.during()
        return EvidenceSuggestions.model_validate({"links": self.links})

    def worker(self) -> Any:
        from stock_ontology.worker import Worker

        return Worker(self.settings, llm_factory=lambda _s: self, clock=self.clock)

    def status(self, kind: str, **params: Any) -> dict[str, Any]:
        ref = self.jobs.submit_claim(f"claim.{kind}", params)
        self.worker().run_once(scan=False)
        return self.jobs.get_status(ref.job_id)

    def claim(self, kind: str, **params: Any) -> dict[str, Any]:
        status = self.status(kind, **params)
        assert status["state"] == "succeeded", status
        return status["result"]

    def refused(self, kind: str, because: str, **params: Any) -> None:
        before = self.rows()
        status = self.status(kind, **params)
        assert (status["state"], status["error_code"]) == ("failed", "invalid"), status
        assert because in status["error"], status["error"]
        assert self.rows() == before

    def add_thesis(self, company: str = "ent_nvda") -> str:
        return str(self.claim("thesis.add", theme_id="thm_power", company_ids=[company], statement="S", sentiment="positive")["thesis_ids"][0])

    def add_catalyst(self, thesis_id: str, **changes: str) -> str:
        return str(self.claim("catalyst.add", thesis_id=thesis_id, **{**_CATALYST, **changes})["catalyst_id"])

    def record(self, node_id: str, day: str | None = "2026-12-05", about: str = "ent_nvda", view: str = "") -> str:
        dated = ({"as_of": day} if view else {"event_date": day}) if day else {}
        facets = {"view_type": view} if view else {"event_type": "news", "status": "occurred"}
        with self.write() as db:
            db.upsert_node(Node(id=node_id, node_type="view" if view else "event", name=node_id, summary="s",
                                facets={**facets, **dated}))
            db.upsert_edge(Edge(id=f"edge_{node_id}", from_id=node_id, to_id=about, relation="RELATES_TO",
                                facets={"basis": "extracted"}, source_doc_id=None, created_at=self.clock()))
        return node_id

    def occurred(self, day: str = "2026-12-05") -> str:
        """Match the desk's catalyst to a news event."""
        self.claim("event.match", catalyst_id=self.catalyst, event_id=self.record("evt_match", day))
        return self.catalyst

    def write(self) -> OntologyDB:
        return OntologyDB(self.settings.db_path, embedding_dim=self.settings.embedding_dim)

    def read(self) -> OntologyDB:
        return OntologyDB(self.settings.db_path, embedding_dim=self.settings.embedding_dim, read_only=True)

    def rows(self) -> dict[str, list[tuple[Any, ...]]]:
        with self.read() as db:
            return {table: sorted((tuple(r) for r in db.conn.execute(f"SELECT * FROM {table}")), key=repr)  # noqa: S608
                    for table in ("claim_theses", "claim_catalysts", "claim_evidence")}

    def evidence(self) -> set[tuple[Any, ...]]:
        return {(catalyst, node, polarity, basis) for _t, catalyst, node, polarity, basis in self.rows()["claim_evidence"]}

    def suggest(self, *records: str) -> str:
        """Run one suggestion job over these records; returns its state."""
        from stock_ontology.services.processing import job_priority

        now = self.clock()
        with self.write() as db:
            job_id = f"job_suggest_{db.conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0]}"
            db.jobs.insert(job_id=job_id, kind="catalyst.suggest", target="", revision="",
                           priority=job_priority("catalyst.suggest"), payload={"node_ids": list(records)},
                           created_at=now.isoformat(), now=now)
        self.worker().run_once(scan=False)
        with self.read() as db:
            job = db.jobs.get(job_id)
            assert job is not None
            return job.state


@pytest.mark.parametrize(("kind", "params", "because"), [
    *_SHAPES,
    ("claim.thesis.settle", {"thesis_id": "{thesis}", "status": "accept", "reason": " "}, "reason is required"),
    ("claim.thesis.settle", {"thesis_id": "{thesis}", "status": "out", "reason": "R"}, "accept or reject"),
    ("claim.catalyst.add", {"thesis_id": "{thesis}", **_CATALYST, "settle_by": "2027-01-01"}, "before by_date"),
    ("claim.catalyst.add", {"thesis_id": "{thesis}", **_CATALYST, **_MEASURED}, "Revenue isn't a metric"),
    ("claim.prediction.grade", {"catalyst_id": "{catalyst}", "followed": "yes", "node_ids": []}, "open"),
    ("claim.evidence.link", {"thesis_id": "{thesis}", "node_id": "evt_q3", "polarity": "support"}, "supports or contradicts"),
])
def test_a_spooled_claim_that_skipped_the_submission_checks_is_refused_by_its_job(
    tmp_path: Path, kind: str, params: dict[str, Any], because: str
) -> None:
    desk = _Desk(tmp_path)
    ids = {"{thesis}": desk.thesis, "{catalyst}": desk.catalyst}
    payload = {key: ids.get(value, value) if isinstance(value, str) else value for key, value in params.items()}
    before = desk.rows()
    ref = desk.jobs._submit("job_spooled", kind, "", "", payload)
    desk.worker().run_once(scan=False)
    status = desk.jobs.get_status(ref.job_id)
    assert (status["state"], status["error_code"]) == ("failed", "invalid"), status
    assert because in status["error"]
    assert desk.rows() == before


def test_claim_rows_take_their_dates_from_the_worker_clock(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    added = desk.clock().isoformat()

    def dates(table: str) -> tuple[Any, ...]:
        with desk.read() as db:
            return tuple(db.conn.execute(f"SELECT created_at, updated_at FROM {table}").fetchone())  # noqa: S608

    assert {dates("claim_theses"), dates("claim_catalysts")} == {(added, added)}
    desk.record("evt_before", "2026-11-23")
    desk.record("evt_added", "2026-11-24")
    desk.refused("event.match", "dated from 2026-11-24 to 2027-03-31", catalyst_id=desk.catalyst, event_id="evt_before")
    desk.clock.advance(86400)
    desk.claim("event.match", catalyst_id=desk.catalyst, event_id="evt_added")
    assert dates("claim_catalysts") == (added, desk.clock().isoformat())
    desk.claim("thesis.settle", thesis_id=desk.thesis, status="reject", reason="R")
    assert dates("claim_theses") == (added, desk.clock().isoformat())


def test_the_by_date_itself_has_not_passed(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    desk.clock.now = datetime(2027, 3, 31, 23, 59, tzinfo=UTC)
    desk.refused("event.did_not_occur", "2027-03-31 hasn't passed", catalyst_id=desk.catalyst)
    desk.clock.now = datetime(2027, 4, 1, 0, 1, tzinfo=UTC)
    desk.claim("event.did_not_occur", catalyst_id=desk.catalyst)
    desk.refused("catalyst.remove", "Waiting", catalyst_id=desk.catalyst)


def test_a_matched_event_that_lost_its_date_takes_no_evidence(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    catalyst = desk.occurred()
    desk.record("evt_later", "2027-01-05")
    with desk.write() as db:
        db.conn.execute("UPDATE nodes SET facets_json = json_remove(facets_json, '$.event_date') WHERE id = 'evt_match'")
        db.conn.commit()
    desk.refused("evidence.link", "can't be evidence", thesis_id=desk.thesis, catalyst_id=catalyst,
                 node_id="evt_later", polarity="supports")
    desk.refused("prediction.grade", "can't be evidence", catalyst_id=catalyst, followed="followed", node_ids=["evt_later"])


def test_a_grade_is_written_whole_or_not_at_all(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from stock_ontology.db.claims import ClaimStore

    desk = _Desk(tmp_path)
    catalyst = desk.occurred()
    desk.record("evt_later", "2027-01-05")
    before = desk.rows()

    def broken(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("disk trouble")

    monkeypatch.setattr(ClaimStore, "set_followed", broken)
    status = desk.status("prediction.grade", catalyst_id=catalyst, followed="followed", node_ids=["evt_later"])
    assert status["state"] == "queued" and "disk trouble" in status["error"]
    assert desk.rows() == before


def test_a_grade_back_to_waiting_can_be_graded_the_other_way_with_a_considered_record(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    catalyst = desk.occurred()
    desk.record("evt_a", "2027-01-05")
    desk.record("evt_b", "2027-01-06")
    desk.claim("prediction.grade", catalyst_id=catalyst, followed="followed", node_ids=["evt_a"])
    desk.refused("prediction.grade", "new event against", catalyst_id=catalyst, followed="open", node_ids=[])
    desk.claim("evidence.link", thesis_id=desk.thesis, catalyst_id=catalyst, node_id="evt_b", polarity="contradicts")
    desk.refused("prediction.grade", "names no records", catalyst_id=catalyst, followed="open", node_ids=["evt_b"])
    desk.claim("prediction.grade", catalyst_id=catalyst, followed="open", node_ids=[])
    desk.claim("prediction.grade", catalyst_id=catalyst, followed="did_not_follow", node_ids=["evt_a"])
    assert desk.evidence() == {(catalyst, "evt_a", "contradicts", "confirmed"), (catalyst, "evt_b", "contradicts", "confirmed")}


def test_evidence_and_catalysts_can_change_on_a_settled_thesis_and_its_answers_cannot(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    catalyst = desk.occurred()
    for node_id in ("evt_a", "evt_b", "evt_c"):
        desk.record(node_id, "2027-01-05")
    desk.claim("prediction.grade", catalyst_id=catalyst, followed="followed", node_ids=["evt_a"])
    waiting = desk.add_catalyst(desk.thesis)
    desk.claim("thesis.settle", thesis_id=desk.thesis, status="accept", reason="R")
    for target in (None, catalyst):
        for node_id in ("evt_b", "evt_c"):
            desk.claim("evidence.link", thesis_id=desk.thesis, catalyst_id=target, node_id=node_id, polarity="supports")
        desk.claim("evidence.remove", thesis_id=desk.thesis, catalyst_id=target, node_id="evt_c")
    desk.claim("evidence.confirm", thesis_id=desk.thesis, catalyst_id=catalyst, node_id="evt_b")
    desk.claim("catalyst.remove", catalyst_id=waiting)
    desk.refused("event.match", "settled", catalyst_id=desk.add_catalyst(desk.thesis), event_id="evt_a")
    assert desk.evidence() == {(catalyst, "evt_a", "supports", "confirmed"), (catalyst, "evt_b", "supports", "confirmed"),
                               (None, "evt_b", "supports", "suggested")}
    # Reopening takes nothing in.
    desk.claim("thesis.reopen", thesis_id=desk.thesis, reason="Again.")
    assert (None, "evt_b", "supports", "suggested") in desk.evidence()


def test_the_model_is_offered_only_what_each_target_can_take_and_other_links_are_dropped(
    tmp_path: Path, caplog: pytest.LogCaptureFixture,
) -> None:
    desk = _Desk(tmp_path)
    catalyst, waiting = desk.occurred(), desk.add_catalyst(desk.thesis)
    second, foundry = desk.add_thesis(), desk.add_thesis("ent_tsmc")
    settled = desk.add_thesis()
    desk.claim("thesis.settle", thesis_id=settled, status="reject", reason="R")
    desk.record("evt_new", "2026-12-05")  # dated the day of the match
    desk.record("vw_early", "2026-12-04", view="rumor")
    desk.record("vw_tsmc", "2026-12-06", about="ent_tsmc", view="analyst_report")
    desk.record("vw_own", "2026-12-06", view="pm_view")
    desk.record("vw_undated", None, view="rumor")
    desk.record("evt_kenji", "2026-12-06", about="ent_kenji")  # about no company
    offered = ("evt_new", "vw_early", "vw_tsmc", "vw_own", "vw_undated", "evt_kenji")

    def link(thesis_id: str, catalyst_id: str | None, node_id: str, polarity: str = "supports") -> dict[str, Any]:
        return {"thesis_id": thesis_id, "catalyst_id": catalyst_id, "node_id": node_id, "polarity": polarity}

    good = [link(desk.thesis, catalyst, "evt_new"), link(desk.thesis, None, "vw_early", "contradicts"),
            link(second, None, "evt_new", "contradicts"), link(foundry, None, "vw_tsmc")]
    desk.links = [
        link(desk.thesis, catalyst, "vw_early"), link(desk.thesis, waiting, "evt_new"), link(second, catalyst, "evt_new"),
        link(settled, None, "evt_new"), link(foundry, None, "evt_new"), link(desk.thesis, None, "vw_own"),
        link(desk.thesis, None, "vw_undated"), link(desk.thesis, None, "evt_match"), link(desk.thesis, None, "evt_kenji"),
        link("ths_made_up", None, "evt_new"), link(desk.thesis, "cat_made_up", "evt_new"),
        *good, link(desk.thesis, catalyst, "evt_new", "contradicts"),  # the first answer for a target is kept
    ]
    with caplog.at_level("WARNING"):
        assert desk.suggest(*offered) == "succeeded"
    assert {row for row in desk.rows()["claim_evidence"]} == {
        (g["thesis_id"], g["catalyst_id"], g["node_id"], g["polarity"], "suggested") for g in good}
    assert "can't take" in caplog.text
    ((theses, records),) = desk.calls
    assert {r["id"]: r["date"] for r in records} == {
        "evt_new": "2026-12-05", "vw_early": "2026-12-04", "vw_tsmc": "2026-12-06"}
    assert {t["id"]: sorted(t["record_ids"]) for t in theses} == {
        desk.thesis: ["evt_new", "vw_early"], second: ["evt_new", "vw_early"], foundry: ["vw_tsmc"]}
    assert [(c["id"], c["record_ids"]) for t in theses for c in t["catalysts"]] == [(catalyst, ["evt_new"])]

    # A linked record is not stored again for its target, and keeps what it says.
    desk.links = [link(desk.thesis, catalyst, "evt_new", "contradicts")]
    stored = desk.rows()
    assert desk.suggest("evt_new") == "succeeded"
    assert desk.rows() == stored


def test_a_suggestion_is_dropped_when_its_target_changed_during_the_call(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    catalyst, second = desk.occurred(), desk.add_thesis()
    desk.record("evt_new", "2026-12-06")
    desk.links = [{"thesis_id": thesis, "catalyst_id": target, "node_id": "evt_new", "polarity": "supports"}
                  for thesis, target in ((desk.thesis, None), (desk.thesis, catalyst), (second, None))]

    def settle() -> None:
        with desk.write() as db, db.transaction():
            db.claims.set_thesis_status(desk.thesis, "accept", "R", desk.clock().isoformat())

    desk.during = settle
    assert desk.suggest("evt_new") == "succeeded"
    assert [row[:3] for row in desk.rows()["claim_evidence"]] == [(second, None, "evt_new")]


def test_a_suggestion_job_with_nothing_left_to_ask_makes_no_call(tmp_path: Path) -> None:
    desk = _Desk(tmp_path)
    desk.record("evt_new", "2026-12-06")
    desk.claim("thesis.settle", thesis_id=desk.thesis, status="accept", reason="R")
    assert desk.suggest("evt_new") == "succeeded"
    assert desk.suggest("evt_gone") == "failed"
    assert desk.calls == []


# --- suggestions on every ingestion path (proposals catalyst-resolution, claim-contract)


class _OfferLLM(_ScriptLLM):
    """Records each offered record; suggests nothing, or fails."""

    def __init__(self, *, failing: bool = False, **hooks: Any) -> None:
        super().__init__(**hooks)
        self.failing = failing
        self.offers: list[list[str]] = []

    def suggest_evidence(self, *, theses: list[Any], records: list[Any], **_: Any) -> Any:
        from stock_ontology.models import EvidenceSuggestions

        self.offers.append([r["name"] for r in records])
        if self.failing:
            raise RuntimeError("suggestion provider down")
        return EvidenceSuggestions(links=[])


def _watched(tmp_path: Path, llm: Any, *, status: str = "open") -> tuple[Settings, _Clock]:
    """A workspace whose one company, from `seed.md`, has a thesis, Open by default."""
    settings = _workspace(tmp_path)
    clock = _Clock()
    _note(settings, "seed.md", "Seed event\n")
    ProcessingService(settings).request_processing("seed.md")
    _worker(settings, llm, clock).run_once(scan=False)
    with OntologyDB(settings.db_path, embedding_dim=DIM) as db:
        db.upsert_node(Node(id="thm", node_type="theme", name="Theme", summary="s", facets={"stage": "emerging"}))
        company = db.find_by_name_or_alias(COMPANY, node_type="entity")
        assert company is not None
        (thesis,) = db.claims.add_theses("thm", [company.id], "S", "positive", clock().isoformat())
        with db.transaction():
            db.claims.set_thesis_status(thesis, status, "R", clock().isoformat())
    llm.offers.clear()
    return settings, clock


def _ingest_by(settings: Settings, path: str, *, force: bool = False) -> None:
    """Spool the path's job, unless it is the worker's own scan."""
    jobs = ProcessingService(settings)
    if path == "ingest":
        jobs.submit_operator("ingest", {"force": force, "data_dir": str(settings.data_dir)})
    elif path == "process":
        for name in ("a.md", "b.md"):
            jobs.request_processing(name)


def _suggest_jobs(settings: Settings) -> list[Any]:
    with _read(settings) as db:
        return [job for job in db.jobs.list() if job.kind == "catalyst.suggest"]


PATHS = pytest.mark.parametrize("path", ["process", "scan", "ingest"])


@PATHS
def test_each_new_note_gets_one_suggestion_job_of_its_own_and_is_never_offered_again(tmp_path: Path, path: str) -> None:
    llm = _OfferLLM()
    settings, clock = _watched(tmp_path, llm)
    _note(settings, "a.md", "Alpha event\n2026-11-20\n")
    _note(settings, "b.md", "Beta event\n2026-11-20\n")
    _note(settings, "empty.md", "\n")
    _ingest_by(settings, path)
    _worker(settings, llm, clock).run_once(scan=path == "scan")
    assert sorted(llm.offers) == [["Alpha event"], ["Beta event"]]
    with _read(settings) as db:
        log = db.get_ingestion_log()
    jobs = {job.target: job for job in _suggest_jobs(settings)}
    assert set(jobs) == {"a.md", "b.md"} and len(_suggest_jobs(settings)) == 2, "none for the seed or an empty note"
    for name, job in jobs.items():
        assert (job.job_id, job.revision, job.state) == (
            f"job_suggest_{log[name]['doc_id']}", log[name]["content_hash"], "succeeded")

    # A later scan, forced ingest, or Process of the same notes, changed or moved, offers nothing more.
    _note(settings, "b.md", "Beta event, rewritten\n")
    (settings.data_dir / "a.md").rename(settings.data_dir / "moved.md")
    for later in ("scan", "ingest"):
        clock.advance(60)
        _ingest_by(settings, later, force=True)
        _worker(settings, llm, clock).run_once(scan=later == "scan")
    for name in ("moved.md", "b.md"):
        clock.advance(60)
        ref = ProcessingService(settings).request_processing(name)
        _worker(settings, llm, clock).run_once(scan=False)
        assert ProcessingService(settings).get_status(ref.job_id)["state"] == "succeeded"
    assert len(llm.offers) == 2 and len(_suggest_jobs(settings)) == 2


@PATHS
def test_a_failing_suggestion_never_fails_the_job_that_ingests_the_note(tmp_path: Path, path: str) -> None:
    llm = _OfferLLM(failing=True)
    settings, clock = _watched(tmp_path, llm)
    _note(settings, "a.md", "Alpha event\n2026-11-20\n")
    _note(settings, "b.md", "Beta event\n2026-11-20\n")
    consensus = len(llm.consensus_calls)
    _ingest_by(settings, path)
    _worker(settings, llm, clock).run_once(scan=path == "scan")
    for _ in range(3):
        clock.advance(600)
        _worker(settings, llm, clock).run_once(scan=False)
    with _read(settings) as db:
        states = {(job.kind, job.state, job.attempts) for job in db.jobs.list() if job.target != "seed.md"}
        assert {"a.md", "b.md"} <= set(db.get_ingestion_log())
        assert db.jobs.pending_consensus() == []
    ingesting = "process" if path == "process" else "ingest"
    assert states == {(ingesting, "succeeded", 1), ("catalyst.suggest", "failed", 3)}
    assert len(llm.consensus_calls) > consensus, "consensus ran as usual"


@PATHS
def test_no_suggestion_job_is_queued_for_a_company_with_no_open_thesis(tmp_path: Path, path: str) -> None:
    llm = _OfferLLM()
    settings, clock = _watched(tmp_path, llm, status="accept")
    _note(settings, "a.md", "Alpha event\n2026-11-20\n")
    _note(settings, "b.md", "Beta event\n2026-11-20\n")
    _ingest_by(settings, path)
    _worker(settings, llm, clock).run_once(scan=path == "scan")
    assert (llm.offers, _suggest_jobs(settings)) == ([], [])


@PATHS
def test_an_attempt_whose_note_never_commits_queues_no_suggestion(tmp_path: Path, path: str) -> None:
    """The job is queued in the note's own transaction: a lost lease rolls both back, and the attempt
    that commits the note queues it once."""
    lapses = [False]
    clock_ref: list[_Clock] = []

    def lapse(_call: int) -> None:
        if lapses[0]:
            lapses[0] = False
            clock_ref[0].advance(31)

    llm = _OfferLLM(on_extract=lapse)
    settings, clock = _watched(tmp_path, llm)
    clock_ref.append(clock)
    _note(settings, "a.md", "Alpha event\n2026-11-20\n")
    _note(settings, "b.md", "Beta event\n2026-11-20\n")
    _ingest_by(settings, path)
    lapses[0] = True
    worker = _worker(settings, llm, clock)
    seen: list[int] = []
    original = worker._execute

    def execute(job: Any) -> None:
        original(job)
        if not lapses[0] and not seen:
            with _read(settings) as db:
                logged = {n for n in ("a.md", "b.md") if db.get_note_state(n)}
            seen.append(len(_suggest_jobs(settings)))
            assert logged == set() and seen == [0], "nothing is left of the attempt that lost its lease"

    worker._execute = execute  # type: ignore[method-assign]
    worker.run_once(scan=path == "scan")
    assert seen == [0]
    clock.advance(600)
    _worker(settings, llm, clock).run_once(scan=True)
    assert sorted(llm.offers) == [["Alpha event"], ["Beta event"]]
    assert sorted(job.target for job in _suggest_jobs(settings)) == ["a.md", "b.md"]


def _raise_down(**_kwargs: Any) -> Any:
    raise RuntimeError("The provider is down.")


def test_a_notes_latest_job_is_never_its_suggestion_job(tmp_path: Path) -> None:
    """The reader shows this job. The suggestion job is created while the ingesting job still runs, so
    it must neither hide that job's failure nor stand in for a scanned note's missing one."""
    llm = _OfferLLM()
    settings, clock = _watched(tmp_path, llm)
    service = ProcessingService(settings)
    _note(settings, "a.md", "Alpha event\n2026-11-20\n")
    _note(settings, "b.md", "Beta event\n2026-11-20\n")
    consensus = llm.synthesize_consensus
    llm.synthesize_consensus = _raise_down  # type: ignore[method-assign]
    ref = service.request_processing("a.md")
    clock.now = datetime.now(UTC)  # a submission is stamped with the real time, so the suggestion job is newer
    for _ in range(4):
        clock.advance(600)
        _worker(settings, llm, clock).run_once(scan=False)
    assert [(job.target, job.state) for job in _suggest_jobs(settings)] == [("a.md", "succeeded")]
    failed = service.get_status(ref.job_id)
    assert failed["state"] == "failed"
    assert service.latest_for_note("a.md") == failed

    llm.synthesize_consensus = consensus  # type: ignore[method-assign]
    clock.advance(600)
    _worker(settings, llm, clock).run_once(scan=True)
    assert sorted(job.target for job in _suggest_jobs(settings)) == ["a.md", "b.md"]
    assert service.latest_for_note("b.md") is None, "a scanned note has no job of its own"


@pytest.mark.parametrize("path", ["ingest", "scan"])
def test_a_batch_that_lost_its_lease_after_one_note_still_ingests_the_rest_and_reports_failures(
    tmp_path: Path, path: str
) -> None:
    """The first logged note used to move the whole job past its write, so the retry skipped every
    other note, dropped their errors, and reported success (live test, 2026-11-29)."""
    clock_ref: list[_Clock] = []
    lapses = [True]

    class _Llm(_ScriptLLM):
        def extract_document(self, *, source_meta: dict[str, Any], text: str, **kw: Any) -> ExtractionResult:
            name = str(source_meta["file_path"])
            if name == "c.md" and lapses[0]:
                lapses[0] = False
                clock_ref[0].advance(31)
            if name == "b.md":
                raise RuntimeError("bad answer")
            return super().extract_document(source_meta=source_meta, text=text, **kw)

    llm = _Llm()
    settings = _workspace(tmp_path)
    clock = _Clock()
    clock_ref.append(clock)
    for name in ("a.md", "b.md", "c.md", "d.md"):
        _note(settings, name, f"{name} event\n")
    _ingest_by(settings, path)
    for _ in range(4):
        _worker(settings, llm, clock).run_once(scan=path == "scan")
        clock.advance(60)
    with _read(settings) as db:
        assert set(db.get_ingestion_log()) == {"a.md", "c.md", "d.md"}
        (job, *_) = [job for job in db.jobs.list() if job.kind == "ingest" and job.attempts > 1]
        assert job.state == "succeeded" and job.result is not None
        assert [error[0] for error in job.result["errors"]] == ["b.md"]
    assert llm.extract_calls.count("a.md") == 1, "a logged note is not read again"


def test_a_long_batch_keeps_its_lease_while_notes_fail(tmp_path: Path) -> None:
    """A failed note saves nothing, so it used to renew nothing: a run of them outlived the lease."""
    clock_ref: list[_Clock] = []

    class _Llm(_ScriptLLM):
        def extract_document(self, *, source_meta: dict[str, Any], text: str, **kw: Any) -> ExtractionResult:
            clock_ref[0].advance(20)  # the test worker's lease is 30 seconds
            if source_meta["file_path"] != "e.md":
                raise RuntimeError("bad answer")
            return super().extract_document(source_meta=source_meta, text=text, **kw)

    settings = _workspace(tmp_path)
    clock = _Clock()
    clock_ref.append(clock)
    for name in ("a.md", "b.md", "c.md", "d.md", "e.md"):
        _note(settings, name, f"{name} event\n")
    _ingest_by(settings, "ingest")
    _worker(settings, _Llm(), clock).run_once(scan=False)
    with _read(settings) as db:
        (job,) = [job for job in db.jobs.list() if job.kind == "ingest"]
        assert (job.state, job.attempts) == ("succeeded", 1)
        assert set(db.get_ingestion_log()) == {"e.md"}


def test_one_notes_many_model_calls_keep_the_lease(tmp_path: Path) -> None:
    """A note is three staged calls, and each regeneration repeats some of them."""
    clock_ref: list[_Clock] = []
    stages: list[str] = []

    class _Staged(_ScriptLLM):
        def extract_stage(self, *, stage: str, source_meta: dict[str, Any], text: str, **kw: Any) -> ExtractionResult:
            stages.append(stage)
            clock_ref[0].advance(20)
            return ExtractionResult() if stage != "entities" else ExtractionResult(entities=[ExtractedEntity(
                temp_id="e_acme", name=COMPANY, summary="Robots.", entity_type="company")])

    settings = _workspace(tmp_path)
    clock = _Clock()
    clock_ref.append(clock)
    _note(settings, "a.md", "Alpha\n")
    ref = ProcessingService(settings).request_processing("a.md")
    _worker(settings, _Staged(), clock).run_once(scan=False)
    status = ProcessingService(settings).get_status(ref.job_id)
    assert (status["state"], status["attempts"], stages) == ("succeeded", 1, ["entities", "events", "views"])


def _companies(tmp_path: Path, letters: str) -> tuple[Settings, _Clock]:
    """A workspace holding the seed note's company, then one company per letter."""
    settings = _workspace(tmp_path)
    clock = _Clock()
    _note(settings, "seed.md", "Seed event\n")
    ProcessingService(settings).request_processing("seed.md")
    _worker(settings, _ScriptLLM(), clock).run_once(scan=False)
    with OntologyDB(settings.db_path, embedding_dim=DIM) as db:
        for n in letters:
            db.upsert_node(Node(id=f"ent_{n}", node_type="entity", name=f"Company {n}", summary="s",
                                facets={"entity_type": "company", "sector": "Tech"}))
            db.upsert_node(Node(id=f"evt_{n}", node_type="event", name=f"Event {n}", summary="s",
                                facets={"event_type": "news"}))
            db.upsert_edge(Edge(id=f"edg_{n}", from_id=f"evt_{n}", to_id=f"ent_{n}", relation="RELATES_TO",
                                facets={"basis": "extracted"}))
    return settings, clock


def test_a_batch_interrupted_in_consensus_resumes_there_and_keeps_its_note_errors(tmp_path: Path) -> None:
    """A retry refreshes only the companies still pending, even for `--rebuild-consensus`, and the
    report still names the note that failed before the interruption."""
    settings, clock = _companies(tmp_path, "BCD")
    lapses = [True]

    def consensus(call: int, _company: Node) -> None:
        if call == 3 and lapses[0]:
            lapses[0] = False
            clock.advance(31)

    def extract(_call: int) -> None:
        raise RuntimeError("bad answer")

    llm = _ScriptLLM(on_extract=extract, on_consensus=consensus)
    _note(settings, "a.md", "Alpha\n")
    ProcessingService(settings).submit_operator(
        "ingest", {"force": False, "rebuild_consensus": True, "data_dir": str(settings.data_dir)})
    for _ in range(2):
        _worker(settings, llm, clock).run_once(scan=False)
        clock.advance(60)
    with _read(settings) as db:
        (job,) = [job for job in db.jobs.list() if job.kind == "ingest"]
    assert (job.state, job.attempts) == ("succeeded", 2)
    assert job.result is not None and [error[0] for error in job.result["errors"]] == ["a.md"]
    assert job.result["files_scanned"] == 2
    assert sorted(llm.consensus_calls) == sorted([llm.consensus_calls[2], *{*llm.consensus_calls}]), "one call twice"
    assert len({*llm.consensus_calls}) == 4


def test_failing_consensus_calls_keep_the_lease(tmp_path: Path) -> None:
    settings, clock = _companies(tmp_path, "BC")

    def consensus(_call: int, _company: Node) -> None:
        clock.advance(20)
        raise RuntimeError("down")

    ProcessingService(settings).submit_operator(
        "ingest", {"force": False, "rebuild_consensus": True, "data_dir": str(settings.data_dir)})
    llm = _ScriptLLM(on_consensus=consensus)
    _worker(settings, llm, clock).run_once(scan=False)
    assert len(llm.consensus_calls) >= 3
    with _read(settings) as db:
        (job,) = [job for job in db.jobs.list() if job.kind == "ingest"]
    assert (job.state, job.attempts) == ("succeeded", 1)


def test_claim_routes_queue_jobs_only_with_actions_enabled(tmp_path: Path) -> None:
    from web_support import FakeWebLLM

    settings = _claim_settings(tmp_path)
    llm = FakeWebLLM()
    body = {"kind": "claim.thesis.add", "params": {"theme_id": "thm_power", "company_ids": ["ent_nvda"], "statement": "S",
                                                   "sentiment": "positive"}}
    readonly = TestClient(create_app(settings, llm=llm, agent_model=llm.model))
    assert readonly.post("/api/claims", json=body).status_code == 503
    assert "data-claim-kind" not in readonly.get("/theme/thm_power").text

    client = TestClient(create_app(settings, llm=llm, agent_model=llm.model, note_actions=True))
    assert 'data-claim-kind="claim.thesis.add"' in client.get("/theme/thm_power").text
    queued = client.post("/api/claims", json=body)
    assert queued.status_code == 202 and queued.json()["state"] == "queued"
    bad = client.post("/api/claims", json={"kind": "claim.prediction.add", "params": {
        "thesis_id": "t", "by_date": "end of Q2", "polarity": "support", "outcome": "X", "reason": "R",
    }})
    assert bad.status_code == 422
    assert client.post("/api/claims", json={"kind": "note.relink", "params": {}}).status_code == 422
