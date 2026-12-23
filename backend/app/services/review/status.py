"""Can reviews run right now, and if not, why? Safe to expose: no secrets."""

from __future__ import annotations

from typing import Any

from app.core.config import settings
from app.services import ollama
from app.services.llm.errors import AIError
from app.services.llm.resolve import AIConfig
from app.services.ollama import OllamaError
from app.services.review.worker import worker


def review_status(cfg: AIConfig | None = None) -> dict[str, Any]:
    """`cfg` is the signed-in user's resolved AI; None means the server's .env AI."""
    if cfg is not None and cfg.source == "user":
        return _user_review_status(cfg)
    info: dict[str, Any] = {
        "available": False,
        "reason": None,
        "model": settings.ollama_vision_model,
        "max_runs_per_project": settings.review_max_runs_per_project,
        "source": "server",
        "provider": "ollama",
        "fix_in_settings": False,
    }
    if not settings.ai_enabled:
        info["reason"] = "AI is turned off (AI_ENABLED=false in the backend environment)."
        return info
    if not settings.review_worker_enabled or not worker.running():
        info["reason"] = (
            "Reviews need the long-running API server. The review worker isn't running here "
            "(serverless hosting, or REVIEW_WORKER_ENABLED=false)."
        )
        return info
    try:
        installed = ollama.installed_models()
    except OllamaError as exc:
        info["reason"] = str(exc)
        return info
    if not ollama.model_available(settings.ollama_vision_model, installed):
        info["reason"] = f"The review model isn't installed. Run: ollama pull {settings.ollama_vision_model}"
        return info
    info["available"] = True
    return info


def _user_review_status(cfg: AIConfig) -> dict[str, Any]:
    from app.services.review.models import review_model_for

    info: dict[str, Any] = {
        "available": False,
        "reason": None,
        "model": cfg.model_label(cfg.vision_model),
        "max_runs_per_project": settings.review_max_runs_per_project,
        "source": "user",
        "provider": cfg.provider,
        "fix_in_settings": False,
    }
    if not settings.ai_enabled:
        info["reason"] = "AI is turned off (AI_ENABLED=false in the backend environment)."
        return info
    if not settings.review_worker_enabled or not worker.running():
        info["reason"] = (
            "Reviews need the long-running API server. The review worker isn't running here "
            "(serverless hosting, or REVIEW_WORKER_ENABLED=false)."
        )
        return info
    try:
        # Local: checks the server answers and the vision model is installed and can see.
        # Cloud: checks the session connection and known capabilities, without spending credit.
        review_model_for(cfg).require()
    except AIError as exc:
        info["reason"] = str(exc)
        info["fix_in_settings"] = exc.fix_in_settings
        return info
    info["available"] = True
    return info
