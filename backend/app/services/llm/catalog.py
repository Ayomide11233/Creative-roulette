"""The AI providers a user can pick, and what we know about their models.

Vision support comes from the most reliable source each provider offers:
  ollama     /api/show "capabilities" (the model itself says whether it reads images)
  anthropic  /v1/models "capabilities.image_input.supported"
  openai     no capability field in /v1/models, so a small rule table below
  gemini     no capability field, so a rule table below
  compatible unknown unless the id matches a known OpenAI family
`None` means "we don't know": the UI says so instead of guessing.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

MODEL_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@+\-]{0,127}$")

LOCAL = "ollama"
CLOUD = ("openai", "anthropic", "gemini", "openai_compatible")
PROVIDER_IDS = (LOCAL, *CLOUD)


@dataclass(frozen=True)
class ProviderInfo:
    id: str
    label: str
    kind: str                     # local | cloud
    needs_key: bool
    needs_base_url: bool
    default_base_url: str | None
    default_text_model: str
    default_vision_model: str
    key_url: str | None           # where to create an API key (official page)
    docs_url: str | None
    blurb: str

    def public(self) -> dict:
        return asdict(self)


PROVIDERS: dict[str, ProviderInfo] = {
    "ollama": ProviderInfo(
        id="ollama", label="Ollama (local)", kind="local", needs_key=False, needs_base_url=True,
        default_base_url="http://localhost:11434", default_text_model="llama3.2", default_vision_model="gemma3:4b",
        key_url=None, docs_url="https://ollama.com/download",
        blurb="Free, runs on your own computer. You install models once with Ollama.",
    ),
    "openai": ProviderInfo(
        id="openai", label="OpenAI", kind="cloud", needs_key=True, needs_base_url=False,
        default_base_url="https://api.openai.com/v1", default_text_model="gpt-5-mini", default_vision_model="gpt-5-mini",
        key_url="https://platform.openai.com/api-keys", docs_url="https://platform.openai.com/docs/models",
        blurb="GPT models. Pay as you go on your OpenAI account.",
    ),
    "anthropic": ProviderInfo(
        id="anthropic", label="Anthropic (Claude)", kind="cloud", needs_key=True, needs_base_url=False,
        default_base_url="https://api.anthropic.com", default_text_model="claude-opus-5-5",
        default_vision_model="claude-opus-5-5",
        key_url="https://platform.claude.com/settings/keys",
        docs_url="https://platform.claude.com/docs/en/about-claude/models/overview",
        blurb="Claude models. Every current Claude model can look at images.",
    ),
    "gemini": ProviderInfo(
        id="gemini", label="Google Gemini", kind="cloud", needs_key=True, needs_base_url=False,
        default_base_url="https://generativelanguage.googleapis.com/v1beta", default_text_model="gemini-2.5-flash",
        default_vision_model="gemini-2.5-flash",
        key_url="https://aistudio.google.com/apikey", docs_url="https://ai.google.dev/gemini-api/docs/models",
        blurb="Gemini models from Google AI Studio. Has a free tier with limits.",
    ),
    "openai_compatible": ProviderInfo(
        id="openai_compatible", label="Other (OpenAI-compatible)", kind="cloud", needs_key=True, needs_base_url=True,
        default_base_url=None, default_text_model="", default_vision_model="",
        key_url=None, docs_url=None,
        blurb="OpenRouter, Groq, Mistral, DeepSeek, Together, LM Studio and others that speak the OpenAI format.",
    ),
}


# --- vision rules ------------------------------------------------------------

_OPENAI_NO_VISION = ("gpt-3.5", "o1-mini", "o3-mini", "gpt-4-0613", "gpt-4-0314", "davinci", "babbage")
_OPENAI_VISION = ("gpt-4o", "chatgpt-4o", "gpt-4.1", "gpt-4.5", "gpt-4-turbo", "gpt-4-vision", "gpt-5", "o1", "o3", "o4")
_OPENAI_NOT_CHAT = ("embedding", "tts", "whisper", "dall-e", "audio", "realtime", "transcribe", "moderation",
                    "image", "search", "instruct", "codex", "computer-use", "davinci", "babbage")


def openai_is_chat_model(model_id: str) -> bool:
    mid = model_id.lower()
    return mid.startswith(("gpt-", "o1", "o3", "o4", "chatgpt")) and not any(x in mid for x in _OPENAI_NOT_CHAT)


def openai_vision(model_id: str) -> bool | None:
    mid = model_id.lower().split("/")[-1]  # OpenRouter-style "openai/gpt-4o"
    if mid == "gpt-4" or mid.startswith(_OPENAI_NO_VISION):
        return False
    if mid.startswith(_OPENAI_VISION):
        return True
    return None


def gemini_vision(model_id: str) -> bool | None:
    mid = model_id.lower().removeprefix("models/")
    if not mid.startswith("gemini-"):
        return None
    if mid.startswith("gemini-1.0") or mid == "gemini-pro":
        return False
    return True  # Gemini 1.5 and later are natively multimodal


def gemini_is_chat_model(model_id: str, methods: list[str]) -> bool:
    mid = model_id.lower()
    return (
        "generateContent" in methods and mid.startswith("gemini-")
        and not any(x in mid for x in ("embedding", "tts", "image-generation", "live", "native-audio", "aqa"))
    )


def anthropic_vision(model_id: str, capabilities: dict | None) -> bool | None:
    try:
        return bool(capabilities["image_input"]["supported"])  # type: ignore[index]
    except (KeyError, TypeError):
        pass
    mid = model_id.lower()
    if mid.startswith(("claude-2", "claude-instant")):
        return False
    return True if mid.startswith("claude-") else None


def valid_model_name(name: str) -> bool:
    return bool(MODEL_NAME_RE.match(name or ""))
