import uuid

from sqlalchemy import Boolean, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, uuid_pk


class TaxonomyTerm(Base, TimestampMixin):
    """Every generator ingredient lives here.

    New client types, locations, moods, constraints, eras and project types can be
    inserted at runtime without touching application code: the engine reads this
    table, and `payload` carries the compatibility tags for each kind.
    """

    __tablename__ = "taxonomy_terms"
    __table_args__ = (UniqueConstraint("kind", "slug", name="uq_taxonomy_kind_slug"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(96), nullable=False)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    weight: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
