"""Publish / hydrate Cadence decks via SharePoint (separate folder from WSR)."""

from __future__ import annotations

import logging
import re
from datetime import date
from pathlib import Path
from typing import Any

from app.paths import cadence_manifest_path, cadence_output_paths
from app.services import sharepoint_storage as storage

logger = logging.getLogger(__name__)

CADENCE_PPTX_RE = re.compile(
    r"^Cadence_(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})_(\d+(?:_\d+)*)(?:_v(\d+))?\.pptx$"
)


def deck_filename(
    start_date: date,
    end_date: date,
    project_ids: list[int],
    variant: int = 1,
) -> str:
    return cadence_output_paths(
        start_date, end_date, project_ids, variant=variant
    ).ppt_path.name


def remote_deck_items(*, use_cache: bool = True) -> dict[str, dict[str, Any]]:
    items = storage.list_folder(storage.cadence_decks_folder(), use_cache=use_cache)
    return {
        str(item["name"]): item
        for item in items
        if item.get("name") and CADENCE_PPTX_RE.match(str(item["name"]))
    }


def publish_deck(
    start_date: date,
    end_date: date,
    project_ids: list[int],
    variant: int = 1,
) -> dict[str, Any]:
    storage.require_storage()
    paths = cadence_output_paths(start_date, end_date, project_ids, variant=variant)
    item = storage.upload_file(paths.ppt_path, storage.cadence_decks_folder())
    if paths.meta_path.is_file():
        storage.upload_file(paths.meta_path, storage.cadence_data_folder())
    return item


def publish_manifest(
    start_date: date, end_date: date, project_ids: list[int]
) -> None:
    path = cadence_manifest_path(start_date, end_date, project_ids)
    if path.is_file():
        storage.upload_file(path, storage.cadence_data_folder())


def restore_manifest(
    start_date: date, end_date: date, project_ids: list[int]
) -> bool:
    path = cadence_manifest_path(start_date, end_date, project_ids)
    return (
        storage.download_file(storage.cadence_data_folder(), path.name, path) is not None
    )


def ensure_local_deck(
    start_date: date,
    end_date: date,
    project_ids: list[int],
    variant: int = 1,
    *,
    refresh: bool = False,
) -> Path:
    path = cadence_output_paths(
        start_date, end_date, project_ids, variant=variant
    ).ppt_path
    if path.is_file() and not refresh:
        return path
    storage.require_storage()
    downloaded = storage.download_file(
        storage.cadence_decks_folder(), path.name, path
    )
    if downloaded is None:
        raise FileNotFoundError(
            f"No Cadence deck found: {path.name} is not in SharePoint folder "
            f"'{storage.cadence_decks_folder()}'."
        )
    return path


def stem_matches(
    start_date: date,
    end_date: date,
    project_ids: list[int],
    filename: str,
) -> bool:
    match = CADENCE_PPTX_RE.match(filename)
    if not match:
        return False
    start_s, end_s, pid_part = match.group(1), match.group(2), match.group(3)
    if start_s != start_date.isoformat() or end_s != end_date.isoformat():
        return False
    try:
        ids = [int(p) for p in pid_part.split("_") if p]
    except ValueError:
        return False
    return ids == sorted(project_ids)