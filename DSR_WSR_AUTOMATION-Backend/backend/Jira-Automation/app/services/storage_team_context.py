"""Per-request SharePoint account folder scope (from X-Team-Name or team_name query)."""

from __future__ import annotations

from contextvars import ContextVar, Token
from urllib.parse import quote

_storage_team_name: ContextVar[str | None] = ContextVar("storage_team_name", default=None)


def get_storage_team_name() -> str | None:
    return _storage_team_name.get()


def set_storage_team_name(team_name: str | None) -> Token:
    return _storage_team_name.set(team_name.strip() if team_name and team_name.strip() else None)


def reset_storage_team_name(token: Token) -> None:
    _storage_team_name.reset(token)


def team_name_query_suffix() -> str:
    """Append to browser-loaded preview/download URLs that cannot send custom headers."""
    name = get_storage_team_name()
    if not name:
        return ""
    return f"&team_name={quote(name)}"


def run_with_storage_team(team_name: str, callback):
    """Run ``callback()`` with SharePoint paths scoped to ``team_name`` (for worker threads)."""
    token = set_storage_team_name(team_name)
    try:
        return callback()
    finally:
        reset_storage_team_name(token)