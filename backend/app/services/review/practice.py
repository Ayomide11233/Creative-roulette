"""From a weak criterion to a practice round the Custom spin can run.

A suggestion is just a mode, a size and a set of pinned catalog slugs. The
mapping is a judgement call, kept as plain data so it is easy to change. The
test suite checks every slug here exists in the seed catalog.
"""

from __future__ import annotations

from typing import Any

from app.services.review.rubric import CRITERIA_BY_SLUG

PRACTICE: dict[str, dict[str, Any]] = {
    "brief_interpretation": {
        "mode": "no_mercy", "size": "standard", "locked": {},
        "why": "More constraints means more ways to misread the brief. Read every line twice before you open a tool, "
               "then check each one off at the end.",
    },
    "creativity": {
        "mode": "custom", "size": "standard", "locked": {"mood": "experimental"},
        "why": "An experimental mood pushes you past the first obvious idea. Spend the first ten minutes on bad "
               "ideas on purpose.",
    },
    "visual_execution": {
        "mode": "custom", "size": "standard", "locked": {"project": "packaging"},
        "why": "Packaging punishes sloppy finish. Colour, consistency and craft have to hold across a whole range.",
    },
    "typography": {
        "mode": "custom", "size": "standard",
        "locked": {"project": "editorial", "visual_language": "oversized-typography"},
        "why": "An editorial brief built on oversized type. Hierarchy, spacing and legibility carry the whole piece.",
    },
    "composition": {
        "mode": "custom", "size": "standard",
        "locked": {"project": "poster-campaign", "visual_language": "geometric-forms"},
        "why": "Posters built from geometric forms leave nowhere to hide: balance, focal point and use of space are the work.",
    },
    "attention_to_detail": {
        "mode": "custom", "size": "standard", "locked": {"project": "menu-system"},
        "why": "A small, repeated system where every misalignment and inconsistency is visible. Zoom in before you submit.",
    },
}


def suggestion_for(criterion: str, average: float | None = None) -> dict[str, Any] | None:
    plan = PRACTICE.get(criterion)
    crit = CRITERIA_BY_SLUG.get(criterion)
    if plan is None or crit is None:
        return None
    return {
        "criterion": criterion,
        "label": crit.label,
        "mode": plan["mode"],
        "size": plan["size"],
        "locked": dict(plan["locked"]),
        "why": plan["why"],
        "average": average,
    }
