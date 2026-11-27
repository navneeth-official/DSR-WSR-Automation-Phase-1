"""Per-track source for WSR Key Activities bullets."""

KEY_ACTIVITIES_IN_PROGRESS = "in_progress"
KEY_ACTIVITIES_TO_DO = "to_do"

KEY_ACTIVITIES_SOURCES: frozenset[str] = frozenset(
    {KEY_ACTIVITIES_IN_PROGRESS, KEY_ACTIVITIES_TO_DO}
)


def normalize_key_activities_source(value: str | None) -> str:
    """Return a valid source id, defaulting to in_progress."""
    if not value:
        return KEY_ACTIVITIES_IN_PROGRESS
    cleaned = value.strip().lower()
    if cleaned in KEY_ACTIVITIES_SOURCES:
        return cleaned
    return KEY_ACTIVITIES_IN_PROGRESS