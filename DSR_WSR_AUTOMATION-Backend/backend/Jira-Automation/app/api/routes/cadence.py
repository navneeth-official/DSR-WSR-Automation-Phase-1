from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_team_name_header
from app.schemas.cadence import (
    CadenceDeckListResponse,
    CadenceDeckSummary,
    CadenceEligibleTrackListResponse,
    CadenceGenerateRequest,
    CadenceGenerateResponse,
    CadenceGenerationCheckResponse,
    CadenceJobStartResponse,
    CadenceMeta,
    CadencePreviewSlide,
    CadenceStatusResponse,
    CadenceTemplateItem,
    CadenceTemplateListResponse,
    CadenceTemplateStageResponse,
    CadenceTemplateUploadResponse,
    CadenceTrackRef,
)
from app.services import cadence_deck_store as deck_store
from app.services import sharepoint_storage as storage
from app.services.cadence_job_service import get_job, start_cadence_job
from app.services.cadence_preview_service import resolve_preview_image_path
from app.services.cadence_service import (
    list_cadence_eligible_tracks,
    list_cadence_templates,
    list_generated_cadence_decks,
    load_cadence_deck,
)
from app.services.cadence_template_upload_service import (
    cancel_draft_template,
    export_template_slide_previews,
    resolve_template_path,
    resolve_template_preview_image_path,
    save_draft_template,
    save_uploaded_template,
    stage_template_upload,
)
from app.services.cadence_variant_service import check_cadence_generation
from app.services.team_scope_service import TeamScopeService

router = APIRouter(prefix="/api/cadence", tags=["cadence"])


def _parse_project_ids(raw: str) -> list[int]:
    try:
        ids = [int(part.strip()) for part in raw.split(",") if part.strip()]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="project_ids must be comma-separated integers.") from exc
    if not ids:
        raise HTTPException(status_code=400, detail="project_ids is required.")
    return sorted(ids)


def _build_response(result: dict) -> CadenceGenerateResponse:
    meta_raw = result.get("meta") or {}
    tracks = [CadenceTrackRef(**t) for t in result.get("tracks", [])]
    return CadenceGenerateResponse(
        report_start_date=date.fromisoformat(str(result["report_start_date"])),
        report_end_date=date.fromisoformat(str(result["report_end_date"])),
        project_ids=[int(i) for i in result.get("project_ids", [])],
        tracks=tracks,
        meta=CadenceMeta(**meta_raw),
        filename=str(result["filename"]),
        download_url=str(result["download_url"]),
        variant=int(result.get("variant") or 1),
        variant_label=str(result.get("variant_label") or "Cadence"),
        template_id=result.get("template_id"),
        template_name=result.get("template_name"),
        onedrive_web_url=result.get("onedrive_web_url"),
        cloud_web_url=result.get("cloud_web_url"),
        cloud_provider=result.get("cloud_provider"),
    )


@router.get("/templates", response_model=CadenceTemplateListResponse)
def get_cadence_templates() -> CadenceTemplateListResponse:
    """List saved cadence deck templates (SharePoint) and any staged draft."""
    payload = list_cadence_templates()
    templates = [CadenceTemplateItem(**item) for item in payload["templates"]]
    draft_raw = payload.get("draft")
    draft = CadenceTemplateItem(**draft_raw) if draft_raw else None
    return CadenceTemplateListResponse(
        count=len(templates),
        templates=templates,
        draft=draft,
        default_template_id=payload.get("default_template_id"),
    )


