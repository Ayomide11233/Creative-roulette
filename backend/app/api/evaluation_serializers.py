"""Evaluation -> API shape. Never exposes raw model output."""

from __future__ import annotations

from typing import Any

from app.services.llm.errors import SETTINGS_KINDS
from app.services.review.rubric import BAND_LABELS, CRITERIA_BY_SLUG, band_for, rating_for


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def evaluation_out(
    ev: Any, *, detail: bool = True, progress: str | None = None, queue_position: int | None = None
) -> dict[str, Any]:
    raw = ev.raw_output or {}
    # Band is derived from the score so older reviews show under the current 20-point bands.
    band = band_for(ev.overall_score) if ev.overall_score is not None else ev.band
    out: dict[str, Any] = {
        "id": str(ev.id),
        "project_id": str(ev.project_id),
        "status": ev.status,
        "attempt": ev.attempt,
        "is_current": ev.is_current,
        "model": ev.model,
        "rubric_version": ev.rubric_version,
        "overall_score": ev.overall_score,
        "rating": rating_for(ev.overall_score) if ev.overall_score is not None else None,
        "band": band,
        "band_label": BAND_LABELS.get(band) if band else None,
        "confidence": ev.confidence,
        "error": ev.error,
        # Lets the UI offer "Open Settings" when the user can fix a failure themselves.
        "fix_in_settings": raw.get("error_kind") in SETTINGS_KINDS,
        "progress": progress,
        "queue_position": queue_position,
        "created_at": _iso(ev.created_at),
        "completed_at": _iso(ev.completed_at),
        "seconds": raw.get("seconds"),
    }
    if not detail:
        return out

    out.update(
        {
            "verdict": ev.verdict,
            "strengths": ev.strengths or [],
            "improvements": ev.improvements or [],
            "suggestions": ev.suggestions or [],
            "criteria": [
                {
                    "criterion": s.criterion,
                    "label": CRITERIA_BY_SLUG[s.criterion].label if s.criterion in CRITERIA_BY_SLUG else s.criterion,
                    "applicable": s.applicable,
                    "score": s.score,
                    "rating": rating_for(s.score) if s.score is not None else None,
                    "weight": s.weight,
                    "confidence": s.confidence,
                    "evidence": s.evidence,
                    "comment": s.comment,
                }
                for s in ev.scores
            ],
            # "What the reviewer saw": lets the user spot a misread.
            "observations": [
                {k: o.get(k) for k in ("label", "kind", "summary", "visible_text", "typefaces", "colours")}
                for o in (ev.observations or [])
            ],
            "constraint_checks": ev.constraint_checks or [],
            "deliverable_checks": ev.deliverable_checks or [],
            "notes": ev.media_notes or [],
            "adjustments": raw.get("adjustments", []),
        }
    )
    return out
