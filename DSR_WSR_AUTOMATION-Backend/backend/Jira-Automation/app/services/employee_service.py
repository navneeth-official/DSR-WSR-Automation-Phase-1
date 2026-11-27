from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.employee import Employee, EmployeeTrack
from app.repositories.employee_repository import EmployeeRepository
from app.repositories.project_repository import ProjectRepository
from app.services.team_scope_service import TeamScopeService
from app.schemas.employee import (
    EmployeeCreateRequest,
    EmployeeDetailResponse,
    EmployeeTrackAssignRequest,
    EmployeeTrackListResponse,
    EmployeeTrackResponse,
    EmployeeTrackUpdateRequest,
)


class EmployeeService:
    """Manage employees and their track assignments per team."""

    def __init__(self, db: Session) -> None:
        self._employees = EmployeeRepository(db)
        self._projects = ProjectRepository(db)

    def list_by_team(
        self,
        team_name: str,
        *,
        active_only: bool = False,
    ) -> EmployeeTrackListResponse:
        normalized = team_name.strip()
        team = self._employees.get_team_by_name(normalized)
        if team is None:
            raise HTTPException(status_code=404, detail=f"Team '{team_name}' not found in database")

        scoped_ids = TeamScopeService(self._employees.db).project_ids_for_team_name(
            normalized
        )
        employees = self._employees.list_employees_for_team(team.team_id, active_only=active_only)
        rows = _flatten_employee_tracks(
            employees,
            active_only=active_only,
            scoped_project_ids=scoped_ids,
        )
        return EmployeeTrackListResponse(count=len(rows), employees=rows)

    def list_by_track(
        self,
        track_id: int,
        *,
        active_only: bool = False,
        team_name: str | None = None,
    ) -> EmployeeTrackListResponse:
        if team_name:
            TeamScopeService(self._employees.db).assert_project_in_scope(team_name, track_id)
        project = self._projects.get_by_id(track_id)
        if project is None:
            raise HTTPException(status_code=404, detail=f"Track with id '{track_id}' not found")

        assignments = self._employees.list_employees_for_track(
            track_id,
            active_only=active_only,
        )
        rows = [_to_track_response(assignment) for assignment in assignments]
        return EmployeeTrackListResponse(count=len(rows), employees=rows)

    def get_employee(
        self, employee_id: int, *, team_name: str | None = None
    ) -> EmployeeDetailResponse:
        employee = self._employees.get_employee_by_id(employee_id)
        if employee is None:
            raise HTTPException(status_code=404, detail=f"Employee '{employee_id}' not found")
        if team_name:
            TeamScopeService(self._employees.db).assert_employee_in_team(
                team_name, employee.team_id
            )

        scoped_ids: frozenset[int] | None = None
        if team_name:
            scoped_ids = TeamScopeService(self._employees.db).project_ids_for_team_name(
                team_name
            )
        tracks = []
        for assignment in sorted(
            employee.track_assignments,
            key=lambda a: (a.project.project_name if a.project else "", a.project_id),
        ):
            if scoped_ids and assignment.project_id not in scoped_ids:
                continue
            assignment.employee = employee
            tracks.append(_to_track_response(assignment))
        return EmployeeDetailResponse(
            employee_id=employee.employee_id,
            employee_name=employee.employee_name,
            team_id=employee.team.team_id,
            team_name=employee.team.team_name,
            tracks=tracks,
        )

    def create_employee(self, body: EmployeeCreateRequest) -> EmployeeTrackResponse:
        normalized_team = body.team_name.strip()
        team = self._employees.get_team_by_name(normalized_team)
        if team is None:
            raise HTTPException(
                status_code=404,
                detail=f"Team '{body.team_name}' not found in database",
            )

        project = self._projects.get_by_id(body.project_id)
        if project is None:
            raise HTTPException(
                status_code=404,
                detail=f"Track with project_id '{body.project_id}' not found",
            )
        TeamScopeService(self._employees.db).assert_project_in_scope(
            normalized_team, body.project_id
        )

        employee_name = body.employee_name.strip()
        existing_employee = self._employees.get_employee_by_name_ci(team.team_id, employee_name)
        if existing_employee is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Assignee '{employee_name}' already exists for team "
                    f"'{normalized_team}' (case-insensitive match)"
                ),
            )

        employee = self._employees.create_employee(
            employee_name=employee_name,
            team_id=team.team_id,
        )
        assignment = self._employees.add_track_assignment(
            employee_id=employee.employee_id,
            project_id=body.project_id,
            is_active=body.is_active,
        )
        assignment.employee = employee
        assignment.project = project
        employee.team = team
        return _to_track_response(assignment)

    def add_track_to_employee(
        self,
        employee_id: int,
        body: EmployeeTrackAssignRequest,
        *,
        team_name: str | None = None,
    ) -> EmployeeTrackResponse:
        employee = self._employees.get_employee_by_id(employee_id)
        if employee is None:
            raise HTTPException(status_code=404, detail=f"Employee '{employee_id}' not found")
        if team_name:
            TeamScopeService(self._employees.db).assert_employee_in_team(
                team_name, employee.team_id
            )

        project = self._projects.get_by_id(body.project_id)
        if project is None:
            raise HTTPException(
                status_code=404,
                detail=f"Track with project_id '{body.project_id}' not found",
            )
        if team_name:
            TeamScopeService(self._employees.db).assert_project_in_scope(
                team_name, body.project_id
            )

        existing = self._employees.get_track_assignment(employee_id, body.project_id)
        if existing is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Employee '{employee_id}' is already assigned to "
                    f"track '{body.project_id}'"
                ),
            )

        assignment = self._employees.add_track_assignment(
            employee_id=employee_id,
            project_id=body.project_id,
            is_active=body.is_active,
        )
        assignment.employee = employee
        assignment.project = project
        return _to_track_response(assignment)

    def update_track_assignment(
        self,
        employee_id: int,
        track_id: int,
        body: EmployeeTrackUpdateRequest,
        *,
        team_name: str | None = None,
    ) -> EmployeeTrackResponse:
        employee = self._employees.get_employee_by_id(employee_id)
        if employee is None:
            raise HTTPException(status_code=404, detail=f"Employee '{employee_id}' not found")
        if team_name:
            scope = TeamScopeService(self._employees.db)
            scope.assert_employee_in_team(team_name, employee.team_id)
            scope.assert_project_in_scope(team_name, track_id)
        assignment = self._employees.get_track_assignment(employee_id, track_id)
        if assignment is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"No track assignment found for employee '{employee_id}' "
                    f"and track '{track_id}'"
                ),
            )

        project = self._projects.get_by_id(track_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Track not found")

        updated = self._employees.update_track_assignment(assignment, is_active=body.is_active)
        updated.employee = employee
        updated.project = project
        return _to_track_response(updated)

    def remove_track_assignment(
        self,
        employee_id: int,
        track_id: int,
        *,
        team_name: str | None = None,
    ) -> None:
        if team_name:
            employee = self._employees.get_employee_by_id(employee_id)
            if employee is None:
                raise HTTPException(status_code=404, detail=f"Employee '{employee_id}' not found")
            scope = TeamScopeService(self._employees.db)
            scope.assert_employee_in_team(team_name, employee.team_id)
            scope.assert_project_in_scope(team_name, track_id)
        assignment = self._employees.get_track_assignment(employee_id, track_id)
        if assignment is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"No track assignment found for employee '{employee_id}' "
                    f"and track '{track_id}'"
                ),
            )
        self._employees.delete_track_assignment(assignment)


