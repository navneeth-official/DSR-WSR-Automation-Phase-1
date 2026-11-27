"""Generate Cadence (monthly MSR) PowerPoint decks from PostgreSQL."""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

from sqlalchemy.orm import Session

from app.paths import (
    cadence_preview_dir,
    cadence_sharepoint_meta_path,
    ensure_output_dir,
)
from app.repositories.project_repository import ProjectRepository
from app.services.team_scope_service import TeamScopeService
from app.services import cadence_deck_store as deck_store
from app.services import sharepoint_storage as storage
from app.services.storage_team_context import team_name_query_suffix
from app.services.cadence_preview_service import build_cadence_preview_image_url
from app.services.cadence_variant_service import (
    check_cadence_generation,
    list_cadence_variants,
    register_generated_variant,
    resolve_variant_paths,
    variant_label,
)
from app.services.deck_thumbnail_service import ensure_first_slide_thumbnail
from app.services.wsr_deck_store import cloud_fields

from app.services.cadence_deck_store import CADENCE_PPTX_RE


class CadenceAlreadyGeneratedError(ValueError):
    """Same period, tracks, and template already generated."""

    def __init__(self, message: str, *, check: dict) -> None:
        super().__init__(message)
        self.check = check

_MONOREPO_ROOT = Path(__file__).resolve().parents[5]
if str(_MONOREPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_MONOREPO_ROOT))


def _ensure_monthly_report_imports() -> None:
    backend_root = Path(__file__).resolve().parents[2]
    if str(backend_root) not in sys.path:
        sys.path.insert(0, str(backend_root))


def _resolve_tracks(db: Session, project_ids: list[int]) -> list[dict]:
    repo = ProjectRepository(db)
    tracks: list[dict] = []
    for pid in project_ids:
        project = repo.get_by_id(pid)
        if project is None:
            raise ValueError(f"Track with id {pid} was not found.")
        tracks.append(
            {
                "project_id": int(project.project_id),
                "project_key": project.project_key,
                "project_name": project.project_name,
            }
        )
    return tracks


def _deck_slide_count(ppt_path: Path) -> int:
    if not ppt_path.is_file():
        return 0
    try:
        from pptx import Presentation

        return len(Presentation(str(ppt_path)).slides)
    except Exception:
        return 0


def _story_count(sections) -> int:
    return sum(len(section.stories) for section in sections)


def list_cadence_templates() -> dict:
    """List cadence templates from SharePoint (newest first) and any staged draft."""
    from app.services.cadence_template_upload_service import (
        get_draft_template_info,
        list_saved_templates,
    )

    templates = list_saved_templates()
    draft = get_draft_template_info()
    default_id = templates[0]["id"] if templates else (draft["id"] if draft else None)
    return {"templates": templates, "draft": draft, "default_template_id": default_id}


def list_cadence_eligible_tracks(
    db: Session,
    *,
    start_date: date,
    end_date: date,
    team_name: str | None = None,
) -> list[dict]:
    """Tracks with sprint/story data overlapping the report period (same rule as generation)."""
    if start_date > end_date:
        raise ValueError(
            f"start_date ({start_date}) must be on or before end_date ({end_date})."
        )
    _ensure_monthly_report_imports()
    from monthly_report.config import project_order_keys
    from monthly_report.data import (
        list_projects_with_sprints_in_period,
        order_projects,
        resolve_report_period,
    )
    from monthly_report.db import get_engine

    period_start, period_end, _ = resolve_report_period(
        start_raw=start_date.isoformat(),
        end_raw=end_date.isoformat(),
        meeting_raw=end_date.isoformat(),
    )
    with get_engine().connect() as conn:
        projects = order_projects(
            list_projects_with_sprints_in_period(conn, period_start, period_end),
            project_order_keys(),
        )
    if not team_name or not team_name.strip():
        return [
            {
                "project_id": int(project.project_id),
                "project_key": project.project_key,
                "project_name": project.project_name,
            }
            for project in projects
        ]
    scoped = TeamScopeService(db).project_ids_for_team_name(team_name.strip())
    return [
        {
            "project_id": int(project.project_id),
            "project_key": project.project_key,
            "project_name": project.project_name,
        }
        for project in projects
        if int(project.project_id) in scoped
    ]


