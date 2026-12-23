"""Pure mapping from a pipeline result to database fields (no DB imports, easy to test)."""

from __future__ import annotations

from typing import Any

from app.services.review.pipeline import PipelineResult
from app.services.review.rubric import CRITERIA


def result_to_fields(result: PipelineResult, applicable: list[str]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Pure mapping from a pipeline result to Evaluation columns and score rows."""
    fields: dict[str, Any] = {
        "status": result.status,
        "error": result.error,
        "observations": result.observations,
        "constraint_checks": result.constraint_checks,
        "deliverable_checks": result.deliverable_checks,
        "media_notes": result.media_notes,
        "raw_output": {
            "model_output": result.raw,
            "adjustments": result.score.adjustments if result.score else [],
            "repairs": [
                {"criterion": j.criterion, "note": j.repaired}
                for j in (result.judgement.criteria.values() if result.judgement else []) if j.repaired
            ],
            "seconds": result.seconds,
            "error_kind": result.error_kind,
        },
    }
    rows: list[dict[str, Any]] = []
    if result.status == "complete" and result.score and result.judgement:
        fields.update(
            overall_score=result.score.overall, band=result.score.band, confidence=result.score.confidence,
            verdict=result.judgement.verdict, strengths=result.judgement.strengths,
            improvements=result.judgement.improvements, suggestions=result.judgement.suggestions,
        )
        scored = {c.criterion: c for c in result.score.criteria}
        for position, crit in enumerate(CRITERIA):
            c = scored.get(crit.slug)
            rows.append(
                {
                    "criterion": crit.slug, "position": position, "applicable": c is not None,
                    "score": c.score if c else None, "weight": c.weight if c else 0.0,
                    "confidence": c.confidence if c else None,
                    "evidence": c.evidence if c else None, "comment": c.comment if c else None,
                }
            )
    return fields, rows
