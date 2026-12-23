"""Your brief material: generate new ingredients with your own AI, and manage what was made.

Everything is scoped to the signed-in user; nobody can see or change another
user's generated material.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from app.api.deps import CurrentUser, DbSession
from app.core.config import settings
from app.models import UserCatalogTerm
from app.services.catalog import global_terms, pool_coverage, user_terms, _with_builtin_names
from app.services.llm.ratelimit import SlidingWindowLimiter
from app.services.llm.resolve import resolve_for_user
from app.services.material import jobs as jobs_mod
from app.services.material.jobs import MAX_USER_TERMS, prefs_row
from app.services.material.rules import AUTO_KINDS, SPECS

router = APIRouter(prefix="/settings/material", tags=["brief-material"])

generate_limiter = SlidingWindowLimiter(4, 600.0)  # at most 4 manual runs per 10 minutes per user
global_loader = None  # tests swap in a loader that doesn't need Postgres


class MaterialPrefsIn(BaseModel):
    auto_generate: bool


class GenerateIn(BaseModel):
    kinds: list[str] = Field(default_factory=lambda: list(AUTO_KINDS), max_length=len(SPECS))


def _ai_view(db, user) -> dict:
    cfg = resolve_for_user(db, user.id)
    out = {"available": False, "reason": None, "provider_label": cfg.label, "model": cfg.text_model,
           "source": cfg.source}
    if not settings.ai_enabled:
        out["reason"] = "AI is turned off on this server (AI_ENABLED=false)."
    elif cfg.problem is not None:
        out["reason"] = str(cfg.problem)
    else:
        out["available"] = True
    return out


def _view(db, user) -> dict:
    prefs = prefs_row(db, user.id)
    running = jobs_mod.jobs.running(user.id)
    g_active, _ = (global_loader or global_terms)(db)
    g_active = _with_builtin_names(g_active)
    rows = db.scalars(
        select(UserCatalogTerm).where(UserCatalogTerm.user_id == user.id, UserCatalogTerm.active.is_(True))
        .order_by(UserCatalogTerm.created_at.desc())
    ).all()
    u_active, _ = user_terms(db, user.id)
    coverage = pool_coverage(db, user.id, g_active + u_active, list(SPECS))
    kinds = [{
        "id": kind,
        "title": spec.title,
        "per_run": spec.per_run,
        "builtin": sum(1 for t in g_active if t.kind == kind),
        "yours": sum(1 for r in rows if r.kind == kind),
        "seen_share": round(coverage.get(kind, 0.0), 2),
        "auto": kind in AUTO_KINDS,
    } for kind, spec in SPECS.items()]
    return {
        "auto_generate": bool(prefs and prefs.auto_generate),
        "status": {
            "state": "running" if running else (prefs.status if prefs else "idle"),
            "message": None if running else (prefs.message if prefs else None),
            "added": {} if running else (prefs.added if prefs else {}),
            "trigger": prefs.trigger if prefs else None,
            "started_at": prefs.started_at.isoformat() if prefs and prefs.started_at else None,
            "finished_at": prefs.finished_at.isoformat() if prefs and prefs.finished_at else None,
        },
        "kinds": kinds,
        "terms": [{
            "id": str(r.id), "kind": r.kind, "label": r.label,
            "summary": SPECS[r.kind].summary(r.payload or {}) if r.kind in SPECS else "",
            "created_at": r.created_at.isoformat() if r.created_at else None,
        } for r in rows[:400]],
        "ai": _ai_view(db, user),
        "limits": {"max_terms": MAX_USER_TERMS, "used": len(rows)},
    }


@router.get("")
def read_material(db: DbSession, user: CurrentUser):
    return _view(db, user)


@router.put("")
def save_material_prefs(payload: MaterialPrefsIn, db: DbSession, user: CurrentUser):
    prefs = prefs_row(db, user.id, create=True)
    prefs.auto_generate = payload.auto_generate
    db.flush()
    return _view(db, user)


@router.post("/generate", status_code=status.HTTP_202_ACCEPTED)
def generate(payload: GenerateIn, db: DbSession, user: CurrentUser):
    kinds = [k for k in dict.fromkeys(payload.kinds) if k in SPECS]
    if not kinds:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Choose at least one kind of material.")
    ai = _ai_view(db, user)
    if not ai["available"]:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=ai["reason"] or "Set up your AI in Settings first.")
    if jobs_mod.jobs.running(user.id):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Already generating. It'll be done in a moment.")
    if not generate_limiter.allow(user.id):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            detail="That's a lot of generating. Wait a few minutes, then try again.")
    cfg = resolve_for_user(db, user.id)
    db.commit()  # the job uses its own session; make sure it sees everything up to now
    jobs_mod.jobs.start(user.id, cfg, kinds, "manual", global_loader=global_loader)
    return _view(db, user)


def _own_term_id(term_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(term_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Item not found.") from exc


@router.delete("/terms/{term_id}")
def delete_term(term_id: str, db: DbSession, user: CurrentUser):
    row = db.get(UserCatalogTerm, _own_term_id(term_id))
    if row is None or row.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Item not found.")
    # Switched off, not erased: briefs that already use it can still be rerolled.
    row.active = False
    db.flush()
    return _view(db, user)


@router.delete("/terms")
def delete_all_terms(db: DbSession, user: CurrentUser):
    db.execute(update(UserCatalogTerm).where(UserCatalogTerm.user_id == user.id).values(active=False))
    db.flush()
    return _view(db, user)