def generate_cadence_deck(
    db: Session,
    *,
    start_date: date,
    end_date: date,
    project_ids: list[int],
    template_filename: str | None = None,
    variant: int | None = None,
    force: bool = False,
    team_name: str | None = None,
) -> dict:
    if start_date > end_date:
        raise ValueError(
            f"start_date ({start_date}) must be on or before end_date ({end_date})."
        )
    if not project_ids:
        raise ValueError("At least one track (project_id) is required.")

    if team_name and team_name.strip():
        TeamScopeService(db).assert_projects_in_scope(team_name.strip(), project_ids)

    allowed_ids = {int(p) for p in project_ids}
    storage.require_storage()
    _ensure_monthly_report_imports()

    from app.services.cadence_template_upload_service import resolve_template_path
    from monthly_report.config import project_display_name, project_order_keys
    from monthly_report.data import (
        list_projects_with_sprints_in_period,
        order_projects,
        resolve_report_period,
        sprints_in_period,
    )
    from monthly_report.deck import ProjectSection, build_monthly_cadence_deck
    from monthly_report.metrics import compute_sprint_metrics
    from monthly_report.stories import stories_in_period
    from monthly_report.track_filter import filter_sections_by_track_names

    tracks = _resolve_tracks(db, project_ids)
    track_names = [t["project_key"] for t in tracks]
    period_start, period_end, meeting_date = resolve_report_period(
        start_raw=start_date.isoformat(),
        end_raw=end_date.isoformat(),
        meeting_raw=end_date.isoformat(),
    )

    from monthly_report.db import get_engine

    with get_engine().connect() as conn:
        projects = order_projects(
            list_projects_with_sprints_in_period(conn, period_start, period_end),
            project_order_keys(),
        )
        sections: list[ProjectSection] = []
        for project in projects:
            if int(project.project_id) not in allowed_ids:
                continue
            sprint_rows = sprints_in_period(conn, project.project_id, period_start, period_end)
            metrics = [
                compute_sprint_metrics(row, period_start, period_end) for row in sprint_rows
            ]
            title = project_display_name(project.project_key, project.project_name)
            story_rows = stories_in_period(conn, project.project_id, period_start, period_end)
            sections.append(
                ProjectSection(
                    project_key=project.project_key,
                    title=title,
                    sprints=metrics,
                    stories=tuple(story_rows),
                )
            )

    filtered, track_warnings = filter_sections_by_track_names(sections, track_names)
    if not filtered:
        raise ValueError(
            "No matching projects with sprint data in the selected period for the chosen tracks."
        )

    if not template_filename:
        raise ValueError("A saved cadence template must be selected.")

    generation_check = check_cadence_generation(
        start_date, end_date, project_ids, template_filename
    )
    if not generation_check["can_generate"]:
        if not force:
            raise CadenceAlreadyGeneratedError(
                str(generation_check["message"]),
                check=generation_check,
            )
        resolved_variant = int(generation_check["variant"])
    else:
        resolved_variant = variant or int(generation_check["variant"])

    paths = resolve_variant_paths(
        start_date, end_date, project_ids, resolved_variant
    )
    ensure_output_dir()
    template = resolve_template_path(template_filename)
    period_label = f"{period_start.isoformat()} to {period_end.isoformat()}"

    try:
        deck_result = build_monthly_cadence_deck(
            template,
            paths.ppt_path,
            filtered,
            period_label=period_label,
            meeting_date=meeting_date,
            period_start=period_start,
            period_end=period_end,
            track_names=track_names,
            use_accomplishments=None,
        )
    except ValueError as exc:
        if "No Delivery Updates slide" in str(exc):
            raise ValueError(
                f"{exc}\n\n"
                f"Generation used the same template file as the UI preview: "
                f"{template.name} ({template.stat().st_size:,} bytes, id={template_filename!r}). "
                f"That file must be a blank cadence template with sprint placeholders "
                f"(e.g. {{{{SC}}}}, {{{{RC}}}}) in table cells—not a deck already filled with data."
            ) from exc
        raise

    warnings = list(track_warnings) + list(deck_result.warnings)
    meta = {
        "story_count": _story_count(filtered),
        "slide_count": _deck_slide_count(paths.ppt_path),
        "projects_included": list(deck_result.projects_included),
        "warnings": warnings,
    }
    variant_record = register_generated_variant(
        start_date,
        end_date,
        project_ids,
        variant=resolved_variant,
        template_id=template_filename,
        ppt_path=paths.ppt_path,
        slide_count=int(meta.get("slide_count") or 0),
    )

    sidecar = {
        "report_start_date": start_date.isoformat(),
        "report_end_date": end_date.isoformat(),
        "project_ids": sorted(project_ids),
        "tracks": tracks,
        "meta": meta,
        "filename": paths.ppt_path.name,
        "variant": resolved_variant,
        "variant_label": variant_label(resolved_variant),
        "template_id": template_filename,
        "template_name": variant_record.get("template_name"),
    }
    paths.meta_path.write_text(json.dumps(sidecar, indent=2), encoding="utf-8")

    deck_item = deck_store.publish_deck(
        start_date, end_date, project_ids, resolved_variant
    )
    sp_meta_path = cadence_sharepoint_meta_path(
        start_date, end_date, project_ids, variant=resolved_variant
    )
    sp_meta_path.write_text(json.dumps(deck_item, indent=2), encoding="utf-8")

    preview_dir = cadence_preview_dir(
        start_date, end_date, project_ids, variant=resolved_variant
    )
    try:
        from app.services.cadence_preview_service import export_cadence_slide_previews

        export_cadence_slide_previews(
            start_date=start_date,
            end_date=end_date,
            project_ids=project_ids,
            variant=resolved_variant,
            use_cache=False,
        )
    except Exception as exc:
        print(f"Warning: Cadence slide preview export failed: {exc}")

    download_url = (
        f"/api/cadence/download?start_date={start_date.isoformat()}"
        f"&end_date={end_date.isoformat()}"
        f"&project_ids={','.join(str(i) for i in sorted(project_ids))}"
        f"&variant={resolved_variant}{team_name_query_suffix()}"
    )
    return {
        "report_start_date": start_date.isoformat(),
        "report_end_date": end_date.isoformat(),
        "project_ids": sorted(project_ids),
        "tracks": tracks,
        "meta": meta,
        "filename": paths.ppt_path.name,
        "variant": resolved_variant,
        "variant_label": variant_label(resolved_variant),
        "template_id": template_filename,
        "template_name": variant_record.get("template_name"),
        "download_url": download_url,
        **cloud_fields(deck_item),
    }


