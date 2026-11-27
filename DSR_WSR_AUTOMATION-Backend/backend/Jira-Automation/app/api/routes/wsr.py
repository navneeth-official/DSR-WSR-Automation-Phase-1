import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_team_name_header
from app.schemas.wsr import (
    WsrContentSlide,
    WsrGenerateRequest,
    WsrGenerateResponse,
    WsrGenerationCheckResponse,
    WsrJobStartResponse,
    WsrMeta,
    WsrPreviewSlide,
    WsrRevalidateRequest,
    WsrRevalidateResponse,
    WsrStatusResponse,
    WsrTemplateInfoResponse,
    WsrTemplateItemResponse,
    WsrTemplateListResponse,
    WsrTemplateStageResponse,
    WsrTemplateUploadResponse,
    WsrWeekListResponse,
    WsrWeekSummary,
)
from app.paths import (
    OUTPUT_DIR,
    wsr_output_paths,
    wsr_validation_dir,
    wsr_validation_report_path,
)
from app.services import sharepoint_storage as storage
from app.services import wsr_deck_store as deck_store
from app.services.validation_upload_service import (
    restore_validation_image,
    restore_validation_images,
    restore_validation_report,
)
from app.services.wsr_validation_service import get_validation_status
from app.services.wsr_revalidate_service import RevalidateBusyError, revalidate_wsr_deck
from app.services.pptx_editor_service import (
    export_editor_document_to_pptx,
    load_wsr_editor_deck,
    save_wsr_editor_deck,
)
from app.services.wsr_job_service import get_job, start_validation_job, start_wsr_job
from app.services.wsr_preview_service import (
    export_wsr_slide_previews,
    resolve_preview_image_path,
)
from app.services.wsr_service import (
    generate_wsr_deck,
    list_generated_wsr_weeks,
    load_wsr_week,
    resolve_wsr_ppt_path,
)
from app.services.wsr_variant_service import check_wsr_generation
from app.services.wsr_template_upload_service import (
    cancel_draft_template,
    export_template_slide_previews,
    get_draft_template_info,
    get_uploaded_template_info,
    list_saved_templates,
    resolve_template_path,
    resolve_template_preview_image_path,
    save_draft_template,
    save_uploaded_template,
    stage_template_upload,
)

router = APIRouter(prefix="/api/wsr", tags=["wsr"])


class EditorDocumentPayload(BaseModel):
    document: dict



def _build_generate_response(result: dict) -> WsrGenerateResponse:
    return WsrGenerateResponse(
        report_start_date=date.fromisoformat(result["report_start_date"]),
        report_end_date=date.fromisoformat(result["report_end_date"]),
        meta=WsrMeta(**result["meta"]),
        preview=result["preview"],
        filename=result["filename"],
        download_url=result["download_url"],
        slides=[WsrContentSlide(**slide) for slide in result.get("slides", [])],
        preview_slides=[
            WsrPreviewSlide(**slide) for slide in result.get("preview_slides", [])
        ],
        onedrive_web_url=result.get("onedrive_web_url"),
        cloud_web_url=result.get("cloud_web_url"),
        cloud_provider=result.get("cloud_provider"),
        variant=int(result.get("variant") or 1),
        variant_label=str(result.get("variant_label") or "WSR"),
        template_id=result.get("template_id"),
        template_name=result.get("template_name"),
    )


@router.get("/weeks", response_model=WsrWeekListResponse)
def list_wsr_weeks() -> WsrWeekListResponse:
    """List all previously generated WSR decks (newest report week first)."""
    weeks = [
        WsrWeekSummary(**item) for item in list_generated_wsr_weeks()
    ]
    return WsrWeekListResponse(count=len(weeks), weeks=weeks)


@router.get("/week", response_model=WsrGenerateResponse)
def get_wsr_week(
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
    variant: int = Query(1, ge=1, description="WSR deck variant (1=primary, 2=V2, …)"),
) -> WsrGenerateResponse:
    """Load an existing generated WSR deck for a week without regenerating."""
    try:
        result = load_wsr_week(start_date, end_date, variant=variant)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _build_generate_response(result)


@router.get("/generate/check", response_model=WsrGenerationCheckResponse)
def check_wsr_generation_route(
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
    template_id: str = Query(..., description="Saved WSR template id"),
) -> WsrGenerationCheckResponse:
    """Check whether a week can be generated with the selected template."""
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

    result = check_wsr_generation(start_date, end_date, template_id)
    return WsrGenerationCheckResponse(**result)


