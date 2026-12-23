"""Database side of a review: create the row, run the pipeline, persist the outcome.

`run_evaluation` commits as it goes (queued -> running -> done) because a review
takes minutes and other requests need to see its status. Phase 3 will call these
from a background worker; today the CLI script does.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import Evaluation, EvaluationScore, Project
from app.services.review.context import context_from_project
from app.services.review.media import prepare_project_media
from app.services.llm.errors import AIError
from app.services.llm.resolve import AIConfig, from_snapshot, server_config
from app.services.review.models import review_model_for
from app.services.review.pipeline import PipelineResult, Progress, run_pipeline
from app.services.review.quota import COUNTED_STATUSES, evaluate_quota
from app.services.review.mapping import result_to_fields
from app.services.review.rubric import PROMPT_VERSION, RUBRIC_VERSION

log = logging.getLogger("cbr.review.runner")

REVIEWABLE_STATUSES = {"completed", "expired"}


def create_evaluation(db: Session, project: Project, user_id, cfg: AIConfig | None = None) -> Evaluation:
    """Queue a review. `cfg` is the requesting user's resolved AI; it is snapshotted (without any
    key) onto the row so the background worker uses this user's choice, not whatever is global."""
    cfg = cfg or server_config()
    if project.status not in REVIEWABLE_STATUSES:
        raise ValueError("Only completed or timed-out projects can be reviewed.")
    if not project.submissions:
        raise ValueError("This project has no submitted work to review.")

    attempt = (db.scalar(select(func.count()).select_from(Evaluation).where(Evaluation.project_id == project.id)) or 0) + 1
    db.execute(update(Evaluation).where(Evaluation.project_id == project.id).values(is_current=False))
    evaluation = Evaluation(
        project_id=project.id, user_id=user_id, status="queued", attempt=attempt, is_current=True,
        rubric_version=RUBRIC_VERSION, prompt_version=PROMPT_VERSION, model=cfg.model_label(cfg.vision_model),
        raw_output={"ai": cfg.snapshot()},
    )
    db.add(evaluation)
    db.flush()
    return evaluation


def run_evaluation(db: Session, evaluation_id, progress: Progress | None = None) -> Evaluation:
    evaluation = db.get(Evaluation, evaluation_id)
    if evaluation is None:
        raise LookupError("Evaluation not found.")

    evaluation.status = "running"
    evaluation.started_at = datetime.now(timezone.utc)
    db.commit()

    # The AI this review was requested with, rebuilt for *its* user (keys come from that user's session).
    snapshot = (evaluation.raw_output or {}).get("ai")
    cfg = from_snapshot(evaluation.user_id, snapshot)

    project = db.get(Project, evaluation.project_id)
    ctx = context_from_project(project)
    try:
        model = review_model_for(cfg)
    except AIError as exc:
        result = PipelineResult(status="failed", error=str(exc), error_kind=exc.kind)
    else:
        media = prepare_project_media(project.submissions)
        result = run_pipeline(ctx, media, progress, model=model)

    fields, rows = result_to_fields(result, ctx.applicable)
    fields["raw_output"]["ai"] = snapshot or cfg.snapshot()
    for key, value in fields.items():
        setattr(evaluation, key, value)
    evaluation.completed_at = datetime.now(timezone.utc)
    for row in rows:
        db.add(EvaluationScore(evaluation_id=evaluation.id, **row))
    db.commit()
    log.info("Evaluation %s finished: %s in %.1fs", evaluation.id, result.status, result.seconds)
    return evaluation


def fail_stuck_evaluations(db: Session, older_than_minutes: int = 30) -> int:
    """Recovery for jobs left 'running' by a crash or restart. Phase 3 calls this at startup."""
    cutoff = datetime.now(timezone.utc).timestamp() - older_than_minutes * 60
    stuck = db.scalars(select(Evaluation).where(Evaluation.status.in_(["running", "queued"]))).all()
    count = 0
    for ev in stuck:
        reference = ev.started_at or ev.created_at
        if reference.timestamp() < cutoff:
            ev.status = "failed"
            ev.error = "The review was interrupted. Please run it again."
            ev.completed_at = datetime.now(timezone.utc)
            count += 1
    db.commit()
    return count


def recover_on_startup(db: Session) -> list[str]:
    """Call once when the API process starts, before the worker does.

    Anything still 'running' was killed with the previous process, so it is failed
    with a clear message. Anything 'queued' never started, so its id is returned to
    be re-queued in order.
    """
    now = datetime.now(timezone.utc)
    for ev in db.scalars(select(Evaluation).where(Evaluation.status == "running")).all():
        ev.status = "failed"
        ev.error = "The server restarted during this review. Please run it again."
        ev.completed_at = now
    queued = db.scalars(
        select(Evaluation).where(Evaluation.status == "queued").order_by(Evaluation.created_at)
    ).all()
    db.commit()
    return [str(ev.id) for ev in queued]


def check_review_quota(db: Session, project_id, user_id) -> None:
    """Raises ReviewLimitError if this project or user has used up its reviews."""
    start_of_day = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    per_project = db.scalar(
        select(func.count()).select_from(Evaluation).where(
            Evaluation.project_id == project_id, Evaluation.status.in_(COUNTED_STATUSES)
        )
    ) or 0
    today = db.scalar(
        select(func.count()).select_from(Evaluation).where(
            Evaluation.user_id == user_id,
            Evaluation.status.in_(COUNTED_STATUSES),
            Evaluation.created_at >= start_of_day,
        )
    ) or 0
    evaluate_quota(runs_for_project=per_project, runs_today=today)