@router.post("/template/stage", response_model=CadenceTemplateStageResponse)
async def stage_cadence_template(
    file: UploadFile = File(..., description="Cadence template .pptx file"),
) -> CadenceTemplateStageResponse:
    filename = file.filename or "template.pptx"
    if not filename.lower().endswith(".pptx"):
        raise HTTPException(status_code=400, detail="Only .pptx files are supported.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        result = stage_template_upload(content=content, original_filename=filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Template staging failed: {exc}") from exc

    preview_slides = [CadencePreviewSlide(**slide) for slide in result.get("preview_slides", [])]
    return CadenceTemplateStageResponse(
        id=result["id"],
        filename=result["filename"],
        original_filename=result["original_filename"],
        updated_at=result["updated_at"],
        slide_count=result["slide_count"],
        file_size_bytes=result["file_size_bytes"],
        is_draft=result.get("is_draft", True),
        thumbnail_url=result["thumbnail_url"],
        preview_slides=preview_slides,
    )


@router.post("/template/save", response_model=CadenceTemplateItem)
def save_staged_cadence_template() -> CadenceTemplateItem:
    try:
        info = save_draft_template()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Template save failed: {exc}") from exc
    return CadenceTemplateItem(**info)


@router.delete("/template/draft", status_code=204)
def discard_staged_cadence_template() -> None:
    cancel_draft_template()


@router.post("/template/upload", response_model=CadenceTemplateUploadResponse)
async def upload_cadence_template(
    file: UploadFile = File(..., description="Cadence template .pptx file"),
) -> CadenceTemplateUploadResponse:
    filename = file.filename or "template.pptx"
    if not filename.lower().endswith(".pptx"):
        raise HTTPException(status_code=400, detail="Only .pptx files are supported.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        result = save_uploaded_template(content=content, original_filename=filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Template upload failed: {exc}") from exc

    preview_slides = [CadencePreviewSlide(**slide) for slide in result.get("preview_slides", [])]
    return CadenceTemplateUploadResponse(
        filename=result["filename"],
        original_filename=result["original_filename"],
        uploaded_at=result["uploaded_at"],
        slide_count=result["slide_count"],
        file_size_bytes=result["file_size_bytes"],
        preview_slides=preview_slides,
    )


@router.get("/template/preview/slides", response_model=list[CadencePreviewSlide])
def list_cadence_template_preview_slides(
    template_id: str | None = Query(None, description="Saved template id or __draft__"),
) -> list[CadencePreviewSlide]:
    try:
        slides = export_template_slide_previews(template_id=template_id, use_cache=True)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Template preview export failed: {exc}") from exc
    return [CadencePreviewSlide(**slide) for slide in slides]


@router.get("/template/preview/image")
def get_cadence_template_preview_image(
    slide_index: int = Query(..., ge=1),
    template_id: str | None = Query(None),
    thumb: int = Query(0, ge=0, le=1),
) -> FileResponse:
    del thumb
    try:
        image_path = resolve_template_preview_image_path(
            slide_index=slide_index,
            template_id=template_id,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path=image_path, media_type="image/png")


@router.get("/tracks", response_model=CadenceEligibleTrackListResponse)
def get_cadence_eligible_tracks(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
    team_name: str = Depends(require_team_name_header),
) -> CadenceEligibleTrackListResponse:
    """Tracks with stories in sprints overlapping the selected report period."""
    if start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail=(
                f"start_date ({start_date}) must be on or before "
                f"end_date ({end_date})."
            ),
        )
    try:
        tracks = list_cadence_eligible_tracks(
            db, start_date=start_date, end_date=end_date, team_name=team_name
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Could not list eligible tracks: {exc}",
        ) from exc
    refs = [CadenceTrackRef(**item) for item in tracks]
    return CadenceEligibleTrackListResponse(
        report_start_date=start_date,
        report_end_date=end_date,
        count=len(refs),
        tracks=refs,
    )


@router.get("/decks", response_model=CadenceDeckListResponse)
def get_cadence_decks() -> CadenceDeckListResponse:
    """List generated Cadence decks stored in SharePoint."""
    storage.require_storage()
    decks = [CadenceDeckSummary(**item) for item in list_generated_cadence_decks()]
    return CadenceDeckListResponse(count=len(decks), decks=decks)


