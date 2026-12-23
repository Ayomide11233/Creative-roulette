"""Turn a user's saved reviews into habits: averages, direction of travel, weakest area.

Pure functions over plain rows, so the logic is testable without a database.

One rule matters most: a criterion the reviewer was unsure about (low confidence)
must never be crowned your "weakest area". Typography is often low confidence
because small models struggle to read text, and sending someone to drill a skill
they may not actually lack would be worse than saying nothing.
"""

from __future__ import annotations

from datetime import datetime, timezone
from statistics import mean
from typing import Any

from app.services.review.rubric import CRITERIA, CRITERIA_BY_SLUG

MIN_REVIEWS_FOR_INSIGHTS = 2
MIN_RELIABLE_SCORES = 2
MIN_GAP_FOR_WEAKEST = 3.0
TREND_LIMIT = 20
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _r(x: float) -> float:
    return round(x, 1)


def compute_review_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """rows: one per project (its current complete review):
    {"project_id", "title", "completed_at", "overall", "criteria": {slug: {"score", "confidence"}}}"""
    ordered = sorted(rows, key=lambda r: r.get("completed_at") or _EPOCH)
    n = len(ordered)
    result: dict[str, Any] = {
        "reviewed": n,
        "average_overall": None,
        "best": None,
        "trend": [],
        "criteria": [],
        "weakest": None,
        "strongest": None,
        "notes": [],
    }
    if n == 0:
        return result

    overall = [r["overall"] for r in ordered]
    result["average_overall"] = _r(mean(overall))
    top = max(ordered, key=lambda r: r["overall"])
    result["best"] = {"overall": top["overall"], "title": top.get("title")}
    result["trend"] = [
        {
            "date": r["completed_at"].isoformat() if r.get("completed_at") else None,
            "overall": r["overall"],
            "title": r.get("title"),
        }
        for r in ordered[-TREND_LIMIT:]
    ]

    for crit in CRITERIA:
        series = [r["criteria"][crit.slug] for r in ordered if crit.slug in r["criteria"]]
        if not series:
            continue
        scores = [s["score"] for s in series]
        reliable = [s["score"] for s in series if s.get("confidence") != "low"]
        change = None
        if len(scores) >= 4:
            change = _r(mean(scores[-2:]) - mean(scores[:-2][-3:]))
        result["criteria"].append(
            {
                "criterion": crit.slug,
                "label": crit.label,
                "average": _r(mean(scores)),
                "count": len(scores),
                "latest": scores[-1],
                "change": change,
                "reliable_average": _r(mean(reliable)) if len(reliable) >= MIN_RELIABLE_SCORES else None,
                "low_confidence": len(reliable) * 2 < len(scores),
            }
        )

    notes: list[str] = result["notes"]
    if n >= MIN_REVIEWS_FOR_INSIGHTS:
        eligible = [c for c in result["criteria"] if c["reliable_average"] is not None]
        if len(eligible) >= 2:
            weakest = min(eligible, key=lambda c: c["reliable_average"])
            strongest = max(eligible, key=lambda c: c["reliable_average"])
            if strongest["reliable_average"] - weakest["reliable_average"] >= MIN_GAP_FOR_WEAKEST:
                result["weakest"] = weakest
                result["strongest"] = strongest
                notes.append(
                    f"Your lowest reliable score is {weakest['label']} (average {weakest['reliable_average']:.0f}). "
                    f"Your strongest is {strongest['label']} ({strongest['reliable_average']:.0f})."
                )
            else:
                notes.append("Your scores are even across the criteria. No single area stands out as weaker yet.")
        unsure = [c["label"] for c in result["criteria"] if c["low_confidence"]]
        if unsure:
            notes.append(
                f"The reviewer was often unsure about {', '.join(unsure)}, so those scores are left out of "
                "the weakest-area call."
            )

    if n >= 4:
        half = n // 2
        diff = mean(overall[half:]) - mean(overall[:half])
        if diff >= 5:
            notes.append(f"Your overall scores are up about {diff:.0f} points since your first reviews.")
        elif diff <= -5:
            notes.append(f"Your overall scores are down about {abs(diff):.0f} points since your first reviews.")
    return result