def load_cadence_deck(
    *,
    start_date: date,
    end_date: date,
    project_ids: list[int],
    variant: int = 1,
) -> dict | None:
    paths = resolve_variant_paths(start_date, end_date, project_ids, variant)
    meta_path = paths.meta_path
    if not meta_path.is_file():
        try:
            storage.require_storage()
            storage.download_file(
                storage.cadence_data_folder(), meta_path.name, meta_path
            )
        except Exception:
            return None
    if not meta_path.is_file():
        return None

    if not paths.ppt_path.is_file():
        try:
            storage.download_file(
                storage.cadence_decks_folder(), paths.ppt_path.name, paths.ppt_path
            )
        except Exception:
            return None

    try:
        sidecar = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    sp_meta_path = cadence_sharepoint_meta_path(
        start_date, end_date, project_ids, variant=variant
    )
    cloud: dict = {}
    if sp_meta_path.is_file():
        try:
            cloud = cloud_fields(json.loads(sp_meta_path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            cloud = {}
    if not cloud.get("cloud_web_url"):
        try:
            item = deck_store.remote_deck_items().get(paths.ppt_path.name)
            if item:
                cloud = cloud_fields(item)
        except Exception:
            pass

    download_url = (
        f"/api/cadence/download?start_date={start_date.isoformat()}"
        f"&end_date={end_date.isoformat()}"
        f"&project_ids={','.join(str(i) for i in sorted(project_ids))}"
        f"&variant={variant}{team_name_query_suffix()}"
    )
    return {
        "report_start_date": sidecar.get("report_start_date", start_date.isoformat()),
        "report_end_date": sidecar.get("report_end_date", end_date.isoformat()),
        "project_ids": sidecar.get("project_ids", sorted(project_ids)),
        "tracks": sidecar.get("tracks", []),
        "meta": sidecar.get("meta", {}),
        "filename": sidecar.get("filename", paths.ppt_path.name),
        "variant": int(sidecar.get("variant") or variant),
        "variant_label": sidecar.get("variant_label") or variant_label(variant),
        "template_id": sidecar.get("template_id"),
        "template_name": sidecar.get("template_name"),
        "download_url": download_url,
        **cloud,
    }


def _track_label_from_sidecar(sidecar: dict, project_ids: list[int]) -> tuple[list[str], str]:
    tracks = sidecar.get("tracks") or []
    track_keys = [
        str(t.get("project_key") or t.get("project_name") or "")
        for t in tracks
        if isinstance(t, dict)
    ]
    track_label = (
        ", ".join(k for k in track_keys if k)
        or f"{len(project_ids)} track{'s' if len(project_ids) != 1 else ''}"
    )
    return track_keys, track_label


def list_generated_cadence_decks() -> list[dict]:
    """List Cadence decks in SharePoint (cadence folder), newest periods first."""
    try:
        remote_decks = deck_store.remote_deck_items()
    except Exception:
        return []

    seen_keys: set[tuple[str, str, tuple[int, ...]]] = set()
    for name in remote_decks:
        match = CADENCE_PPTX_RE.match(name)
        if not match:
            continue
        start_s, end_s, pid_part = match.group(1), match.group(2), match.group(3)
        try:
            project_ids = tuple(int(p) for p in pid_part.split("_") if p)
        except ValueError:
            continue
        if not project_ids:
            continue
        seen_keys.add((start_s, end_s, project_ids))

    decks: list[dict] = []
    for start_s, end_s, project_ids_tuple in seen_keys:
        start_date = date.fromisoformat(start_s)
        end_date = date.fromisoformat(end_s)
        project_ids = list(project_ids_tuple)

        for variant_info in list_cadence_variants(start_date, end_date, project_ids):
            variant = int(variant_info.get("variant") or 1)
            paths = resolve_variant_paths(
                start_date, end_date, project_ids, variant
            )
            remote_item = remote_decks.get(paths.ppt_path.name)
            if remote_item is None:
                continue

            preview_dir = cadence_preview_dir(
                start_date, end_date, project_ids, variant=variant
            )
            try:
                if not paths.ppt_path.is_file():
                    deck_store.ensure_local_deck(
                        start_date, end_date, project_ids, variant
                    )
                ensure_first_slide_thumbnail(paths.ppt_path, preview_dir)
            except Exception:
                pass

            thumbnail_url: str | None = None
            if (preview_dir / "slide_01.png").is_file():
                thumbnail_url = build_cadence_preview_image_url(
                    start_date=start_date,
                    end_date=end_date,
                    project_ids=project_ids,
                    slide_index=1,
                    variant=variant,
                )

            loaded = load_cadence_deck(
                start_date=start_date,
                end_date=end_date,
                project_ids=project_ids,
                variant=variant,
            )
            meta = (loaded or {}).get("meta") or {}
            track_keys, track_label = (
                _track_label_from_sidecar(loaded or {}, project_ids)
                if loaded
                else ([], f"{len(project_ids)} tracks")
            )
            generated_at = variant_info.get("generated_at") or remote_item.get(
                "lastModifiedDateTime"
            )
            cloud = cloud_fields(remote_item)
            decks.append(
                {
                    "report_start_date": start_s,
                    "report_end_date": end_s,
                    "project_ids": project_ids,
                    "track_keys": track_keys,
                    "track_label": track_label,
                    "variant": variant,
                    "variant_label": variant_label(variant),
                    "template_id": variant_info.get("template_id"),
                    "template_name": variant_info.get("template_name"),
                    "filename": paths.ppt_path.name,
                    "generated_at": generated_at,
                    "story_count": int(meta.get("story_count") or 0),
                    "slide_count": int(
                        variant_info.get("slide_count")
                        or meta.get("slide_count")
                        or 0
                    ),
                    "download_url": (
                        f"/api/cadence/download?start_date={start_s}"
                        f"&end_date={end_s}"
                        f"&project_ids={','.join(str(i) for i in sorted(project_ids))}"
                        f"&variant={variant}{team_name_query_suffix()}"
                    ),
                    "thumbnail_url": thumbnail_url,
                    "cloud_web_url": cloud["cloud_web_url"],
                    "cloud_provider": cloud["cloud_provider"],
                }
            )

    decks.sort(
        key=lambda row: (row["report_start_date"], row["report_end_date"], -row["variant"]),
        reverse=True,
    )
    return decks