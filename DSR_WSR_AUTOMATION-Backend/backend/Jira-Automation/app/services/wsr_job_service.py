"""Background WSR generation jobs so the API stays responsive."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

from app.database import SessionLocal
from app.services.wsr_revalidate_service import record_validation_fingerprint_from_sharepoint
from app.services.wsr_service import generate_wsr_deck
from app.services.storage_team_context import run_with_storage_team
from app.services.wsr_validation_service import (
    begin_validation,
    get_validation_status,
    run_wsr_validation,
)

logger = logging.getLogger(__name__)

JobStatus = Literal["queued", "running", "completed", "failed"]


@dataclass
class WsrJob:
    job_id: str
    start_date: date
    end_date: date
    template_id: str
    status: JobStatus = "queued"
    error: str | None = None
    result: dict[str, Any] | None = None
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None


_lock = threading.Lock()
_jobs: dict[str, WsrJob] = {}


def job_id_for_range(start_date: date, end_date: date) -> str:
    return f"{start_date.isoformat()}_{end_date.isoformat()}"


def get_job(start_date: date, end_date: date) -> WsrJob | None:
    job_id = job_id_for_range(start_date, end_date)
    with _lock:
        return _jobs.get(job_id)


def start_wsr_job(
    *,
    start_date: date,
    end_date: date,
    template_id: str,
    team_name: str,
    force: bool = False,
) -> WsrJob:
    """Queue WSR generation on a background thread."""
    job_id = job_id_for_range(start_date, end_date)

    with _lock:
        existing = _jobs.get(job_id)
        if existing and existing.status in {"queued", "running"} and not force:
            return existing
        job = WsrJob(
            job_id=job_id,
            start_date=start_date,
            end_date=end_date,
            template_id=template_id,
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
            variant = 1
            generated = False
            try:
                result = generate_wsr_deck(
                    db,
                    start_date=start_date,
                    end_date=end_date,
                    template_id=job.template_id,
                    team_name=team_name,
                )
                variant = int(result.get("variant") or 1)
                try:
                    begin_validation(start_date, end_date, variant=variant)
                except Exception:  # noqa: BLE001
                    logger.exception("Could not mark validation as pending")
                with _lock:
                    job.status = "completed"
                    job.result = result
                    job.finished_at = time.time()
                generated = True
            except Exception as exc:
                with _lock:
                    job.status = "failed"
                    job.error = str(exc)
                    job.finished_at = time.time()
            finally:
                db.close()

            if generated:
                summary = run_wsr_validation(
                    start_date,
                    end_date,
                    variant=variant,
                    template_id=job.template_id,
                )
                if summary is not None:
                    record_validation_fingerprint_from_sharepoint(
                        start_date,
                        end_date,
                        variant=variant,
                        template_id=job.template_id,
                    )

        run_with_storage_team(team_name.strip(), work)

    threading.Thread(target=_run, name=f"wsr-{job_id}", daemon=True).start()
    return job


def start_validation_job(
    *,
    start_date: date,
    end_date: date,
    variant: int = 1,
    team_name: str,
) -> dict[str, Any]:
    """Run validation on an already generated deck (background). Returns current status."""
    with _lock:
        status = get_validation_status(start_date, end_date, variant=variant)
        if status["status"] == "pending":
            return status
        begin_validation(start_date, end_date, variant=variant)

    def _run() -> None:
        run_with_storage_team(
            team_name.strip(),
            lambda: run_wsr_validation(start_date, end_date, variant=variant),
        )

    name = f"wsr-validate-{start_date}_{end_date}_v{variant}"
    threading.Thread(target=_run, name=name, daemon=True).start()
    return get_validation_status(start_date, end_date, variant=variant)
