"""What each kind of brief material looks like, and the checks AI output must pass.

The engine's coherence comes from tags in each term's payload (which industries a
city suits, which medium a constraint bans, which constraints contradict...). AI
output is only accepted when every tag refers to something that really exists in
the catalog, so generated material slots into spins and rerolls exactly like the
built-in material. Anything that doesn't fit is dropped, never "repaired" by guessing.
"""

from __future__ import annotations

import re
import secrets
import string
from dataclasses import dataclass, field
from typing import Any, Callable

from slugify import slugify

from app.generator.data import SIZES
from app.generator.engine import Term

MEDIUMS = ["geometry", "illustration", "motion", "photography", "texture", "typography"]
AUDIENCE_FIELDS = {"age", "industry_word", "location"}
NAME_FIELDS = {"word", "word2"}


class Reject(ValueError):
    """Why one generated item was not accepted."""


@dataclass
class Vocab:
    """What the AI may refer to, taken from the user's current catalog."""

    industries: list[str]
    moods: list[str]
    projects: list[str]
    constraints: list[str]
    labels: dict[str, set[str]] = field(default_factory=dict)  # kind -> lower-cased labels already in use

    @classmethod
    def from_terms(cls, terms: list[Term]) -> "Vocab":
        def slugs(kind: str) -> list[str]:
            return sorted({t.slug for t in terms if t.kind == kind})

        labels: dict[str, set[str]] = {}
        for t in terms:
            labels.setdefault(t.kind, set()).add(t.label.strip().lower())
        return cls(slugs("industry"), slugs("mood"), slugs("project"), slugs("constraint"), labels)


@dataclass(frozen=True)
class KindSpec:
    kind: str
    title: str             # shown in Settings
    per_run: int           # how many to ask for in one generation
    brief: str             # what the AI is asked to invent
    item_schema: dict[str, Any]
    validate: Callable[[dict, Vocab], tuple[str, dict]]  # -> (label, payload)
    summary: Callable[[dict], str]


# --- helpers -------------------------------------------------------------------


def _text(d: dict, key: str, lo: int, hi: int, what: str) -> str:
    value = d.get(key)
    if not isinstance(value, str):
        raise Reject(f"{what} is missing")
    value = " ".join(value.split())
    if not lo <= len(value) <= hi:
        raise Reject(f"{what} must be {lo}-{hi} characters")
    return value


def _tags(d: dict, key: str, allowed: list[str], minimum: int, what: str) -> list[str]:
    raw = d.get(key) or []
    if isinstance(raw, str):
        raw = [raw]
    picked = []
    for item in raw:
        if isinstance(item, str):
            s = item.strip().lower()
            if s in allowed and s not in picked:
                picked.append(s)
    if len(picked) < minimum:
        raise Reject(f"needs at least {minimum} known {what}")
    return picked


def _strings(d: dict, key: str, lo: int, hi: int, max_len: int) -> list[str]:
    raw = d.get(key) or []
    out = [" ".join(x.split()) for x in raw if isinstance(x, str) and 2 <= len(x.strip()) <= max_len]
    if len(out) < lo:
        raise Reject(f"needs at least {lo} {key}")
    return out[:hi]


def _fields(template: str) -> set[str]:
    try:
        return {name for _, name, _, _ in string.Formatter().parse(template) if name is not None}
    except ValueError as exc:
        raise Reject("has broken {placeholders}") from exc


def _arr(item: dict, n: int | None = None) -> dict:
    schema: dict[str, Any] = {"type": "array", "items": item}
    return schema


S = {"type": "string"}
SA = _arr(S)


# --- per kind validators -----------------------------------------------------------


def v_location(d: dict, v: Vocab) -> tuple[str, dict]:
    label = _text(d, "label", 2, 40, "city name")
    return label, {
        "industries": _tags(d, "industries", v.industries, 1, "industries"),
        "texture": _text(d, "texture", 8, 120, "texture line"),
    }


def v_name_word(d: dict, v: Vocab) -> tuple[str, dict]:
    word = _text(d, "label", 3, 12, "name word").upper()
    if not re.fullmatch(r"[^\W\d_]{3,12}", word):
        raise Reject("must be one word, letters only")
    return word, {}


_BRIEF_VERBS = re.compile(r"^(design|create|make|develop|produce|build|craft|draw)\b", re.I)
_SIZE_PREFIX = re.compile(r"^(quick|standard|deep|tier\s*\d)\b\s*[:\-]", re.I)


