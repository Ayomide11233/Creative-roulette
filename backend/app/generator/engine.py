"""The brief engine.

Curated randomness: every slot is chosen against compatibility rules derived from
the taxonomy payloads, so a brief is surprising but internally coherent. The goal
is unexpected, not meaningless.

The engine is pure — it takes a catalog and a seeded RNG and returns plain data.
Persistence, auth and HTTP live elsewhere.
"""

from __future__ import annotations

import random
import secrets
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from app.generator.data import (
    AUDIENCE_TEMPLATES,
    HEADLINES,
    INDUSTRY_WORDS,
    NAME_WORDS,
    NAME_WORDS_2,
    PROBLEM_TEMPLATES,
    SIZES,
)

SLOTS = [
    "industry",
    "client",
    "location",
    "project",
    "audience",
    "mood",
    "visual_language",
    "energy",
    "era",
]

REROLLABLE_SLOTS = [
    "client",
    "location",
    "project",
    "audience",
    "mood",
    "visual_language",
    "constraint",
    "deliverables",
]

MODE_RULES = {
    "roulette": {"extra_constraints": 0, "coherence": "strict", "blind": False},
    "custom": {"extra_constraints": 0, "coherence": "strict", "blind": False},
    "quick_fire": {"extra_constraints": 0, "coherence": "strict", "blind": False, "force_size": "quick"},
    "no_mercy": {"extra_constraints": 3, "coherence": "strict", "blind": False},
    "blind": {"extra_constraints": 0, "coherence": "strict", "blind": True},
    "yazo": {"extra_constraints": 1, "coherence": "loose", "blind": False},
}

BASE_CONSTRAINTS_BY_SIZE = {"quick": 2, "standard": 3, "deep": 4}


@dataclass(frozen=True)
class Term:
    kind: str
    slug: str
    label: str
    payload: dict[str, Any] = field(default_factory=dict)
    weight: float = 10  # fractional after freshness weighting

    def as_component(self, detail: str | None = None) -> dict[str, Any]:
        return {
            "slug": self.slug,
            "label": self.label,
            "detail": detail,
            "payload": self.payload,
        }


class Catalog:
    """Grouped taxonomy terms, loaded from the database.

    `retired` terms are never picked, but can still be looked up by slug, so a brief
    made with a term that was later switched off or deleted can still be rerolled.
    """

    def __init__(self, terms: Iterable[Term], retired: Iterable[Term] = ()):
        self._by_kind: dict[str, list[Term]] = {}
        for term in terms:
            self._by_kind.setdefault(term.kind, []).append(term)
        self._retired: dict[tuple[str, str], Term] = {(t.kind, t.slug): t for t in retired}

    def kind(self, kind: str) -> list[Term]:
        return list(self._by_kind.get(kind, []))

    def get(self, kind: str, slug: str) -> Term | None:
        for term in self._by_kind.get(kind, []):
            if term.slug == slug:
                return term
        return self._retired.get((kind, slug))

    @property
    def kinds(self) -> list[str]:
        return sorted(self._by_kind)


class GenerationError(RuntimeError):
    pass


def _weighted_pick(
    rng: random.Random,
    candidates: list[Term],
    score: Callable[[Term], float],
    exclude: set[str] | None = None,
    allow_fallback: bool = True,
) -> Term:
    exclude = exclude or set()
    pool = [t for t in candidates if t.slug not in exclude]
    if not pool:
        pool = list(candidates)
    scored = [(t, score(t) * max(t.weight, 0.05)) for t in pool]  # fractional weights = freshness penalties
    viable = [(t, s) for t, s in scored if s > 0]
    if not viable:
        if not allow_fallback:
            raise GenerationError("no compatible candidate")
        viable = [(t, 1.0) for t, _ in scored]
    total = sum(s for _, s in viable)
    roll = rng.uniform(0, total)
    upto = 0.0
    for term, s in viable:
        upto += s
        if roll <= upto:
            return term
    return viable[-1][0]


# --- individual slot rules -------------------------------------------------


def pick_industry(cat: Catalog, rng: random.Random, exclude: set[str] | None = None) -> Term:
    return _weighted_pick(rng, cat.kind("industry"), lambda t: 1.0, exclude)


def pick_client(cat: Catalog, rng: random.Random, industry: Term, loose: bool, exclude=None) -> Term:
    def score(t: Term) -> float:
        industries = t.payload.get("industries", [])
        if industry.slug in industries:
            return 3.0
        return 0.35 if loose else 0.0

    return _weighted_pick(rng, cat.kind("client_type"), score, exclude)


