from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class CadenceMeta(BaseModel):
    story_count: int = 0
    slide_count: int = 0
    projects_included: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class CadenceTrackRef(BaseModel):
    project_id: int
    project_key: str
    project_name: str


class CadenceEligibleTrackListResponse(BaseModel):
    report_start_date: date
    report_end_date: date
    count: int
    tracks: list[CadenceTrackRef]


class CadencePreviewSlide(BaseModel):
    slide_index: int
    title: str
    image_url: str


class CadenceTemplateItem(BaseModel):
    id: str
    filename: str
    original_filename: str
    updated_at: str
    slide_count: int = 0
    file_size_bytes: int = 0
    is_draft: bool = False
    thumbnail_url: str = ""


class CadenceTemplateListResponse(BaseModel):
    count: int
    templates: list[CadenceTemplateItem]
    draft: CadenceTemplateItem | None = None
    default_template_id: str | None = None


class CadenceTemplateStageResponse(CadenceTemplateItem):
    preview_slides: list[CadencePreviewSlide] = Field(default_factory=list)


class CadenceTemplateUploadResponse(BaseModel):
    filename: str
    original_filename: str
    uploaded_at: str
    slide_count: int
    file_size_bytes: int
    preview_slides: list[CadencePreviewSlide] = Field(default_factory=list)


class CadenceGenerateRequest(BaseModel):
    start_date: date
    end_date: date
    project_ids: list[int] = Field(min_length=1)
    template_filename: str | None = Field(
        default=None,
        description="Saved cadence template id from the template library (SharePoint).",
    )
    force: bool = False


class CadenceGenerateResponse(BaseModel):
    report_start_date: date
    report_end_date: date
    project_ids: list[int]
    tracks: list[CadenceTrackRef]
    meta: CadenceMeta
    filename: str
    download_url: str
    variant: int = 1
    variant_label: str = "Cadence"
    template_id: str | None = None
    template_name: str | None = None
    onedrive_web_url: str | None = None
    cloud_web_url: str | None = None
    cloud_provider: str | None = None


class CadenceGenerationCheckResponse(BaseModel):
    can_generate: bool
    reason: Literal["new_period", "different_template", "same_template"]
    variant: int = 1
    variant_label: str = "Cadence"
    template_id: str | None = None
    template_name: str | None = None
    message: str
    existing_variants: list[dict] = Field(default_factory=list)


class CadenceJobStartResponse(BaseModel):
    job_id: str
    status: str
    report_start_date: date
    report_end_date: date
    project_ids: list[int]
    message: str


class CadenceStatusResponse(BaseModel):
    status: str
    job_id: str | None = None
    report_start_date: date | None = None
    report_end_date: date | None = None
    project_ids: list[int] | None = None
    error: str | None = None
    result: CadenceGenerateResponse | None = None


class CadenceDeckSummary(BaseModel):
    report_start_date: date
    report_end_date: date
    project_ids: list[int]
    track_keys: list[str] = Field(default_factory=list)
    track_label: str = ""
    variant: int = 1
    variant_label: str = "Cadence"
    template_id: str | None = None
    template_name: str | None = None
    filename: str
    generated_at: datetime | str = ""
    story_count: int = 0
    slide_count: int = 0
    thumbnail_url: str | None = None
    download_url: str
    cloud_web_url: str | None = None
    cloud_provider: str | None = None


class CadenceDeckListResponse(BaseModel):
    count: int
    decks: list[CadenceDeckSummary]