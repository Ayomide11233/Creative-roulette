"""Database reads for review trends."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Evaluation, Project


def load_review_rows(db: Session, user_id) -> list[dict[str, Any]]:
    """The current complete review of each of the user's projects, as plain rows."""
    stmt = (
        select(Evaluation, Project.title)
        .join(Project, Project.id == Evaluation.project_id)
        .where(
            Evaluation.user_id == user_id,
            Evaluation.is_current.is_(True),
            Evaluation.status == "complete",
            Evaluation.overall_score.is_not(None),
        )
        .options(selectinload(Evaluation.scores))
    )
    rows: list[dict[str, Any]] = []
    for ev, title in db.execute(stmt).all():
        rows.append(
            {
                "project_id": str(ev.project_id),
                "title": title,
                "completed_at": ev.completed_at or ev.created_at,
                "overall": ev.overall_score,
                "criteria": {
                    s.criterion: {"score": s.score, "confidence": s.confidence}
                    for s in ev.scores
                    if s.applicable and s.score is not None
                },
            }
        )
    return rows