@router.post("/generate", response_model=WsrJobStartResponse, status_code=202)
def generate_wsr(
    body: WsrGenerateRequest,
    db: Session = Depends(get_db),
    team_name: str = Depends(require_team_name_header),
) -> WsrJobStartResponse:
    """
    Queue WSR generation on a background thread.

    Poll GET /api/wsr/status until status is completed or failed.
    """
    del db  # generation uses its own DB session in the worker thread

    # SharePoint is the only store for templates and decks: fail fast (HTTP 503).
    storage.require_storage()

    if body.start_date > body.end_date:
        raise HTTPException(
            status_code=400,
            detail=(
                f"start_date ({body.start_date}) must be on or before "
                f"end_date ({body.end_date})."
            ),
        )

    try:
        resolve_template_path(body.template_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    generation_check = check_wsr_generation(
        body.start_date,
        body.end_date,
        body.template_id,
    )
    if not generation_check["can_generate"]:
        raise HTTPException(
            status_code=409,
            detail=generation_check["message"],
        )

    job = start_wsr_job(
        start_date=body.start_date,
        end_date=body.end_date,
        template_id=body.template_id,
        team_name=team_name,
        force=body.force,
    )
    return WsrJobStartResponse(
        job_id=job.job_id,
        status=job.status,
        report_start_date=body.start_date,
        report_end_date=body.end_date,
        message=(
            "WSR generation started in the background. "
            "Poll GET /api/wsr/status for progress."
        ),
    )


@router.get("/status", response_model=WsrStatusResponse)
def get_wsr_status(
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
) -> WsrStatusResponse:
    """Poll background WSR generation for a week."""
    job = get_job(start_date, end_date)
    if job is None:
        return WsrStatusResponse(status="not_found")

    response = WsrStatusResponse(
        status=job.status,
        job_id=job.job_id,
        report_start_date=job.start_date,
        report_end_date=job.end_date,
        error=job.error,
    )
    if job.status == "completed" and job.result is not None:
        if "download_url" not in job.result:
            variant = int(job.result.get("variant") or 1)
            job.result["download_url"] = (
                f"/api/wsr/download?start_date={start_date.isoformat()}"
                f"&end_date={end_date.isoformat()}"
                f"&variant={variant}"
            )
        response.result = _build_generate_response(job.result)
    return response


@router.get("/preview/slides", response_model=list[WsrPreviewSlide])
def list_wsr_preview_slides(
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
    variant: int = Query(1, ge=1, description="WSR deck variant (1=primary, 2=V2, …)"),
) -> list[WsrPreviewSlide]:
    """Return rendered slide previews for an existing WSR deck."""
    try:
        slides = export_wsr_slide_previews(
            start_date=start_date,
            end_date=end_date,
            variant=variant,
            use_cache=True,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"WSR preview export failed: {exc}",
        ) from exc
    return [WsrPreviewSlide(**slide) for slide in slides]


@router.get("/preview/image")
def get_wsr_preview_image(
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
    slide_index: int = Query(..., ge=1, description="1-based slide index"),
    variant: int = Query(1, ge=1, description="WSR deck variant (1=primary, 2=V2, …)"),
) -> FileResponse:
    """Serve a rendered PNG preview for one slide of the generated WSR deck."""
    try:
        image_path = resolve_preview_image_path(
            start_date=start_date,
            end_date=end_date,
            slide_index=slide_index,
            variant=variant,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path=Path(image_path), media_type="image/png")


@router.get("/download")
def download_wsr_deck(
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
    variant: int = Query(1, ge=1, description="WSR deck variant (1=primary, 2=V2, …)"),
) -> FileResponse:
    """Download the generated PowerPoint for a WSR week."""
    try:
        ppt_path = deck_store.ensure_local_deck(start_date, end_date, variant)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=(
                f"No deck found for {start_date} to {end_date}. "
                "Call POST /api/wsr/generate first."
            ),
        ) from exc
    return FileResponse(
        path=Path(ppt_path),
        media_type=(
            "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        ),
        filename=ppt_path.name,
    )


# ── Deck validation / slide review ───────────────────────────────────────────

_ANNOTATION_NAME_RE = re.compile(r"^slide_(\d+)_([a-z0-9._-]+)\.png$")
_PATH_KEYS = ("source_file", "template_file", "content_file")


def _read_validation_report(start_date: date, end_date: date, variant: int) -> dict | None:
    """Per-deck report first, then the legacy global ``output/validation_report.json``."""
    report_path = wsr_validation_report_path(start_date, end_date, variant=variant)
    if not report_path.is_file():
        status = get_validation_status(start_date, end_date, variant=variant)["status"]
        if status in ("pending", "error"):
            return None
        if not restore_validation_report(start_date, end_date, variant=variant):
            report_path = OUTPUT_DIR / "validation_report.json"
    if not report_path.is_file():
        return None
    try:
        data = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _public_report(report: dict) -> dict:
    """Strip server file-system paths before sending a report to the browser."""
    cleaned = dict(report)
    for key in _PATH_KEYS:
        if cleaned.get(key):
            cleaned[key] = Path(str(cleaned[key]).replace("\\", "/")).name
    findings = []
    for finding in cleaned.get("findings") or []:
        item = dict(finding)
        if item.get("image"):
            item["image"] = Path(str(item["image"]).replace("\\", "/")).name
        findings.append(item)
    cleaned["findings"] = findings
    return cleaned


def _annotation_image_url(start_date: date, end_date: date, variant: int, filename: str) -> str:
    return (
        f"/api/wsr/annotation-image?start_date={start_date.isoformat()}"
        f"&end_date={end_date.isoformat()}&variant={variant}&filename={quote(filename)}"
    )


@router.get("/validation-report")
def get_wsr_validation_report(
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
    variant: int = Query(1, ge=1, description="WSR deck variant (1=primary, 2=V2, …)"),
) -> dict:
    """Validation report (findings + per-slide summaries). 404 until validation finishes."""
    report = _read_validation_report(start_date, end_date, variant)
    if report is None:
        raise HTTPException(status_code=404, detail="Validation report not available yet.")
    return _public_report(report)


@router.get("/validation-status")
def get_wsr_validation_status(
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
    variant: int = Query(1, ge=1, description="WSR deck variant (1=primary, 2=V2, …)"),
) -> dict:
    """``status``: ready | pending | error | not_started (validation never ran for this deck)."""
    status = get_validation_status(start_date, end_date, variant=variant)
    if status["status"] == "not_started" and restore_validation_report(
        start_date, end_date, variant=variant
    ):
        status = get_validation_status(start_date, end_date, variant=variant)
    return status


@router.post("/validation/run", status_code=202)
def run_wsr_validation_route(
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
    variant: int = Query(1, ge=1, description="WSR deck variant (1=primary, 2=V2, …)"),
    team_name: str = Depends(require_team_name_header),
) -> dict:
    """(Re)run validation for an existing deck in the background."""
    try:
        deck_store.ensure_local_deck(start_date, end_date, variant)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="No deck found for this week.") from exc
    return start_validation_job(
        start_date=start_date,
        end_date=end_date,
        variant=variant,
        team_name=team_name,
    )


