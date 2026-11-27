"""Account-scoped projects (teams.team_id on projects).

Revision ID: 019_project_team_scope
Revises: 018_story_status_lookup
Create Date: 2026-11-20

Some databases were stamped at this revision before the file was added to the repo.
Upgrade is idempotent: add ``projects.team_id`` only when missing.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "019_project_team_scope"
down_revision: Union[str, None] = "018_story_status_lookup"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {c["name"] for c in inspector.get_columns("projects")}
    if "team_id" not in columns:
        op.add_column(
            "projects",
            sa.Column("team_id", sa.Integer(), nullable=True),
        )
        op.create_foreign_key(
            "fk_projects_team_id",
            "projects",
            "teams",
            ["team_id"],
            ["team_id"],
            ondelete="RESTRICT",
        )
        op.create_index("ix_projects_team_id", "projects", ["team_id"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {c["name"] for c in inspector.get_columns("projects")}
    if "team_id" in columns:
        op.drop_index("ix_projects_team_id", table_name="projects")
        op.drop_constraint("fk_projects_team_id", "projects", type_="foreignkey")
        op.drop_column("projects", "team_id")