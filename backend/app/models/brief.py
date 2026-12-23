import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, uuid_pk


class Brief(Base, TimestampMixin):
    __tablename__ = "briefs"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)

    mode: Mapped[str] = mapped_column(String(32), default="roulette", nullable=False)
    size: Mapped[str] = mapped_column(String(32), default="standard", nullable=False)
    seed: Mapped[str] = mapped_column(String(64), nullable=False)

    client_name: Mapped[str] = mapped_column(String(160), nullable=False)
    client_personality: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    problem: Mapped[str] = mapped_column(Text, nullable=False)
    audience: Mapped[str] = mapped_column(Text, nullable=False)
    headline: Mapped[str] = mapped_column(String(200), nullable=False)

    time_limit_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    difficulty: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    harder_steps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rerolls_remaining: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    blind: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    accepted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source: Mapped[str] = mapped_column(String(24), default="engine", nullable=False)

    user = relationship("User", back_populates="briefs")
    components = relationship(
        "BriefComponent", back_populates="brief", cascade="all, delete-orphan",
        order_by="BriefComponent.position",
    )
    constraints = relationship(
        "BriefConstraint", back_populates="brief", cascade="all, delete-orphan",
        order_by="BriefConstraint.position",
    )
    deliverables = relationship(
        "Deliverable", back_populates="brief", cascade="all, delete-orphan",
        order_by="Deliverable.position",
    )
    sessions = relationship("ChallengeSession", back_populates="brief", cascade="all, delete-orphan")


class BriefComponent(Base, TimestampMixin):
    """One rerollable slot of a brief (client, location, project, mood, ...)."""

    __tablename__ = "brief_components"
    __table_args__ = (UniqueConstraint("brief_id", "slot", name="uq_component_slot"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    brief_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("briefs.id", ondelete="CASCADE"), index=True)
    slot: Mapped[str] = mapped_column(String(48), nullable=False)
    term_slug: Mapped[str] = mapped_column(String(96), nullable=False)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reroll_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    brief = relationship("Brief", back_populates="components")


class BriefConstraint(Base, TimestampMixin):
    __tablename__ = "brief_constraints"

    id: Mapped[uuid.UUID] = uuid_pk()
    brief_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("briefs.id", ondelete="CASCADE"), index=True)
    term_slug: Mapped[str] = mapped_column(String(96), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    tier: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    added_by_harder: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    brief = relationship("Brief", back_populates="constraints")


class Deliverable(Base, TimestampMixin):
    __tablename__ = "deliverables"

    id: Mapped[uuid.UUID] = uuid_pk()
    brief_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("briefs.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    brief = relationship("Brief", back_populates="deliverables")
