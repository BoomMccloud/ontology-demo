"""Job submission and status: the command spool and the job rows the worker writes.

Adapters never write `ontology.db`. A submission is a small JSON file in the command spool
next to the database (`<db>.commands/`), published with an atomic rename. The worker moves
each one into the `jobs` table and is the only process that changes job state. A note's
processing job ID is derived from the note path and content revision, so duplicate requests
for one revision share a job.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import tempfile
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from stock_ontology.config import Settings, note_revision
from stock_ontology.db import Job, read_jobs
from stock_ontology.dates import is_whole_months
from stock_ontology.search import resolve_safe_note_path
from stock_ontology.services.errors import ServiceError
from stock_ontology.types import Period

logger = logging.getLogger(__name__)

# Attempts per job revision, and the first retry delay; each later retry doubles it.
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = 60

@dataclass(frozen=True)
class JobKind:
    """How one job kind is queued: its claim `priority` (lower runs first) and who may `submit` it:
    `correction` (the note reader and Ontology page), `operator` (CLI and registry actions),
    `process` (note extraction), `claim` (thesis, catalyst and evidence writes from the claim forms), `worker` (queued
    only by the worker itself), or `retired` (no longer submitted; already-queued jobs still run)."""

    priority: int
    submit: str


PROCESS_KIND = "process"
SUGGEST_KIND = "catalyst.suggest"
# The one table of job kinds. The worker keys its executors by it and refuses to start when they
# disagree; a submission or spooled job of a kind not listed here is refused as `invalid`.
JOB_KINDS: dict[str, JobKind] = {
    **{kind: JobKind(0, "correction") for kind in (
        "note.relink", "note.entity.add", "note.entity.delete", "note.ontology.correction",
    )},
    **{kind: JobKind(10, "operator") for kind in (
        "ingest", "reembed", "repair", "registry.publish", "registry.apply", "registry.apply.preview",
    )},
    # Claim graph writes: the team's per-company theses, catalysts and evidence, outside the ontology.
    **{kind: JobKind(0, "claim") for kind in (
        "claim.thesis.add", "claim.thesis.reword", "claim.thesis.settle", "claim.thesis.reopen", "claim.thesis.remove",
        "claim.catalyst.add", "claim.catalyst.remove", "claim.event.match", "claim.event.did_not_occur",
        "claim.prediction.grade", "claim.evidence.link", "claim.evidence.confirm", "claim.evidence.remove",
    )},
    PROCESS_KIND: JobKind(20, "process"),
    # Queued by the worker: evidence suggestions for a newly ingested note's records. Writes only
    # `claim_evidence`.
    SUGGEST_KIND: JobKind(20, "worker"),
}
# A notes scan is an `ingest` job queued by the worker itself, after note extraction.
SCAN_PRIORITY = 20


def job_priority(kind: str) -> int:
    """Lower runs first: reader corrections and claim writes, then operator commands, then note extraction."""
    return JOB_KINDS[kind].priority


def _declared(kind: str, submit: str) -> bool:
    entry = JOB_KINDS.get(kind)
    return entry is not None and entry.submit == submit


def spool_dir(db_path: Path | str) -> Path:
    return Path(f"{db_path}.commands")


@dataclass(frozen=True)
class JobRef:
    job_id: str
    state: str


@dataclass(frozen=True)
class Submission:
    """One spooled command: `enqueue` a job, or `retry` a failed one."""

    path: Path
    op: str
    job_id: str
    kind: str = ""
    target: str = ""
    revision: str = ""
    payload: dict[str, Any] | None = None
    created_at: str = ""


def resolve_note(data_dir: Path, file: str) -> Path:
    """The note file at `file` under `data_dir`, or a `not_found` error."""
    path = resolve_safe_note_path(data_dir, file)
    if path is None or not path.is_file():
        raise ServiceError("not_found", f"Note not found: {file}", key="service_error.note_missing", params={"file": file})
    return path


def _recorded_status(job: Job, spooled: list[Submission]) -> dict[str, Any]:
    """A recorded job's status, showing a spooled retry as the fresh job `JobStore.reopen` will store."""
    status = job.to_status()
    if status["state"] == "failed" and any(s.op == "retry" for s in spooled):
        status.update(state="queued", attempts=0, error_code=None, error=None)
    return status


