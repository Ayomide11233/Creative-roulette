"""AI creative review: request one, watch it run, read it later.

Reviews run in a background worker (services/review/worker.py). The POST returns
202 immediately; the client polls GET /evaluations/{id} until it is no longer
queued or running.
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, OptionalUser
from app.api.evaluation_serializers import evaluation_out
from app.core.config import settings
from app.models import Evaluation, Project
from app.services.llm.resolve import resolve_for_user
from app.services.review.quota import ReviewLimitError
from app.services.review.rubric import BAND_LABELS
from app.services.review.runner import check_review_quota, create_evaluation
from app.services.review.status import review_status
from app.services.review.worker import is_orphaned, worker

router = APIRouter(tags=["review"])


def _uuid_or_404(value: str, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"{what} not found.")


def _owned_project(db, user, project_id: str) -> Project:
    project = db.get(Project, _uuid_or_404(project_id, "Project"))
    if not project or str(project.user_id) != str(user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return project


def _reap_if_orphaned(db, ev: Evaluation) -> None:
    """A row marked queued/running that this process isn't working on is a leftover from a crash."""
    if not worker.running():
        return
    reference = ev.started_at or ev.created_at
    if reference and is_orphaned(ev.status, reference, worker.tracked(ev.id)):
        ev.status = "failed"
        ev.error = "This review was interrupted. Please run it again."
        ev.completed_at = datetime.now(timezone.utc)
        db.commit()


def _out(ev: Evaluation, *, detail: bool = True) -> dict:
    return evaluation_out(
        ev, detail=detail,
        progress=worker.progress(ev.id) if ev.status in ("queued", "running") else None,
        queue_position=worker.position(ev.id) if ev.status in ("queued", "running") else None,
    )


@router.get("/review/status")
def review_availability(db: DbSession, user: OptionalUser):
    """Can reviews run right now (for this user's AI)? The UI uses this to enable or explain the button."""
    return review_status(resolve_for_user(db, user.id) if user else None)


@router.post("/projects/{project_id}/evaluations", status_code=status.HTTP_202_ACCEPTED)
def request_review(project_id: str, db: DbSession, user: CurrentUser):
    project = _owned_project(db, user, project_id)

    if not settings.ai_enabled:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="AI reviews are turned off on this server.")
    if not (settings.review_worker_enabled and worker.running()):
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Reviews need the long-running API server, and the review worker isn't running here.",
        )

    # A double-click, or a second tab, returns the review already in flight.
    active = db.scalar(
        select(Evaluation).where(
            Evaluation.project_id == project.id, Evaluation.status.in_(["queued", "running"])
        ).order_by(Evaluation.created_at.desc())
    )
    if active is not None:
        _reap_if_orphaned(db, active)
        if active.status in ("queued", "running"):
            return _out(active, detail=False)

    cfg = resolve_for_user(db, user.id)
    if cfg.problem is not None:
        # e.g. a cloud provider is chosen but its session connection has ended: say so now, don't queue.
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(cfg.problem))

    try:
        check_review_quota(db, project.id, user.id)
    except ReviewLimitError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc

    try:
        evaluation = create_evaluation(db, project, user.id, cfg)
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    # The worker uses its own session, so the row must be committed before it can see it.
    db.commit()
    worker.enqueue(evaluation.id)
    return _out(evaluation, detail=False)


@router.get("/projects/{project_id}/evaluations")
def list_reviews(project_id: str, db: DbSession, user: CurrentUser):
    project = _owned_project(db, user, project_id)
    rows = db.scalars(
        select(Evaluation).where(Evaluation.project_id == project.id).order_by(Evaluation.created_at.desc())
    ).all()
    for ev in rows:
        _reap_if_orphaned(db, ev)
    return [_out(ev, detail=False) for ev in rows]


@router.get("/evaluations/summary")
def review_summaries(db: DbSession, user: CurrentUser):
    """The current review of each of the user's projects, in one call (for archive badges).

    Declared before /evaluations/{evaluation_id} so "summary" isn't read as an id.
    """
    rows = db.scalars(
        select(Evaluation).where(Evaluation.user_id == user.id, Evaluation.is_current.is_(True))
    ).all()
    return [
        {
            "project_id": str(ev.project_id),
            "status": ev.status,
            "overall_score": ev.overall_score,
            "band": ev.band,
            "band_label": BAND_LABELS.get(ev.band) if ev.band else None,
        }
        for ev in rows
    ]


@router.get("/evaluations/{evaluation_id}")
def read_review(evaluation_id: str, db: DbSession, user: CurrentUser):
    ev = db.get(Evaluation, _uuid_or_404(evaluation_id, "Review"))
    if not ev or str(ev.user_id) != str(user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Review not found.")
    _reap_if_orphaned(db, ev)
    return _out(ev)
