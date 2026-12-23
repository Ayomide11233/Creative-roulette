"""Thin Ollama client used by the creative review pipeline and the AI providers.

Separate from services/ai.py on purpose: client Q&A is plain text chat, while
review needs images, JSON-schema output, a fixed seed and long timeouts. Kept
apart so the review work can't change how the client answers.

Every function talks to the server's .env Ollama by default. Passing `base_url`
targets a user's own Ollama instead; such addresses are checked by
`check_destination` before every request (see services/llm/urls.py).
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx

from app.core.config import settings
from app.services.llm.errors import AIError

log = logging.getLogger("cbr.ollama")


class OllamaError(AIError):
    """A failure with a message safe to show the user."""

    def __init__(self, message: str, kind: str = "provider_error"):
        super().__init__(message, kind)


def _headers(api_key: str | None = None) -> dict[str, str]:
    headers = {"content-type": "application/json"}
    key = api_key if api_key is not None else settings.ollama_api_key
    if key:
        headers["authorization"] = f"Bearer {key}"
    return headers


def _target(base_url: str | None, allow_private: bool | None) -> tuple[str, bool]:
    """(base, is_user_supplied). User-supplied addresses are checked on every call."""
    if base_url is None:
        return settings.ollama_base_url.rstrip("/"), False
    from app.services.llm.urls import check_destination

    check_destination(base_url, settings.allow_private_ai_addresses if allow_private is None else allow_private)
    return base_url.rstrip("/"), True


def _unreachable(base: str, exc: Exception, user: bool) -> OllamaError:
    if user:
        return OllamaError(
            f"We couldn't reach your local AI at {base}. Check that Ollama is running and that the "
            "address in Settings is correct.", "unreachable",
        )
    return OllamaError(
        f"Can't reach Ollama at {base} ({exc.__class__.__name__}). Is `ollama serve` running?", "unreachable"
    )


def installed_models(base_url: str | None = None, allow_private: bool | None = None) -> list[str]:
    base, user = _target(base_url, allow_private)
    try:
        resp = httpx.get(f"{base}/api/tags", headers=_headers(None if not user else ""), timeout=5.0,
                         follow_redirects=False)
        resp.raise_for_status()
        return [m.get("name", "") for m in resp.json().get("models", [])]
    except httpx.HTTPStatusError as exc:
        raise OllamaError(
            f"The server at {base} answered, but not like Ollama does ({exc.response.status_code}). "
            "Check the address.", "unreachable",
        ) from exc
    except httpx.HTTPError as exc:
        raise _unreachable(base, exc, user) from exc
    except ValueError as exc:  # not JSON: something else is listening there
        raise OllamaError(f"The server at {base} doesn't look like Ollama. Check the address.", "unreachable") from exc


def model_capabilities(name: str, base_url: str | None = None, allow_private: bool | None = None) -> list[str] | None:
    """What the model says it can do (e.g. ["completion", "vision"]). None if this Ollama is too old to say."""
    base, user = _target(base_url, allow_private)
    try:
        resp = httpx.post(f"{base}/api/show", headers=_headers(None if not user else ""), json={"model": name},
                          timeout=10.0, follow_redirects=False)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        caps = resp.json().get("capabilities")
    except (httpx.HTTPError, ValueError):
        return None
    return [str(c) for c in caps] if isinstance(caps, list) else None


def model_available(name: str, installed: list[str] | None = None) -> bool:
    names = installed if installed is not None else installed_models()
    return any(n == name or n == f"{name}:latest" or (":" not in name and n.split(":")[0] == name) for n in names)


def require_model(name: str, base_url: str | None = None, allow_private: bool | None = None) -> None:
    installed = installed_models(base_url, allow_private) if base_url is not None else None
    if not model_available(name, installed):
        if base_url is not None:
            raise OllamaError(
                f"Your vision model '{name}' isn't installed yet. Open Settings to choose another model, "
                f"or install it with: ollama pull {name}", "model_missing",
            )
        raise OllamaError(f"The review model '{name}' isn't installed. Run: ollama pull {name}", "model_missing")


def chat_text(
    *, model: str, system: str, messages: list[dict[str, str]], max_tokens: int = 350, temperature: float = 0.7,
    base_url: str | None = None, allow_private: bool | None = None, timeout: float | None = None,
) -> str:
    base, user = _target(base_url, allow_private)
    try:
        resp = httpx.post(
            f"{base}/api/chat", headers=_headers(None if not user else ""),
            json={
                "model": model, "stream": False,
                "messages": [{"role": "system", "content": system}, *messages],
                "options": {"num_predict": max_tokens, "temperature": temperature, "top_p": 0.9, "num_ctx": 4096},
            },
            timeout=timeout or settings.ollama_timeout_seconds, follow_redirects=False,
        )
        resp.raise_for_status()
        return (resp.json().get("message", {}).get("content") or "").strip()
    except httpx.TimeoutException as exc:
        raise OllamaError("Your local AI took too long to answer. Try a smaller model.", "timeout") from exc
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise OllamaError(
                f"Your text model '{model}' isn't installed yet. Open Settings to choose another model, "
                f"or install it with: ollama pull {model}", "model_missing",
            ) from exc
        raise OllamaError(f"Ollama returned an error ({exc.response.status_code}).") from exc
    except httpx.HTTPError as exc:
        raise _unreachable(base, exc, user) from exc
    except ValueError as exc:
        raise OllamaError("Ollama returned an unreadable answer.", "bad_output") from exc


def chat_json(
    *,
    model: str,
    system: str,
    user: str,
    images_b64: list[str] | None = None,
    schema: dict[str, Any] | None = None,
    num_predict: int = 600,
    base_url: str | None = None,
    allow_private: bool | None = None,
    temperature: float | None = None,
) -> tuple[dict[str, Any], str]:
    """One deterministic chat call that must return a JSON object.

    Returns (parsed_json, raw_text). Raises OllamaError for transport problems and
    for output that isn't JSON, so callers can retry with a corrective hint.
    """
    user_message: dict[str, Any] = {"role": "user", "content": user}
    if images_b64:
        user_message["images"] = images_b64

    body: dict[str, Any] = {
        "model": model,
        "stream": False,
        "messages": [{"role": "system", "content": system}, user_message],
        "format": schema if schema is not None else "json",
        "keep_alive": settings.review_keep_alive,
        "options": {
            # Reviews: fixed temperature and seed, so a re-run is comparable. Creative
            # generation passes a temperature and gets a fresh seed every call.
            "temperature": settings.review_temperature if temperature is None else temperature,
            "seed": settings.review_seed if temperature is None else int.from_bytes(os.urandom(4), "big"),
            "num_ctx": settings.review_num_ctx,
            "num_predict": num_predict,
        },
    }
    if settings.review_disable_thinking:
        body["think"] = False

    base, is_user = _target(base_url, allow_private)
    try:
        resp = httpx.post(
            f"{base}/api/chat", headers=_headers(None if not is_user else ""), json=body,
            timeout=settings.review_timeout_seconds, follow_redirects=False,
        )
        resp.raise_for_status()
    except httpx.TimeoutException as exc:
        raise OllamaError(
            "The review model took too long to answer. Try again, or use a smaller model.", "timeout"
        ) from exc
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text[:300]
        log.warning("Ollama HTTP %s: %s", exc.response.status_code, detail)
        if exc.response.status_code == 404:
            raise OllamaError(
                f"The review model '{model}' isn't installed. Run: ollama pull {model}", "model_missing"
            ) from exc
        raise OllamaError(f"Ollama returned an error ({exc.response.status_code}).") from exc
    except httpx.HTTPError as exc:
        if is_user:
            raise _unreachable(base, exc, True) from exc
        raise OllamaError(f"Can't reach Ollama at {base} ({exc.__class__.__name__}).", "unreachable") from exc

    raw = (resp.json().get("message", {}).get("content") or "").strip()
    if not raw:
        raise OllamaError("The review model returned an empty answer.", "bad_output")
    return parse_json_object(raw, OllamaError), raw


def parse_json_object(raw: str, error_cls: type[AIError] = AIError) -> dict[str, Any]:
    try:
        data = json.loads(_strip_fences(raw))
    except json.JSONDecodeError as exc:
        raise error_cls(f"The review model didn't return valid JSON ({exc.msg}).", "bad_output") from exc
    if not isinstance(data, dict):
        raise error_cls("The review model didn't return valid JSON (expected an object).", "bad_output")
    return data


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text[3:]
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    return text.strip()