_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
SETTLED = ("accept", "reject")
# What a thesis means for its company. The PM sets it when adding the thesis; nothing else does.
SENTIMENTS = ("positive", "negative")
CATALYST_FIELDS = ("event", "by_date", "polarity", "outcome", "settle_by", "reason")
# A prediction's optional measurable test. All of it is given or none, with a currency only for money.
TEST_FIELDS = ("metric", "period_start", "period_end", "operator", "threshold", "currency")
OPERATORS = ("above", "at_least", "below", "at_most")
_NUMBER = re.compile(r"-?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)")
GRADES = ("followed", "did_not_follow", "open")
# The evidence polarity that agrees with a grade.
AGREES = {"followed": "supports", "did_not_follow": "contradicts"}


def _invalid(message: str) -> ServiceError:
    return ServiceError("invalid", message)


def _claim_text(params: dict[str, Any], key: str, *, required: bool = False) -> str:
    value = params.get(key)
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise _invalid(f"{key} must be text.")
    value = value.strip()
    if required and not value:
        raise _invalid(f"{key} is required.")
    return value


def _claim_choice(params: dict[str, Any], key: str, choices: tuple[str, ...]) -> str:
    value = params.get(key)
    if value not in choices:
        raise _invalid(f"{key} must be {', '.join(choices[:-1])} or {choices[-1]}.")
    return str(value)


def _claim_date(params: dict[str, Any], key: str) -> str:
    """A real calendar date written YYYY-MM-DD, or an `invalid` error."""
    value = _claim_text(params, key, required=True)
    if not _ISO_DATE.fullmatch(value):
        raise _invalid(f"{key} must be a date written YYYY-MM-DD.")
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise _invalid(f"{key} must be a real date.") from exc


def _claim_number(params: dict[str, Any], key: str) -> float:
    """One plain finite number, typed or already a number, or an `invalid` error."""
    value = params.get(key)
    plain = _NUMBER.fullmatch(value.strip()) if isinstance(value, str) else type(value) in (int, float)
    try:
        number = float(value) if plain and value is not None else math.nan
    except OverflowError:
        number = math.inf
    if not math.isfinite(number):
        raise _invalid(f"{key} must be one plain number, such as 138000000000 or 4.85.")
    return number


def _claim_test(params: dict[str, Any]) -> dict[str, Any]:
    """A catalyst's measurable test, or {} when every field is blank. The job checks its metric and currency."""
    if all(value is None or (isinstance(value, str) and not value.strip()) for value in map(params.get, TEST_FIELDS)):
        return {}
    test = {
        "metric": _claim_text(params, "metric", required=True),
        "period_start": _claim_date(params, "period_start"), "period_end": _claim_date(params, "period_end"),
        "operator": _claim_choice(params, "operator", OPERATORS), "threshold": _claim_number(params, "threshold"),
        "currency": _claim_text(params, "currency") or None,
    }
    try:
        period = Period.model_validate({"start": test["period_start"], "end": test["period_end"]})
    except ValidationError:
        period = None
    if period is None or not is_whole_months(period.start.root, period.end.root):
        raise _invalid("The period must be whole months, from the first day of one to the last day of one.")
    return test


def _claim_ids(params: dict[str, Any], key: str) -> list[str]:
    value = params.get(key)
    if not isinstance(value, list):
        raise _invalid(f"{key} must be a list.")
    ids = [_claim_text({key: item}, key, required=True) for item in value]
    if len(set(ids)) != len(ids):
        raise _invalid(f"{key} lists one twice.")
    return ids


