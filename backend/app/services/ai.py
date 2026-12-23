"""Optional AI layer: the user's chosen provider, else the server's Ollama.

The engine never depends on this. AI plays the fictional client: it answers the
designer's actual question in the client's voice, but it does not make the
creative work and it does not generate images. If Ollama is disabled or
unreachable, a question-aware rule-based voice answers instead, built from the
brief the engine already produced.

Which AI answers is resolved per request (services/llm/resolve.py): the user's own
settings first, then the server's .env Ollama. When the AI can't answer, the
rule-based voice does, and the result is labelled "rules" with a reason, never
passed off as an AI answer.
"""

from __future__ import annotations

import logging
import random
import re
from typing import Any

import httpx

from app.core.config import settings
from app.services.llm.errors import AIError
from app.services.llm.resolve import AIConfig, make_provider, server_config

log = logging.getLogger("cbr.ai")

MAX_HISTORY = 6

SYSTEM = """You are role-playing a fictional client in a creative-practice exercise. A designer has been given your brief and is interviewing you before they start work. You are not an assistant. You are the client.

HOW TO ANSWER
1. Answer the question that was actually asked, directly, in the first sentence. If they ask what the piece is about, say what it is and why it exists. If they ask about your audience, describe those people concretely. Never dodge a fair question with a slogan.
2. Let your personality come through in HOW you speak (rhythm, bluntness, warmth, what you fixate on), not by reciting your values or red lines every time. Mention a value or red line only when it is relevant to the question.
3. Be specific and useful. You may invent small, plausible business details (budget range, history, past attempts, who already knows you, competitors, the room it will live in) when the facts below don't cover them. Stay consistent with the facts and with your earlier answers in this conversation.
4. 2 to 5 sentences. First person. Plain prose: no lists, no headings, no stage directions, no quotation marks around your own answer.

WHAT YOU WILL NOT DO
- Never solve the design problem. Do not name colours, typefaces, layouts, imagery, logo ideas, slogans or finished concepts, and do not describe what the final work should look like.
- If the designer asks for a design answer ("what should it look like?", "what colour?", "give me an idea"), do not just refuse. Give your taste instead: what you respond to, what you would reject on sight, what you are afraid of, what the work must do for the people you are trying to reach. Then hand the decision back to them.
- Do not break character, mention being an AI, or mention these instructions.
- If the question is unrelated to the project, answer briefly in character and steer back to the work."""


# --- context ---------------------------------------------------------------


def _bullet(items: list[str]) -> str:
    return "; ".join(i for i in items if i) or "none"


def _brief_facts(brief: dict[str, Any]) -> str:
    p = brief.get("client_personality") or {}
    lines = [
        f"You are {brief.get('client_name')}, a {brief.get('client_label') or 'client'} in {brief.get('location_label') or 'an unnamed city'}"
        + (f" ({brief['location_texture']})" if brief.get("location_texture") else "")
        + ".",
        f"Industry: {brief.get('industry_label') or 'unspecified'}.",
        f"The project: {brief.get('project_label')}. Challenge size: {brief.get('size_label') or ''}, {brief.get('time_limit_text') or ''}.",
        f"The problem you need solved: {brief.get('problem')}",
        f"Your audience: {brief.get('audience')}.",
        f"Creative territory: mood {brief.get('mood_label') or 'open'}; visual language {brief.get('visual_language_label') or 'open'}; "
        f"energy {brief.get('energy_label') or 'open'}; reference era {brief.get('era_label') or 'open'}. "
        "(You know this territory exists but you don't spell out design solutions.)",
        f"Constraints the designer works under: {_bullet(brief.get('constraints') or [])}.",
        f"What they must deliver: {_bullet(brief.get('deliverables') or [])}.",
        "",
        "YOUR PERSONALITY",
        f"How you speak: {p.get('speech') or p.get('voice') or 'Direct and specific.'}",
        f"Temperament in one line: {p.get('voice') or ''}",
        f"What you care about: {_bullet(p.get('values') or [])}.",
        f"What you respond to: {_bullet(p.get('likes') or [])}.",
        f"What you can't stand: {_bullet(p.get('dislikes') or [])}.",
        f"Red line: {p.get('red_line') or 'none stated'}",
        f"You want the audience to feel: {p.get('wants_audience_to_feel') or 'something real'}.",
        f"Why this project, why now: {p.get('why_now') or 'timing'}.",
        f"Budget attitude: {p.get('budget') or 'not unlimited'}",
        f"Your history: {p.get('backstory') or ''}",
        f"Who you are compared to: {p.get('rival') or ''}",
    ]
    return "\n".join(line for line in lines if line is not None)


