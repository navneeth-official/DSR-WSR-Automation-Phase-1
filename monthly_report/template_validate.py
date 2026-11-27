"""Validate that a .pptx is a monthly cadence (MSR) master template."""

from __future__ import annotations

from pathlib import Path


def validate_monthly_cadence_template(ppt_path: Path) -> None:
    """Raise ValueError when required Accomplishments / Delivery slides are missing."""
    from pptx import Presentation

    from monthly_report.accomplishments_slide import find_accomplishments_slide
    from monthly_report.delivery_slide import find_delivery_slide

    if not ppt_path.is_file():
        raise FileNotFoundError(f"Template not found: {ppt_path}")

    prs = Presentation(str(ppt_path))
    errors: list[str] = []
    try:
        find_accomplishments_slide(prs)
    except ValueError as exc:
        errors.append(str(exc))
    try:
        find_delivery_slide(prs)
    except ValueError as exc:
        errors.append(str(exc))

    if errors:
        hint = (
            "Use a monthly cadence master from templates/monthly/ "
            "(e.g. G10X_H-E-B_MSR_Template_two.pptx), not a WSR weekly template."
        )
        body = "\n".join(f"• {line}" for line in errors)
        raise ValueError(f"Invalid cadence template:\n{body}\n\n{hint}")