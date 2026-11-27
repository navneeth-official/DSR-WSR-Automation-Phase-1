from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.jira_story import JiraStory
    from app.models.sprint import Sprint
    from app.models.team import Team


class Project(Base):
    """Jira project; one row per unique project_key."""

    __tablename__ = "projects"

    project_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_key: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    project_name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    key_activities_status_source: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="in_progress",
        comment="WSR Key Activities: in_progress (default) or to_do by priority",
    )
    team_id: Mapped[int | None] = mapped_column(
        ForeignKey("teams.team_id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    team: Mapped["Team | None"] = relationship()
    stories: Mapped[list["JiraStory"]] = relationship(back_populates="project")
    sprints: Mapped[list["Sprint"]] = relationship(back_populates="project")

    def __repr__(self) -> str:
        return f"<Project(id={self.project_id}, key={self.project_key!r})>"