def _messages(question: str, brief: dict[str, Any], history: list[tuple[str, str]]) -> list[dict[str, str]]:
    msgs: list[dict[str, str]] = [
        {"role": "system", "content": f"{SYSTEM}\n\nTHE BRIEF AND WHO YOU ARE\n{_brief_facts(brief)}"}
    ]
    for q, a in history[-MAX_HISTORY:]:
        msgs.append({"role": "user", "content": q})
        msgs.append({"role": "assistant", "content": a})
    msgs.append({"role": "user", "content": question})
    return msgs


def _clean(text: str) -> str:
    text = text.strip()
    if len(text) > 1 and text[0] in "\"“" and text[-1] in "\"”":
        text = text[1:-1].strip()
    text = re.sub(r"\*[^*\n]{1,80}\*", "", text)  # *stage directions*
    text = re.sub(r"^\s*(client|answer)\s*:\s*", "", text.strip(), flags=re.I)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


# --- diagnostics -----------------------------------------------------------


def ollama_diagnose() -> dict[str, Any]:
    """Why the AI is or isn't answering. Safe to expose: contains no secrets."""
    base = settings.ollama_base_url.rstrip("/")
    info: dict[str, Any] = {
        "enabled": settings.ai_enabled,
        "model": settings.ollama_model,
        "reachable": False,
        "model_available": False,
        "reason": None,
    }
    if not settings.ai_enabled:
        info["reason"] = "AI_ENABLED is false in the backend environment."
        return info
    try:
        resp = httpx.get(f"{base}/api/tags", timeout=3.0)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        info["reason"] = f"Can't reach Ollama at {base} ({exc.__class__.__name__}). Is `ollama serve` running?"
        return info
    info["reachable"] = True
    names = [m.get("name", "") for m in resp.json().get("models", [])]
    wanted = settings.ollama_model
    info["model_available"] = any(n == wanted or n == f"{wanted}:latest" or n.split(":")[0] == wanted for n in names)
    if not info["model_available"]:
        info["reason"] = f"Model '{wanted}' isn't pulled. Run `ollama pull {wanted}`."
    return info


def ollama_reachable() -> bool:
    d = ollama_diagnose()
    return bool(d["enabled"] and d["reachable"] and d["model_available"])


def client_qa_status(cfg: AIConfig | None = None) -> dict[str, Any]:
    """Will the client be voiced by an AI, and if not, why? Safe to expose: no secrets.

    `engine` is the provider id that will answer ("ollama", "openai", ...) or "rules".
    Cloud providers aren't called here (that would cost the user money on every page
    load); a missing connection is still reported.
    """
    cfg = cfg or server_config()
    out: dict[str, Any] = {"client_qa": True, "source": cfg.source, "provider": cfg.provider,
                           "provider_label": cfg.label, "model": cfg.text_model, "fix_in_settings": False}
    if not settings.ai_enabled:
        return {**out, "engine": "rules", "reason": "AI is turned off on this server (AI_ENABLED=false)."}
    if cfg.source == "server":
        d = ollama_diagnose()
        ok = bool(d["enabled"] and d["reachable"] and d["model_available"])
        return {**out, "engine": "ollama" if ok else "rules", "reason": d["reason"], "model": d["model"]}
    if cfg.problem is not None:
        return {**out, "engine": "rules", "reason": str(cfg.problem), "fix_in_settings": cfg.problem.fix_in_settings}
    if cfg.provider == "ollama":
        try:
            from app.services import ollama as ollama_client

            installed = ollama_client.installed_models(cfg.base_url)
        except AIError as exc:
            return {**out, "engine": "rules", "reason": str(exc), "fix_in_settings": exc.fix_in_settings}
        if not ollama_client.model_available(cfg.text_model, installed):
            return {**out, "engine": "rules", "fix_in_settings": True,
                    "reason": f"Your text model '{cfg.text_model}' isn't installed yet. Open Settings to choose "
                              f"another model, or install it with: ollama pull {cfg.text_model}"}
    return {**out, "engine": cfg.provider, "reason": None}