def v_client_type(d: dict, v: Vocab) -> tuple[str, dict]:
    label = _text(d, "label", 3, 60, "client type")
    if label.isupper() or label.lower().startswith("u-") or len(label.split()) < 2:
        raise Reject("must describe a kind of client (e.g. 'Independent record label'), not a company name")
    label = label[0].upper() + label[1:]
    names = []
    for pattern in d.get("names") or []:
        if not isinstance(pattern, str) or not 3 <= len(pattern) <= 40:
            continue
        fields = _fields(pattern)
        if fields and fields <= NAME_FIELDS:
            names.append(pattern.strip())
    if not names:
        raise Reject("needs name patterns using {word}")
    scale = d.get("scale") if d.get("scale") in ("small", "medium", "large") else "small"
    return label, {
        "industries": _tags(d, "industries", v.industries, 1, "industries"),
        "scale": scale,
        "tone": _tags(d, "tone", v.moods, 1, "moods"),
        "projects": _tags(d, "projects", v.projects, 1, "projects"),
        "names": names[:4],
        "values": _strings(d, "values", 2, 4, 80),
        "needs": _strings(d, "needs", 1, 3, 110),
    }


def v_constraint(d: dict, v: Vocab) -> tuple[str, dict]:
    label = _text(d, "label", 3, 32, "constraint name")
    if ":" in label or _SIZE_PREFIX.match(label):
        raise Reject("name must be a short title, no prefixes")
    try:
        tier = max(1, min(4, int(d.get("tier", 2))))
    except (TypeError, ValueError):
        tier = 2
    payload: dict[str, Any] = {
        "tier": tier,
        "text": _constraint_text(d),
        "conflicts": _tags(d, "conflicts", v.constraints, 0, "constraints"),
    }
    blocks = (d.get("blocks_medium") or "").strip().lower() if isinstance(d.get("blocks_medium"), str) else ""
    requires = (d.get("requires_medium") or "").strip().lower() if isinstance(d.get("requires_medium"), str) else ""
    if blocks in MEDIUMS:
        payload["blocks_medium"] = blocks
    if requires in MEDIUMS and requires != blocks:
        payload["requires_medium"] = requires
    return label, payload


def _constraint_text(d: dict) -> str:
    text = _text(d, "text", 10, 130, "constraint text")
    if _BRIEF_VERBS.match(text):
        raise Reject("must be a rule for the work, not a new project brief")
    return text


def v_project(d: dict, v: Vocab) -> tuple[str, dict]:
    label = _text(d, "label", 3, 50, "project name")
    sizes = _tags(d, "sizes", list(SIZES), 1, "sizes")
    deliverables = []
    for item in d.get("deliverables") or []:
        if isinstance(item, dict) and isinstance(item.get("label"), str) and 3 <= len(item["label"].strip()) <= 60:
            detail = item.get("detail") if isinstance(item.get("detail"), str) else ""
            deliverables.append({"label": " ".join(item["label"].split()), "detail": " ".join(detail.split())[:140]})
    need = max(SIZES[s]["deliverable_count"] for s in sizes)
    if len(deliverables) < need:
        raise Reject(f"needs at least {need} deliverables for its sizes")
    return label, {
        "industries": _tags(d, "industries", v.industries, 1, "industries"),
        "mediums": _tags(d, "mediums", MEDIUMS, 1, "mediums"),
        "sizes": sizes,
        "deliverables": deliverables[:6],
    }


def v_mood(d: dict, v: Vocab) -> tuple[str, dict]:
    label = _text(d, "label", 3, 30, "mood")
    return label, {"mediums": _tags(d, "mediums", MEDIUMS, 1, "mediums"), "avoid_mediums": []}


def v_visual_language(d: dict, v: Vocab) -> tuple[str, dict]:
    label = _text(d, "label", 3, 50, "visual language")
    medium = (d.get("medium") or "").strip().lower() if isinstance(d.get("medium"), str) else ""
    if medium not in MEDIUMS:
        raise Reject("needs one known medium")
    return label, {"medium": medium, "moods": _tags(d, "moods", v.moods, 1, "moods")}


def v_audience(d: dict, v: Vocab) -> tuple[str, dict]:
    label = _text(d, "label", 2, 30, "audience name")
    template = _text(d, "template", 20, 200, "audience sentence")
    fields = _fields(template)
    if "location" not in fields or not fields <= AUDIENCE_FIELDS:
        raise Reject("sentence must use {location} and only {age}, {industry_word}, {location}")
    try:
        template.format(age="Young", industry_word="music", location="Lagos")
    except (KeyError, IndexError, ValueError) as exc:
        raise Reject("sentence doesn't fill in correctly") from exc
    return label, {"industries": _tags(d, "industries", v.industries, 1, "industries"), "template": template}


def v_label_only(lo: int, hi: int, what: str):
    def check(d: dict, v: Vocab) -> tuple[str, dict]:
        return _text(d, "label", lo, hi, what), {}

    return check


def _obj(props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required}


