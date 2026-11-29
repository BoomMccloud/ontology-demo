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
import os
import re
import tempfile
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from stock_ontology.config import Settings, note_revision
from stock_ontology.db import Job, read_jobs
from stock_ontology.search import resolve_safe_note_path
from stock_ontology.services.errors import ServiceError

logger = logging.getLogger(__name__)

# Attempts per job revision, and the first retry delay; each later retry doubles it.
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = 60

@dataclass(frozen=True)
class JobKind:
    """How one job kind is queued: its claim `priority` (lower runs first) and who may `submit` it:
    `correction` (the note reader and Ontology page), `operator` (CLI and registry actions),
    `process` (note extraction), `claim` (thesis, prediction and driver writes from the claim forms), `worker` (queued
    only by the worker itself), or `retired` (no longer submitted; already-queued jobs still run)."""

    priority: int
    submit: str


PROCESS_KIND = "process"
SUGGEST_KIND = "catalyst.suggest"
WINDOW_KIND = "catalyst.window"
# The one table of job kinds. The worker keys its executors by it and refuses to start when they
# disagree; a submission or spooled job of a kind not listed here is refused as `invalid`.
JOB_KINDS: dict[str, JobKind] = {
    **{kind: JobKind(0, "correction") for kind in (
        "note.relink", "note.entity.add", "note.entity.delete", "note.ontology.correction",
    )},
    **{kind: JobKind(10, "operator") for kind in (
        "ingest", "reembed", "repair", "registry.publish", "registry.apply", "registry.apply.preview",
    )},
    # Claim graph writes: the team's per-company theses, predictions and drivers, outside the ontology.
    **{kind: JobKind(0, "claim") for kind in (
        "claim.thesis.add", "claim.thesis.edit", "claim.thesis.remove",
        "claim.prediction.add", "claim.prediction.edit", "claim.prediction.remove",
        "claim.driver.add", "claim.driver.edit", "claim.driver.remove",
        "claim.outcome.decide", "claim.link.accept", "claim.link.reject",
    )},
    PROCESS_KIND: JobKind(20, "process"),
    # Queued by the worker: link suggestions for a newly ingested note's events, and closing drivers
    # whose date passed. Both write only `claim_*` rows.
    SUGGEST_KIND: JobKind(20, "worker"),
    WINDOW_KIND: JobKind(0, "worker"),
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
THESIS_STATUSES = ("candidate", "in", "out")
PREDICTION_FIELDS = ("outcome", "by_date", "polarity", "reason")
DRIVER_FIELDS = ("event", "by_date", "effect", "reason")
# Fields that take one of two values.
_CHOICES = {"polarity": ("support", "detract"), "effect": ("more_likely", "less_likely")}
OUTCOME_VERDICTS = ("happened", "did_not_happen")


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


def claim_date(value: str) -> str:
    """A real calendar date written YYYY-MM-DD, or an `invalid` error."""
    if not _ISO_DATE.fullmatch(value):
        raise _invalid("by_date must be a date written YYYY-MM-DD.")
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise _invalid("by_date must be a real date.") from exc


def check_thesis(status: str, reason: str, statuses: tuple[str, ...] = THESIS_STATUSES) -> None:
    """A thesis status is one of `statuses`; *in* and *out* need a written reason."""
    if status not in statuses:
        raise _invalid(f"status must be one of {', '.join(statuses)}.")
    if status != "candidate" and not reason:
        raise _invalid(f"Status {status} needs a written reason.")


def _company_ids(params: dict[str, Any]) -> list[str]:
    value = params.get("company_ids")
    if not isinstance(value, list) or not value:
        raise _invalid("company_ids must list one or more companies.")
    ids = [_claim_text({"company_id": item}, "company_id", required=True) for item in value]
    if len(set(ids)) != len(ids):
        raise _invalid("company_ids lists a company twice.")
    return ids


def _claim_fields(params: dict[str, Any], keys: tuple[str, ...], *, whole: bool) -> dict[str, str]:
    """The prediction or driver fields present in `params` (all of `keys` when `whole`), cleaned. An
    add or edit never grades: `verdict` may only be given as `open`."""
    if params.get("verdict", "open") != "open":
        raise _invalid("verdict starts open; an add or edit can't set it.")
    cleaned = {key: _claim_text(params, key, required=True) for key in keys if whole or key in params}
    if "by_date" in cleaned:
        cleaned["by_date"] = claim_date(cleaned["by_date"])
    for key, choices in _CHOICES.items():
        if key in cleaned and cleaned[key] not in choices:
            raise _invalid(f"{key} must be {' or '.join(choices)}.")
    if not cleaned:
        raise _invalid("Nothing to change.")
    return cleaned


def check_claim(kind: str, params: dict[str, Any]) -> dict[str, Any]:
    """Validate a claim write's shape and return the payload to queue. The worker checks that the
    referenced theme, company, thesis, prediction, or driver exists, rechecks a thesis edit as a
    whole, and refuses a decision whose date has not passed."""
    if kind == "claim.thesis.add":
        status = _claim_text(params, "status") or "candidate"
        reason = _claim_text(params, "reason")
        check_thesis(status, reason, ("candidate", "in"))
        return {"theme_id": _claim_text(params, "theme_id", required=True),
                "company_ids": _company_ids(params),
                "statement": _claim_text(params, "statement", required=True),
                "status": status, "reason": reason}
    if kind == "claim.thesis.edit":
        if "theme_id" in params or "company_id" in params or "company_ids" in params:
            raise _invalid("A thesis's theme and company can't change; add a new thesis instead.")
        changes = {key: _claim_text(params, key, required=key == "statement")
                   for key in ("statement", "status", "reason") if key in params}
        if not changes:
            raise _invalid("Nothing to change.")
        if "status" in changes and changes["status"] not in THESIS_STATUSES:
            raise _invalid(f"status must be one of {', '.join(THESIS_STATUSES)}.")
        return {"thesis_id": _claim_text(params, "thesis_id", required=True), **changes}
    if kind == "claim.thesis.remove":
        return {"thesis_id": _claim_text(params, "thesis_id", required=True)}
    if kind == "claim.prediction.add":
        return {"thesis_id": _claim_text(params, "thesis_id", required=True),
                **_claim_fields(params, PREDICTION_FIELDS, whole=True)}
    if kind == "claim.prediction.edit":
        if "thesis_id" in params:
            raise _invalid("A prediction can't move to another thesis; remove it and add a new one.")
        return {"prediction_id": _claim_text(params, "prediction_id", required=True),
                **_claim_fields(params, PREDICTION_FIELDS, whole=False)}
    if kind == "claim.prediction.remove":
        return {"prediction_id": _claim_text(params, "prediction_id", required=True)}
    if kind == "claim.driver.add":
        return {"prediction_id": _claim_text(params, "prediction_id", required=True),
                **_claim_fields(params, DRIVER_FIELDS, whole=True)}
    if kind == "claim.driver.edit":
        if "prediction_id" in params:
            raise _invalid("A driver can't move to another prediction; remove it and add a new one.")
        return {"driver_id": _claim_text(params, "driver_id", required=True),
                **_claim_fields(params, DRIVER_FIELDS, whole=False)}
    if kind == "claim.driver.remove":
        return {"driver_id": _claim_text(params, "driver_id", required=True)}
    if kind == "claim.outcome.decide":
        if params.get("verdict") not in OUTCOME_VERDICTS:
            raise _invalid(f"verdict must be {' or '.join(OUTCOME_VERDICTS)}.")
        return {"prediction_id": _claim_text(params, "prediction_id", required=True), "verdict": params["verdict"],
                "reason": _claim_text(params, "reason", required=True)}
    if kind in ("claim.link.accept", "claim.link.reject"):
        return {"link_id": _claim_text(params, "link_id", required=True)}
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
        """Queue a claim graph write; the result carries the IDs of what it wrote (`thesis_ids`,
        `thesis_id`, `prediction_id`, `driver_id` or `link_id`)."""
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