def pick_project(
    cat: Catalog, rng: random.Random, industry: Term, client: Term, size: str, loose: bool, exclude=None
) -> Term:
    preferred = client.payload.get("projects", [])

    def score(t: Term) -> float:
        if size not in t.payload.get("sizes", ["standard"]):
            return 0.0
        s = 0.0
        if t.slug in preferred:
            s += 3.0
        if industry.slug in t.payload.get("industries", []):
            s += 2.0
        if s == 0.0 and loose:
            s = 0.4
        return s

    return _weighted_pick(rng, cat.kind("project"), score, exclude)


def pick_location(cat: Catalog, rng: random.Random, industry: Term, exclude=None) -> Term:
    def score(t: Term) -> float:
        # A location outside the obvious circuit is allowed, just rarer.
        return 3.0 if industry.slug in t.payload.get("industries", []) else 0.8

    return _weighted_pick(rng, cat.kind("location"), score, exclude)


def pick_mood(cat: Catalog, rng: random.Random, client: Term, project: Term, exclude=None) -> Term:
    tone = client.payload.get("tone", [])
    project_mediums = set(project.payload.get("mediums", []))

    def score(t: Term) -> float:
        s = 0.5
        if t.slug in tone:
            s += 3.0
        if project_mediums & set(t.payload.get("mediums", [])):
            s += 1.0
        return s

    return _weighted_pick(rng, cat.kind("mood"), score, exclude)


def pick_visual_language(
    cat: Catalog, rng: random.Random, mood: Term, project: Term, industry: Term, exclude=None
) -> Term:
    project_mediums = set(project.payload.get("mediums", []))
    industry_mediums = set(industry.payload.get("mediums", []))

    def score(t: Term) -> float:
        s = 0.0
        if mood.slug in t.payload.get("moods", []):
            s += 3.0
        medium = t.payload.get("medium")
        if medium in project_mediums:
            s += 2.0
        elif medium in industry_mediums:
            s += 1.0
        return s

    return _weighted_pick(rng, cat.kind("visual_language"), score, exclude)


def pick_audience(cat: Catalog, rng: random.Random, industry: Term, location: Term, exclude=None) -> Term:
    def score(t: Term) -> float:
        return 3.0 if industry.slug in t.payload.get("industries", []) else 0.5

    return _weighted_pick(rng, cat.kind("audience_template"), score, exclude)


def render_audience(template: Term, industry: Term, location: Term, rng: random.Random) -> str:
    text = template.payload.get("template", "people in {location}")
    return text.format(
        location=location.label,
        industry_word=INDUSTRY_WORDS.get(industry.slug, industry.label.lower()),
        age=rng.choice(["Twenty-something", "Late-twenties", "Thirty-something", "Young"]),
    )


# --- constraints -----------------------------------------------------------


def _constraint_conflicts(candidate: Term, chosen: list[Term], visual_language: Term, project: Term) -> bool:
    chosen_slugs = {c.slug for c in chosen}
    payload = candidate.payload

    if candidate.slug in chosen_slugs:
        return True
    if set(payload.get("conflicts", [])) & chosen_slugs:
        return True
    for c in chosen:
        if candidate.slug in c.payload.get("conflicts", []):
            return True

    vl_medium = visual_language.payload.get("medium")
    # Don't ban the medium the creative direction is built on.
    if payload.get("blocks_medium") and payload["blocks_medium"] == vl_medium:
        return True
    # Don't demand a medium the direction rules out.
    required = payload.get("requires_medium")
    if required and required != vl_medium and required not in project.payload.get("mediums", []):
        return True
    return False


def pick_constraints(
    cat: Catalog,
    rng: random.Random,
    count: int,
    visual_language: Term,
    project: Term,
    already: list[Term] | None = None,
    min_tier: int = 1,
    max_tier: int = 2,
) -> list[Term]:
    chosen = list(already or [])
    pool = cat.kind("constraint")
    attempts = 0
    while len(chosen) - len(already or []) < count and attempts < 200:
        attempts += 1
        tier_pool = [
            t for t in pool
            if min_tier <= int(t.payload.get("tier", 1)) <= max_tier
            and not _constraint_conflicts(t, chosen, visual_language, project)
        ]
        if not tier_pool:
            if max_tier < 4:
                max_tier += 1
                continue
            break
        chosen.append(_weighted_pick(rng, tier_pool, lambda t: 1.0))
    return chosen