@router.post("/revalidate", response_model=WsrRevalidateResponse)
def revalidate_wsr_deck_endpoint(body: WsrRevalidateRequest) -> WsrRevalidateResponse:
    """Re-check a deck: pull the latest SharePoint copy (if configured) and re-validate it.

    Runs synchronously and returns once the report + annotations are refreshed. When the
    SharePoint copy is unchanged since the last check, nothing is downloaded or validated
    (``status="unchanged"``) unless ``force`` is set.
    """
    try:
        result = revalidate_wsr_deck(
            body.start_date,
            body.end_date,
            variant=body.variant,
            template_id=body.template_id,
            from_sharepoint=body.from_sharepoint,
            force=body.force,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RevalidateBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except storage.StorageNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Re-check failed: {exc}") from exc
    return WsrRevalidateResponse(**result)


@router.get("/annotations")
def list_wsr_annotations(
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
    variant: int = Query(1, ge=1, description="WSR deck variant (1=primary, 2=V2, …)"),
) -> list[dict]:
    """Annotated slide images for a deck (``slide_{index}_{rule-id}.png``), with slide numbers."""
    directory = wsr_validation_dir(start_date, end_date, variant=variant)
    report = _read_validation_report(start_date, end_date, variant) or {}
    if report and not (directory.is_dir() and any(directory.glob("slide_*_*.png"))):
        # Local cache was cleaned: fetch the annotated images from SharePoint.
        restore_validation_images(start_date, end_date, variant=variant)
    if not directory.is_dir():
        return []
    number_by_index = {
        int(s["slide_index"]): int(s["slide_number"])
        for s in report.get("slide_summaries") or []
        if s.get("slide_index") is not None and s.get("slide_number") is not None
    }
    finding_by_key = {
        (int(f["slide_index"]), str(f.get("rule_id") or "").lower()): f
        for f in report.get("findings") or []
        if f.get("slide_index") is not None
    }

    items: list[dict] = []
    for path in directory.iterdir():
        match = _ANNOTATION_NAME_RE.match(path.name)
        if not match or not path.is_file():
            continue
        slide_index = int(match.group(1))
        slug = match.group(2)
        finding = finding_by_key.get((slide_index, slug), {})
        items.append(
            {
                "filename": path.name,
                "slide_index": slide_index,
                "slide_number": number_by_index.get(slide_index, slide_index),
                "rule_id": slug.upper(),
                "severity": finding.get("severity"),
                "label": finding.get("annotation_label") or finding.get("issue"),
                "image_url": _annotation_image_url(start_date, end_date, variant, path.name),
            }
        )
    items.sort(key=lambda item: (item["slide_number"], item["rule_id"]))
    return items


@router.get("/annotation-image")
def get_wsr_annotation_image(
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
    filename: str = Query(..., description="Annotated PNG name, e.g. slide_3_hl-waste-01.png"),
    variant: int = Query(1, ge=1, description="WSR deck variant (1=primary, 2=V2, …)"),
) -> FileResponse:
    """Serve one annotated PNG (local first, SharePoint copy as fallback)."""
    if not _ANNOTATION_NAME_RE.match(filename):
        raise HTTPException(status_code=400, detail="Invalid annotation filename.")

    directory = wsr_validation_dir(start_date, end_date, variant=variant).resolve()
    image_path = (directory / filename).resolve()
    if image_path.parent != directory:
        raise HTTPException(status_code=400, detail="Invalid annotation filename.")

    if not image_path.is_file():
        restored = restore_validation_image(start_date, end_date, filename, variant=variant)
        if restored is None or not restored.is_file():
            raise HTTPException(status_code=404, detail="Annotation image not found.")
        image_path = restored.resolve()
    return FileResponse(path=image_path, media_type="image/png")


@router.get("/editor/deck")
def get_editor_deck(
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
) -> dict:
    """Parse the generated WSR .pptx into an editable JSON document."""
    preview_slides: list[dict] = []
    try:
        preview_slides = export_wsr_slide_previews(
            start_date=start_date,
            end_date=end_date,
            use_cache=True,
        )
    except Exception:
        preview_slides = []

    if not preview_slides:
        try:
            preview_slides = export_wsr_slide_previews(
                start_date=start_date,
                end_date=end_date,
                use_cache=False,
            )
        except Exception:
            preview_slides = []

    try:
        return load_wsr_editor_deck(
            start_date,
            end_date,
            preview_slides=preview_slides,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to load editor deck: {exc}",
        ) from exc


@router.put("/editor/deck")
def save_editor_deck(
    body: EditorDocumentPayload,
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
) -> dict:
    """Persist the in-browser editor document for a WSR week."""
    path = save_wsr_editor_deck(start_date, end_date, body.document)
    return {"saved": True, "path": str(path)}


@router.post("/editor/sync")
def sync_editor_deck(
    body: EditorDocumentPayload,
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
) -> dict:
    """Apply editor changes directly to the .pptx and refresh slide preview images."""
    paths = wsr_output_paths(start_date, end_date)
    try:
        deck_store.ensure_local_deck(start_date, end_date, 1)
        export_editor_document_to_pptx(body.document, paths.ppt_path)
        save_wsr_editor_deck(start_date, end_date, body.document)
        # SharePoint holds the only durable copy: publish before refreshing previews.
        deck_item = deck_store.publish_deck_file(start_date, end_date, 1)
        preview_slides = export_wsr_slide_previews(
            start_date=start_date,
            end_date=end_date,
            use_cache=False,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Sync to PowerPoint failed: {exc}",
        ) from exc
    return {
        "ok": True,
        "preview_slides": preview_slides,
        **deck_store.cloud_fields(deck_item),
    }


@router.post("/editor/export")
def export_editor_deck(
    body: EditorDocumentPayload,
    start_date: date = Query(..., description="WSR week start (Monday)"),
    end_date: date = Query(..., description="WSR week end (Friday)"),
) -> FileResponse:
    """Export the edited document back to .pptx."""
    paths = wsr_output_paths(start_date, end_date)
    try:
        deck_store.ensure_local_deck(start_date, end_date, 1)
        export_editor_document_to_pptx(body.document, paths.ppt_path)
        save_wsr_editor_deck(start_date, end_date, body.document)
        deck_store.publish_deck_file(start_date, end_date, 1)
        try:
            export_wsr_slide_previews(
                start_date=start_date,
                end_date=end_date,
                use_cache=False,
            )
        except Exception:
            pass
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Export failed: {exc}",
        ) from exc
    return FileResponse(
        path=paths.ppt_path,
        media_type=(
            "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        ),
        filename=paths.ppt_path.name,
    )


@router.get("/templates", response_model=WsrTemplateListResponse)
def list_wsr_templates() -> WsrTemplateListResponse:
    """List saved WSR templates (newest first) and any staged draft."""
    templates = [WsrTemplateItemResponse(**item) for item in list_saved_templates()]
    draft_info = get_draft_template_info()
    draft = WsrTemplateItemResponse(**draft_info) if draft_info else None
    return WsrTemplateListResponse(templates=templates, draft=draft)


@router.get("/template", response_model=WsrTemplateInfoResponse | None)
def get_wsr_uploaded_template() -> WsrTemplateInfoResponse | None:
    """Return metadata for the newest saved WSR template."""
    info = get_uploaded_template_info()
    if info is None:
        return None
    return WsrTemplateInfoResponse(**info)


@router.post("/template/stage", response_model=WsrTemplateStageResponse)
async def stage_wsr_template(
    file: UploadFile = File(..., description="WSR template .pptx file"),
) -> WsrTemplateStageResponse:
    """Stage an uploaded template for preview; call /template/save to persist it."""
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
        raise HTTPException(
            status_code=500,
            detail=f"Template staging failed: {exc}",
        ) from exc

    preview_slides = [
        WsrPreviewSlide(**slide) for slide in result.get("preview_slides", [])
    ]
    return WsrTemplateStageResponse(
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


@router.post("/template/save", response_model=WsrTemplateItemResponse)
def save_staged_wsr_template() -> WsrTemplateItemResponse:
    """Persist a staged draft template into the saved template library."""
    try:
        info = save_draft_template()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Template save failed: {exc}",
        ) from exc
    return WsrTemplateItemResponse(**info)


@router.delete("/template/draft", status_code=204)
def discard_staged_wsr_template() -> None:
    """Discard the staged draft template without saving."""
    cancel_draft_template()


@router.post("/template/upload", response_model=WsrTemplateUploadResponse)
async def upload_wsr_template(
    file: UploadFile = File(..., description="WSR template .pptx file"),
) -> WsrTemplateUploadResponse:
    """Save an uploaded template directly to the template library."""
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
        raise HTTPException(
            status_code=500,
            detail=f"Template upload failed: {exc}",
        ) from exc

    preview_slides = [
        WsrPreviewSlide(**slide) for slide in result.get("preview_slides", [])
    ]
    return WsrTemplateUploadResponse(
        filename=result["filename"],
        original_filename=result["original_filename"],
        uploaded_at=result["uploaded_at"],
        slide_count=result["slide_count"],
        file_size_bytes=result["file_size_bytes"],
        preview_slides=preview_slides,
    )


@router.get("/template/preview/slides", response_model=list[WsrPreviewSlide])
def list_wsr_template_preview_slides(
    template_id: str | None = Query(
        None,
        description="Saved template id or __draft__ for staged upload",
    ),
) -> list[WsrPreviewSlide]:
    """Return rendered slide previews for a saved or staged WSR template."""
    try:
        slides = export_template_slide_previews(
            template_id=template_id,
            use_cache=True,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Template preview export failed: {exc}",
        ) from exc
    return [WsrPreviewSlide(**slide) for slide in slides]


@router.get("/template/preview/image")
def get_wsr_template_preview_image(
    slide_index: int = Query(..., ge=1, description="1-based slide index"),
    template_id: str | None = Query(
        None,
        description="Saved template id or __draft__ for staged upload",
    ),
    thumb: int = Query(0, ge=0, le=1, description="Reserved for thumbnail requests"),
) -> FileResponse:
    """Serve a rendered PNG preview for one slide of a WSR template."""
    del thumb
    try:
        image_path = resolve_template_preview_image_path(
            slide_index=slide_index,
            template_id=template_id,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path=image_path, media_type="image/png")

