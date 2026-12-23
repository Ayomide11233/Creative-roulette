import logging
import random
from datetime import timedelta

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.api.serializers import brief_out, brief_state, session_out
from app.core.config import settings
from app.db.base import utcnow
from app.generator.engine import GenerationError, difficulty_score, next_harder_constraint, spin
from app.generator.reroll import reroll as reroll_component
from app.models import Brief, BriefComponent, BriefConstraint, ChallengeSession, Deliverable
from app.schemas import RerollIn, SpinIn
from app.services.catalog import load_catalog_for_user
from app.services.material.jobs import maybe_auto_generate

log = logging.getLogger("cbr.briefs")

router = APIRouter(prefix="/briefs", tags=["briefs"])

SLOT_ORDER = [
    "client", "industry", "location", "project", "audience",
    "mood", "visual_language", "energy", "era",
]


def _get_brief(db, user, brief_id) -> Brief:
    brief = db.get(Brief, brief_id)
    if not brief or str(brief.user_id) != str(user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Brief not found.")
    return brief


def _write_components(db, brief: Brief, components: dict) -> None:
    for slot, data in components.items():
        existing = next((c for c in brief.components if c.slot == slot), None)
        if existing:
            existing.term_slug = data["slug"]
            existing.label = data["label"]
            existing.detail = data.get("detail")
            existing.payload = data.get("payload", {})
            existing.reroll_count += 1
        else:
            db.add(
                BriefComponent(
                    brief_id=brief.id,
                    slot=slot,
                    term_slug=data["slug"],
                    label=data["label"],
                    detail=data.get("detail"),
                    payload=data.get("payload", {}),
                    position=SLOT_ORDER.index(slot) if slot in SLOT_ORDER else 99,
                )
            )


def _write_constraints(db, brief: Brief, constraints: list[dict]) -> None:
    for row in list(brief.constraints):
        db.delete(row)
    db.flush()
    for i, c in enumerate(constraints):
        db.add(
            BriefConstraint(
                brief_id=brief.id, term_slug=c["slug"], text=c["text"], tier=c.get("tier", 1),
                position=i, added_by_harder=c.get("added_by_harder", False),
            )
        )


def _write_deliverables(db, brief: Brief, deliverables: list[dict]) -> None:
    for row in list(brief.deliverables):
        db.delete(row)
    db.flush()
    for i, d in enumerate(deliverables):
        db.add(Deliverable(brief_id=brief.id, label=d["label"], detail=d.get("detail"), position=i))


@router.post("/spin", status_code=status.HTTP_201_CREATED)
def spin_brief(payload: SpinIn, db: DbSession, user: CurrentUser):
    # Built-in + your own generated material, weighted away from what you saw recently.
    catalog = load_catalog_for_user(db, user.id)
    try:
        result = spin(catalog, size=payload.size, mode=payload.mode, seed=payload.seed, locked=payload.locked)
    except GenerationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    brief = Brief(
        user_id=user.id,
        mode=result["mode"],
        size=result["size"],
        seed=result["seed"],
        client_name=result["client_name"],
        client_personality=result["client_personality"],
        problem=result["problem"],
        audience=result["audience"],
        headline=result["headline"],
        time_limit_minutes=result["time_limit_minutes"],
        difficulty=result["difficulty"],
        rerolls_remaining=settings.default_rerolls,
        blind=result["blind"],
    )
    db.add(brief)
    db.flush()
    _write_components(db, brief, result["components"])
    _write_constraints(db, brief, result["constraints"])
    _write_deliverables(db, brief, result["deliverables"])
    db.flush()
    db.refresh(brief)
    try:
        maybe_auto_generate(db, user.id)  # tops up brief material in the background if switched on
    except Exception:  # never let a top-up check break a spin
        log.exception("Auto material check failed")
    return brief_out(brief)


@router.get("/{brief_id}")
def get_brief(brief_id: str, db: DbSession, user: CurrentUser):
    brief = _get_brief(db, user, brief_id)
    return brief_out(brief)


@router.get("")
def list_briefs(db: DbSession, user: CurrentUser, limit: int = 20):
    briefs = db.scalars(
        select(Brief).where(Brief.user_id == user.id).order_by(Brief.created_at.desc()).limit(min(limit, 50))
    ).all()
    return [brief_out(b) for b in briefs]


@router.post("/{brief_id}/reroll")
def reroll_slot(brief_id: str, payload: RerollIn, db: DbSession, user: CurrentUser):
    brief = _get_brief(db, user, brief_id)
    if brief.accepted:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="The challenge has started. Rerolls are closed.")
    if brief.rerolls_remaining <= 0:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="No rerolls left. Work with what you have.")

    catalog = load_catalog_for_user(db, user.id)
    try:
        patch = reroll_component(catalog, brief_state(brief), payload.slot)
    except GenerationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    if patch.get("components"):
        _write_components(db, brief, patch["components"])
    if patch.get("constraints") is not None:
        _write_constraints(db, brief, patch["constraints"])
    if patch.get("deliverables") is not None:
        _write_deliverables(db, brief, patch["deliverables"])
    for key in ("client_name", "client_personality", "problem", "audience", "difficulty"):
        if key in patch and patch[key] is not None:
            setattr(brief, key, patch[key])
    brief.rerolls_remaining -= 1
    db.flush()
    db.refresh(brief)
    return {"brief": brief_out(brief), "changed": list(patch.get("components", {}).keys()) or [payload.slot]}


