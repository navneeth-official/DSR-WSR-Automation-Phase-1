"""Add per-track Key Activities status source (in_progress vs to_do).

Revision ID: 020_ka_status_source
Revises: 019_project_team_scope
Create Date: 2026-11-27
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "020_ka_status_source"
down_revision: Union[str, None] = "019_project_team_scope"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {c["name"] for c in inspector.get_columns("projects")}
    if "key_activities_status_source" not in columns:
        op.add_column(
            "projects",
            sa.Column(
                "key_activities_status_source",
                sa.String(length=20),
                nullable=False,
                server_default=sa.text("'in_progress'"),
            ),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {c["name"] for c in inspector.get_columns("projects")}
    if "key_activities_status_source" in columns:
        op.drop_column("projects", "key_activities_status_source")