def check_claim(kind: str, params: dict[str, Any]) -> dict[str, Any]:
    """Validate a claim write's shape and return its payload. A submission calls this before queueing,
    and the job calls it again, since a spooled payload can skip the submission; the job alone checks
    the stored rows and records the write names."""
    def ids(*keys: str) -> dict[str, str]:
        return {key: _claim_text(params, key, required=True) for key in keys}

    if kind == "claim.thesis.add":
        if "status" in params or "reason" in params:
            raise _invalid("A new thesis starts Undecided; settle it from its page.")
        company_ids = _claim_ids(params, "company_ids")
        if not company_ids:
            raise _invalid("company_ids must list one or more companies.")
        return {**ids("theme_id", "statement"), "company_ids": company_ids,
                "sentiment": _claim_choice(params, "sentiment", SENTIMENTS)}
    if kind == "claim.thesis.reword":
        return ids("thesis_id", "statement")
    if kind == "claim.thesis.settle":
        return {**ids("thesis_id", "reason"), "status": _claim_choice(params, "status", SETTLED)}
    if kind == "claim.thesis.reopen":
        return ids("thesis_id", "reason")
    if kind == "claim.thesis.remove":
        return ids("thesis_id")
    if kind == "claim.catalyst.add":
        fields = {
            **ids("thesis_id", "event", "outcome", "reason"),
            "polarity": _claim_choice(params, "polarity", ("support", "detract")),
            "by_date": _claim_date(params, "by_date"), "settle_by": _claim_date(params, "settle_by"),
        }
        if fields["settle_by"] < fields["by_date"]:
            raise _invalid("settle_by can't be before by_date.")
        return {**fields, **_claim_test(params)}
    if kind in ("claim.catalyst.remove", "claim.event.did_not_occur"):
        return ids("catalyst_id")
    if kind == "claim.event.match":
        return ids("catalyst_id", "event_id")
    if kind == "claim.prediction.grade":
        return {**ids("catalyst_id"), "followed": _claim_choice(params, "followed", GRADES),
                "node_ids": _claim_ids({"node_ids": [], **params}, "node_ids")}
    if kind in ("claim.evidence.link", "claim.evidence.confirm", "claim.evidence.remove"):
        target = {**ids("thesis_id", "node_id"), "catalyst_id": _claim_text(params, "catalyst_id") or None}
        if kind == "claim.evidence.link":
            target["polarity"] = _claim_choice(params, "polarity", tuple(AGREES.values()))
        return target
    raise _invalid(f"Unknown claim write: {kind}")


def process_job_id(file: str, revision: str) -> str:
    return "job_" + hashlib.sha256(f"{PROCESS_KIND}\0{file}\0{revision}".encode()).hexdigest()[:24]


