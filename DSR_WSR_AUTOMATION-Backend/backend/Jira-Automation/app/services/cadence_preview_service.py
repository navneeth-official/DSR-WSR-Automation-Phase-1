"""Rendered PNG previews for generated Cadence decks."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from app.paths import cadence_preview_dir
from app.services.storage_team_context import team_name_query_suffix
from app.services import cadence_deck_store as deck_store
from app.services.cadence_variant_service import resolve_variant_paths
from app.services.deck_thumbnail_service import ensure_first_slide_thumbnail
from app.services.ppt_slide_images import export_all_slides_to_png, export_slides_to_png


def build_cadence_preview_image_url(
    *,
    start_date: date,
    end_date: date,
    project_ids: list[int],
    slide_index: int,
    variant: int = 1,
    version: int | None = None,
) -> str:
    ids = ",".join(str(i) for i in sorted(project_ids))
    url = (
        f"/api/cadence/preview/image?start_date={start_date.isoformat()}"
        f"&end_date={end_date.isoformat()}&project_ids={ids}"
        f"&slide_index={slide_index}&variant={variant}"
    )
    if version is not None:
        url = f"{url}&v={version}"
    return url + team_name_query_suffix()


def _ppt_preview_version(ppt_path: Path) -> int:
    return int(ppt_path.stat().st_mtime)


def export_cadence_slide_previews(
    *,
    start_date: date,
    end_date: date,
    project_ids: list[int],
    variant: int = 1,
    use_cache: bool = True,
    width_px: int = 1280,
) -> list[dict]:
    paths = resolve_variant_paths(start_date, end_date, project_ids, variant)
    preview_dir = cadence_preview_dir(
        start_date, end_date, project_ids, variant=variant
    )
    if use_cache and preview_dir.is_dir() and any(preview_dir.glob("slide_*.png")):
        if paths.ppt_path.is_file():
            ppt_mtime = paths.ppt_path.stat().st_mtime
            stale = any(p.stat().st_mtime + 2 < ppt_mtime for p in preview_dir.glob("slide_*.png"))
            if not stale:
                preview_version = _ppt_preview_version(paths.ppt_path)
                return [
                    {
                        "slide_index": int(p.stem.split("_", 1)[1]),
                        "image_url": build_cadence_preview_image_url(
                            start_date=start_date,
                            end_date=end_date,
                            project_ids=project_ids,
                            slide_index=int(p.stem.split("_", 1)[1]),
                            variant=variant,
                            version=preview_version,
                        ),
                    }
                    for p in sorted(preview_dir.glob("slide_*.png"))
                ]

    preview_dir.mkdir(parents=True, exist_ok=True)
    exported = export_all_slides_to_png(
        paths.ppt_path, preview_dir, width_px=width_px
    )
    preview_version = _ppt_preview_version(paths.ppt_path) if paths.ppt_path.is_file() else None
    return [
        {
            "slide_index": item["slide_index"],
            "image_url": build_cadence_preview_image_url(
                start_date=start_date,
                end_date=end_date,
                project_ids=project_ids,
                slide_index=int(item["slide_index"]),
                variant=variant,
                version=preview_version,
            ),
        }
        for item in exported
    ]


def resolve_preview_image_path(
    *,
    start_date: date,
    end_date: date,
    project_ids: list[int],
    slide_index: int,
    variant: int = 1,
) -> Path:
    paths = resolve_variant_paths(start_date, end_date, project_ids, variant)
    preview_dir = cadence_preview_dir(
        start_date, end_date, project_ids, variant=variant
    )
    image_path = preview_dir / f"slide_{slide_index:02d}.png"
    if image_path.is_file():
        if paths.ppt_path.is_file() and image_path.stat().st_mtime + 2 >= paths.ppt_path.stat().st_mtime:
            return image_path

    if not paths.ppt_path.is_file():
        deck_store.ensure_local_deck(
            start_date, end_date, project_ids, variant
        )
    if slide_index == 1:
        thumb = ensure_first_slide_thumbnail(paths.ppt_path, preview_dir)
        if thumb and thumb.is_file():
            return thumb
    else:
        export_slides_to_png(
            paths.ppt_path,
            preview_dir,
            slide_indices=[slide_index],
        )
    if not image_path.is_file():
        raise FileNotFoundError(
            f"Cadence preview not found for slide {slide_index} "
            f"({start_date} to {end_date}, variant {variant})."
        )
    return image_path