@router.post("/{brief_id}/harder")
def make_harder(brief_id: str, db: DbSession, user: CurrentUser):
    brief = _get_brief(db, user, brief_id)
    if brief.accepted:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="The challenge has started. The brief is locked.")
    if brief.harder_steps >= settings.max_harder_steps:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="This brief is as hard as it gets.")

    catalog = load_catalog_for_user(db, user.id)
    state = brief_state(brief)
    project = catalog.get("project", state["components"]["project"]["slug"])
    visual_language = catalog.get("visual_language", state["components"]["visual_language"]["slug"])
    current = [catalog.get("constraint", c["slug"]) for c in state["constraints"]]
    current = [c for c in current if c is not None]

    addition = next_harder_constraint(
        catalog,
        random.Random(f"{brief.seed}:harder:{brief.harder_steps}"),
        current, visual_language, project, brief.harder_steps + 1,
    )
    if addition is None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="No constraint left that still makes sense here.")

    db.add(
        BriefConstraint(
            brief_id=brief.id,
            term_slug=addition.slug,
            text=addition.payload.get("text", addition.label),
            tier=int(addition.payload.get("tier", 1)),
            position=len(current),
            added_by_harder=True,
        )
    )
    brief.harder_steps += 1
    brief.difficulty = difficulty_score(brief.size, len(current) + 1, brief.harder_steps)
    db.flush()
    db.refresh(brief)
    body: dict = {"brief": brief_out(brief)}
    if (not brief.blind) or brief.accepted:
        body["added"] = {"slug": addition.slug, "text": addition.payload.get("text")}
    return body


@router.post("/{brief_id}/accept", status_code=status.HTTP_201_CREATED)
def accept_brief(brief_id: str, db: DbSession, user: CurrentUser):
    brief = _get_brief(db, user, brief_id)
    existing = db.scalar(
        select(ChallengeSession).where(
            ChallengeSession.brief_id == brief.id,
            ChallengeSession.status.in_(["running", "paused"]),
        )
    )
    if existing:
        return {"session": session_out(existing), "brief": brief_out(brief)}

    now = utcnow()
    session = ChallengeSession(
        brief_id=brief.id,
        user_id=user.id,
        status="running",
        started_at=now,
        ends_at=now + timedelta(minutes=brief.time_limit_minutes),
    )
    brief.accepted = True
    db.add(session)
    db.flush()
    db.refresh(brief)
    return {"session": session_out(session), "brief": brief_out(brief)}
