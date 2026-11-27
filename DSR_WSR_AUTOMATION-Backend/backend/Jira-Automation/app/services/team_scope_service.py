"""Resolve which tracks (projects) belong to a client account (team)."""

from __future__ import annotations

from collections.abc import Collection

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.constants.teams import DEFAULT_TEAM_NAME
from app.repositories.employee_repository import EmployeeRepository
from app.repositories.project_repository import ProjectRepository


class TeamScopeService:
    def __init__(self, db: Session) -> None:
        self._employees = EmployeeRepository(db)
        self._projects = ProjectRepository(db)

    def project_ids_for_team_name(self, team_name: str) -> frozenset[int]:
        normalized = team_name.strip()
        if not normalized:
            raise HTTPException(status_code=400, detail="Team name is required")

        team = self._employees.get_team_by_name(normalized)
        if team is None:
            raise HTTPException(status_code=404, detail=f"Team '{normalized}' not found")

        ids: set[int] = set(self._employees.list_project_ids_for_team(team.team_id))
        ids.update(p.project_id for p in self._projects.list_by_team_id(team.team_id))
        if ids:
            return frozenset(ids)

        # Legacy HEB installs may have stories before employee_tracks were fully seeded.
        if normalized == DEFAULT_TEAM_NAME:
            legacy = {
                p.project_id
                for p in self._projects.get_all()
                if p.is_active and (p.team_id is None or p.team_id == team.team_id)
            }
            return frozenset(legacy)

        return frozenset()

    def assert_project_in_scope(self, team_name: str, project_id: int) -> None:
        scoped = self.project_ids_for_team_name(team_name)
        if scoped and project_id not in scoped:
            raise HTTPException(
                status_code=404,
                detail=f"Track with id '{project_id}' not found for this account",
            )

    def assert_projects_in_scope(self, team_name: str, project_ids: Collection[int]) -> None:
        """Reject generation/list requests that reference tracks outside the account."""
        ids = list(project_ids)
        if not ids:
            raise HTTPException(status_code=400, detail="At least one track is required.")
        scoped = self.project_ids_for_team_name(team_name)
        if not scoped:
            raise HTTPException(
                status_code=400,
                detail="No tracks are configured for this account.",
            )
        out_of_scope = sorted({int(p) for p in ids if int(p) not in scoped})
        if out_of_scope:
            raise HTTPException(
                status_code=403,
                detail=(
                    "One or more tracks do not belong to the signed-in account: "
                    f"{out_of_scope}"
                ),
            )

    def assert_employee_in_team(self, team_name: str, employee_team_id: int) -> None:
        team = self._employees.get_team_by_name(team_name.strip())
        if team is None:
            raise HTTPException(status_code=404, detail=f"Team '{team_name}' not found")
        if employee_team_id != team.team_id:
            raise HTTPException(
                status_code=403,
                detail="Assignee does not belong to the signed-in account.",
            )