def _flatten_employee_tracks(
    employees: list[Employee],
    *,
    active_only: bool,
    scoped_project_ids: frozenset[int] | None = None,
) -> list[EmployeeTrackResponse]:
    """Flatten employees → assignment rows.

    Employees with NO track assignments are always included (with null track
    fields) unless active_only=True is requested, so newly signed-up users
    appear in the Create/Edit assignees picker immediately after signup.
    """
    rows: list[EmployeeTrackResponse] = []
    for employee in employees:
        assignments = list(employee.track_assignments)

        if not assignments:
            # No tracks yet (e.g. newly signed-up user).
            # Exclude from active_only queries; include in all-employees queries.
            if not active_only:
                rows.append(
                    EmployeeTrackResponse(
                        employee_id=employee.employee_id,
                        employee_name=employee.employee_name,
                        team_id=employee.team.team_id,
                        team_name=employee.team.team_name,
                        project_id=None,
                        track_id=None,
                        project_key=None,
                        project_name=None,
                        is_active=True,
                    )
                )
            continue

        for assignment in assignments:
            if (
                scoped_project_ids
                and assignment.project_id is not None
                and assignment.project_id not in scoped_project_ids
            ):
                continue
            if active_only and not assignment.is_active:
                continue
            if active_only and assignment.project is not None and not assignment.project.is_active:
                continue
            assignment.employee = employee
            rows.append(_to_track_response(assignment))

    return rows


def _to_track_response(assignment: EmployeeTrack) -> EmployeeTrackResponse:
    employee = assignment.employee
    project = assignment.project
    team = employee.team
    return EmployeeTrackResponse(
        employee_id=employee.employee_id,
        employee_name=employee.employee_name,
        team_id=team.team_id,
        team_name=team.team_name,
        project_id=project.project_id if project else None,
        track_id=project.project_id if project else None,
        project_key=project.project_key if project else None,
        project_name=project.project_name if project else None,
        is_active=assignment.is_active,
    )
