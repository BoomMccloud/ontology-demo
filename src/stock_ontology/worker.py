"""Background worker: the only code that opens `ontology.db` for writing.

Adapters submit jobs to the command spool (`services.ProcessingService`). The worker moves
submissions into the `jobs` table, claims the most urgent due job under a lease, runs its
executor, and records the outcome. Every graph commit made for a job checks that the claim is
still held, so an attempt whose lease expired cannot publish. A change of the applied registry
reopens the connection and retries; other failures retry three times with exponential backoff
from 60 seconds, except invalid input and conflicts, which fail at once.

The registry rollout preview also lives here because it writes a disposable copy.
Registry publication is a job too, though it changes only the registry file.
"""

from __future__ import annotations

import json
import logging
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

from stock_ontology.config import NoteConflictError, Settings, note_revision
from stock_ontology.db import TERMINAL_STATES, Job, LeaseLostError, OntologyDB, RegistryChangedError
from stock_ontology.pipeline import IngestionPipeline, IngestReport, reembed_all_nodes, reembed_nodes
from stock_ontology.registry import (
    OntologyRegistry,
    RegistryPublication,
    RegistrySuggestions,
    fiscal_year_problems,
    load_registry,
    normalize_name_key,
    normalize_ticker,
    save_registry_json,
)
from stock_ontology.repair import RepairReport, repair_ontology, validate_rollout
from stock_ontology.services import (
    BACKOFF_SECONDS,
    MAX_ATTEMPTS,
    NotesService,
    ProcessingService,
    RegistryService,
    ServiceError,
    job_priority,
)
from stock_ontology.services.processing import JOB_KINDS, SCAN_PRIORITY, SUGGEST_KIND, WINDOW_KIND
from stock_ontology.services.notes import has_changes
from stock_ontology.services.corrections import review_note_correction
from stock_ontology.services.processing import (
    DRIVER_FIELDS,
    PREDICTION_FIELDS,
    check_thesis,
    claim_date,
    process_job_id,
)
from stock_ontology.services.registry import changed_fields, identity_labels, labels_taken, unique_labels

logger = logging.getLogger(__name__)

DEFAULT_LEASE_SECONDS = 900
# Reopen-and-retry limit when the applied registry keeps changing under one attempt.
REGISTRY_REOPENS = 3
# How often the service loop looks for spooled submissions between notes scans.
SPOOL_SECONDS = 2.0


class _Superseded(Exception):
    """The note changed after this job was queued; a job for the current revision replaces it."""


def load_suggestions(path: Path, fallback: RegistrySuggestions) -> RegistrySuggestions:
    if not path.exists():
        return fallback
    return RegistrySuggestions.model_validate(json.loads(path.read_text(encoding="utf-8"))["suggestions"])


def load_repair_registry(registry_path: Path) -> OntologyRegistry:
    """The published registry with its pending suggestions, as `repair` reviews it."""
    reg = load_registry(registry_path)
    reg.suggestions = load_suggestions(registry_path.with_suffix(".suggestions.json"), reg.suggestions)
    return reg


def _rows_digest(rows: list[str]) -> str:
    return sha256(json.dumps(rows).encode("utf-8")).hexdigest()


def _jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value))


@dataclass(frozen=True)
class RolloutPlan:
    """A repair previewed on a copy, and the state it must still match when applied."""

    before: list[str]
    after: list[str]
    planned: RepairReport
    applied_version: int | None
    old_revision: str | None
    old_stamp: str | None
    published_revision: str
    record_diff: list[dict[str, Any]] | None = None

    def job_payload(self, settings: Settings, *, adoption: bool, reembed: bool = False) -> dict[str, Any]:
        return {
            "registry_path": str(settings.registry_path), "data_dir": str(settings.data_dir),
            "adoption": adoption, "reembed": reembed, "published_revision": self.published_revision,
            "old_revision": self.old_revision, "old_stamp": self.old_stamp,
            "before": _rows_digest(self.before), "after": _rows_digest(self.after),
            "plan": sha256(json.dumps([self.before, self.after]).encode("utf-8")).hexdigest(),
            "planned": _jsonable(asdict(self.planned)),
            **({"browser_record": True} if self.record_diff is not None else {}),
        }


