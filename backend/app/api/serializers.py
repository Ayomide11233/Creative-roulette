"""ORM -> API shapes, and the engine state shape used by reroll/harder."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.generator.data import SIZES
from app.models import Brief, ChallengeSession, Project


def brief_state(brief: Brief) -> dict[str, Any]:
    """Rebuild the engine payload shape from stored rows."""
    return {
        "seed": brief.seed,
        "mode": brief.mode,
        "size": brief.size,
        "harder_steps": brief.harder_steps,
        "client_name": brief.client_name,
        "client_personality": brief.client_personality,
        "problem": brief.problem,
        "audience": brief.audience,
        "reroll_salt": brief.rerolls_remaining,
        "components": {
            c.slot: {"slug": c.term_slug, "label": c.label, "detail": c.detail, "payload": c.payload}
            for c in brief.components
        },
        "constraints": [
            {"slug": c.term_slug, "label": c.term_slug.replace("-", " ").title(), "text": c.text, "tier": c.tier}
            for c in brief.constraints
        ],
        "deliverables": [{"label": d.label, "detail": d.detail or ""} for d in brief.deliverables],
    }


def brief_out(brief: Brief, *, reveal: bool | None = None) -> dict[str, Any]:
    if reveal is None:
        reveal = (not brief.blind) or brief.accepted
    size = SIZES.get(brief.size, SIZES["standard"])
    payload = {
        "id": str(brief.id),
        "mode": brief.mode,
        "size": brief.size,
        "size_label": size["label"],
        "size_range": size["range"],
        "difficulty": brief.difficulty,
        "harder_steps": brief.harder_steps,
        "rerolls_remaining": brief.rerolls_remaining,
        "time_limit_minutes": brief.time_limit_minutes,
        "blind": brief.blind,
        "accepted": brief.accepted,
        "created_at": brief.created_at.isoformat(),
        "constraint_count": len(brief.constraints),
    }
    if brief.blind and not reveal:
        payload["hidden"] = True
        payload["components"] = {}
        return payload
    payload.update(
        {
            "seed": brief.seed,
            "headline": brief.headline,
            "components": {
                c.slot: {
                    "slug": c.term_slug,
                    "label": c.label,
                    "detail": c.detail,
                    "reroll_count": c.reroll_count,
                }
                for c in brief.components
            },
            "client_name": brief.client_name,
            "client_personality": brief.client_personality,
            "problem": brief.problem,
            "audience": brief.audience,
            "constraints": [
                {
                    "id": str(c.id),
                    "slug": c.term_slug,
                    "text": c.text,
                    "tier": c.tier,
                    "added_by_harder": c.added_by_harder,
                }
                for c in brief.constraints
            ],
            "deliverables": [
                {"id": str(d.id), "label": d.label, "detail": d.detail, "position": d.position}
                for d in brief.deliverables
            ],
        }
    )
    return payload


def session_out(session: ChallengeSession) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    remaining = int((session.ends_at - now).total_seconds())
    if session.status == "paused" and session.paused_at:
        remaining = int((session.ends_at - session.paused_at).total_seconds())
    if session.status in {"submitted", "expired", "abandoned"}:
        remaining = 0
    return {
        "id": str(session.id),
        "brief_id": str(session.brief_id),
        "status": session.status,
        "started_at": session.started_at.isoformat(),
        "ends_at": session.ends_at.isoformat(),
        "paused_at": session.paused_at.isoformat() if session.paused_at else None,
        "ended_at": session.ended_at.isoformat() if session.ended_at else None,
        "pause_count": session.pause_count,
        "seconds_remaining": max(0, remaining),
        "end_reason": session.end_reason,
        "server_time": now.isoformat(),
    }


def public_project_out(project: Project) -> dict[str, Any]:
    """What a published case study shows to anyone. Private parts of the reflection (the
    satisfaction rating, the constraint note) stay with the owner."""
    data = project_out(project)
    if data.get("reflection"):
        data["reflection"] = {k: data["reflection"][k] for k in ("difficult", "would_change")}
    return data


def project_out(project: Project, *, include_brief: bool = True) -> dict[str, Any]:
    entry = project.portfolio_entry
    data = {
        "id": str(project.id),
        "title": project.title,
        "slug": project.slug,
        "description": project.description,
        "concept": project.concept,
        "inspiration": project.inspiration,
        "status": project.status,
        "minutes_spent": project.minutes_spent,
        "created_at": project.created_at.isoformat(),
        "is_public": bool(entry and entry.published),
        "public_slug": entry.slug if entry else None,
        "headline": entry.headline if entry else None,
        "submissions": [
            {
                "id": str(s.id),
                "url": s.url,
                "filename": s.filename,
                "content_type": s.content_type,
                "byte_size": s.byte_size,
            }
            for s in project.submissions
        ],
        "reflection": (
            {
                "difficult": project.reflection.difficult,
                "would_change": project.reflection.would_change,
                "constraint_that_helped": project.reflection.constraint_that_helped,
                "satisfaction": project.reflection.satisfaction,
            }
            if project.reflection
            else None
        ),
    }
    if include_brief and project.brief:
        data["brief"] = brief_out(project.brief)
    return data
