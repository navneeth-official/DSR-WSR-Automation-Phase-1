from collections.abc import Generator

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.repositories.employee_repository import EmployeeRepository
from app.services.team_scope_service import TeamScopeService


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_team_name_header(
    x_team_name: str | None = Header(default=None, alias="X-Team-Name"),
) -> str | None:
    if x_team_name is None:
        return None
    stripped = x_team_name.strip()
    return stripped or None


def get_scoped_project_ids(
    db: Session = Depends(get_db),
    team_name: str | None = Depends(get_team_name_header),
) -> frozenset[int] | None:
    if not team_name:
        return None
    return TeamScopeService(db).project_ids_for_team_name(team_name)


def require_scoped_project_ids(
    db: Session = Depends(get_db),
    team_name: str | None = Depends(get_team_name_header),
) -> frozenset[int]:
    if not team_name:
        raise HTTPException(
            status_code=400,
            detail="X-Team-Name header is required (client account from sign-in).",
        )
    return TeamScopeService(db).project_ids_for_team_name(team_name)


def require_account_team_id(
    db: Session = Depends(get_db),
    team_name: str | None = Depends(get_team_name_header),
) -> int:
    if not team_name:
        raise HTTPException(
            status_code=400,
            detail="X-Team-Name header is required (client account from sign-in).",
        )
    team = EmployeeRepository(db).get_team_by_name(team_name.strip())
    if team is None:
        raise HTTPException(status_code=404, detail=f"Team '{team_name}' not found")
    return int(team.team_id)


def require_team_name_header(
    team_name: str | None = Depends(get_team_name_header),
) -> str:
    """Signed-in account name (same as X-Team-Name)."""
    if not team_name:
        raise HTTPException(
            status_code=400,
            detail="X-Team-Name header is required (client account from sign-in).",
        )
    return team_name.strip()


def assert_path_team_matches_header(path_team: str, header_team: str) -> None:
    if path_team.strip().casefold() != header_team.strip().casefold():
        raise HTTPException(
            status_code=403,
            detail="Team in URL does not match the signed-in account.",
        )