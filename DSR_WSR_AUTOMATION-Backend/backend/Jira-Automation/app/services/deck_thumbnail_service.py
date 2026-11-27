"""Ensure slide 1 PNG exists for deck library thumbnails (WSR + Cadence)."""

from __future__ import annotations

import logging
from pathlib import Path

from app.services.ppt_slide_images import export_slides_to_png

logger = logging.getLogger(__name__)


def ensure_first_slide_thumbnail(
    ppt_path: Path,
    preview_dir: Path,
    *,
    width_px: int = 1280,
) -> Path | None:
    """Render slide 1 when missing or older than the PPT. Returns PNG path or None."""
    ppt_path = Path(ppt_path)
    preview_dir = Path(preview_dir)
    if not ppt_path.is_file():
        return None

    preview_dir.mkdir(parents=True, exist_ok=True)
    slide_path = preview_dir / "slide_01.png"
    ppt_mtime = ppt_path.stat().st_mtime
    if slide_path.is_file() and slide_path.stat().st_mtime + 2 >= ppt_mtime:
        return slide_path

    try:
        export_slides_to_png(
            ppt_path,
            preview_dir,
            slide_indices=[1],
            width_px=width_px,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not render slide 1 thumbnail for %s: %s", ppt_path.name, exc)
        return slide_path if slide_path.is_file() else None

    return slide_path if slide_path.is_file() else None