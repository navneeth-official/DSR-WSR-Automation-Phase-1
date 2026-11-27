from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.constants.key_activities import normalize_key_activities_source
from app.models.project import Project
from app.repositories.employee_repository import EmployeeRepository
from app.repositories.project_repository import ProjectRepository, normalize_project_key
from app.services.team_scope_service import TeamScopeService
from app.schemas.track import TrackCreateRequest, TrackListResponse, TrackResponse, TrackUpdateRequest


class TrackService:
    """Manage tracks (projects lookup table)."""

    def __init__(self, db: Session) -> None:
        self._projects = ProjectRepository(db)
        self._employees = EmployeeRepository(db)

    def list_tracks(
        self,
        team_name: str,
        *,
        active_only: bool = False,
    ) -> TrackListResponse:
        scoped_ids = TeamScopeService(self._projects.db).project_ids_for_team_name(
            team_name
        )
        projects = self._projects.get_all()
        if scoped_ids:
            projects = [p for p in projects if p.project_id in scoped_ids]
        else:
            projects = []
        if active_only:
            projects = [p for p in projects if p.is_active]
        tracks = [_to_response(project) for project in projects]
        return TrackListResponse(count=len(tracks), tracks=tracks)

    def create_track(self, body: TrackCreateRequest, *, team_id: int) -> TrackResponse:
        project_key = normalize_project_key(body.project_key.strip(), body.project_name.strip())
        project_name = body.project_name.strip()

        existing_by_name = self._projects.get_by_name_ci(project_name)
        if existing_by_name is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Track with name '{project_name}' already exists "
                    f"(case-insensitive match)"
                ),
            )

        existing_by_key = self._projects.get_by_key_ci(project_key)
        if existing_by_key is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Track with key '{project_key}' already exists "
                    f"(case-insensitive match)"
                ),
            )

        project = self._projects.create(
            project_key=project_key,
            project_name=project_name,
            is_active=body.is_active,
            team_id=team_id,
            key_activities_status_source=body.key_activities_status_source,
        )
        return _to_response(project)

    def update_track(
        self, track_id: int, body: TrackUpdateRequest, *, team_name: str
    ) -> TrackResponse:
        if body.is_active is None and body.key_activities_status_source is None:
            raise HTTPException(status_code=400, detail="No fields to update")

        scope = TeamScopeService(self._projects.db)
        scope.assert_project_in_scope(team_name, track_id)
        project = self._projects.get_by_id(track_id)
        if project is None:
            raise HTTPException(status_code=404, detail=f"Track with id '{track_id}' not found")

        if body.is_active is not None:
            self._projects.set_is_active(track_id, body.is_active)
            if not body.is_active:
                self._employees.deactivate_assignments_for_track(track_id)

        if body.key_activities_status_source is not None:
            self._projects.set_key_activities_status_source(
                track_id,
                normalize_key_activities_source(body.key_activities_status_source),
            )

        updated = self._projects.get_by_id(track_id)
        assert updated is not None
        return _to_response(updated)


def _to_response(project: Project) -> TrackResponse:
    return TrackResponse(
        project_id=project.project_id,
        track_id=project.project_id,
        project_key=project.project_key,
        project_name=project.project_name,
        is_active=project.is_active,
        key_activities_status_source=normalize_key_activities_source(
            project.key_activities_status_source
        ),
    )
