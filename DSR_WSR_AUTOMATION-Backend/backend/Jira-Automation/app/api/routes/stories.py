from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_account_team_id, require_scoped_project_ids
from app.schemas.jira_story import (
    JiraStoryCreateRequest,
    JiraStoryListResponse,
    JiraStoryResponse,
    JiraStorySaveRequest,
    StoryCommentRequest,
    TitleSuggestionsResponse,
)
from app.services.jira_story_service import JiraStoryService

router = APIRouter(prefix="/api/stories", tags=["stories"])


@router.get("", response_model=JiraStoryListResponse)
def list_stories(
    snapshot_date: date | None = Query(
        default=None,
        description="Return all stories for this snapshot date. Omit for latest per jira_key.",
    ),
    all_versions: bool = Query(
        default=False,
        description="Return every snapshot row (Story Board). Default is latest per jira_key.",
    ),
    db: Session = Depends(get_db),
    project_ids: frozenset[int] = Depends(require_scoped_project_ids),
    team_id: int = Depends(require_account_team_id),
) -> JiraStoryListResponse:
    """List Jira stories (latest snapshot per key, all versions, or rows for a given date)."""
    return JiraStoryService(db, team_id=team_id).list_stories(
        snapshot_date=snapshot_date,
        all_versions=all_versions,
        project_ids=project_ids,
    )


@router.post("", response_model=JiraStoryResponse, status_code=201)
def create_story(
    body: JiraStoryCreateRequest,
    db: Session = Depends(get_db),
    project_ids: frozenset[int] = Depends(require_scoped_project_ids),
    team_id: int = Depends(require_account_team_id),
) -> JiraStoryResponse:
    """Create a new Jira story snapshot."""
    return JiraStoryService(db, team_id=team_id).create_story(body, project_ids=project_ids)


@router.put("", response_model=JiraStoryResponse)
def update_story(
    body: JiraStorySaveRequest,
    db: Session = Depends(get_db),
    project_ids: frozenset[int] = Depends(require_scoped_project_ids),
    team_id: int = Depends(require_account_team_id),
) -> JiraStoryResponse:
    """Upsert today's snapshot (or body snapshot_date) for an existing jira_key."""
    return JiraStoryService(db, team_id=team_id).update_story_from_body(body, project_ids=project_ids)


@router.post("/{jira_key}/regenerate-title", response_model=TitleSuggestionsResponse)
def regenerate_story_title(
    jira_key: str,
    snapshot_date: date | None = Query(
        default=None,
        description="Snapshot date for the row to regenerate (defaults to today).",
    ),
    db: Session = Depends(get_db),
    project_ids: frozenset[int] = Depends(require_scoped_project_ids),
    team_id: int = Depends(require_account_team_id),
) -> TitleSuggestionsResponse:
    """Return multiple AI title suggestions from the story summary and description."""
    return JiraStoryService(db, team_id=team_id).suggest_story_titles(
        jira_key,
        snapshot_date=snapshot_date,
        project_ids=project_ids,
    )


@router.get("/{jira_key}/history", response_model=JiraStoryListResponse)
def list_story_history(
    jira_key: str,
    db: Session = Depends(get_db),
    project_ids: frozenset[int] = Depends(require_scoped_project_ids),
    team_id: int = Depends(require_account_team_id),
) -> JiraStoryListResponse:
    """List all historical snapshots for one jira_key, newest first."""
    return JiraStoryService(db, team_id=team_id).list_story_history(jira_key, project_ids=project_ids)


@router.post("/{jira_key}/comment", response_model=JiraStoryResponse, status_code=201)
def add_story_comment(
    jira_key: str,
    body: StoryCommentRequest,
    db: Session = Depends(get_db),
    project_ids: frozenset[int] = Depends(require_scoped_project_ids),
    team_id: int = Depends(require_account_team_id),
) -> JiraStoryResponse:
    """Add a developer comment as a new snapshot version for the story."""
    return JiraStoryService(db, team_id=team_id).add_story_comment(
        jira_key, body.comment, project_ids=project_ids
    )


@router.get("/track/{track_id}/dsr", response_model=JiraStoryListResponse)
def list_dsr_stories_by_track(
    track_id: int,
    dsr_date: date | None = Query(
        default=None,
        description="DSR viewing date; returns latest stories in sprints active on this date.",
    ),
    db: Session = Depends(get_db),
    project_ids: frozenset[int] = Depends(require_scoped_project_ids),
    team_id: int = Depends(require_account_team_id),
) -> JiraStoryListResponse:
    """View DSR: latest snapshot per jira_key for sprints containing ``dsr_date``."""
    view_date = dsr_date or date.today()
    return JiraStoryService(db, team_id=team_id).list_dsr_stories_for_track(
        track_id, view_date, project_ids=project_ids
    )


@router.get("/track/{track_id}", response_model=JiraStoryListResponse)
def list_stories_by_track_id(
    track_id: int,
    all_versions: bool = Query(
        default=False,
        description="Return every snapshot for the track instead of latest per jira_key.",
    ),
    db: Session = Depends(get_db),
    project_ids: frozenset[int] = Depends(require_scoped_project_ids),
    team_id: int = Depends(require_account_team_id),
) -> JiraStoryListResponse:
    """List snapshots for a track (project_id)."""
    return JiraStoryService(db, team_id=team_id).list_stories_by_track_id(
        track_id, all_versions=all_versions, project_ids=project_ids
    )


@router.get("/assignee/{assignee}", response_model=JiraStoryListResponse)
def list_stories_by_assignee(
    assignee: str,
    all_versions: bool = Query(
        default=False,
        description="Return every matching snapshot instead of latest per jira_key.",
    ),
    db: Session = Depends(get_db),
    project_ids: frozenset[int] = Depends(require_scoped_project_ids),
    team_id: int = Depends(require_account_team_id),
) -> JiraStoryListResponse:
    """List snapshots assigned to a person."""
    return JiraStoryService(db, team_id=team_id).list_stories_by_assignee(
        assignee, all_versions=all_versions, project_ids=project_ids
    )


@router.get("/sprint/{sprint_id}", response_model=JiraStoryListResponse)
def list_stories_by_sprint_id(
    sprint_id: int,
    all_versions: bool = Query(
        default=False,
        description="Return every matching snapshot instead of latest per jira_key.",
    ),
    db: Session = Depends(get_db),
    project_ids: frozenset[int] = Depends(require_scoped_project_ids),
    team_id: int = Depends(require_account_team_id),
) -> JiraStoryListResponse:
    """List snapshots in a sprint."""
    return JiraStoryService(db, team_id=team_id).list_stories_by_sprint_id(
        sprint_id, all_versions=all_versions, project_ids=project_ids
    )


@router.put("/{jira_key}", response_model=JiraStoryResponse)
def update_story_by_key(
    jira_key: str,
    body: JiraStorySaveRequest,
    db: Session = Depends(get_db),
    project_ids: frozenset[int] = Depends(require_scoped_project_ids),
    team_id: int = Depends(require_account_team_id),
) -> JiraStoryResponse:
    """Upsert a snapshot. URL jira_key must match body jira_key."""
    return JiraStoryService(db, team_id=team_id).update_story(jira_key, body, project_ids=project_ids)