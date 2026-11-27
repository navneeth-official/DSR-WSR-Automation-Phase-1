from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_team_name_header
from app.schemas.sprint import SprintDatesUpdateRequest, SprintResponse
from app.services.sprint_service import SprintService

router = APIRouter(prefix="/api/sprints", tags=["sprints"])


@router.patch("/dates", response_model=SprintResponse)
def update_sprint_dates(
    body: SprintDatesUpdateRequest,
    project_id: int = Query(description="Track / project id"),
    sprint_name: str = Query(description="Sprint name"),
    db: Session = Depends(get_db),
    team_name: str = Depends(require_team_name_header),
) -> SprintResponse:
    """Set sprint start/end dates for a project sprint (View DSR edits)."""
    return SprintService(db).update_dates_by_name(
        project_id=project_id,
        sprint_name=sprint_name,
        body=body,
        team_name=team_name,
    )