"""JSON schemas sent to the model, and strict validators for what comes back.

Schemas are deliberately flat and small: small local vision models fail on deep
or clever structures. The validators are the real contract. They repair what is
safely repairable (a score outside its band, a missing check) and raise
ReviewSchemaError, with a message precise enough to use as a retry hint, for
anything else.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.services.review.rubric import BAND_NAMES, band_for, band_range

CONFIDENCES = ["low", "medium", "high"]
CONSTRAINT_STATUSES = ["met", "violated", "unclear"]
DELIVERABLE_STATUSES = ["present", "partial", "missing", "unclear"]

TEXT_LIMIT = 500
ITEM_LIMIT = 320
MAX_ITEMS = 4


class ReviewSchemaError(ValueError):
    """Model output didn't satisfy the contract. The message is safe to feed back as a hint."""


def _s(value: Any, limit: int = TEXT_LIMIT) -> str:
    return " ".join(str(value if value is not None else "").split())[:limit]


def _obj(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ReviewSchemaError("The answer must be a JSON object.")
    return data


# --- observe ---------------------------------------------------------------

OBSERVE_FIELDS = ["kind", "summary", "layout", "colours", "visible_text", "typefaces", "details"]


def observe_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {f: {"type": "string"} for f in OBSERVE_FIELDS},
        "required": OBSERVE_FIELDS,
    }


def validate_observation(data: Any) -> dict[str, str]:
    d = _obj(data)
    out = {f: _s(d.get(f)) for f in OBSERVE_FIELDS}
    if not out["summary"]:
        raise ReviewSchemaError("'summary' is empty. Describe what is visible in the image.")
    return out


# --- checklist -------------------------------------------------------------


def checks_schema() -> dict[str, Any]:
    def item(statuses: list[str]) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "id": {"type": "integer"},
                "status": {"type": "string", "enum": statuses},
                "evidence": {"type": "string"},
            },
            "required": ["id", "status", "evidence"],
        }

    return {
        "type": "object",
        "properties": {
            "constraints": {"type": "array", "items": item(CONSTRAINT_STATUSES)},
            "deliverables": {"type": "array", "items": item(DELIVERABLE_STATUSES)},
        },
        "required": ["constraints", "deliverables"],
    }


def _validate_check_list(raw: Any, n: int, statuses: list[str], names: list[str]) -> list[dict[str, Any]]:
    seen: dict[int, dict[str, Any]] = {}
    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, dict):
            continue
        try:
            idx = int(entry.get("id"))
        except (TypeError, ValueError):
            continue
        status = _s(entry.get("status")).lower()
        if 1 <= idx <= n and status in statuses and idx not in seen:
            seen[idx] = {"status": status, "evidence": _s(entry.get("evidence"), ITEM_LIMIT)}
    out = []
    for i in range(1, n + 1):
        found = seen.get(i, {"status": "unclear", "evidence": "The reviewer did not assess this."})
        out.append({"id": i, "item": names[i - 1], **found})
    return out


def validate_checks(
    data: Any, constraints: list[str], deliverables: list[str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    d = _obj(data)
    return (
        _validate_check_list(d.get("constraints"), len(constraints), CONSTRAINT_STATUSES, constraints),
        _validate_check_list(d.get("deliverables"), len(deliverables), DELIVERABLE_STATUSES, deliverables),
    )


# --- judge -----------------------------------------------------------------


def judge_schema(applicable: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "criteria": {
                "type": "array",
                "minItems": len(applicable),
                "items": {
                    "type": "object",
                    "properties": {
                        "criterion": {"type": "string", "enum": applicable},
                        "evidence": {"type": "string"},
                        "band": {"type": "string", "enum": BAND_NAMES},
                        "score": {"type": "integer"},
                        "confidence": {"type": "string", "enum": CONFIDENCES},
                        "comment": {"type": "string"},
                    },
                    "required": ["criterion", "evidence", "band", "score", "confidence", "comment"],
                },
            },
            "strengths": {"type": "array", "items": {"type": "string"}},
            "improvements": {"type": "array", "items": {"type": "string"}},
            "suggestions": {"type": "array", "items": {"type": "string"}},
            "verdict": {"type": "string"},
            "confidence": {"type": "string", "enum": CONFIDENCES},
        },
        "required": ["criteria", "strengths", "improvements", "suggestions", "verdict", "confidence"],
    }


@dataclass
class JudgedCriterion:
    criterion: str
    score: int
    band: str
    confidence: str
    evidence: str
    comment: str
    model_score: int | None = None
    repaired: str | None = None      # note when the validator changed something


@dataclass
class Judgement:
    criteria: dict[str, JudgedCriterion] = field(default_factory=dict)
    strengths: list[str] = field(default_factory=list)
    improvements: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    verdict: str = ""
    confidence: str = "medium"


def _items(raw: Any, name: str) -> list[str]:
    if isinstance(raw, str):
        raw = [raw]
    items = [_s(x, ITEM_LIMIT) for x in raw] if isinstance(raw, list) else []
    items = [i for i in items if i][:MAX_ITEMS]
    if not items:
        raise ReviewSchemaError(f"'{name}' needs at least one specific item.")
    return items


def validate_judgement(data: Any, applicable: list[str]) -> Judgement:
    d = _obj(data)
    raw_criteria = d.get("criteria")
    if not isinstance(raw_criteria, list):
        raise ReviewSchemaError("'criteria' must be a list with one entry per criterion.")

    judged: dict[str, JudgedCriterion] = {}
    for entry in raw_criteria:
        if not isinstance(entry, dict):
            continue
        slug = _s(entry.get("criterion")).lower()
        if slug not in applicable or slug in judged:
            continue
        try:
            score = int(round(float(entry.get("score"))))
        except (TypeError, ValueError):
            raise ReviewSchemaError(f"The score for '{slug}' must be a whole number from 0 to 100.")
        model_score = score
        score = max(0, min(100, score))
        band = _s(entry.get("band")).lower()
        repaired = None
        if band in BAND_NAMES:
            lo, hi = band_range(band)
            if not lo <= score <= hi:
                score = max(lo, min(hi, score))
                repaired = f"score {model_score} was outside the '{band}' band and was moved to {score}"
        else:
            band = band_for(score)
            repaired = f"band was missing or invalid; set to '{band}' from the score"
        confidence = _s(entry.get("confidence")).lower()
        judged[slug] = JudgedCriterion(
            criterion=slug,
            score=score,
            band=band,
            confidence=confidence if confidence in CONFIDENCES else "low",
            evidence=_s(entry.get("evidence")),
            comment=_s(entry.get("comment")),
            model_score=model_score,
            repaired=repaired,
        )

    missing = [s for s in applicable if s not in judged]
    if missing:
        raise ReviewSchemaError("Missing criteria: " + ", ".join(missing) + ". Score every listed criterion once.")

    verdict = _s(d.get("verdict"), 700)
    if len(verdict) < 15:
        raise ReviewSchemaError("'verdict' needs a short overall creative director's verdict (2-3 sentences).")

    confidence = _s(d.get("confidence")).lower()
    return Judgement(
        criteria=judged,
        strengths=_items(d.get("strengths"), "strengths"),
        improvements=_items(d.get("improvements"), "improvements"),
        suggestions=_items(d.get("suggestions"), "suggestions"),
        verdict=verdict,
        confidence=confidence if confidence in CONFIDENCES else "medium",
    )