SPECS: dict[str, KindSpec] = {s.kind: s for s in [
    KindSpec("location", "Cities", 4,
             "real cities anywhere in the world that are NOT already in the list, each with a one-line texture "
             "that captures how the place feels to work in",
             _obj({"label": S, "texture": S, "industries": SA}, ["label", "texture", "industries"]),
             v_location, lambda p: p.get("texture", "")),
    KindSpec("client_type", "Client types", 3,
             "kinds of clients who commission design work. The label is a KIND of client in sentence case (see the "
             "examples), never a company name. Put possible company "
             "names in `names` as patterns using {word} (a brand word) or {word2} (a surname), e.g. "
             "\"{word} RECORDS\" or \"STUDIO {word2}\"",
             _obj({"label": S, "industries": SA, "scale": S, "tone": SA, "projects": SA, "names": SA,
                   "values": SA, "needs": SA},
                  ["label", "industries", "tone", "projects", "names", "values", "needs"]),
             v_client_type, lambda p: ", ".join(p.get("industries", []))),
    KindSpec("name_word", "Client names", 12,
             "short, evocative single brand words in CAPITALS (like ODEON, KESTREL, SALT) used to name fictional "
             "clients. Mix languages and cultures. No real brand names",
             _obj({"label": S}, ["label"]),
             v_name_word, lambda p: ""),
    KindSpec("constraint", "Constraints", 4,
             "creative constraints: each is ONE short rule that limits HOW the work is made (colour, type, image, "
             "format, process), in the style of the examples. The label is a 2-4 word title. The "
             "text is one or two short sentences, under 130 characters. It must NOT describe a project or a client "
             "(never start with Design/Create/Make). Tier 1 is gentle, 4 is brutal",
             _obj({"label": S, "text": S, "tier": {"type": "integer"}, "conflicts": SA,
                   "blocks_medium": S, "requires_medium": S}, ["label", "text", "tier"]),
             v_constraint, lambda p: p.get("text", "")),
    KindSpec("project", "Projects", 2,
             "types of design projects a client could commission, each with a list of concrete deliverables",
             _obj({"label": S, "industries": SA, "mediums": SA, "sizes": SA,
                   "deliverables": _arr(_obj({"label": S, "detail": S}, ["label", "detail"]))},
                  ["label", "industries", "mediums", "sizes", "deliverables"]),
             v_project, lambda p: f"{len(p.get('deliverables', []))} deliverables · {', '.join(p.get('sizes', []))}"),
    KindSpec("mood", "Moods", 2,
             "single-word or two-word moods or attitudes a piece of design work can have",
             _obj({"label": S, "mediums": SA}, ["label", "mediums"]),
             v_mood, lambda p: ", ".join(p.get("mediums", []))),
    KindSpec("visual_language", "Visual languages", 3,
             "visual languages / art directions a designer could work in, each built on one main medium",
             _obj({"label": S, "medium": S, "moods": SA}, ["label", "medium", "moods"]),
             v_visual_language, lambda p: p.get("medium", "")),
    KindSpec("audience_template", "Audiences", 3,
             "audience descriptions as one sentence template using {location}, and optionally {age} (an age word "
             "like Twenty-something) and {industry_word} (like music or fashion)",
             _obj({"label": S, "template": S, "industries": SA}, ["label", "template", "industries"]),
             v_audience, lambda p: p.get("template", "")),
    KindSpec("era", "Reference eras", 2,
             "reference eras or periods to borrow from, e.g. \"1920s Bauhaus\" or \"Y2K\"",
             _obj({"label": S}, ["label"]), v_label_only(3, 40, "era"), lambda p: ""),
    KindSpec("energy", "Energies", 2,
             "energy arcs written as two words with an arrow, e.g. \"Calm → urgent\"",
             _obj({"label": S}, ["label"]), v_label_only(3, 40, "energy"), lambda p: ""),
]}

# Kinds an automatic top-up refreshes (the ones people notice repeating first).
AUTO_KINDS = ["location", "client_type", "name_word", "constraint"]


def batch_schema(spec: KindSpec) -> dict[str, Any]:
    return _obj({"items": _arr(spec.item_schema)}, ["items"])


def new_slug(label: str) -> str:
    """Prefixed and suffixed so it can never collide with a built-in term."""
    base = slugify(label, max_length=60) or "item"
    return f"u-{base}-{secrets.token_hex(2)}"


@dataclass
class Accepted:
    kind: str
    slug: str
    label: str
    payload: dict


def accept_items(spec: KindSpec, items: Any, vocab: Vocab) -> tuple[list[Accepted], list[str]]:
    """Validate a batch: returns the accepted terms and a short reason for each rejection."""
    accepted: list[Accepted] = []
    rejected: list[str] = []
    seen = set(vocab.labels.get(spec.kind, set()))
    for raw in items if isinstance(items, list) else []:
        if not isinstance(raw, dict):
            rejected.append("not an object")
            continue
        try:
            label, payload = spec.validate(raw, vocab)
        except Reject as exc:
            rejected.append(f"{str(raw.get('label', '?'))[:40]}: {exc}")
            continue
        if label.lower() in seen:
            rejected.append(f"{label}: already exists")
            continue
        seen.add(label.lower())
        accepted.append(Accepted(spec.kind, new_slug(label), label, payload))
    return accepted, rejected
