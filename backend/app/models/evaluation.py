import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, uuid_pk


class Evaluation(Base, TimestampMixin):
    """One AI review of one project. Re-runs add rows; `is_current` marks the one shown.

    Deliberately has no relationship on Project yet: the FKs cascade in the
    database, so deleting a project removes its reviews without touching the
    Project model. Phase 3 adds the relationship when the API needs it.
    """

    __tablename__ = "evaluations"

    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)

    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False, index=True)
    # queued | running | complete | failed | not_assessable
    attempt: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Versions travel with every result so scores are only compared like for like.
    rubric_version: Mapped[str] = mapped_column(String(32), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(96), nullable=False)

    # Result. The overall score is computed in code from the criterion scores.
    overall_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    band: Mapped[str | None] = mapped_column(String(32), nullable=True)
    confidence: Mapped[str | None] = mapped_column(String(16), nullable=True)
    verdict: Mapped[str | None] = mapped_column(Text, nullable=True)
    strengths: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    improvements: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    suggestions: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)

    # Evidence: what the reviewer saw, and how the brief's checklists came out.
    observations: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    constraint_checks: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    deliverable_checks: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    media_notes: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)

    raw_output: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    scores = relationship(
        "EvaluationScore", back_populates="evaluation", cascade="all, delete-orphan",
        order_by="EvaluationScore.position",
    )


class EvaluationScore(Base, TimestampMixin):
    """One row per criterion, so per-criterion trends are a plain query."""

    __tablename__ = "evaluation_scores"
    __table_args__ = (UniqueConstraint("evaluation_id", "criterion", name="uq_eval_criterion"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    evaluation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evaluations.id", ondelete="CASCADE"), index=True
    )
    criterion: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    applicable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 0-100, null if not applicable
    weight: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)  # after renormalising
    confidence: Mapped[str | None] = mapped_column(String(16), nullable=True)  # low | medium | high
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    evaluation = relationship("Evaluation", back_populates="scores")