@router.get("/deck", response_model=CadenceGenerateResponse)
def get_cadence_deck(
    start_date: date = Query(...),
    end_date: date = Query(...),
    project_ids: str = Query(..., description="Comma-separated project ids"),
    variant: int = Query(1, ge=1, description="Cadence deck variant"),
) -> CadenceGenerateResponse:
    ids = _parse_project_ids(project_ids)
    result = load_cadence_deck(
        start_date=start_date,
        end_date=end_date,
        project_ids=ids,
        variant=variant,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="No Cadence deck found for this selection.")
    return _build_response(result)


@router.get("/generate/check", response_model=CadenceGenerationCheckResponse)
def check_cadence_generation_route(
    start_date: date = Query(...),
    end_date: date = Query(...),
    project_ids: str = Query(..., description="Comma-separated project ids"),
    template_id: str = Query(..., description="Saved cadence template id"),
) -> CadenceGenerationCheckResponse:
    ids = _parse_project_ids(project_ids)
    try:
        resolve_template_path(template_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail=(
                f"start_date ({start_date}) must be on or before "
                f"end_date ({end_date})."
            ),
        )

    result = check_cadence_generation(start_date, end_date, ids, template_id)
    return CadenceGenerationCheckResponse(**result)


@router.get("/preview/image")
def get_cadence_preview_image(
    start_date: date = Query(...),
    end_date: date = Query(...),
    project_ids: str = Query(...),
    slide_index: int = Query(..., ge=1),
    variant: int = Query(1, ge=1),
) -> FileResponse:
    ids = _parse_project_ids(project_ids)
    try:
        image_path = resolve_preview_image_path(
            start_date=start_date,
            end_date=end_date,
            project_ids=ids,
            slide_index=slide_index,
            variant=variant,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path=Path(image_path), media_type="image/png")


@router.post("/generate", response_model=CadenceJobStartResponse, status_code=202)
def generate_cadence(
    body: CadenceGenerateRequest,
    db: Session = Depends(get_db),
    team_name: str = Depends(require_team_name_header),
) -> CadenceJobStartResponse:
    storage.require_storage()
    TeamScopeService(db).assert_projects_in_scope(team_name, body.project_ids)
    if body.start_date > body.end_date:
        raise HTTPException(
            status_code=400,
            detail=(
                f"start_date ({body.start_date}) must be on or before "
                f"end_date ({body.end_date})."
            ),
        )

    job = start_cadence_job(
        start_date=body.start_date,
        end_date=body.end_date,
        project_ids=body.project_ids,
        team_name=team_name,
        template_filename=body.template_filename,
        force=body.force,
    )
    return CadenceJobStartResponse(
        job_id=job.job_id,
        status=job.status,
        report_start_date=body.start_date,
        report_end_date=body.end_date,
        project_ids=sorted(body.project_ids),
        message=(
            "Cadence deck generation started in the background. "
            "Poll GET /api/cadence/status for progress."
        ),
    )


@router.get("/status", response_model=CadenceStatusResponse)
def get_cadence_status(
    start_date: date = Query(...),
    end_date: date = Query(...),
    project_ids: str = Query(...),
) -> CadenceStatusResponse:
    ids = _parse_project_ids(project_ids)
    job = get_job(start_date, end_date, ids)
    if job is None:
        return CadenceStatusResponse(status="not_found")

    response = CadenceStatusResponse(
        status=job.status,
        job_id=job.job_id,
        report_start_date=job.start_date,
        report_end_date=job.end_date,
        project_ids=job.project_ids,
        error=job.error,
    )
    if job.status == "completed" and job.result is not None:
        response.result = _build_response(job.result)
    return response


@router.get("/download")
def download_cadence(
    start_date: date = Query(...),
    end_date: date = Query(...),
    project_ids: str = Query(...),
    variant: int = Query(1, ge=1),
    db: Session = Depends(get_db),
):
    del db
    ids = _parse_project_ids(project_ids)
    try:
        ppt_path = deck_store.ensure_local_deck(
            start_date, end_date, ids, variant
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return FileResponse(
        ppt_path,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename=ppt_path.name,
    )