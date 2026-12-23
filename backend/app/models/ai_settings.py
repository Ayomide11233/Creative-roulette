import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, uuid_pk


class UserAISettings(Base, TimestampMixin):
    """One row per user who chose their own AI. No row = use the server's .env AI.

    Holds no secrets: cloud API keys live only in server memory (services/llm/keystore.py).
    """

    __tablename__ = "user_ai_settings"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)       # ollama | openai | anthropic | gemini | openai_compatible
    base_url: Mapped[str | None] = mapped_column(String(300), nullable=True)  # ollama / openai_compatible only
    text_model: Mapped[str] = mapped_column(String(128), nullable=False)
    vision_model: Mapped[str] = mapped_column(String(128), nullable=False)
