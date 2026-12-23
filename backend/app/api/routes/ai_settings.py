"""Your AI: choose local Ollama or a cloud provider, test it, connect a key for this session.

Every route is scoped to the signed-in user; no route takes a user id, so nobody
can read or change someone else's settings. No response ever contains an API key,
and keys are never written to the database (see services/llm/keystore.py).
"""

from __future__ import annotations

import os
import time
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, SecretStr
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import BearerCredentials, CurrentUser, DbSession
from app.core.config import settings
from app.core.security import token_expiry
from app.models import UserAISettings
from app.services import ollama
from app.services.llm import catalog
from app.services.llm.errors import AIError
from app.services.llm.keystore import keystore
from app.services.llm.providers import ModelInfo
from app.services.llm.ratelimit import SlidingWindowLimiter
from app.services.llm.resolve import AIConfig, make_provider
from app.services.llm.urls import normalize_base_url
from app.services.review.models import known_vision

router = APIRouter(prefix="/settings/ai", tags=["ai-settings"])

limiter = SlidingWindowLimiter(settings.ai_connection_tests_per_minute, 60.0)
MAX_LISTED_OLLAMA_MODELS = 60

ProviderId = Literal["ollama", "openai", "anthropic", "gemini", "openai_compatible"]


class AISettingsIn(BaseModel):
    provider: ProviderId
    base_url: str | None = None
    text_model: str = ""
    vision_model: str = ""


class AITestIn(AISettingsIn):
    # SecretStr: masked in repr/logs. Never echoed back; validation is done by hand so a bad
    # key never appears in a 422 response either.
    api_key: SecretStr | None = None


# --- helpers -------------------------------------------------------------------


def _bad(message: str, code: int = status.HTTP_422_UNPROCESSABLE_CONTENT) -> HTTPException:
    return HTTPException(code, detail=message)


def _clean(payload: AISettingsIn, *, need_models: bool = True) -> tuple[str, str | None, str, str]:
    info = catalog.PROVIDERS[payload.provider]
    base_url: str | None = None
    if info.needs_base_url:
        try:
            base_url = normalize_base_url(payload.base_url or info.default_base_url or "")
        except AIError as exc:
            raise _bad(str(exc)) from exc
    text = (payload.text_model or "").strip()
    vision = (payload.vision_model or "").strip()
    if need_models:
        if not text or not vision:
            raise _bad("Choose a text model and a vision model.")
        for label, name in (("text", text), ("vision", vision)):
            if not catalog.valid_model_name(name):
                raise _bad(f"The {label} model name '{name[:60]}' has characters a model name can't have.")
    return payload.provider, base_url, text, vision


def _clean_key(provider: str, secret: SecretStr | None, *, required: bool) -> str | None:
    key = (secret.get_secret_value() if secret else "").strip()
    if not key:
        if required:
            raise _bad("Paste your API key to connect.")
        return None
    if len(key) < 8 or len(key) > 400 or any(ch.isspace() or ord(ch) < 32 for ch in key):
        raise _bad("That API key doesn't look right. Copy it again from your provider, without spaces.")
    return key


def _rate_limit(user) -> None:
    if not limiter.allow(user.id):
        raise _bad("You're testing very quickly. Wait a minute, then try again.", status.HTTP_429_TOO_MANY_REQUESTS)


def _row(db, user_id, lock: bool = False) -> UserAISettings | None:
    q = select(UserAISettings).where(UserAISettings.user_id == user_id)
    return db.scalar(q.with_for_update() if lock else q)


