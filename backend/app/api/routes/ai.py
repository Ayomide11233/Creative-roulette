"""AI sits beside the work, never inside it: it plays the client, it doesn't design."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, OptionalUser
from app.generator.data import SIZES
from app.models import AIInteraction, Brief
from app.schemas import ClientQuestionIn
from app.services.ai import MAX_HISTORY, ask_client_detailed, client_qa_status
from app.services.llm.resolve import resolve_for_user, server_config

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/status")
def ai_status(db: DbSession, user: OptionalUser):
    """Signed in: the status of *your* AI. Signed out: the server's default AI."""
    cfg = resolve_for_user(db, user.id) if user else server_config()
    return client_qa_status(cfg)


def _minutes_text(m: int) -> str:
    if m < 60:
        return f"{m} minutes"
    if m < 60 * 24:
        return f"{m // 60} hours" if m % 60 == 0 else f"{m // 60}h {m % 60}m"
    return f"{round(m / (60 * 24))} days"


def _brief_context(brief: Brief) -> dict:
    comps = {c.slot: c for c in brief.components}

    def label(slot: str) -> str | None:
        return comps[slot].label if slot in comps else None

    return {
        "seed": brief.seed,
        "client_name": brief.client_name,
        "client_label": label("client"),
        "location_label": label("location"),
        "location_texture": comps["location"].detail if "location" in comps else None,
        "industry_label": label("industry"),
        "project_label": label("project"),
        "mood_label": label("mood"),
        "visual_language_label": label("visual_language"),
        "energy_label": label("energy"),
        "era_label": label("era"),
        "size_label": SIZES.get(brief.size, {}).get("label"),
        "time_limit_text": _minutes_text(brief.time_limit_minutes),
        "client_personality": brief.client_personality,
        "problem": brief.problem,
        "audience": brief.audience,
        "constraints": [c.text for c in brief.constraints],
        "deliverables": [d.label for d in brief.deliverables],
    }


@router.post("/briefs/{brief_id}/ask-client")
def ask(brief_id: str, payload: ClientQuestionIn, db: DbSession, user: CurrentUser):
    brief = db.get(Brief, brief_id)
    if not brief or str(brief.user_id) != str(user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Brief not found.")
    if brief.blind and not brief.accepted:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="This brief is sealed until you start the challenge.")

    prior = db.scalars(
        select(AIInteraction)
        .where(
            AIInteraction.brief_id == brief.id,
            AIInteraction.user_id == user.id,
            AIInteraction.kind == "client_qa",
        )
        .order_by(AIInteraction.created_at.desc())
        .limit(MAX_HISTORY)
    ).all()
    history = [(row.question, row.answer) for row in reversed(prior)]

    cfg = resolve_for_user(db, user.id)
    answer, engine, notice = ask_client_detailed(payload.question, _brief_context(brief), history, cfg)
    db.add(
        AIInteraction(
            user_id=user.id, brief_id=brief.id, kind="client_qa",
            question=payload.question, answer=answer, engine=engine,
        )
    )
    return {"answer": answer, "engine": engine, "client_name": brief.client_name, "notice": notice}
