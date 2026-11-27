from datetime import date

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.repositories.sprint_repository import SprintRepository
from app.schemas.sprint import SprintDatesUpdateRequest, SprintResponse
from app.services.team_scope_service import TeamScopeService


class SprintService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._sprints = SprintRepository(db)

    def update_dates_by_name(
        self,
        *,
        project_id: int,
        sprint_name: str,
        body: SprintDatesUpdateRequest,
        team_name: str,
    ) -> SprintResponse:
        TeamScopeService(self._db).assert_project_in_scope(team_name, project_id)

        name = sprint_name.strip()
        if not name:
            raise HTTPException(status_code=400, detail="sprint_name is required")

        if body.sprint_start_date > body.sprint_end_date:
            raise HTTPException(
                status_code=400,
                detail="sprint_start_date must be on or before sprint_end_date",
            )

        sprint = self._sprints.get_by_project_and_name(project_id, name)
        if sprint is None:
            sprint = self._sprints.get_or_create(
                project_id=project_id,
                sprint_name=name,
                sprint_start_date=body.sprint_start_date,
                sprint_end_date=body.sprint_end_date,
            )
            if sprint is None:
                raise HTTPException(status_code=404, detail="Sprint not found")
            return SprintResponse.model_validate(sprint)

        sprint.sprint_start_date = body.sprint_start_date
        sprint.sprint_end_date = body.sprint_end_date
        self._db.commit()
        self._db.refresh(sprint)
        return SprintResponse.model_validate(sprint)