"""Brief material a user generated with their own AI, plus their generation preferences.

Kept apart from `taxonomy_terms` (the shared, seeded catalog) so each user's
material is private to them and a new table needs no migration of existing ones.
"""

import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, uuid_pk

JSONType = JSON().with_variant(JSONB(), "postgresql")


class UserCatalogTerm(Base, TimestampMixin):
    """One generated ingredient (a city, client type, name word, constraint...).

    Same shape as TaxonomyTerm so the engine treats it identically. `active=False`
    means the user removed it: it is never picked again, but stays readable so
    briefs that already use it can still be rerolled.
    """

    __tablename__ = "user_catalog_terms"
    __table_args__ = (UniqueConstraint("user_id", "kind", "slug", name="uq_user_catalog_kind_slug"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(48), nullable=False)
    slug: Mapped[str] = mapped_column(String(96), nullable=False)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    weight: Mapped[int] = mapped_column(Integer, default=12, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    source: Mapped[str] = mapped_column(String(64), default="ai", nullable=False)  # e.g. "ai:ollama/llama3.2"


class BriefMaterialSettings(Base, TimestampMixin):
    """Per-user switch for automatic top-ups, and the state of the latest generation run."""

    __tablename__ = "brief_material_settings"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    auto_generate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="idle", nullable=False)  # idle|running|done|failed
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    added: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)   # {"location": 3, ...}
    trigger: Mapped[str | None] = mapped_column(String(16), nullable=True)       # manual | auto
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
