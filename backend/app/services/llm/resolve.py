"""Which AI does this request use? Worked out per call, never stored globally.

Order:
  1. the user's own settings (user_ai_settings row), if they saved any;
  2. the server's .env configuration (OLLAMA_*), exactly as before this feature;
  3. the rule-based fallback, which callers use when 1/2 can't answer, and which
     they always label as such ("rules"), never as an AI result.

A user who picked a cloud provider but has no connected key in this session gets
an AIConfig with `problem` set; callers decide what that means (client Q&A falls
back to rules with an explanation; a review fails with a "reconnect" message).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.llm import catalog
from app.services.llm.errors import AIError
from app.services.llm.keystore import SessionKeyStore, keystore as default_keystore
from app.services.llm.providers import (
    AnthropicProvider,
    GeminiProvider,
    OllamaProvider,
    OpenAIProvider,
    Provider,
)


@dataclass(frozen=True)
class AIConfig:
    source: str                       # "user" | "server"
    provider: str                     # catalog id
    base_url: str | None              # None for server Ollama and fixed-address clouds
    text_model: str
    vision_model: str
    api_key: str | None = field(default=None, repr=False)
    problem: AIError | None = field(default=None, compare=False)

    @property
    def label(self) -> str:
        info = catalog.PROVIDERS.get(self.provider)
        return info.label if info else self.provider

    @property
    def is_cloud(self) -> bool:
        return self.provider in catalog.CLOUD

    def model_label(self, model: str) -> str:
        """What gets stored on a review row and shown under the score."""
        if self.source == "server" or self.provider == "ollama":
            return model[:96]
        return f"{model} ({self.label})"[:96]

    def snapshot(self) -> dict:
        """Everything a background review needs to rebuild this config, minus the key."""
        return {"source": self.source, "provider": self.provider, "base_url": self.base_url,
                "text_model": self.text_model, "vision_model": self.vision_model}


def server_config() -> AIConfig:
    return AIConfig(source="server", provider="ollama", base_url=None,
                    text_model=settings.ollama_model, vision_model=settings.ollama_vision_model)


def _not_connected(provider: str) -> AIError:
    label = catalog.PROVIDERS[provider].label if provider in catalog.PROVIDERS else provider
    return AIError(
        f"Your {label} connection isn't active. Connections last for your session only and end when you sign out, "
        "disconnect, or the server restarts. Open Settings and connect again with your API key.",
        "not_connected",
    )


def config_from_values(user_id, source: str, provider: str, base_url: str | None, text_model: str,
                       vision_model: str, store: SessionKeyStore | None = None) -> AIConfig:
    if source != "user":
        return server_config()
    store = store or default_keystore
    key = None
    problem = None
    if provider in catalog.CLOUD:
        key = store.key_for(user_id, provider, base_url)
        if key is None and not (provider == "openai_compatible" and _keyless_ok(user_id, provider, base_url, store)):
            problem = _not_connected(provider)
    return AIConfig(source="user", provider=provider, base_url=base_url, text_model=text_model,
                    vision_model=vision_model, api_key=key, problem=problem)


def _keyless_ok(user_id, provider: str, base_url: str | None, store: SessionKeyStore) -> bool:
    """OpenAI-compatible servers such as LM Studio may need no key; a keyless connection is stored as ''."""
    conn = store.get(user_id)
    return conn is not None and conn.matches(provider, base_url) and conn.key == ""


def resolve_for_user(db: Session, user_id, store: SessionKeyStore | None = None) -> AIConfig:
    from app.models import UserAISettings

    row = db.scalar(select(UserAISettings).where(UserAISettings.user_id == user_id))
    if row is None:
        return server_config()
    return config_from_values(user_id, "user", row.provider, row.base_url, row.text_model, row.vision_model, store)


def from_snapshot(user_id, snap: dict | None, store: SessionKeyStore | None = None) -> AIConfig:
    """Rebuild the config a queued review was requested with (worker side)."""
    if not snap or snap.get("source") != "user":
        return server_config()
    return config_from_values(user_id, "user", snap["provider"], snap.get("base_url"),
                              snap.get("text_model", ""), snap.get("vision_model", ""), store)


def make_provider(cfg: AIConfig, allow_private: bool | None = None) -> Provider:
    if cfg.problem is not None:
        raise cfg.problem
    if cfg.provider == "ollama":
        return OllamaProvider(cfg.base_url if cfg.source == "user" else None, allow_private)
    if cfg.provider == "openai":
        return OpenAIProvider(cfg.api_key)
    if cfg.provider == "openai_compatible":
        return OpenAIProvider(cfg.api_key or None, base_url=cfg.base_url, compatible=True, allow_private=allow_private)
    if cfg.provider == "anthropic":
        return AnthropicProvider(cfg.api_key or "")
    if cfg.provider == "gemini":
        return GeminiProvider(cfg.api_key or "")
    raise AIError(f"Unknown AI provider '{cfg.provider}'. Choose one in Settings.", "provider_error")