def next_harder_constraint(
    cat: Catalog, rng: random.Random, current: list[Term], visual_language: Term, project: Term, step: int
) -> Term | None:
    """MAKE IT HARDER adds; it never replaces."""
    target_tier = min(1 + step, 4)
    for tier in (target_tier, target_tier + 1, target_tier - 1, 4, 3, 2, 1):
        if tier < 1 or tier > 4:
            continue
        pool = [
            t for t in cat.kind("constraint")
            if int(t.payload.get("tier", 1)) == tier
            and not _constraint_conflicts(t, current, visual_language, project)
        ]
        if pool:
            return _weighted_pick(rng, pool, lambda t: 1.0)
    return None


# --- copy ------------------------------------------------------------------

# Optional richer client detail. Everything here is first person so it reads
# naturally whether it is quoted by the rule-based voice or fed to the model.
SPEECH_STYLES = {
    "raw": "Short, blunt sentences. Says the uncomfortable part first. Never apologises.",
    "elegant": "Measured and understated. Complete sentences, no slang, never gushes.",
    "spiritual": "Talks about feeling and intention before format. Slightly oblique, always sincere.",
    "rebellious": "Contrarian and quick. Pushes back on the question before answering it.",
    "quiet": "Slow, precise, sparing. Says less than they know.",
    "energetic": "Fast, enthusiastic, jumps between thoughts but lands every one.",
    "experimental": "Curious and a little elliptical. Answers with a provocation as often as a fact.",
    "warm": "Generous and chatty. Over-explains kindly and wants you to succeed.",
    "clinical": "Precise and structured. Gives reasons, not feelings.",
}

CLIENT_LIKES = [
    "work that looks made by one person, not a committee",
    "things that reward a second look",
    "confidence over polish",
    "a visible risk taken on purpose",
    "specific over generic, every time",
]
CLIENT_DISLIKES = [
    "anything that could belong to a competitor",
    "trend-chasing dressed up as strategy",
    "decoration with no reason behind it",
    "being told what we are supposed to feel",
    "safe choices defended as taste",
]
CLIENT_BUDGETS = [
    "Tight. Every spend has to show.",
    "Modest, but we will spend where it counts.",
    "More than we admit, less than you would like.",
    "Fixed, and not up for negotiation.",
]
CLIENT_BACKSTORIES = [
    "We started with a few people and a strong opinion about how this category gets it wrong.",
    "We have been at it for years and are still treated like the new kid.",
    "We grew by word of mouth and never had to explain ourselves until now.",
    "We were small on purpose, and that stopped being an advantage.",
]
CLIENT_RIVALS = [
    "a bigger name in the same city that everyone assumes is the default",
    "a newer outfit that copied our early look",
    "the loudest name in the category, whom we refuse to imitate",
]



def make_client_name(client: Term, rng: random.Random, cat: Catalog | None = None) -> str:
    """Fill the client type's name pattern. Name words come from the catalog when it has
    any (so they can grow and be freshness-weighted), else from the built-in list."""
    pattern = rng.choice(client.payload.get("names", ["{word}"]))
    words = cat.kind("name_word") if cat is not None else []
    word = _weighted_pick(rng, words, lambda t: 1.0).label if words else rng.choice(NAME_WORDS)
    try:
        return pattern.format(word=word, word2=rng.choice(NAME_WORDS_2)).title()
    except (KeyError, IndexError, ValueError):  # a malformed pattern must never break a spin
        return word.title()


def make_personality(client: Term, mood: Term, location: Term, rng: random.Random) -> dict[str, Any]:
    values = client.payload.get("values", [])
    needs = client.payload.get("needs", ["a piece of work that finally looks like them"])
    voices = {
        "raw": "Blunt. Sends three-word replies and one very long voice note.",
        "elegant": "Understated. Will not say the word 'pop'.",
        "spiritual": "Talks about feeling before format. Distrusts deadlines.",
        "rebellious": "Contrarian. Rejects the first thing you show on principle.",
        "quiet": "Slow to answer, precise when they do. Hates being sold to.",
        "energetic": "Answers at 1am. Changes their mind twice, then backs you.",
        "experimental": "Wants to be surprised more than reassured.",
        "warm": "Generous, over-shares, will feed you.",
        "clinical": "Asks for the reasoning before the visual.",
    }
    return {
        "voice": voices.get(mood.slug, "Direct, impatient, specific."),
        "values": rng.sample(values, k=min(2, len(values))) if values else [],
        "wants_audience_to_feel": rng.choice(
            ["seen", "let in on something", "slightly unsettled", "at home", "early to something", "trusted"]
        ),
        "why_now": rng.choice(needs),
        "red_line": rng.choice(
            [
                "Will walk if it looks like a template.",
                "Will not approve anything that could belong to a competitor.",
                "Hates stock photography and says so often.",
                "Refuses to be described as 'premium'.",
                "Does not want their own face anywhere in it.",
            ]
        ),
        "context": location.payload.get("texture", ""),
        # Added after launch. Older stored briefs lack these; every reader must default.
        "mood_slug": mood.slug,
        "speech": SPEECH_STYLES.get(mood.slug, "Direct and specific."),
        "likes": rng.sample(CLIENT_LIKES, k=2),
        "dislikes": rng.sample(CLIENT_DISLIKES, k=2),
        "budget": rng.choice(CLIENT_BUDGETS),
        "backstory": rng.choice(CLIENT_BACKSTORIES),
        "rival": rng.choice(CLIENT_RIVALS),
    }


