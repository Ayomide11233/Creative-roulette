"""All arithmetic and guard rails live here, in plain code, so they are testable
and a model can't talk its way into a number.

The model supplies per-criterion judgements. This module applies the brief's
hard facts (violated constraints, missing deliverables), enforces the evidence
rule for high scores, and computes weights, the overall score, band and confidence.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.services.review.rubric import band_for, weights_for
from app.services.review.schemas import Judgement

CAP_ONE_VIOLATION = 55
CAP_TWO_VIOLATIONS = 45
HIGH_SCORE = 80
MIN_EVIDENCE_FOR_HIGH = 25
MIN_DELIVERABLE_MULTIPLIER = 0.6


@dataclass
class CriterionResult:
    criterion: str
    score: int
    model_score: int | None
    band: str
    weight: float
    confidence: str
    evidence: str
    comment: str


@dataclass
class ScoreResult:
    overall: int
    band: str
    confidence: str
    criteria: list[CriterionResult]
    adjustments: list[dict[str, Any]] = field(default_factory=list)


def _adjust(
    criteria: dict[str, CriterionResult], slug: str, new: int, reason: str, log: list[dict[str, Any]]
) -> None:
    c = criteria.get(slug)
    if c is None or new >= c.score:
        return
    log.append({"criterion": slug, "from": c.score, "to": new, "reason": reason})
    c.score = new
    c.band = band_for(new)


def compute_scores(
    judgement: Judgement,
    applicable: list[str],
    project_slug: str | None,
    constraint_checks: list[dict[str, Any]],
    deliverable_checks: list[dict[str, Any]],
    typography_text_seen: bool = True,
) -> ScoreResult:
    weights = weights_for(project_slug, applicable)
    criteria: dict[str, CriterionResult] = {}
    for slug in applicable:
        j = judgement.criteria[slug]
        criteria[slug] = CriterionResult(
            criterion=slug, score=j.score, model_score=j.model_score, band=band_for(j.score),
            weight=round(weights[slug], 4), confidence=j.confidence, evidence=j.evidence, comment=j.comment,
        )
    log: list[dict[str, Any]] = []

    # 1. Evidence rule: a score above 80 must be backed by something concrete.
    for slug, c in criteria.items():
        if c.score > HIGH_SCORE and len(c.evidence.strip()) < MIN_EVIDENCE_FOR_HIGH:
            _adjust(criteria, slug, HIGH_SCORE, "Scores above 80 need concrete evidence; none was given.", log)

    # 2. Violated constraints cap Brief interpretation.
    violated = sum(1 for c in constraint_checks if c["status"] == "violated")
    if violated:
        cap = CAP_TWO_VIOLATIONS if violated >= 2 else CAP_ONE_VIOLATION
        _adjust(criteria, "brief_interpretation", cap,
                f"{violated} constraint{'s' if violated != 1 else ''} violated.", log)

    # 3. Missing or partial deliverables reduce Brief interpretation proportionally.
    if deliverable_checks:
        points = {"present": 1.0, "partial": 0.5, "missing": 0.0}
        judged = [c for c in deliverable_checks if c["status"] in points]
        if judged:
            completeness = sum(points[c["status"]] for c in judged) / len(judged)
            if completeness < 1.0:
                multiplier = MIN_DELIVERABLE_MULTIPLIER + (1 - MIN_DELIVERABLE_MULTIPLIER) * completeness
                current = criteria["brief_interpretation"].score
                _adjust(criteria, "brief_interpretation", int(round(current * multiplier)),
                        f"Deliverables {round(completeness * 100)}% complete.", log)

    # 4. Typography cannot be judged with confidence if no text could be read.
    if "typography" in criteria and not typography_text_seen:
        criteria["typography"].confidence = "low"

    overall = int(round(sum(c.weight * c.score for c in criteria.values())))
    overall = max(0, min(100, overall))

    confs = [c.confidence for c in criteria.values()]
    low = confs.count("low")
    if judgement.confidence == "low" or low * 2 >= len(confs):
        confidence = "low"
    elif judgement.confidence == "high" and low == 0 and all(x == "high" for x in confs):
        confidence = "high"
    else:
        confidence = "medium"

    ordered = [criteria[s] for s in applicable]
    return ScoreResult(overall=overall, band=band_for(overall), confidence=confidence, criteria=ordered, adjustments=log)
