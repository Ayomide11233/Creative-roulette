"""The strict clock. The server decides when time is up."""

from datetime import timedelta

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.api.serializers import brief_out, session_out
from app.db.base import utcnow
from app.models import ChallengeSession

router = APIRouter(prefix="/challenges", tags=["challenges"])

MAX_PAUSES = 2
ACTIVE = {"running", "paused"}


def enforce_clock(db, session: ChallengeSession) -> ChallengeSession:
    """Expire a session whose time ran out, whenever we next look at it."""
    if session.status == "running" and utcnow() >= session.ends_at:
        session.status = "expired"
        session.ended_at = session.ends_at
        session.end_reason = "time_expired"
        db.flush()
    return session


def get_session(db, user, session_id) -> ChallengeSession:
    session = db.get(ChallengeSession, session_id)
    if not session or str(session.user_id) != str(user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Challenge not found.")
    return enforce_clock(db, session)


@router.get("/active")
def active(db: DbSession, user: CurrentUser):
    sessions = db.scalars(
        select(ChallengeSession)
        .where(ChallengeSession.user_id == user.id, ChallengeSession.status.in_(list(ACTIVE)))
        .order_by(ChallengeSession.started_at.desc())
    ).all()
    for s in sessions:
        enforce_clock(db, s)
    live = [s for s in sessions if s.status in ACTIVE]
    if not live:
        return None
    return {"session": session_out(live[0]), "brief": brief_out(live[0].brief)}


@router.get("/{session_id}")
def read(session_id: str, db: DbSession, user: CurrentUser):
    session = get_session(db, user, session_id)
    return {"session": session_out(session), "brief": brief_out(session.brief)}


@router.post("/{session_id}/pause")
def pause(session_id: str, db: DbSession, user: CurrentUser):
    session = get_session(db, user, session_id)
    if session.status != "running":
        raise HTTPException(status.HTTP_409_CONFLICT, detail="This challenge isn't running.")
    if session.pause_count >= MAX_PAUSES:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail=f"You've used both pauses. The clock stays on."
        )
    session.status = "paused"
    session.paused_at = utcnow()
    session.pause_count += 1
    db.flush()
    return session_out(session)


@router.post("/{session_id}/resume")
def resume(session_id: str, db: DbSession, user: CurrentUser):
    session = get_session(db, user, session_id)
    if session.status != "paused" or not session.paused_at:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="This challenge isn't paused.")
    elapsed = int((utcnow() - session.paused_at).total_seconds())
    session.paused_seconds += elapsed
    session.ends_at = session.ends_at + timedelta(seconds=elapsed)
    session.paused_at = None
    session.status = "running"
    db.flush()
    return session_out(session)


@router.post("/{session_id}/finish")
def finish_early(session_id: str, db: DbSession, user: CurrentUser):
    """Stops the clock and opens submission. Nothing is recorded until they submit."""
    session = get_session(db, user, session_id)
    if session.status not in ACTIVE:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="This challenge is already over.")
    now = utcnow()
    session.status = "expired"
    session.ends_at = now
    session.ended_at = now
    session.end_reason = "finished_early"
    db.flush()
    return session_out(session)
