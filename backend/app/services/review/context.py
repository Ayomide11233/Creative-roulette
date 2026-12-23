"""What the reviewer is told about the brief, as plain data (no ORM, no DB)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.services.review.rubric import applicable_criteria

CONCEPT_LIMIT = 800


@dataclass
class ReviewContext:
    client_name: str
    client_type: str
    location: str
    project_label: str
    project_slug: str | None
    problem: str
    audience: str
    mood: str
    visual_language: str
    energy: str
    era: str
    size_label: str
    constraints: list[dict[str, str]]       # [{"slug", "text"}]
    deliverables: list[str]
    project_mediums: list[str] = field(default_factory=list)
    visual_language_medium: str | None = None
    concept: str = ""                       # the designer's own claim; never evidence
    submitted_after_deadline: bool = False

    @property
    def applicable(self) -> list[str]:
        return applicable_criteria(
            self.project_mediums, self.visual_language_medium, [c["slug"] for c in self.constraints]
        )

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ReviewContext":
        return cls(
            client_name=d.get("client_name", "the client"),
            client_type=d.get("client_type", ""),
            location=d.get("location", ""),
            project_label=d.get("project_label", "project"),
            project_slug=d.get("project_slug"),
            problem=d.get("problem", ""),
            audience=d.get("audience", ""),
            mood=d.get("mood", ""),
            visual_language=d.get("visual_language", ""),
            energy=d.get("energy", ""),
            era=d.get("era", ""),
            size_label=d.get("size_label", ""),
            constraints=[
                c if isinstance(c, dict) else {"slug": "", "text": str(c)} for c in d.get("constraints", [])
            ],
            deliverables=[str(x) for x in d.get("deliverables", [])],
            project_mediums=list(d.get("project_mediums", [])),
            visual_language_medium=d.get("visual_language_medium"),
            concept=(d.get("concept") or "")[:CONCEPT_LIMIT],
            submitted_after_deadline=bool(d.get("submitted_after_deadline", False)),
        )


def context_from_project(project: Any) -> ReviewContext:
    """Build a context from an ORM Project (duck-typed so tests need no database)."""
    brief = project.brief
    comps = {c.slot: c for c in brief.components}

    def label(slot: str) -> str:
        return comps[slot].label if slot in comps else ""

    project_payload = comps["project"].payload if "project" in comps else {}
    vl_payload = comps["visual_language"].payload if "visual_language" in comps else {}

    return ReviewContext(
        client_name=brief.client_name,
        client_type=label("client"),
        location=label("location"),
        project_label=label("project"),
        project_slug=comps["project"].term_slug if "project" in comps else None,
        problem=brief.problem,
        audience=brief.audience,
        mood=label("mood"),
        visual_language=label("visual_language"),
        energy=label("energy"),
        era=label("era"),
        size_label=brief.size,
        constraints=[{"slug": c.term_slug, "text": c.text} for c in brief.constraints],
        deliverables=[d.label for d in brief.deliverables],
        project_mediums=list((project_payload or {}).get("mediums", [])),
        visual_language_medium=(vl_payload or {}).get("medium"),
        concept=(project.concept or "")[:CONCEPT_LIMIT],
        submitted_after_deadline=project.status == "expired",
    )