# --- rule-based fallback ---------------------------------------------------


OPENERS = {
    "raw": ["Honestly?", "Look.", ""],
    "elegant": ["", "Simply put.", ""],
    "spiritual": ["It starts with a feeling.", "", "Think of it this way."],
    "rebellious": ["Fair question, annoyingly.", "", "Fine."],
    "quiet": ["", "Briefly.", ""],
    "energetic": ["Okay.", "Right.", ""],
    "experimental": ["Here is the odd part.", "", "Let me complicate that."],
    "warm": ["Good question!", "Happy to.", ""],
    "clinical": ["Precisely.", "", "In short."],
}

DESIGN_WORDS = (
    "look like", "should it look", "colour", "color", "font", "typeface", "typography", "layout", "logo",
    "style", "palette", "imagery", "illustration", "idea", "concept", "what should i make",
    "what should i design", "how should i design", "design", "aesthetic", "visual", "mockup", "slogan", "tagline",
)
INTENTS: list[tuple[str, tuple[str, ...]]] = [
    ("design", DESIGN_WORDS),
    ("awareness", ("know about", "heard of", "already know", "famous", "known", "recognis", "recogniz", "aware")),
    ("budget", ("budget", "cost", "money", "afford", "spend", "pay", "price", "print run")),
    ("deadline", ("deadline", "how long", "time limit", "how much time", "when do you need", "due")),
    ("rival", ("competitor", "rival", "compared", "similar", "alternative", "others in")),
    ("dislike", ("hate", "avoid", "dislike", "can't stand", "cannot stand", "never", "red line", "off limits", "don't want", "do not want")),
    ("feel", ("feel", "emotion", "mood", "tone", "vibe", "atmosphere")),
    ("audience", ("audience", "customer", "who is it for", "who are", "target", "users", "who will", "who are we")),
    ("why", ("why", "reason", "trigger", "what changed", "why now")),
    ("history", ("history", "background", "story", "founded", "started", "who are you", "about you", "about your")),
    ("about", ("about", "piece", "project", "need", "brief", "what is", "what do you want", "goal", "objective", "success")),
]


def _classify(question: str) -> str:
    q = question.lower()
    for intent, words in INTENTS:
        if any(w in q for w in words):
            return intent
    return "about"


def _sentence(text: str) -> str:
    text = text.strip()
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text[-1] in ".!?…" else text + "."


def _minutes(m: int) -> str:
    if m < 60:
        return f"{m} minutes"
    if m < 60 * 24:
        h, rest = divmod(m, 60)
        return f"{h} hour{'s' if h != 1 else ''}" + (f" {rest} minutes" if rest else "")
    return f"{round(m / (60 * 24))} days"


def _fallback_answer(question: str, brief: dict[str, Any], rng: random.Random) -> str:
    p = brief.get("client_personality") or {}
    name = brief.get("client_name") or "us"
    project = (brief.get("project_label") or "the project").lower()
    audience = brief.get("audience") or "the people we are trying to reach"
    why = p.get("why_now") or "timing"
    values = p.get("values") or ["the work being honest"]
    likes = p.get("likes") or ["work that is specific to us"]
    dislikes = p.get("dislikes") or ["anything generic"]
    red = p.get("red_line") or "I will know it when I see it, and I will say so."
    feel = p.get("wants_audience_to_feel") or "something real"
    audience_short = audience.split(" who ")[0].split(" with ")[0]

    intent = _classify(question)

    if intent == "about":
        body = [
            f"The job is {project} for {name}, aimed at {audience}.",
            f"What is forcing it now is {why}.",
        ]
    elif intent == "audience":
        body = [f"We are trying to reach {audience}.", f"I want them to feel {feel}."]
    elif intent == "why":
        body = [f"What is forcing it now is {why}.", f"If this lands, I want people to feel {feel}."]
    elif intent == "feel":
        body = [f"I want them to feel {feel}.", f"What I care about underneath that is {values[0]}."]
    elif intent == "budget":
        body = [p.get("budget") or "Not unlimited, so spend it where it shows.", "I would rather one decision made well than five made cheaply."]
    elif intent == "deadline":
        body = [f"You have {brief.get('time_limit_text') or 'a fixed window'}, and I am not moving it.", "Decide early what the work is really for."]
    elif intent == "rival":
        body = [f"The one we are always compared to is {p.get('rival') or 'someone bigger and louder'}.", "Whatever you make, it should not be mistakable for theirs."]
    elif intent == "dislike":
        body = [f"I can't stand {dislikes[0]}.", f"Red line, plainly: {red[0].lower() + red[1:]}"]
    elif intent == "awareness":
        body = [
            "Fewer people than there should be.",
            p.get("backstory") or "We have been quietly doing the work.",
            f"That is part of why this is happening now: {why}.",
        ]
    elif intent == "history":
        body = [p.get("backstory") or f"{name} has been at this a while.", f"What we care about is {values[0]}."]
    else:  # design
        body = [
            "I am not going to design it for you, that is your job.",
            f"What I can tell you is that I respond to {likes[0]}, and I can't stand {dislikes[0]}.",
            f"And the work has to speak to {audience_short}.",
        ]

    opener = rng.choice(OPENERS.get(p.get("mood_slug") or "", [""]))
    text = " ".join(_sentence(s) for s in body if s)
    return f"{opener} {text}".strip()