class ProcessingService:
    """Submit jobs, report their status, and reopen failed ones."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.spool = spool_dir(settings.db_path)

    # --- submission

    def _write(self, op: str, job_id: str, record: dict[str, Any]) -> None:
        self.spool.mkdir(parents=True, exist_ok=True)
        name = f"{time.time_ns():020d}-{op}-{job_id}.json"
        fd, tmp = tempfile.mkstemp(prefix=".submit-", suffix=".tmp", dir=self.spool)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"op": op, "job_id": job_id, **record}, handle)
            os.replace(tmp, self.spool / name)
        finally:
            Path(tmp).unlink(missing_ok=True)

    def _submit(self, job_id: str, kind: str, target: str, revision: str, payload: dict[str, Any]) -> JobRef:
        self._write("enqueue", job_id, {
            "kind": kind, "target": target, "revision": revision, "payload": payload,
            "created_at": datetime.now(UTC).isoformat(),
        })
        return JobRef(job_id, "queued")

    def _note_revision(self, file: str) -> str:
        return note_revision(resolve_note(Path(self.settings.data_dir), file).read_text(encoding="utf-8"))

    def request_processing(self, file: str) -> JobRef:
        """Queue extraction and consensus for the note's current revision, reopening it if it failed."""
        if not _declared(PROCESS_KIND, "process"):
            raise ServiceError("invalid", f"Unknown job kind: {PROCESS_KIND}")
        revision = self._note_revision(file)
        job_id = process_job_id(file, revision)
        existing = self._find(job_id)
        if existing is not None:
            # The job id is fixed per revision, so asking again for a failed revision is a retry.
            if existing["state"] == "failed":
                return self._reopen(job_id)
            return JobRef(job_id, existing["state"])
        return self._submit(job_id, PROCESS_KIND, file, revision, {"file": file})

    def submit_correction(self, kind: str, file: str, params: dict[str, Any]) -> JobRef:
        """Queue a note-reader correction; the worker checks the note revision at commit."""
        if not _declared(kind, "correction"):
            raise ServiceError("invalid", f"Unknown correction: {kind}")
        self._note_revision(file)
        return self._submit(
            f"job_{uuid.uuid4().hex}", kind, file, str(params.get("expected_hash") or ""), {"file": file, **params}
        )

    def submit_claim(self, kind: str, params: dict[str, Any]) -> JobRef:
        """Queue a claim graph write; the result carries the IDs it names and wrote (`thesis_ids`,
        `thesis_id`, `catalyst_id` or `node_id`)."""
        if not _declared(kind, "claim"):
            raise ServiceError("invalid", f"Unknown claim write: {kind}")
        return self._submit(f"job_{uuid.uuid4().hex}", kind, "", "", check_claim(kind, params))

    def submit_operator(self, kind: str, params: dict[str, Any]) -> JobRef:
        if not _declared(kind, "operator"):
            raise ServiceError("invalid", f"Unknown operator job: {kind}")
        return self._submit(f"job_{uuid.uuid4().hex}", kind, "", "", params)

    def submit_reviewed_rollout(self, preview_job_id: str, confirmation: str) -> JobRef:
        """Queue the private plan from a completed worker preview owned by the caller's review."""
        job = self._job(preview_job_id)
        if (
            job is None or job.kind != "registry.apply.preview" or job.state != "succeeded"
            or not job.result or job.result.get("confirmation") != confirmation
        ):
            raise ServiceError("conflict", "The worker has not completed this registry preview.", key="service_error.preview_pending")
        return self.submit_operator("registry.apply", job.result["_plan"])

    def retry(self, job_id: str) -> JobRef:
        status = self.get_status(job_id)
        if status["state"] != "failed":
            raise ServiceError("conflict", f"Only a failed job can be retried; this one is {status['state']}.", key="service_error.retry_not_failed", params={"state": status["state"]}, enums={"state": "job_state"})
        return self._reopen(job_id)

    def _reopen(self, job_id: str) -> JobRef:
        self._write("retry", job_id, {})
        return JobRef(job_id, "queued")

    # --- status

    def _job(self, job_id: str) -> Job | None:
        with read_jobs(self.settings.db_path) as jobs:
            return jobs.get(job_id) if jobs is not None else None

    def _spooled(self, job_id: str) -> list[Submission]:
        return self.read_spool(f"*-{job_id}.json")

    def _find(self, job_id: str) -> dict[str, Any] | None:
        job = self._job(job_id)
        spooled = self._spooled(job_id)
        if job is not None:
            return _recorded_status(job, spooled)
        enqueued = next((s for s in spooled if s.op == "enqueue"), None)
        if enqueued is None:
            return None
        return {
            "job_id": job_id, "kind": enqueued.kind, "target": enqueued.target, "revision": enqueued.revision,
            "state": "queued", "stage": "write", "attempts": 0, "next_attempt_at": enqueued.created_at,
            "error_code": None, "error": None, "companies": [], "result": None,
            "created_at": enqueued.created_at, "updated_at": enqueued.created_at,
        }

    def get_status(self, job_id: str) -> dict[str, Any]:
        status = self._find(job_id)
        if status is None:
            raise ServiceError("not_found", f"Job not found: {job_id}", key="service_error.job_missing", params={"job_id": job_id})
        return status

    def latest_for_note(self, file: str) -> dict[str, Any] | None:
        """The most recent job for a note, spooled or recorded, other than its suggestion job: that one
        is created while the ingesting job still runs, so it would hide that job's failure."""
        candidates: list[dict[str, Any]] = []
        with read_jobs(self.settings.db_path) as jobs:
            job = jobs.latest(target=file, skip_kind=SUGGEST_KIND) if jobs is not None else None
        if job is not None:
            candidates.append(_recorded_status(job, self._spooled(job.job_id)))
        spooled = [s for s in self.read_spool() if s.op == "enqueue" and s.target == file]
        if spooled:
            found = self._find(spooled[-1].job_id)
            if found is not None:
                candidates.append(found)
        return max(candidates, key=lambda status: status["created_at"]) if candidates else None

    # --- spool access for the worker

    def has_submissions(self) -> bool:
        """Whether any submission waits in the spool, without reading it."""
        return self.spool.is_dir() and next(self.spool.glob("*.json"), None) is not None

    def read_spool(self, pattern: str = "*.json", *, quarantine: bool = False) -> list[Submission]:
        """Parsed submissions. Submissions are published by atomic rename, so one that does not
        parse, or cannot be read, is corrupt, not half-written: skip it, and with `quarantine` (the
        worker's intake) rename it to `.bad` so it stops matching `has_submissions`. One removed
        while being read is gone, not corrupt."""
        if not self.spool.is_dir():
            return []
        found: list[Submission] = []
        for path in sorted(self.spool.glob(pattern)):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                continue
            except (OSError, ValueError):
                record = None
            if not isinstance(record, dict):
                if quarantine:
                    logger.warning("Moving unreadable spool submission %s aside as .bad", path.name)
                    try:
                        path.replace(path.with_suffix(".bad"))
                    except OSError:
                        logger.exception("Could not move spool submission %s aside", path.name)
                continue
            found.append(Submission(
                path=path, op=record.get("op", ""), job_id=record.get("job_id", ""),
                kind=record.get("kind", ""), target=record.get("target", ""),
                revision=record.get("revision", ""), payload=record.get("payload") or {},
                created_at=record.get("created_at", ""),
            ))
        return found
