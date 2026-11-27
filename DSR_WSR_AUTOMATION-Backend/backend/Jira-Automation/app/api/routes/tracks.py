from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_account_team_id, require_team_name_header
from app.schemas.track import (
    TrackCreateRequest,
    TrackListResponse,
    TrackResponse,
    TrackUpdateRequest,
)
from app.services.track_service import TrackService

router = APIRouter(prefix="/api/tracks", tags=["tracks"])


@router.get("", response_model=TrackListResponse)
def list_tracks(
    active_only: bool = Query(
        default=False,
        description="When true, return only active tracks",
    ),
    db: Session = Depends(get_db),
    team_name: str = Depends(require_team_name_header),
) -> TrackListResponse:
    """List tracks for the signed-in account."""
    return TrackService(db).list_tracks(team_name, active_only=active_only)


@router.post("", response_model=TrackResponse, status_code=201)
def create_track(
    body: TrackCreateRequest,
    db: Session = Depends(get_db),
    team_id: int = Depends(require_account_team_id),
) -> TrackResponse:
    """Add a new track to the projects table."""
    return TrackService(db).create_track(body, team_id=team_id)


@router.patch("/{track_id}", response_model=TrackResponse)
def update_track(
    track_id: int,
    body: TrackUpdateRequest,
    db: Session = Depends(get_db),
    team_name: str = Depends(require_team_name_header),
) -> TrackResponse:
    """Update track metadata (active flag, Key Activities source)."""
    return TrackService(db).update_track(track_id, body, team_name=team_name)
