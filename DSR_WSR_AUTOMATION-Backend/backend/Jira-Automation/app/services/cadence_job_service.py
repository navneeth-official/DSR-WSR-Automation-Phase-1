"""Background Cadence deck generation jobs."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

from app.database import SessionLocal
from app.paths import cadence_project_suffix
from app.services.cadence_service import generate_cadence_deck
from app.services.storage_team_context import run_with_storage_team

logger = logging.getLogger(__name__)

JobStatus = Literal["queued", "running", "completed", "failed"]


@dataclass
class CadenceJob:
    job_id: str
    start_date: date
    end_date: date
    project_ids: list[int]
    template_filename: str | None = None
    status: JobStatus = "queued"
    error: str | None = None
    result: dict[str, Any] | None = None
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None


_lock = threading.Lock()
_jobs: dict[str, CadenceJob] = {}


def job_id_for_cadence(start_date: date, end_date: date, project_ids: list[int]) -> str:
    suffix = cadence_project_suffix(project_ids)
    return f"{start_date.isoformat()}_{end_date.isoformat()}_{suffix}"


def get_job(start_date: date, end_date: date, project_ids: list[int]) -> CadenceJob | None:
    job_id = job_id_for_cadence(start_date, end_date, project_ids)
    with _lock:
        return _jobs.get(job_id)


def start_cadence_job(
    *,
    start_date: date,
    end_date: date,
    project_ids: list[int],
    team_name: str,
    template_filename: str | None = None,
    force: bool = False,
) -> CadenceJob:
    job_id = job_id_for_cadence(start_date, end_date, project_ids)
    ordered_ids = list(project_ids)

    with _lock:
        existing = _jobs.get(job_id)
        if existing and existing.status in {"queued", "running"} and not force:
            return existing
        job = CadenceJob(
            job_id=job_id,
            start_date=start_date,
            end_date=end_date,
            project_ids=ordered_ids,
            template_filename=template_filename,
        )
        _jobs[job_id] = job

    def _run() -> None:
        def work() -> None:
            with _lock:
                job.status = "running"
                job.started_at = time.time()
                job.error = None
                job.result = None

            db = SessionLocal()
            try:
                result = generate_cadence_deck(
                    db,
                    start_date=start_date,
                    end_date=end_date,
                    project_ids=ordered_ids,
                    template_filename=job.template_filename,
                    force=force,
                    team_name=team_name,
                )
                with _lock:
                    job.status = "completed"
                    job.result = result
                    job.finished_at = time.time()
            except Exception as exc:
                logger.exception("Cadence deck generation failed")
                with _lock:
                    job.status = "failed"
                    job.error = str(exc)
                    job.finished_at = time.time()
            finally:
                db.close()

        run_with_storage_team(team_name.strip(), work)

    thread = threading.Thread(target=_run, name=f"cadence-{job_id}", daemon=True)
    thread.start()
    return job