"""The rubric: what is judged, when it applies, how much it counts, what scores mean.

Everything here is data plus small pure functions, so it can be tuned and tested
without a model. Bump RUBRIC_VERSION whenever criteria, weights or bands change:
scores are only comparable within a version.
"""

from __future__ import annotations

from dataclasses import dataclass

RUBRIC_VERSION = "2.0"
PROMPT_VERSION = "1.0"

# Inclusive score ranges: five equal 20-point bands, shown to users as 1-5.
# The model picks a band first, then a number inside it.
BANDS: list[tuple[str, int, int]] = [
    ("not_yet", 0, 19),
    ("developing", 20, 39),
    ("competent", 40, 59),
    ("strong", 60, 79),
    ("exceptional", 80, 100),
]
BAND_NAMES = [b[0] for b in BANDS]
BAND_LABELS = {
    "not_yet": "Not yet",
    "developing": "Developing",
    "competent": "Competent",
    "strong": "Strong",
    "exceptional": "Exceptional",
}

BAND_MEANING = (
    "not_yet 0-19 (1/5): fails the brief or has serious execution problems. "
    "developing 20-39 (2/5): partly meets the brief, clear weaknesses. "
    "competent 40-59 (3/5): meets the brief, solid student or junior-level work. "
    "strong 60-79 (4/5): confident and professional, few weaknesses. "
    "exceptional 80-100 (5/5): rare, distinctive and flawless."
)


def band_for(score: int) -> str:
    for name, lo, hi in BANDS:
        if lo <= score <= hi:
            return name
    return "exceptional" if score > 100 else "not_yet"


def rating_for(score: int) -> float:
    """0-100 score -> rating out of 5, one decimal (20 points = 1.0, so 52 -> 2.6)."""
    return round(max(0, min(100, score)) / 20, 1)


def band_range(name: str) -> tuple[int, int]:
    for n, lo, hi in BANDS:
        if n == name:
            return lo, hi
    raise KeyError(name)


@dataclass(frozen=True)
class Criterion:
    slug: str
    label: str
    question: str       # what the reviewer asks of the work
    weight: float       # base weight before project-type adjustment


CRITERIA: list[Criterion] = [
    Criterion("brief_interpretation", "Brief interpretation",
              "Did the designer understand and answer this specific brief: the client, audience, problem and deliverables?", 0.25),
    Criterion("creativity", "Creativity",
              "How original, surprising and well-chosen is the creative idea, as opposed to the obvious solution?", 0.22),
    Criterion("visual_execution", "Visual execution",
              "How well is the work made: image quality, colour, consistency, finish?", 0.20),
    Criterion("typography", "Typography",
              "How well are the typefaces, hierarchy, spacing and legibility handled?", 0.12),
    Criterion("composition", "Composition",
              "How well are the elements arranged: balance, hierarchy, space, focal point?", 0.13),
    Criterion("attention_to_detail", "Attention to detail",
              "How polished and intentional does it feel: alignment, edges, consistency across pieces?", 0.08),
]
CRITERIA_BY_SLUG = {c.slug: c for c in CRITERIA}

# Multipliers applied to the base weights per project type, then renormalised.
PROJECT_WEIGHT_MULTIPLIERS: dict[str, dict[str, float]] = {
    "brand-identity": {"typography": 1.6, "creativity": 1.1},
    "poster-campaign": {"composition": 1.5, "typography": 1.2},
    "album-artwork": {"creativity": 1.3, "composition": 1.2},
    "editorial": {"typography": 1.7, "composition": 1.4},
    "website": {"visual_execution": 1.2, "typography": 1.3},
    "packaging": {"visual_execution": 1.3, "typography": 1.2},
    "exhibition": {"composition": 1.4, "typography": 1.3},
    "fashion-campaign": {"composition": 1.3, "creativity": 1.2, "typography": 0.7},
    "social-campaign": {"composition": 1.2, "brief_interpretation": 1.1},
    "motion-project": {"creativity": 1.3, "typography": 0.8},
    "signage": {"typography": 1.8, "composition": 1.2},
    "menu-system": {"typography": 1.9},
    "lookbook": {"composition": 1.4, "typography": 0.8},
    "merch": {"creativity": 1.2, "visual_execution": 1.1},
}

TYPE_CONSTRAINT_SLUGS = {"two-typefaces", "one-typeface", "type-only"}


def applicable_criteria(
    project_mediums: list[str], visual_language_medium: str | None, constraint_slugs: list[str]
) -> list[str]:
    """Which criteria make sense for this brief. Typography is the only conditional one today."""
    slugs = [c.slug for c in CRITERIA]
    typographic = (
        "typography" in project_mediums
        or visual_language_medium == "typography"
        or bool(TYPE_CONSTRAINT_SLUGS & set(constraint_slugs))
    )
    if not typographic:
        slugs.remove("typography")
    return slugs


def weights_for(project_slug: str | None, applicable: list[str]) -> dict[str, float]:
    """Normalised weights over the applicable criteria only."""
    mult = PROJECT_WEIGHT_MULTIPLIERS.get(project_slug or "", {})
    raw = {s: CRITERIA_BY_SLUG[s].weight * mult.get(s, 1.0) for s in applicable}
    total = sum(raw.values()) or 1.0
    return {s: v / total for s, v in raw.items()}
