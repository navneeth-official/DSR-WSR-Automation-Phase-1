from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

KeyActivitiesStatusSource = Literal["in_progress", "to_do"]


class TrackCreateRequest(BaseModel):
    project_key: str = Field(
        min_length=1,
        max_length=32,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$",
        description="Official Jira/Rovo project key (e.g. TJDATA, COST)",
    )
    project_name: str = Field(description="Display name, e.g. LOCO or Cost Core Service")
    is_active: bool = Field(default=True, description="Whether the track is active in the UI")
    key_activities_status_source: KeyActivitiesStatusSource = Field(
        default="in_progress",
        description="WSR Key Activities: priority order from In Progress or To Do stories",
    )


class TrackUpdateRequest(BaseModel):
    is_active: bool | None = Field(
        default=None,
        description="Whether the track is active in the UI",
    )
    key_activities_status_source: KeyActivitiesStatusSource | None = Field(
        default=None,
        description="WSR Key Activities: priority order from In Progress or To Do stories",
    )


class TrackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    project_id: int
    track_id: int = Field(description="Alias for project_id")
    project_key: str
    project_name: str
    is_active: bool
    key_activities_status_source: KeyActivitiesStatusSource


class TrackListResponse(BaseModel):
    count: int
    tracks: list[TrackResponse]
