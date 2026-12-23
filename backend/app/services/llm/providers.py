"""One interface over every AI provider: list models, chat (client Q&A), JSON with images (reviews).

Plain httpx, no provider SDKs: the project already talks to Ollama this way and
the spec asks for no unnecessary dependencies. Each provider:
  * sends the key only in a header (never in a URL, so it can't reach access logs);
  * never follows redirects;
  * maps HTTP failures to AIError kinds with messages written for creatives;
  * scrubs the key out of any provider text before it is logged or shown.
"""

from __future__ import annotations

import copy
import json
import logging
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import quote

import httpx

from app.core.config import settings
from app.services import ollama
from app.services.llm import catalog
from app.services.llm.errors import AIError, scrub
from app.services.llm.urls import check_destination

log = logging.getLogger("cbr.llm")


@dataclass(frozen=True)
class ModelInfo:
    name: str
    vision: bool | None  # None = unknown

    def public(self) -> dict:
        return {"name": self.name, "vision": self.vision}


class Provider(Protocol):
    id: str

    def list_models(self) -> list[ModelInfo]: ...

    def chat_text(self, *, model: str, system: str, messages: list[dict[str, str]],
                  max_tokens: int = 350, temperature: float = 0.7) -> str: ...

    def chat_json(self, *, model: str, system: str, user: str, images_b64: list[str] | None = None,
                  schema: dict[str, Any] | None = None, num_predict: int = 600,
                  temperature: float | None = None) -> tuple[dict[str, Any], str]: ...


# --- shared helpers ----------------------------------------------------------


def strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Adapt a schema to what cloud structured-output modes accept: every object closed,
    no numeric/length/array-size constraints (validators in code still enforce those)."""
    drop = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
            "minLength", "maxLength", "minItems", "maxItems", "uniqueItems", "pattern"}

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            out = {k: walk(v) for k, v in node.items() if k not in drop}
            if out.get("type") == "object":
                out["additionalProperties"] = False
            return out
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(copy.deepcopy(schema))


def schema_instructions(schema: dict[str, Any] | None) -> str:
    if not schema:
        return "\n\nAnswer with a single JSON object and nothing else."
    return ("\n\nAnswer with a single JSON object and nothing else. It must match this JSON Schema:\n"
            + json.dumps(schema, separators=(",", ":")))


class _HTTP:
    """Request + error mapping shared by the cloud providers."""

    label: str = "The AI provider"
    key: str | None = None

    def _post(self, url: str, *, headers: dict[str, str], body: dict[str, Any], timeout: float,
              model: str | None = None) -> dict[str, Any]:
        return self._send("POST", url, headers=headers, body=body, timeout=timeout, model=model)

    def _get(self, url: str, *, headers: dict[str, str], timeout: float) -> dict[str, Any]:
        return self._send("GET", url, headers=headers, body=None, timeout=timeout, model=None)

    def _send(self, method: str, url: str, *, headers: dict[str, str], body: dict[str, Any] | None,
              timeout: float, model: str | None) -> dict[str, Any]:
        try:
            resp = httpx.request(method, url, headers=headers, json=body, timeout=timeout, follow_redirects=False)
        except httpx.TimeoutException as exc:
            raise AIError(f"{self.label} took too long to answer. Try again, or pick a faster model.", "timeout") from exc
        except httpx.HTTPError as exc:
            raise AIError(
                f"We couldn't reach {self.label}. Check your internet connection"
                + (" and the address in Settings." if getattr(self, "custom_url", False) else "."),
                "unreachable",
            ) from exc
        if resp.status_code >= 400:
            raise self._http_error(resp, model)
        try:
            data = resp.json()
        except ValueError as exc:
            raise AIError(f"{self.label} sent back something we couldn't read.", "provider_error") from exc
        if not isinstance(data, dict):
            raise AIError(f"{self.label} sent back something we couldn't read.", "provider_error")
        return data

    def _provider_message(self, resp: httpx.Response) -> str:
        try:
            data = resp.json()
        except ValueError:
            return scrub(resp.text[:200], self.key)
        err = data.get("error") if isinstance(data, dict) else None
        msg = err.get("message") if isinstance(err, dict) else (err if isinstance(err, str) else "")
        return scrub(str(msg or "")[:240], self.key)

    def _http_error(self, resp: httpx.Response, model: str | None) -> AIError:
        code = resp.status_code
        detail = self._provider_message(resp)
        log.warning("%s HTTP %s: %s", self.label, code, detail)  # scrubbed; never the request headers
        if code in (401, 403):
            return AIError(
                f"{self.label} didn't accept your API key. Check that you copied all of it, or create a new key, "
                "then reconnect in Settings.", "auth_failed",
            )
        if code == 404:
            if model:
                return AIError(
                    f"The model '{model}' isn't available on your {self.label} account. Open Settings to choose "
                    "another model.", "model_missing",
                )
            return AIError(f"{self.label} doesn't recognise that address. Check it in Settings.", "unreachable")
        if code in (402, 429):
            return AIError(
                f"{self.label} is limiting requests right now, or your account is out of credit. Wait a minute "
                "and try again, or check your billing with the provider.", "rate_limited",
            )
        if code >= 500:
            return AIError(f"{self.label} is having problems right now. Try again in a few minutes.", "provider_error")
        if model and "model" in detail.lower() and ("not" in detail.lower() or "invalid" in detail.lower()):
            return AIError(
                f"{self.label} can't use the model '{model}'. Open Settings to choose another model.", "model_missing"
            )
        return AIError(f"{self.label} rejected the request: {detail or 'no reason given'}.", "provider_error")


# --- Ollama (the user's own server) -------------------------------------------


class OllamaProvider:
    id = "ollama"

    def __init__(self, base_url: str | None, allow_private: bool | None = None):
        self.base_url = base_url  # None = server .env Ollama
        self.allow_private = allow_private

    def list_models(self) -> list[ModelInfo]:
        names = ollama.installed_models(self.base_url, self.allow_private)
        out = []
        for name in names:
            caps = ollama.model_capabilities(name, self.base_url, self.allow_private)
            out.append(ModelInfo(name, None if caps is None else "vision" in caps))
        return out

    def chat_text(self, *, model, system, messages, max_tokens=350, temperature=0.7) -> str:
        return ollama.chat_text(model=model, system=system, messages=messages, max_tokens=max_tokens,
                                temperature=temperature, base_url=self.base_url, allow_private=self.allow_private)

    def chat_json(self, *, model, system, user, images_b64=None, schema=None, num_predict=600, temperature=None):
        extra = {} if temperature is None else {"temperature": temperature}
        if self.base_url is None:
            # Looked up at call time so tests that patch ollama.chat_json keep working.
            return ollama.chat_json(model=model, system=system, user=user, images_b64=images_b64,
                                    schema=schema, num_predict=num_predict, **extra)
        return ollama.chat_json(model=model, system=system, user=user, images_b64=images_b64, schema=schema,
                                num_predict=num_predict, base_url=self.base_url, allow_private=self.allow_private,
                                **extra)

    def require_vision_model(self, name: str) -> None:
        if self.base_url is None:
            ollama.require_model(name)
            return
        ollama.require_model(name, self.base_url, self.allow_private)
        caps = ollama.model_capabilities(name, self.base_url, self.allow_private)
        if caps is not None and "vision" not in caps:
            raise AIError(
                f"'{name}' is installed but can't look at images, so it can't review your work. Open Settings and "
                "choose a vision model (for example gemma3:4b).", "not_vision",
            )


# --- OpenAI and OpenAI-compatible --------------------------------------------


class OpenAIProvider(_HTTP):
    def __init__(self, api_key: str | None, base_url: str | None = None, compatible: bool = False,
                 allow_private: bool | None = None):
        self.id = "openai_compatible" if compatible else "openai"
        self.compatible = compatible
        self.custom_url = compatible
        self.key = api_key
        self.base_url = (base_url or catalog.PROVIDERS["openai"].default_base_url or "").rstrip("/")
        self.allow_private = settings.allow_private_ai_addresses if allow_private is None else allow_private
        self.label = "Your AI provider" if compatible else "OpenAI"

    def _headers(self) -> dict[str, str]:
        h = {"content-type": "application/json"}
        if self.key:
            h["authorization"] = f"Bearer {self.key}"
        return h

    def _url(self, path: str) -> str:
        if self.compatible:
            check_destination(self.base_url, self.allow_private)
        return f"{self.base_url}{path}"

    def list_models(self) -> list[ModelInfo]:
        data = self._get(self._url("/models"), headers=self._headers(), timeout=settings.cloud_ai_timeout_seconds)
        ids = [str(m.get("id")) for m in data.get("data", []) if isinstance(m, dict) and m.get("id")]
        if not self.compatible:
            ids = [i for i in ids if catalog.openai_is_chat_model(i)]
        return [ModelInfo(i, catalog.openai_vision(i)) for i in sorted(set(ids))]

    def _reasoning(self, model: str) -> bool:
        mid = model.lower().split("/")[-1]
        return mid.startswith(("o1", "o3", "o4", "gpt-5"))

    def _body(self, model: str, messages: list[dict[str, Any]], max_tokens: int, temperature: float | None) -> dict:
        body: dict[str, Any] = {"model": model, "messages": messages}
        if self.compatible:
            body["max_tokens"] = max_tokens
            if temperature is not None:
                body["temperature"] = temperature
        else:
            body["max_completion_tokens"] = max_tokens
            if temperature is not None and not self._reasoning(model):
                body["temperature"] = temperature
        return body

    def _text(self, data: dict[str, Any]) -> str:
        choices = data.get("choices") or []
        if not choices:
            raise AIError(f"{self.label} returned an empty answer.", "bad_output")
        msg = choices[0].get("message") or {}
        if msg.get("refusal") or choices[0].get("finish_reason") == "content_filter":
            raise AIError(f"{self.label}'s safety system declined this request.", "refused")
        content = msg.get("content")
        if isinstance(content, list):
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        return (content or "").strip()

    def chat_text(self, *, model, system, messages, max_tokens=350, temperature=0.7) -> str:
        budget = max_tokens if self.compatible else max(max_tokens, settings.cloud_max_output_tokens)
        body = self._body(model, [{"role": "system", "content": system}, *messages], budget, temperature)
        data = self._post(self._url("/chat/completions"), headers=self._headers(), body=body,
                          timeout=settings.cloud_ai_timeout_seconds, model=model)
        return self._text(data)

    def chat_json(self, *, model, system, user, images_b64=None, schema=None, num_predict=600, temperature=None):
        content: list[dict[str, Any]] = [{"type": "text", "text": user}]
        for b64 in images_b64 or []:
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
        sys_text = system if (schema and not self.compatible) else system + schema_instructions(schema)
        messages = [{"role": "system", "content": sys_text}, {"role": "user", "content": content}]
        budget = max(num_predict, settings.cloud_max_output_tokens) if not self.compatible else max(num_predict, 2048)
        body = self._body(model, messages, budget,
                          settings.review_temperature if temperature is None else temperature)
        if schema and not self.compatible:
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"name": "result", "schema": strict_schema(schema), "strict": False}}
        else:
            body["response_format"] = {"type": "json_object"}
        try:
            data = self._post(self._url("/chat/completions"), headers=self._headers(), body=body,
                              timeout=settings.review_timeout_seconds, model=model)
        except AIError as exc:
            if exc.kind != "provider_error" or "response_format" not in str(exc).lower() and "json" not in str(exc).lower():
                raise
            # Some compatible servers don't support response_format: ask in the prompt instead.
            body.pop("response_format", None)
            body["messages"][0]["content"] = system + schema_instructions(schema)
            data = self._post(self._url("/chat/completions"), headers=self._headers(), body=body,
                              timeout=settings.review_timeout_seconds, model=model)
        raw = self._text(data)
        if not raw:
            raise AIError("The review model returned an empty answer.", "bad_output")
        return ollama.parse_json_object(raw), raw


# --- Anthropic ---------------------------------------------------------------

ANTHROPIC_VERSION = "2026-10-21"
# Models that support server-side refusal fallbacks; elsewhere the parameter is left out.
_ANTHROPIC_FALLBACK_MODELS = ("claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5",
                              "claude-sonnet-5-5")


class AnthropicProvider(_HTTP):
    id = "anthropic"
    label = "Anthropic"
    base = "https://api.anthropic.com/v1"

    def __init__(self, api_key: str):
        self.key = api_key

    def _headers(self, model: str | None = None) -> dict[str, str]:
        h = {"content-type": "application/json", "x-api-key": self.key or "", "anthropic-version": ANTHROPIC_VERSION}
        if model in _ANTHROPIC_FALLBACK_MODELS:
            h["anthropic-beta"] = "server-side-fallback-2026-07-01"
        return h

    def _body(self, model: str, system: str, messages: list[dict[str, Any]], max_tokens: int) -> dict[str, Any]:
        # No temperature/top_p: API version 2026-10-21 rejects sampling parameters on every model.
        body: dict[str, Any] = {"model": model, "max_tokens": max_tokens, "system": system, "messages": messages}
        if model in _ANTHROPIC_FALLBACK_MODELS:
            body["fallbacks"] = "default"
        return body

    def list_models(self) -> list[ModelInfo]:
        out: list[ModelInfo] = []
        after: str | None = None
        for _ in range(5):  # a few pages is plenty
            url = f"{self.base}/models?limit=100" + (f"&after_id={quote(after, safe='')}" if after else "")
            data = self._get(url, headers=self._headers(), timeout=settings.cloud_ai_timeout_seconds)
            for m in data.get("data", []):
                if isinstance(m, dict) and m.get("id"):
                    out.append(ModelInfo(str(m["id"]), catalog.anthropic_vision(str(m["id"]), m.get("capabilities"))))
            if not data.get("has_more"):
                break
            after = data.get("last_id")
        return out

    def _text(self, data: dict[str, Any]) -> str:
        if data.get("stop_reason") == "refusal":
            raise AIError("Anthropic's safety system declined this request.", "refused")
        parts = [b.get("text", "") for b in data.get("content", []) if isinstance(b, dict) and b.get("type") == "text"]
        return "".join(parts).strip()

    def chat_text(self, *, model, system, messages, max_tokens=350, temperature=0.7) -> str:
        body = self._body(model, system, messages, max(max_tokens, settings.cloud_max_output_tokens))
        data = self._post(f"{self.base}/messages", headers=self._headers(model), body=body,
                          timeout=settings.cloud_ai_timeout_seconds, model=model)
        return self._text(data)

    def chat_json(self, *, model, system, user, images_b64=None, schema=None, num_predict=600, temperature=None):
        # temperature is accepted for interface parity but not sent: API version 2026-10-21 rejects it.
        content: list[dict[str, Any]] = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}}
            for b64 in images_b64 or []
        ]
        content.append({"type": "text", "text": user})
        body = self._body(model, system, [{"role": "user", "content": content}],
                          max(num_predict, settings.cloud_max_output_tokens))
        if schema:
            body["output_config"] = {"format": {"type": "json_schema", "schema": strict_schema(schema)}}
        try:
            data = self._post(f"{self.base}/messages", headers=self._headers(model), body=body,
                              timeout=settings.review_timeout_seconds, model=model)
        except AIError as exc:
            # Older models without structured outputs: ask for JSON in the prompt instead.
            if not schema or exc.kind != "provider_error" or not any(
                w in str(exc).lower() for w in ("output_config", "format", "structured")
            ):
                raise
            body.pop("output_config", None)
            body["system"] = system + schema_instructions(schema)
            data = self._post(f"{self.base}/messages", headers=self._headers(model), body=body,
                              timeout=settings.review_timeout_seconds, model=model)
        raw = self._text(data)
        if not raw:
            raise AIError("The review model returned an empty answer.", "bad_output")
        return ollama.parse_json_object(raw), raw


# --- Google Gemini -----------------------------------------------------------


class GeminiProvider(_HTTP):
    id = "gemini"
    label = "Google Gemini"
    base = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, api_key: str):
        self.key = api_key

    def _headers(self) -> dict[str, str]:
        return {"content-type": "application/json", "x-goog-api-key": self.key or ""}  # header, never ?key=

    def _model_url(self, model: str) -> str:
        return f"{self.base}/models/{quote(model.removeprefix('models/'), safe='')}:generateContent"

    def list_models(self) -> list[ModelInfo]:
        out: list[ModelInfo] = []
        token: str | None = None
        for _ in range(5):
            url = f"{self.base}/models?pageSize=200" + (f"&pageToken={quote(token, safe='')}" if token else "")
            data = self._get(url, headers=self._headers(), timeout=settings.cloud_ai_timeout_seconds)
            for m in data.get("models", []):
                name = str(m.get("name", "")).removeprefix("models/")
                if catalog.gemini_is_chat_model(name, m.get("supportedGenerationMethods") or []):
                    out.append(ModelInfo(name, catalog.gemini_vision(name)))
            token = data.get("nextPageToken")
            if not token:
                break
        return out

    def _text(self, data: dict[str, Any]) -> str:
        if (data.get("promptFeedback") or {}).get("blockReason"):
            raise AIError("Google's safety system declined this request.", "refused")
        cands = data.get("candidates") or []
        if not cands:
            raise AIError("Gemini returned an empty answer.", "bad_output")
        if cands[0].get("finishReason") in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII"):
            raise AIError("Google's safety system declined this request.", "refused")
        parts = (cands[0].get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought")).strip()

    def chat_text(self, *, model, system, messages, max_tokens=350, temperature=0.7) -> str:
        contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                    for m in messages]
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": contents,
            "generationConfig": {"maxOutputTokens": max(max_tokens, settings.cloud_max_output_tokens),
                                 "temperature": temperature},
        }
        data = self._post(self._model_url(model), headers=self._headers(), body=body,
                          timeout=settings.cloud_ai_timeout_seconds, model=model)
        return self._text(data)

    def chat_json(self, *, model, system, user, images_b64=None, schema=None, num_predict=600, temperature=None):
        parts: list[dict[str, Any]] = [{"inline_data": {"mime_type": "image/jpeg", "data": b64}}
                                       for b64 in images_b64 or []]
        parts.append({"text": user})
        body = {
            "systemInstruction": {"parts": [{"text": system + schema_instructions(schema)}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "maxOutputTokens": max(num_predict, settings.cloud_max_output_tokens),
                "temperature": settings.review_temperature if temperature is None else temperature,
                "responseMimeType": "application/json",
            },
        }
        data = self._post(self._model_url(model), headers=self._headers(), body=body,
                          timeout=settings.review_timeout_seconds, model=model)
        raw = self._text(data)
        if not raw:
            raise AIError("The review model returned an empty answer.", "bad_output")
        return ollama.parse_json_object(raw), raw