def _view(db, user) -> dict[str, Any]:
    row = _row(db, user.id)
    conn = keystore.get(user.id)
    return {
        "mode": "custom" if row else "default",
        "settings": None if row is None else {
            "provider": row.provider, "base_url": row.base_url, "text_model": row.text_model,
            "vision_model": row.vision_model, "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        },
        "connection": conn.public() if conn else None,
        "server_default": {
            "provider": "ollama", "text_model": settings.ollama_model,
            "vision_model": settings.ollama_vision_model, "ai_enabled": settings.ai_enabled,
        },
        "providers": [p.public() for p in catalog.PROVIDERS.values()],
        "policy": {
            "allow_private_addresses": settings.allow_private_ai_addresses,
            "session_minutes": settings.ai_session_key_minutes,
            "server_in_docker": os.path.exists("/.dockerenv"),
        },
    }


def _upsert(db, user_id, provider: str, base_url: str | None, text: str, vision: str) -> None:
    values = {"provider": provider, "base_url": base_url, "text_model": text, "vision_model": vision}
    row = _row(db, user_id, lock=True)
    if row is None:
        try:
            with db.begin_nested():  # two tabs saving at once: the unique user_id decides, then update
                db.add(UserAISettings(user_id=user_id, **values))
        except IntegrityError:
            row = _row(db, user_id, lock=True)
    if row is not None:
        for k, v in values.items():
            setattr(row, k, v)
    db.flush()


def _drop_mismatched_connection(user_id, provider: str, base_url: str | None) -> None:
    conn = keystore.get(user_id)
    if conn is not None and not conn.matches(provider, base_url):
        keystore.clear(user_id)


def _find(models: list[ModelInfo], name: str, provider: str) -> ModelInfo | None:
    if provider == "ollama":
        names = [m.name for m in models]
        if not ollama.model_available(name, names):
            return None
        for m in models:
            if m.name in (name, f"{name}:latest") or (":" not in name and m.name.split(":")[0] == name):
                return m
    wanted = name.removeprefix("models/")
    return next((m for m in models if m.name == wanted), None)


def run_test(provider: str, base_url: str | None, text: str, vision: str, key: str | None) -> dict[str, Any]:
    """Reach the provider, list models, and check both chosen models. Never raises AIError."""
    cfg = AIConfig(source="user", provider=provider, base_url=base_url, text_model=text, vision_model=vision,
                   api_key=key)
    try:
        prov = make_provider(cfg)
        models = prov.list_models() if provider != "ollama" else _ollama_models(base_url)
    except AIError as exc:
        return {"ok": False, "reachable": False, "models": [],
                "error": {"kind": exc.kind, "message": str(exc), "fix_in_settings": exc.fix_in_settings},
                "text_model": None, "vision_model": None, "problems": [str(exc)], "warnings": []}

    problems: list[str] = []
    warnings: list[str] = []
    label = catalog.PROVIDERS[provider].label

    def check(name: str, role: str) -> dict[str, Any] | None:
        if not name:
            return None
        found = _find(models, name, provider)
        vision_ok = found.vision if found else known_vision(provider, name)
        out: dict[str, Any] = {"name": name, "found": found is not None, "vision": vision_ok,
                               "install_command": None, "message": None}
        if found is None:
            if provider == "ollama":
                out["install_command"] = f"ollama pull {name}"
                out["message"] = f"Your {role} model isn't installed yet."
            elif provider == "openai_compatible":
                out["message"] = f"Your {role} model wasn't in the server's list. It may still work; check the name."
            else:
                out["message"] = f"Your {role} model isn't available on your {label} account."
            (warnings if provider == "openai_compatible" else problems).append(f"{out['message']} ({name})")
        if role == "vision":
            if vision_ok is False:
                out["message"] = f"'{name}' can't look at images, so it can't review your work."
                problems.append(out["message"])
            elif vision_ok is None and found is not None:
                warnings.append(f"We couldn't confirm that '{name}' can look at images. A review will tell you if it can't.")
        return out

    text_info, vision_info = check(text, "text"), check(vision, "vision")
    return {"ok": not problems, "reachable": True, "models": [m.public() for m in models],
            "error": None, "text_model": text_info, "vision_model": vision_info,
            "problems": problems, "warnings": warnings}


def _ollama_models(base_url: str | None) -> list[ModelInfo]:
    names = ollama.installed_models(base_url)
    out = []
    for name in names[:MAX_LISTED_OLLAMA_MODELS]:
        caps = ollama.model_capabilities(name, base_url)
        out.append(ModelInfo(name, None if caps is None else "vision" in caps))
    return out


# --- routes ----------------------------------------------------------------------


@router.get("")
def read_settings(db: DbSession, user: CurrentUser):
    return _view(db, user)


@router.put("")
def save_settings(payload: AISettingsIn, db: DbSession, user: CurrentUser):
    provider, base_url, text, vision = _clean(payload)
    _upsert(db, user.id, provider, base_url, text, vision)
    _drop_mismatched_connection(user.id, provider, base_url)
    return _view(db, user)


@router.delete("")
def reset_settings(db: DbSession, user: CurrentUser):
    row = _row(db, user.id, lock=True)
    if row is not None:
        db.delete(row)
        db.flush()
    keystore.clear(user.id)
    return _view(db, user)


@router.post("/test")
def test_settings(payload: AITestIn, user: CurrentUser):
    _rate_limit(user)
    provider, base_url, text, vision = _clean(payload, need_models=False)
    key = None
    if provider in catalog.CLOUD:
        key = _clean_key(provider, payload.api_key, required=False)
        if key is None:
            key = keystore.key_for(user.id, provider, base_url)
        if key is None and provider != "openai_compatible":
            return {"ok": False, "reachable": False, "models": [], "text_model": None, "vision_model": None,
                    "warnings": [], "problems": ["Paste your API key to test the connection."],
                    "error": {"kind": "not_connected", "message": "Paste your API key to test the connection.",
                              "fix_in_settings": True}}
    return run_test(provider, base_url, text, vision, key)


@router.post("/connection")
def connect(payload: AITestIn, db: DbSession, user: CurrentUser, credentials: BearerCredentials):
    """Check a cloud key with the provider, then keep it in server memory for this session."""
    _rate_limit(user)
    provider, base_url, text, vision = _clean(payload)
    if provider not in catalog.CLOUD:
        raise _bad("Only cloud providers need a connection. Local AI just needs saving.")
    key = _clean_key(provider, payload.api_key, required=provider != "openai_compatible")

    result = run_test(provider, base_url, text, vision, key)
    if not result["reachable"]:
        err = result["error"] or {}
        raise _bad(err.get("message") or "We couldn't connect.", status.HTTP_400_BAD_REQUEST)

    ttl = settings.ai_session_key_minutes * 60
    exp = token_expiry(credentials.credentials) if credentials else None
    if exp is not None:
        ttl = min(ttl, max(0.0, exp.timestamp() - time.time()))
    conn = keystore.put(user.id, provider, key or "", ttl, base_url)

    _upsert(db, user.id, provider, base_url, text, vision)
    return {"connection": conn.public(), "test": result, "settings": _view(db, user)}


@router.delete("/connection")
def disconnect(db: DbSession, user: CurrentUser):
    keystore.clear(user.id)
    return _view(db, user)