def _rollout_record_metadata(
    db: OntologyDB, applied: OntologyRegistry, target: OntologyRegistry,
) -> list[dict[str, Any]]:
    """Update uniquely linked metadata without repairing unrelated data."""
    editable = {"version", "companies", "themes"}
    current_other = {key: value for key, value in applied.official_definitions().items() if key not in editable}
    target_other = {key: value for key, value in target.official_definitions().items() if key not in editable}
    if current_other != target_other or any(
        len(getattr(applied, group)) != len(getattr(target, group)) for group in ("companies", "themes")
    ):
        raise ServiceError("conflict", "This revision requires a full CLI registry apply.")

    diff = []
    for group, node_type in (("companies", "entity"), ("themes", "theme")):
        for old, new in zip(getattr(applied, group), getattr(target, group), strict=True):
            edits = changed_fields(old.model_dump(), new.model_dump())
            if not edits:
                continue
            nodes = db.list_nodes(node_type=node_type, limit=-1)
            matches = []
            for node in nodes:
                if node_type == "entity":
                    if node.facets.get("entity_type") != "company":
                        continue
                    ticker = node.facets.get("ticker")
                    match = applied.resolve_company(node.name, ticker=str(ticker) if ticker else None, aliases=node.aliases)
                else:
                    match = applied.resolve_theme(node.name, aliases=node.aliases)
                if match is not None and match.spec == old:
                    matches.append(node)

            entry: dict[str, Any] = {"record": old.name, "changes": edits, "effect": "registry_only"}
            if len(matches) > 1:
                entry["effect"] = "ambiguous"
            elif matches:
                node = matches[0]
                requested = {edit["field"]: edit["after"] for edit in edits}
                introduced = identity_labels(requested.get("name"), *requested.get("aliases", []))
                ticker = normalize_ticker(requested.get("ticker"))
                others = [other for other in nodes if other.id != node.id]
                if labels_taken(introduced, (identity_labels(other.name, *other.aliases) for other in others)) or any(
                    ticker and node_type == "entity"
                    and other.facets.get("entity_type") == "company"
                    and normalize_ticker(str(other.facets.get("ticker") or "")) == ticker
                    for other in others
                ):
                    entry["effect"] = "ambiguous"
                else:
                    aliases = node.aliases
                    name = requested.get("name", node.name)
                    if "aliases" in requested or name != node.name:
                        removed = set(map(normalize_name_key, old.aliases)) - set(map(normalize_name_key, new.aliases))
                        aliases = unique_labels(
                            [alias for alias in node.aliases if normalize_name_key(alias) not in removed]
                            + list(requested.get("aliases", [])), excluding=name,
                        )
                    facets = node.facets.copy()
                    for field in ("ticker", "sector", "stage"):
                        if field in requested:
                            if requested[field] is None:
                                facets.pop(field, None)
                            else:
                                facets[field] = requested[field]
                    if (name, aliases, facets) != (node.name, node.aliases, node.facets):
                        original_values = {"name": node.name, "aliases": node.aliases, **node.facets}
                        update_values = {"name": name, "aliases": aliases, **facets}
                        graph_changes = changed_fields(
                            original_values, {key: update_values.get(key) for key in ("name", "aliases", "ticker", "sector", "stage")}
                        )
                        with db.checking_against(target):
                            db.upsert_node(node.model_copy(update={"name": name, "aliases": aliases, "facets": facets}))
                        entry.update(effect="linked", graph_id=node.id, graph_changes=graph_changes)
            diff.append(entry)
    return diff


def plan_rollout(
    settings: Settings, target: OntologyRegistry, *, adoption: bool, browser_record: bool = False,
) -> RolloutPlan:
    """Run the repair on a disposable copy of the database and report the row diff."""
    published_revision = load_registry(settings.registry_path).revision()
    if adoption and published_revision != target.revision():
        raise ValueError("The published registry changed. Run a new preview.")  # noqa: TRY003
    with tempfile.TemporaryDirectory(prefix="ontology-rollout-") as temp_dir:
        copy_path = Path(temp_dir) / "preview.db"
        with OntologyDB(settings.db_path, embedding_dim=settings.embedding_dim, read_only=True) as source:
            source.copy_to(copy_path)
        with OntologyDB(copy_path, embedding_dim=settings.embedding_dim) as preview:
            applied = preview.applied_registry()
            old_revision = applied.revision() if applied else None
            old_stamp = preview.get_metadata("registry_version")
            if adoption and applied and old_revision != target.revision() and (
                not target.publications or target.publications[-1].revision != target.revision()
            ):
                raise ValueError("Publish this registry proposal using registry-publish before applying it.")  # noqa: TRY003
            if not adoption and (old_revision or old_stamp) and (
                old_revision != target.revision() if applied else old_stamp != target.schema_stamp()
            ):
                raise ValueError("Use registry-apply to review and adopt a different registry version.")  # noqa: TRY003
            before = preview.registry_rollout_rows()
            record_diff = None
            if browser_record:
                if not RegistryService.browser_publication(preview, target, applied):
                    raise ServiceError("conflict", "Only an outstanding browser record edit can be applied here.")
                assert applied is not None
                record_diff = _rollout_record_metadata(preview, applied, target)
                planned = RepairReport()
            else:
                planned = repair_ontology(preview, target, data_dir=settings.data_dir)
            validate_rollout(preview, target)
            after = preview.registry_rollout_rows()
    return RolloutPlan(
        before=before, after=after, planned=planned, applied_version=applied.version if applied else None,
        old_revision=old_revision, old_stamp=old_stamp, published_revision=published_revision, record_diff=record_diff,
    )


def _event_date(event: Any) -> str | None:
    value = event.facets.get("event_date") if event is not None else None
    return str(value) if value else None


def _offered_event(event: Any) -> dict[str, Any]:
    return {"id": event.id, "name": event.name, "summary": event.summary, "event_date": _event_date(event)}


