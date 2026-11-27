"""Track multiple Cadence deck variants (templates) per period + track selection."""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from app.paths import OUTPUT_DIR, cadence_manifest_path, cadence_output_paths, cadence_stem
from app.services import cadence_deck_store as deck_store
from app.services.cadence_template_upload_service import get_template_info

logger = logging.getLogger(__name__)


def variant_label(variant: int) -> str:
    if variant <= 1:
        return "Cadence"
    return f"V{variant} Cadence"


def _template_display_name(template_id: str | None) -> str:
    if not template_id:
        return "Unknown template"
    info = get_template_info(template_id)
    if info is None:
        return template_id
    return str(info.get("original_filename") or info.get("filename") or template_id)


def _empty_manifest(start_date: date, end_date: date, project_ids: list[int]) -> dict[str, Any]:
    return {
        "report_start_date": start_date.isoformat(),
        "report_end_date": end_date.isoformat(),
        "project_ids": sorted(project_ids),
        "variants": [],
    }


def _load_manifest(
    start_date: date, end_date: date, project_ids: list[int]
) -> dict[str, Any]:
    path = cadence_manifest_path(start_date, end_date, project_ids)
    if not path.is_file():
        try:
            deck_store.restore_manifest(start_date, end_date, project_ids)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not restore cadence manifest from SharePoint: %s", exc)
    if not path.is_file():
        return _empty_manifest(start_date, end_date, project_ids)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return _empty_manifest(start_date, end_date, project_ids)
    if not isinstance(data, dict):
        return _empty_manifest(start_date, end_date, project_ids)
    data.setdefault("variants", [])
    return data


def _save_manifest(
    start_date: date, end_date: date, project_ids: list[int], manifest: dict[str, Any]
) -> None:
    path = cadence_manifest_path(start_date, end_date, project_ids)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


def _variant_from_ppt(
    ppt_path: Path,
    *,
    variant: int,
    template_id: str | None = None,
    template_name: str | None = None,
) -> dict[str, Any]:
    modified = datetime.fromtimestamp(ppt_path.stat().st_mtime, tz=timezone.utc)
    return {
        "variant": variant,
        "template_id": template_id,
        "template_name": template_name or _template_display_name(template_id),
        "filename": ppt_path.name,
        "generated_at": modified.isoformat(),
    }


def sync_manifest_from_disk(
    start_date: date, end_date: date, project_ids: list[int]
) -> dict[str, Any]:
    manifest = _load_manifest(start_date, end_date, project_ids)
    remote = {
        name: item
        for name, item in deck_store.remote_deck_items().items()
        if deck_store.stem_matches(start_date, end_date, project_ids, name)
    }

    manifest["variants"] = [v for v in manifest["variants"] if v.get("filename") in remote]
    known_filenames = {v.get("filename") for v in manifest["variants"]}

    for name in sorted(remote):
        if name in known_filenames:
            continue
        match = deck_store.CADENCE_PPTX_RE.match(name)
        variant = int(match.group(4) or "1") if match else 1
        local = OUTPUT_DIR / name
        if local.is_file():
            record = _variant_from_ppt(local, variant=variant)
        else:
            record = {
                "variant": variant,
                "template_id": None,
                "template_name": _template_display_name(None),
                "filename": name,
                "generated_at": remote[name].get("lastModifiedDateTime")
                or datetime.now(timezone.utc).isoformat(),
            }
        manifest["variants"].append(record)
        known_filenames.add(name)

    manifest["variants"] = sorted(
        manifest["variants"],
        key=lambda item: int(item.get("variant") or 1),
    )
    _save_manifest(start_date, end_date, project_ids, manifest)
    return manifest


def list_cadence_variants(
    start_date: date, end_date: date, project_ids: list[int]
) -> list[dict[str, Any]]:
    manifest = sync_manifest_from_disk(start_date, end_date, project_ids)
    return [v for v in manifest["variants"] if v.get("filename")]


def find_variant_by_template(
    start_date: date,
    end_date: date,
    project_ids: list[int],
    template_id: str,
) -> dict[str, Any] | None:
    for item in list_cadence_variants(start_date, end_date, project_ids):
        if item.get("template_id") == template_id:
            return item
    return None


def next_variant_number(
    start_date: date, end_date: date, project_ids: list[int]
) -> int:
    variants = list_cadence_variants(start_date, end_date, project_ids)
    if not variants:
        return 1
    return max(int(v.get("variant") or 1) for v in variants) + 1


def check_cadence_generation(
    start_date: date,
    end_date: date,
    project_ids: list[int],
    template_id: str,
) -> dict[str, Any]:
    existing_same = find_variant_by_template(
        start_date, end_date, project_ids, template_id
    )
    if existing_same is not None:
        variant = int(existing_same.get("variant") or 1)
        return {
            "can_generate": False,
            "reason": "same_template",
            "variant": variant,
            "variant_label": variant_label(variant),
            "template_id": template_id,
            "template_name": existing_same.get("template_name"),
            "message": (
                f"A Cadence deck for {start_date.isoformat()} to {end_date.isoformat()} "
                f"with this track selection was already generated using this template. "
                f"Open View Cadence to review it, or use Regenerate to replace it."
            ),
        }

    variants = list_cadence_variants(start_date, end_date, project_ids)
    next_variant = next_variant_number(start_date, end_date, project_ids)
    if variants:
        return {
            "can_generate": True,
            "reason": "different_template",
            "variant": next_variant,
            "variant_label": variant_label(next_variant),
            "existing_variants": [
                {
                    "variant": int(v.get("variant") or 1),
                    "variant_label": variant_label(int(v.get("variant") or 1)),
                    "template_id": v.get("template_id"),
                    "template_name": v.get("template_name"),
                }
                for v in variants
            ],
            "message": (
                f"This period and track selection already has a generated Cadence deck. "
                f"The new deck will be saved as {variant_label(next_variant)}."
            ),
        }

    return {
        "can_generate": True,
        "reason": "new_period",
        "variant": 1,
        "variant_label": variant_label(1),
        "message": "No Cadence deck exists for this period and track selection yet.",
    }


def register_generated_variant(
    start_date: date,
    end_date: date,
    project_ids: list[int],
    *,
    variant: int,
    template_id: str,
    ppt_path: Path,
    slide_count: int | None = None,
) -> dict[str, Any]:
    manifest = sync_manifest_from_disk(start_date, end_date, project_ids)
    record = _variant_from_ppt(
        ppt_path,
        variant=variant,
        template_id=template_id,
        template_name=_template_display_name(template_id),
    )
    if slide_count:
        record["slide_count"] = int(slide_count)
    manifest["variants"] = [
        v for v in manifest["variants"] if int(v.get("variant") or 1) != variant
    ]
    manifest["variants"].append(record)
    manifest["variants"] = sorted(
        manifest["variants"],
        key=lambda item: int(item.get("variant") or 1),
    )
    _save_manifest(start_date, end_date, project_ids, manifest)
    deck_store.publish_manifest(start_date, end_date, project_ids)
    return record


def resolve_variant_paths(
    start_date: date, end_date: date, project_ids: list[int], variant: int = 1
):
    return cadence_output_paths(start_date, end_date, project_ids, variant=variant)