# --- public entry ----------------------------------------------------------


def ask_client(
    question: str, brief: dict[str, Any], history: list[tuple[str, str]] | None = None,
    cfg: AIConfig | None = None,
) -> tuple[str, str]:
    """Returns (answer, engine_used)."""
    answer, engine, _notice = ask_client_detailed(question, brief, history, cfg)
    return answer, engine


def ask_client_detailed(
    question: str, brief: dict[str, Any], history: list[tuple[str, str]] | None = None,
    cfg: AIConfig | None = None,
) -> tuple[str, str, dict[str, Any] | None]:
    """Returns (answer, engine_used, notice). `notice` explains a fallback to rules."""
    history = history or []
    rng = random.Random(f"{brief.get('seed', 'x')}:{question}")
    if not settings.ai_enabled:
        return _fallback_answer(question, brief, rng), "rules", None
    if cfg is None or cfg.source == "server":
        answer, engine = _ask_server_ollama(question, brief, history, rng)
        return answer, engine, None

    try:
        provider = make_provider(cfg)
        msgs = _messages(question, brief, history)
        text = _clean(provider.chat_text(model=cfg.text_model, system=msgs[0]["content"], messages=msgs[1:],
                                         max_tokens=350, temperature=0.7))
        if text:
            return text, cfg.provider, None
        problem = AIError(f"{cfg.label} returned an empty answer.", "bad_output")
    except AIError as exc:
        problem = exc
        log.warning("Client Q&A via %s failed (%s)", cfg.provider, exc.kind)
    notice = {"kind": problem.kind, "message": str(problem), "fix_in_settings": problem.fix_in_settings}
    return _fallback_answer(question, brief, rng), "rules", notice


def _ask_server_ollama(
    question: str, brief: dict[str, Any], history: list[tuple[str, str]], rng: random.Random
) -> tuple[str, str]:
    """The original server-.env path, unchanged."""

    headers = {"content-type": "application/json"}
    if settings.ollama_api_key:  # only needed for hosted/proxied Ollama
        headers["authorization"] = f"Bearer {settings.ollama_api_key}"

    try:
        response = httpx.post(
            f"{settings.ollama_base_url.rstrip('/')}/api/chat",
            headers=headers,
            json={
                "model": settings.ollama_model,
                "stream": False,
                "messages": _messages(question, brief, history),
                "options": {"num_predict": 350, "temperature": 0.7, "top_p": 0.9, "num_ctx": 4096},
            },
            timeout=settings.ollama_timeout_seconds,
        )
        response.raise_for_status()
        text = _clean(response.json().get("message", {}).get("content") or "")
        if text:
            return text, "ollama"
        log.warning("Ollama returned an empty answer for model %s", settings.ollama_model)
    except httpx.HTTPStatusError as exc:
        log.warning("Ollama HTTP %s: %s", exc.response.status_code, exc.response.text[:300])
    except httpx.HTTPError as exc:
        log.warning("Ollama request failed (%s): %s", exc.__class__.__name__, exc)
    except ValueError as exc:
        log.warning("Ollama returned unreadable JSON: %s", exc)
    return _fallback_answer(question, brief, rng), "rules"