def _offered_predictions(db: OntologyDB, predictions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What the LLM sees of each prediction and its drivers: what each watches for, its verdict, and
    its evidence so far."""
    offered = []
    for prediction in predictions:
        links = [link for link in db.claims.prediction_links(prediction["id"]) if link["state"] != "rejected"]
        names = {node.id: node.name for node in db.get_nodes([str(link["event_id"]) for link in links])}

        def seen(row: dict[str, Any], keys: tuple[str, ...], driver_id: str | None) -> dict[str, Any]:
            return {
                "id": row["id"], **{key: row[key] for key in keys}, "verdict": row["verdict"],
                "evidence": [{"event_id": str(link["event_id"]), "name": names.get(str(link["event_id"]), ""),
                              "role": str(link["role"])} for link in links if link["driver_id"] == driver_id],
            }

        offered.append({
            **seen(prediction, PREDICTION_FIELDS, None),
            "drivers": [seen(driver, DRIVER_FIELDS, driver["id"]) for driver in prediction["drivers"]],
        })
    return offered


def _checked_links(
    db: OntologyDB, answer: list[Any], predictions: list[dict[str, Any]], about: set[tuple[str, str]],
) -> list[dict[str, Any]]:
    """Keep the suggested links that join one offered driver or outcome, in a role it takes, to a new
    event about its company. A `same_as_event_id` that names no stored event, or the link's own event,
    is dropped."""
    companies = {str(p["id"]): str(p["company_id"]) for p in predictions}
    drivers = {str(d["id"]): companies[str(p["id"])] for p in predictions for d in p["drivers"]}
    repeats = {link.same_as_event_id for link in answer if link.same_as_event_id}
    stored = {node.id for node in db.get_nodes(sorted(repeats)) if node.node_type == "event"}
    kept = []
    for link in answer:
        if (link.driver_id is None) == (link.prediction_id is None):
            continue
        if (link.role == "occurred") != (link.driver_id is not None):
            continue
        company = drivers.get(link.driver_id) if link.driver_id else companies.get(link.prediction_id)
        if company is None or (link.event_id, company) not in about:
            continue
        same_as = link.same_as_event_id if link.same_as_event_id in stored - {link.event_id} else None
        kept.append({"driver_id": link.driver_id, "prediction_id": link.prediction_id, "event_id": link.event_id,
                     "role": link.role, "reason": link.reason.strip(), "same_as_event_id": same_as})
    return kept


class Worker:
    """Claims and runs jobs. `run_once` drains due work; `run_until` waits for one job."""

    def __init__(
        self,
        settings: Settings,
        llm_factory: Callable[[Settings], Any],
        *,
        lease_seconds: float = DEFAULT_LEASE_SECONDS,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.settings = settings
        self.llm_factory = llm_factory
        self.lease_seconds = lease_seconds
        self.clock = clock or (lambda: datetime.now(UTC))
        self.processing = ProcessingService(settings)
        self._llm: Any = None
        self._queue_db: OntologyDB | None = None
        self._sessions = 0
        correction = self._run_correction
        self._executors: dict[str, Callable[[OntologyDB, Job], dict[str, Any] | None]] = {
            "process": self._run_process,
            **dict.fromkeys(("note.relink", "note.entity.add", "note.entity.delete"), correction),
            "note.ontology.correction": self._run_ontology_correction,
            "ingest": self._run_ingest,
            "reembed": self._run_reembed,
            "repair": self._run_rollout,
            "registry.apply": self._run_rollout,
            "registry.apply.preview": self._run_apply_preview,
            "registry.publish": self._run_publish,
            **dict.fromkeys((kind for kind in JOB_KINDS if kind.startswith("claim.")), self._run_claim),
            SUGGEST_KIND: self._run_suggest,
            WINDOW_KIND: self._run_window,
        }
        if mismatched := sorted(set(self._executors) ^ set(JOB_KINDS)):
            raise ValueError(f"Job kinds and worker executors disagree: {', '.join(mismatched)}")  # noqa: TRY003

    # --- connections and the queue

    @contextmanager
    def open_store(self, settings: Settings | None = None) -> Iterator[OntologyDB]:
        """Open the writable database for one job attempt."""
        target = settings or self.settings
        with OntologyDB(target.db_path, embedding_dim=target.embedding_dim) as db:
            yield db

    @contextmanager
    def _session(self) -> Iterator[None]:
        """Hold one queue connection for a `run_forever` loop or one `run_once` / `run_until` call."""
        self._sessions += 1
        try:
            yield
        finally:
            self._sessions -= 1
            if self._sessions == 0:
                self._close_queue()

    def _close_queue(self) -> None:
        if self._queue_db is not None:
            self._queue_db.close()
            self._queue_db = None

    def _queue[T](self, op: Callable[[OntologyDB], T]) -> T:
        """Run a queue operation on the session's connection; a changed registry reopens it once."""
        for reopened in (False, True):
            if self._queue_db is None:
                self._queue_db = OntologyDB(self.settings.db_path, embedding_dim=self.settings.embedding_dim)
            try:
                return op(self._queue_db)
            except RegistryChangedError:
                self._close_queue()
                if reopened:
                    raise
            except BaseException:
                self._close_queue()
                raise
            finally:
                if self._sessions == 0:
                    self._close_queue()
        raise AssertionError("unreachable")

    def llm(self) -> Any:
        if self._llm is None:
            self._llm = self.llm_factory(self.settings)
        return self._llm

    def intake(self, db: OntologyDB) -> int:
        """Move spooled submissions into the jobs table."""
        moved = 0
        for submission in self.processing.read_spool(quarantine=True):
            if submission.op == "enqueue":
                job = {
                    "job_id": submission.job_id, "kind": submission.kind, "target": submission.target,
                    "revision": submission.revision, "payload": submission.payload or {},
                    "created_at": submission.created_at or self.clock().isoformat(), "now": self.clock(),
                }
                if submission.kind in JOB_KINDS:
                    db.jobs.insert(**job, priority=job_priority(submission.kind))
                else:
                    db.jobs.insert_refused(**job, code="invalid", error=f"Unknown job kind: {submission.kind}")
            elif submission.op == "retry":
                db.jobs.reopen(submission.job_id, self.clock())
            submission.path.unlink(missing_ok=True)
            moved += 1
        return moved

    def run_once(self, *, scan: bool = True) -> int:
        """Recover and run every due job, then (with `scan`) queue and run a scan for note changes."""
        with self._session():
            self._queue(self.intake)
            ran = self._drain()
            if scan and (self._queue_window() | self._queue_scan()):
                ran += self._drain()
            return ran

    def run_until(self, job_id: str, *, poll_seconds: float = 1.0) -> Job:
        """Run the worker loop in this process until `job_id` reaches a terminal state."""
        with self._session():
            while True:
                self._queue(self.intake)
                self._drain()
                job = self._queue(lambda db: db.jobs.get(job_id))
                if job is None:
                    raise ServiceError("not_found", f"Job not found: {job_id}")
                if job.state in TERMINAL_STATES:
                    return job
                due = job.next_attempt_at if job.state == "queued" else job.lease_expires_at
                wait = (datetime.fromisoformat(due) - self.clock()).total_seconds() if due else poll_seconds
                time.sleep(min(max(wait, 0.05), poll_seconds * 5))

    def run_forever(self, interval_seconds: float) -> None:
        """The long-running worker: scan notes every `interval_seconds`, and between scans
        start spooled submissions within `SPOOL_SECONDS`. One queue connection serves the loop."""
        next_scan = time.monotonic()
        with self._session():
            while True:
                try:
                    if time.monotonic() >= next_scan:
                        next_scan = time.monotonic() + interval_seconds
                        self.run_once(scan=True)
                    elif self.processing.has_submissions():
                        self.run_once(scan=False)
                except Exception:  # noqa: BLE001 - one failing tick must not stop the worker
                    logger.exception("Worker tick failed; retrying after %s seconds", SPOOL_SECONDS)
                time.sleep(max(0.0, min(SPOOL_SECONDS, next_scan - time.monotonic())))

    def _drain(self) -> int:
        ran = 0
        while True:
            job = self._queue(lambda db: db.jobs.claim(self.clock(), self.lease_seconds, max_attempts=MAX_ATTEMPTS))
            if job is None:
                return ran
            self._execute(job)
            ran += 1

    def _queue_scan(self) -> bool:
        """Queue one ingest scan when notes changed on disk or a consensus refresh is still pending."""
        def queue(db: OntologyDB) -> bool:
            if db.jobs.has_active("ingest"):
                return False
            if not db.jobs.pending_consensus() and not has_changes(Path(self.settings.data_dir), db.get_ingestion_log()):
                return False
            now = self.clock()
            db.jobs.insert(
                job_id=f"job_scan_{now.strftime('%Y%m%dT%H%M%S%f')}", kind="ingest", target="", revision="",
                priority=SCAN_PRIORITY, payload={"scan": True}, created_at=now.isoformat(), now=now,
            )
            return True

        return self._queue(queue)

    def _queue_window(self) -> bool:
        """Queue one window pass when an open driver's by-date is before today's date."""
        def queue(db: OntologyDB) -> bool:
            now = self.clock()
            today = now.date().isoformat()
            if db.jobs.has_active(WINDOW_KIND) or not db.claims.overdue_drivers(today):
                return False
            db.jobs.insert(
                job_id=f"job_window_{now.strftime('%Y%m%dT%H%M%S%f')}", kind=WINDOW_KIND, target="", revision="",
                priority=job_priority(WINDOW_KIND), payload={"before": today}, created_at=now.isoformat(), now=now,
            )
            return True

        return self._queue(queue)

    # --- one attempt

    def _execute(self, job: Job) -> None:
        for _ in range(REGISTRY_REOPENS):
            try:
                with self.open_store() as db:
                    result = self._run(db, job)
                    if result is not None:
                        with db.transaction():
                            db.jobs.check_claim(job.job_id, job.claim_id or "", self.clock(), self.lease_seconds)
                            db.jobs.finish(job.job_id, job.claim_id or "", result, self.clock())
            except RegistryChangedError:
                logger.info("Applied registry changed during %s; reopening", job.job_id)
                continue
            except LeaseLostError:
                logger.warning("Lost the claim on %s; another worker owns it", job.job_id)
                return
            except _Superseded:
                return
            except ServiceError as exc:
                self._fail(job, exc.code, exc.message, terminal=True)
                return
            except NoteConflictError as exc:
                self._fail(job, "conflict", str(exc), terminal=True)
                return
            except FileNotFoundError as exc:
                self._fail(job, "not_found", str(exc), terminal=True)
                return
            except ValueError as exc:
                self._fail(job, "invalid", str(exc), terminal=True)
                return
            except Exception as exc:  # noqa: BLE001 - transient: provider, network, or database
                logger.warning("Job %s attempt %d failed: %s", job.job_id, job.attempts, exc)
                self._fail(job, "transient", str(exc), terminal=False)
                return
            else:
                return
        self._fail(job, "transient", "The applied registry kept changing.", terminal=False)

    def _fail(self, job: Job, code: str, error: str, *, terminal: bool) -> None:
        now = self.clock()
        retry_at = None
        if not terminal and job.attempts < MAX_ATTEMPTS:
            retry_at = now + timedelta(seconds=BACKOFF_SECONDS * 2 ** (job.attempts - 1))
        if not terminal and retry_at is None:
            code = "failed"
        self._queue(lambda db: db.jobs.fail(
            job.job_id, job.claim_id or "", code=code, error=error[:2000], retry_at=retry_at, now=now,
        ))

    def _check(self, db: OntologyDB, job: Job) -> None:
        db.jobs.check_claim(job.job_id, job.claim_id or "", self.clock(), self.lease_seconds)

    def _run(self, db: OntologyDB, job: Job) -> dict[str, Any] | None:
        """Run one attempt. Returns the result to record, or None when the executor finished the job."""
        executor = self._executors.get(job.kind)
        if executor is None:
            raise ServiceError("invalid", f"Unknown job kind: {job.kind}")
        return executor(db, job)

    def _run_apply_preview(self, db: OntologyDB, job: Job) -> dict[str, Any]:
        target = load_registry(self.settings.registry_path)
        plan = plan_rollout(self.settings, target, adoption=True, browser_record=True)
        return {
            "confirmation": job.payload["confirmation"], "diff": (plan.record_diff or [])[:100],
            "version": target.version, "_plan": plan.job_payload(self.settings, adoption=True),
        }

    # --- graph jobs

    def _pipeline(self, db: OntologyDB, job: Job, settings: Settings | None = None, note: Path | None = None) -> IngestionPipeline:
        target = settings or self.settings
        registry = RegistryService(target).get_applied(db)
        pipeline = IngestionPipeline(db, self.llm(), target.data_dir, registry=registry)

        def commit_check(revisions: dict[str, int]) -> None:
            self._check(db, job)
            if note is not None and note_revision(note.read_text(encoding="utf-8")) != job.revision:
                raise NoteConflictError
            if revisions:
                db.jobs.record_companies(job.job_id, revisions, written=job.kind != "ingest")

        pipeline.commit_check = commit_check
        pipeline.before_model_call = lambda: self._check_now(db, job)
        pipeline.note_logged = lambda file, doc_id, revision: self._queue_suggestions(db, file, doc_id, revision)
        return pipeline

    def _wrote(self, db: OntologyDB, job: Job) -> None:
        with db.transaction():
            self._check(db, job)
            db.jobs.set_stage(job.job_id, "consensus")

    def _finish_consensus(self, db: OntologyDB, pipeline: IngestionPipeline, job: Job) -> list[str]:
        """Check each company this job's write queued reached that revision. A resumed attempt (the
        write committed earlier) refreshes them first; a fresh one already refreshed after its write."""
        current = db.jobs.get(job.job_id)
        waiting = current.companies if current else {}

        def unfinished() -> list[str]:
            return sorted(
                company_id for company_id, revision in waiting.items()
                if int((db.jobs.consensus_state(company_id) or {}).get("completed_revision", 0)) < revision
            )

        report = IngestReport()
        if job.stage == "consensus":
            pipeline.refresh_consensus(unfinished(), report)
        left = unfinished()
        if left:
            errors = "; ".join(err for _, err in report.errors) or "newer evidence arrived"
            raise RuntimeError(f"Consensus refresh incomplete for {', '.join(left)}: {errors}")  # noqa: TRY003
        return report.consensus_updated_for

    def _run_process(self, db: OntologyDB, job: Job) -> dict[str, Any]:
        notes = NotesService(self.settings, self.processing)
        path = notes.resolve(job.target)
        if job.stage == "write":
            current = note_revision(path.read_text(encoding="utf-8"))
            if current != job.revision:
                self._supersede(db, job, current)
            pipeline = self._pipeline(db, job, note=path)
            try:
                pipeline.process_note(path.resolve())
            except NoteConflictError:
                current = note_revision(path.read_text(encoding="utf-8"))
                if current != job.revision:
                    self._supersede(db, job, current)
                raise
            self._wrote(db, job)
        else:
            pipeline = self._pipeline(db, job)
        updated = self._finish_consensus(db, pipeline, job)
        return {"file": job.target, "revision": job.revision, "consensus_updated_for": updated}

    def _queue_suggestions(self, db: OntologyDB, file: str, doc_id: str, revision: str) -> None:
        """Queue a newly logged note's link-suggestion job when a company its events are about has a
        prediction. It commits with the note, so a job that dies later still gets the note offered, and
        a logged note is never offered again. A separate job, so its failure never fails this one."""
        event_ids = db.claims.note_event_ids(doc_id)
        if not event_ids or not db.claims.company_predictions({c for _, c in db.claims.about_pairs(event_ids)}):
            return
        now = self.clock()
        db.jobs.insert(
            job_id=f"job_suggest_{doc_id}", kind=SUGGEST_KIND, target=file, revision=revision,
            priority=job_priority(SUGGEST_KIND), payload={"file": file, "event_ids": event_ids},
            created_at=now.isoformat(), now=now,
        )

    def _supersede(self, db: OntologyDB, job: Job, revision: str) -> None:
        now = self.clock()
        with db.transaction():
            self._check(db, job)
            db.jobs.supersede(job.job_id, job.claim_id or "", "The note changed; a newer job processes it.", now)
            db.jobs.insert(
                job_id=process_job_id(job.target, revision), kind="process", target=job.target, revision=revision,
                priority=job_priority("process"), payload={"file": job.target}, created_at=now.isoformat(), now=now,
            )
        raise _Superseded

    def _run_correction(self, db: OntologyDB, job: Job) -> dict[str, Any]:
        params = job.payload
        path = NotesService(self.settings, self.processing).resolve(job.target).resolve()
        pipeline = self._pipeline(db, job)
        if job.stage == "write":
            expected = params.get("expected_hash")
            if job.kind == "note.relink":
                pipeline.relink_note_entity(
                    path, params["entity_id"], params.get("replacement_id"), params.get("new_entity"), expected
                )
            elif job.kind == "note.entity.add":
                pipeline.add_note_entity(path, params["entity_id"], expected)
            else:  # note.entity.delete, the last kind `_executors` routes here
                pipeline.delete_note_entity(path, params["entity_id"], expected)
            self._wrote(db, job)
        updated = self._finish_consensus(db, pipeline, job)
        return {"file": job.target, "consensus_updated_for": updated}

    def _run_ontology_correction(self, db: OntologyDB, job: Job) -> dict[str, Any]:
        path = NotesService(self.settings, self.processing).resolve(job.target).resolve()
        pipeline = self._pipeline(db, job)
        reviewed = job.payload
        if job.stage == "write":
            with db.transaction(immediate=True):
                self._check(db, job)
                fresh = review_note_correction(db, path, self.settings.data_dir, **reviewed["request"])
                if fresh != reviewed:
                    raise ServiceError("conflict", "The source or graph changed after review.")
                pipeline.apply_note_correction(path, fresh)
                self._wrote(db, job)
        updated = self._finish_consensus(db, pipeline, replace(job, stage="consensus"))
        return {"file": job.target, "consensus_updated_for": updated}

    # --- claim graph jobs (each finishes its job inside the transaction that writes the claim)

    def _run_claim(self, db: OntologyDB, job: Job) -> None:
        """Apply one claim write. Claim jobs write only `claim_*` rows, never the ontology."""
        with db.transaction(immediate=True):
            self._check(db, job)
            result = self._apply_claim(db, job.kind, job.payload)
            db.jobs.finish(job.job_id, job.claim_id or "", result, self.clock())

    def _run_suggest(self, db: OntologyDB, job: Job) -> None:
        """Ask the LLM which of a note's events bear on the drivers and outcomes of the companies
        they are about, and store each answer as a pending suggestion. Nothing is applied here."""
        events = [node for node in db.get_nodes(list(job.payload["event_ids"])) if node.node_type == "event"]
        if not events:
            raise ServiceError("not_found", "None of the note's events exist any more; a newer job covers the note.")
        about = db.claims.about_pairs(event.id for event in events)
        predictions = db.claims.company_predictions({company for _, company in about})
        links: list[dict[str, Any]] = []
        if predictions:
            answer = self.llm().suggest_catalyst_links(
                predictions=_offered_predictions(db, predictions), events=[_offered_event(event) for event in events],
            )
            links = _checked_links(db, answer.links, predictions, about)
        with db.transaction(immediate=True):
            self._check(db, job)
            added = db.claims.add_links(links, self.clock().isoformat())
            db.jobs.finish(job.job_id, job.claim_id or "", {"file": job.target, "suggested": added}, self.clock())

    def _run_window(self, db: OntologyDB, job: Job) -> None:
        """Mark each open driver whose by-date is before the job's date as did not occur. Outcomes wait
        for the analyst, and no status moves."""
        try:
            before = claim_date(str(job.payload.get("before", "")))
        except ServiceError as exc:
            raise ServiceError("invalid", f"The window's date is not valid: {exc.message}") from exc
        now = self.clock().isoformat()
        with db.transaction(immediate=True):
            self._check(db, job)
            closed = db.claims.overdue_drivers(before)
            for driver in closed:
                db.claims.set_driver_verdict(driver["id"], "did_not_occur", None, now)
                db.claims.record(driver["thesis_id"], driver["prediction_id"], driver["id"], "did_not_occur",
                                 f"No event by {driver['by_date']}: {driver['event']}", now)
            db.jobs.finish(job.job_id, job.claim_id or "", {"closed": [d["id"] for d in closed]}, self.clock())

    def _apply_link(self, db: OntologyDB, kind: str, link_id: str) -> dict[str, Any]:
        """Accept or reject one suggested link. Accepting marks its driver occurred, reopening a closed
        one, or grades its outcome when that is still open; the first outcome verdict stands."""
        claims = db.claims
        link = claims.get_link(link_id)
        if link is None:
            raise ServiceError("not_found", f"Link not found: {link_id}")
        if link["state"] != "suggested":
            raise ServiceError("invalid", f"This link was already {link['state']}.")
        prediction = claims.get_prediction(link["of_prediction_id"])
        driver = claims.get_driver(link["driver_id"]) if link["driver_id"] else None
        if prediction is None or (link["driver_id"] and driver is None):
            raise ServiceError("not_found", f"The link's prediction or driver was not found: {link_id}")
        event = db.get_node(link["event_id"])
        label = event.name if event is not None else str(link["event_id"])
        day = _event_date(event)
        dated = f"{label} ({day})" if day else label
        now = self.clock().isoformat()

        def record(change: str, detail: str) -> None:
            claims.record(prediction["thesis_id"], prediction["id"], link["driver_id"], change, detail, now)

        target = driver["event"] if driver else prediction["outcome"]
        accepted = kind == "claim.link.accept"
        claims.set_link_state(link_id, "accepted" if accepted else "rejected", now)
        record("link_accepted" if accepted else "link_rejected", f"{link['role']}: {label}, for: {target}")
        if accepted and driver is None:
            if prediction["verdict"] == "open":
                self._grade_outcome(db, prediction, link["role"], dated, now, event_id=link["event_id"])
        elif accepted and driver and driver["verdict"] != "occurred":
            claims.set_driver_verdict(driver["id"], "occurred", link["event_id"], now)
            record("occurred", f"{target}: {dated}")
        return {"link_id": link_id, "prediction_id": prediction["id"], "driver_id": link["driver_id"],
                "thesis_id": prediction["thesis_id"]}

    @staticmethod
    def _grade_outcome(
        db: OntologyDB, prediction: dict[str, Any], verdict: str, basis: str, now: str, **source: str
    ) -> None:
        """Set an open outcome's verdict on `basis`. One that happened moves the thesis as the
        prediction's polarity sets; nothing else does."""
        claims = db.claims
        claims.set_outcome_verdict(prediction["id"], verdict, now=now, **source)
        claims.record(prediction["thesis_id"], prediction["id"], None, verdict, f"{prediction['outcome']}: {basis}", now)
        thesis = claims.get_thesis(prediction["thesis_id"])
        status = {"support": "in", "detract": "out"}[prediction["polarity"]]
        if verdict != "happened" or thesis is None or thesis["status"] == status:
            return
        reason = f"The {prediction['polarity']} prediction's outcome happened: {prediction['outcome']}; {basis}"
        check_thesis(status, reason)
        claims.move_thesis(thesis["id"], status, reason, now)
        claims.record(thesis["id"], prediction["id"], None, "status", f"{thesis['status']} to {status}: {reason}", now)

    def _decide_outcome(self, db: OntologyDB, params: dict[str, Any]) -> dict[str, Any]:
        """Grade an outcome the analyst decided, once its date has passed."""
        prediction = db.claims.get_prediction(params["prediction_id"])
        if prediction is None:
            raise ServiceError("not_found", f"Prediction not found: {params['prediction_id']}")
        if prediction["verdict"] != "open":
            raise ServiceError("invalid", f"This outcome was already graded {prediction['verdict']}.")
        now = self.clock()
        today = now.date().isoformat()
        if today <= prediction["by_date"]:
            raise ServiceError("invalid", f"The outcome can't be decided until its date, {prediction['by_date']}, has passed.")
        self._grade_outcome(
            db, prediction, params["verdict"], f"Decided {today}: {params['reason']}", now.isoformat(), decided_on=today,
        )
        return {"prediction_id": prediction["id"], "thesis_id": prediction["thesis_id"]}

    @staticmethod
    def _require_node(db: OntologyDB, node_id: str, node_type: str, entity_type: str | None = None) -> None:
        node = db.get_node(node_id)
        if node is None or node.node_type != node_type or (
            entity_type is not None and node.facets.get("entity_type") != entity_type
        ):
            raise ServiceError("invalid", f"No {entity_type or node_type} with id {node_id}.")

    def _apply_claim(self, db: OntologyDB, kind: str, params: dict[str, Any]) -> dict[str, Any]:
        claims = db.claims
        if kind == "claim.thesis.add":
            self._require_node(db, params["theme_id"], "theme")
            for company_id in params["company_ids"]:
                self._require_node(db, company_id, "entity", "company")
            return {"thesis_ids": claims.add_theses(
                params["theme_id"], params["company_ids"], params["statement"], params["status"], params["reason"],
            )}
        if kind == "claim.thesis.edit":
            current = claims.get_thesis(params["thesis_id"])
            if current is None:
                raise ServiceError("not_found", f"Thesis not found: {params['thesis_id']}")
            fields = {key: params.get(key, current[key]) for key in ("statement", "status", "reason")}
            check_thesis(fields["status"], fields["reason"])
            claims.edit_thesis(current["id"], fields["statement"], fields["status"], fields["reason"])
            if fields["status"] != current["status"]:
                move = f"{current['status']} to {fields['status']}"
                detail = f"{move}: {fields['reason']}" if fields["reason"] else move
                claims.record(current["id"], None, None, "status", detail, self.clock().isoformat())
            return {"thesis_id": current["id"]}
        if kind == "claim.thesis.remove":
            if not claims.remove_thesis(params["thesis_id"]):
                raise ServiceError("not_found", f"Thesis not found: {params['thesis_id']}")
            return {"thesis_id": params["thesis_id"]}
        if kind == "claim.prediction.add":
            thesis_id = params["thesis_id"]
            if claims.get_thesis(thesis_id) is None:
                raise ServiceError("invalid", f"Thesis not found: {thesis_id}")
            prediction_id = claims.add_prediction(thesis_id, *(params[key] for key in PREDICTION_FIELDS))
            return {"prediction_id": prediction_id, "thesis_id": thesis_id}
        if kind in ("claim.prediction.edit", "claim.prediction.remove"):
            current = claims.get_prediction(params["prediction_id"])
            if current is None:
                raise ServiceError("not_found", f"Prediction not found: {params['prediction_id']}")
            if kind == "claim.prediction.edit":
                claims.edit_prediction(current["id"], *(params.get(key, current[key]) for key in PREDICTION_FIELDS))
            else:
                claims.remove_prediction(current["id"])
            return {"prediction_id": current["id"], "thesis_id": current["thesis_id"]}
        if kind == "claim.driver.add":
            prediction_id = params["prediction_id"]
            if claims.get_prediction(prediction_id) is None:
                raise ServiceError("invalid", f"Prediction not found: {prediction_id}")
            driver_id = claims.add_driver(prediction_id, *(params[key] for key in DRIVER_FIELDS))
            return {"driver_id": driver_id, "prediction_id": prediction_id}
        if kind in ("claim.driver.edit", "claim.driver.remove"):
            current = claims.get_driver(params["driver_id"])
            if current is None:
                raise ServiceError("not_found", f"Driver not found: {params['driver_id']}")
            if kind == "claim.driver.edit":
                claims.edit_driver(current["id"], *(params.get(key, current[key]) for key in DRIVER_FIELDS))
            else:
                claims.remove_driver(current["id"])
            return {"driver_id": current["id"], "prediction_id": current["prediction_id"]}
        if kind == "claim.outcome.decide":
            return self._decide_outcome(db, params)
        if kind in ("claim.link.accept", "claim.link.reject"):
            return self._apply_link(db, kind, params["link_id"])
        raise ServiceError("invalid", f"Unknown claim write: {kind}")

    def _operator_settings(self, job: Job) -> Settings:
        updates: dict[str, Any] = {}
        for key in ("data_dir", "registry_path"):
            if job.payload.get(key):
                updates[key] = Path(job.payload[key])
        return self.settings.model_copy(update=updates)

    def _run_ingest(self, db: OntologyDB, job: Job) -> dict[str, Any]:
        settings = self._operator_settings(job)
        pipeline = self._pipeline(db, job, settings=settings)

        def notes_finished(report: IngestReport) -> None:
            self._wrote(db, job)
            db.jobs.record_result(job.job_id, _jsonable(asdict(report)))

        pipeline.notes_finished = notes_finished
        if job.stage == "write":
            report = pipeline.run(
                force=bool(job.payload.get("force")), rebuild_consensus=bool(job.payload.get("rebuild_consensus"))
            )
        else:
            # The notes are done: keep what they reported, errors included, and refresh what is left.
            report = IngestReport(**(job.result or {}))
        # Retry refreshes an earlier run left pending (a killed worker, or newer evidence).
        pipeline.refresh_consensus(db.jobs.pending_consensus(), report)
        return _jsonable(asdict(report))

    def _run_reembed(self, db: OntologyDB, job: Job) -> dict[str, Any]:
        updates: dict[str, Any] = {"llm_fallback_enabled": bool(job.payload.get("allow_fallback"))}
        if job.payload.get("provider"):
            updates["embedding_providers"] = [job.payload["provider"]]
        llm = self.llm_factory(self.settings.model_copy(update=updates))
        try:
            self._check_now(db, job)
            report = reembed_all_nodes(db, llm)
        finally:
            close = getattr(llm, "close", None)
            if callable(close):
                close()
        return _jsonable(asdict(report))

    def _check_now(self, db: OntologyDB, job: Job) -> None:
        with db.transaction():
            self._check(db, job)

    # --- registry jobs (each finishes its job inside the transaction that changes the registry)

    def _run_rollout(self, db: OntologyDB, job: Job) -> None:
        params = job.payload
        settings = self._operator_settings(job)
        registry_path = Path(settings.registry_path)
        adoption = job.kind == "registry.apply"
        target = load_registry(registry_path) if adoption else load_repair_registry(registry_path)
        with db.transaction(immediate=True):
            self._check(db, job)
            current = db.applied_registry()
            if (
                load_registry(registry_path).revision() != params["published_revision"]
                or (current.revision() if current else None) != params["old_revision"]
                or db.get_metadata("registry_version") != params["old_stamp"]
                or _rows_digest(db.registry_rollout_rows()) != params["before"]
            ):
                raise ValueError("Registry or database changed during review. Run a new preview.")  # noqa: TRY003
            if params.get("browser_record"):
                if not RegistryService.browser_publication(db, target, current):
                    raise ServiceError("conflict", "Only an outstanding browser record edit can be applied here.")
                assert current is not None
                _rollout_record_metadata(db, current, target)
                result = RepairReport()
            else:
                result = repair_ontology(db, target, data_dir=settings.data_dir)
            validate_rollout(db, target)
            if _rows_digest(db.registry_rollout_rows()) != params["after"] or _jsonable(asdict(result)) != params["planned"]:
                raise ValueError("The migration result changed during review. Run a new preview.")  # noqa: TRY003
            if adoption:
                db.record_registry_adoption(target, params["old_revision"], params["plan"])
            db.jobs.finish(job.job_id, job.claim_id or "", {"report": _jsonable(asdict(result)), "reembedded": 0}, self.clock())
        if params.get("reembed") and result.merged_survivor_ids:
            with self.open_store() as fresh:
                reembedded = reembed_nodes(fresh, self.llm_factory(settings), result.merged_survivor_ids)
                with fresh.transaction():
                    fresh.jobs.record_result(job.job_id, {"report": _jsonable(asdict(result)), "reembedded": reembedded})
        return None

    def _run_publish(self, db: OntologyDB, job: Job) -> None:
        """Write the reviewed proposal as the published registry. It changes only the registry
        file; the job finishes in the same write transaction that serializes it with other jobs."""
        params = job.payload
        registry_path = Path(params.get("registry_path", self.settings.registry_path))
        with db.transaction(immediate=True):
            self._check(db, job)
            current = load_registry(registry_path)
            if current.revision() != params["current_revision"]:
                raise ValueError("The published registry changed during review. Preview the proposal again.")  # noqa: TRY003
            browser_edit = params.get("browser_record")
            if browser_edit:
                expected = RegistryService(self.settings).review_record_edit(db, **browser_edit)
                if expected["payload"]["proposed"] != params["proposed"]:
                    raise ServiceError("conflict", "The reviewed registry record edit changed.")
                proposed = OntologyRegistry.model_validate(params["proposed"])
            else:
                proposed = load_registry(Path(params["proposal_path"]))
            if proposed.revision() != params["proposed_revision"]:
                raise ValueError("The proposal changed during review. Preview it again.")  # noqa: TRY003
            if problems := fiscal_year_problems(proposed):
                raise ValueError("Every company needs a fiscal year: " + "; ".join(problems))  # noqa: TRY003
            suggestion_path = registry_path.with_suffix(".suggestions.json")
            if not suggestion_path.exists():
                save_registry_json({"suggestions": current.suggestions.model_dump(mode="json")}, suggestion_path)
            official = proposed.official_definitions()
            publication = RegistryPublication(
                version=proposed.version,
                revision=proposed.revision(),
                previous_revision=current.revision(),
                confirmed_at=datetime.now(UTC).isoformat(),
            )
            official["publications"] = [item.model_dump(mode="json") for item in [*current.publications, publication]]
            save_registry_json(official, registry_path)
            db.jobs.finish(job.job_id, job.claim_id or "", {"version": proposed.version}, self.clock())
