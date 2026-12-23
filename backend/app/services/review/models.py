"""Turn a resolved AI configuration into the vision model a review runs on."""

from __future__ import annotations

from app.services.llm import catalog
from app.services.llm.errors import AIError
from app.services.llm.resolve import AIConfig, make_provider
from app.services.llm.providers import OllamaProvider
from app.services.review.pipeline import ReviewModel, server_review_model


def known_vision(provider: str, model: str) -> bool | None:
    """Vision support from the capability rules, without a network call. None = unknown."""
    if provider == "openai" or provider == "openai_compatible":
        return catalog.openai_vision(model)
    if provider == "gemini":
        return catalog.gemini_vision(model)
    if provider == "anthropic":
        return catalog.anthropic_vision(model, None)
    return None


def review_model_for(cfg: AIConfig) -> ReviewModel:
    """Raises AIError (e.g. not_connected) when the user's AI can't run a review right now."""
    if cfg.source == "server":
        return server_review_model()
    provider = make_provider(cfg)
    name = cfg.vision_model

    if isinstance(provider, OllamaProvider):
        def require() -> None:
            provider.require_vision_model(name)
    else:
        def require() -> None:
            if known_vision(cfg.provider, name) is False:
                raise AIError(
                    f"'{name}' can't look at images, so it can't review your work. Open Settings and choose a "
                    "vision model.", "not_vision",
                )

    return ReviewModel(name=name, chat_json=provider.chat_json, require=require, label=cfg.model_label(name))