def make_problem(
    rng: random.Random, client_name: str, project: Term, location: Term, audience_text: str
) -> str:
    template = rng.choice(PROBLEM_TEMPLATES)["payload"]["template"]
    audience_short = audience_text.split(" who ")[0].split(" with ")[0]
    return template.format(
        client=client_name,
        project_lower=project.label.lower(),
        location=location.label,
        audience_short=audience_short,
    )


def deliverables_for(project: Term, size: str, rng: random.Random) -> list[dict[str, str]]:
    count = SIZES[size]["deliverable_count"]
    items = project.payload.get("deliverables", [])[:]
    return items[:count]


def difficulty_score(size: str, constraint_count: int, harder_steps: int) -> int:
    base = {"quick": 1, "standard": 2, "deep": 3}[size]
    return min(10, base + max(0, constraint_count - 2) + harder_steps)


# --- top level -------------------------------------------------------------


def spin(
    cat: Catalog,
    size: str = "standard",
    mode: str = "roulette",
    seed: str | None = None,
    locked: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Generate one complete, coherent brief.

    `locked` lets CUSTOM mode pin specific slugs (e.g. {"industry": "music"}).
    """
    if size not in SIZES:
        raise GenerationError(f"unknown size: {size}")
    rules = MODE_RULES.get(mode, MODE_RULES["roulette"])
    if rules.get("force_size"):
        size = rules["force_size"]
    loose = rules["coherence"] == "loose"
    locked = locked or {}
    seed = seed or secrets.token_hex(8)
    rng = random.Random(seed)

    def locked_term(slot: str, kind: str) -> Term | None:
        slug = locked.get(slot)
        return cat.get(kind, slug) if slug else None

    industry = locked_term("industry", "industry") or pick_industry(cat, rng)
    client = locked_term("client", "client_type") or pick_client(cat, rng, industry, loose)
    project = locked_term("project", "project") or pick_project(cat, rng, industry, client, size, loose)
    location = locked_term("location", "location") or pick_location(cat, rng, industry)
    mood = locked_term("mood", "mood") or pick_mood(cat, rng, client, project)
    visual_language = locked_term("visual_language", "visual_language") or pick_visual_language(
        cat, rng, mood, project, industry
    )
    energy = locked_term("energy", "energy") or _weighted_pick(rng, cat.kind("energy"), lambda t: 1.0)
    era = locked_term("era", "era") or _weighted_pick(rng, cat.kind("era"), lambda t: 1.0)
    audience_term = locked_term("audience", "audience_template") or pick_audience(cat, rng, industry, location)
    audience_text = render_audience(audience_term, industry, location, rng)

    count = BASE_CONSTRAINTS_BY_SIZE[size] + rules["extra_constraints"]
    constraints = pick_constraints(cat, rng, count, visual_language, project)

    client_name = make_client_name(client, rng, cat)
    personality = make_personality(client, mood, location, rng)
    problem = make_problem(rng, client_name, project, location, audience_text)

    return {
        "seed": seed,
        "mode": mode,
        "size": size,
        "blind": bool(rules["blind"]),
        "time_limit_minutes": SIZES[size]["minutes"],
        "client_name": client_name,
        "client_personality": personality,
        "problem": problem,
        "audience": audience_text,
        "headline": rng.choice(HEADLINES),
        "difficulty": difficulty_score(size, len(constraints), 0),
        "components": {
            "industry": industry.as_component(),
            "client": client.as_component(detail=client_name),
            "location": location.as_component(detail=location.payload.get("texture")),
            "project": project.as_component(),
            "audience": audience_term.as_component(detail=audience_text),
            "mood": mood.as_component(),
            "visual_language": visual_language.as_component(),
            "energy": energy.as_component(),
            "era": era.as_component(),
        },
        "constraints": [
            {"slug": c.slug, "label": c.label, "text": c.payload.get("text", c.label), "tier": int(c.payload.get("tier", 1))}
            for c in constraints
        ],
        "deliverables": deliverables_for(project, size, rng),
    }
