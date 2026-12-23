from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import DbSession
from app.api.serializers import public_project_out
from app.models import PortfolioEntry, Project, User

router = APIRouter(prefix="/portfolio", tags=["portfolio"])


@router.get("/{handle}")
def public_portfolio(handle: str, db: DbSession):
    user = db.scalar(select(User).where(User.handle == handle.lower()))
    if not user or not user.portfolio_public:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No portfolio here.")
    entries = db.scalars(
        select(PortfolioEntry)
        .where(PortfolioEntry.user_id == user.id, PortfolioEntry.published.is_(True))
        .order_by(PortfolioEntry.published_at.desc())
    ).all()
    return {
        "handle": user.handle,
        "display_name": user.display_name,
        "projects": [public_project_out(e.project) for e in entries],
    }


@router.get("/{handle}/{slug}")
def public_case_study(handle: str, slug: str, db: DbSession):
    user = db.scalar(select(User).where(User.handle == handle.lower()))
    if not user or not user.portfolio_public:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No portfolio here.")
    entry = db.scalar(
        select(PortfolioEntry).where(
            PortfolioEntry.user_id == user.id,
            PortfolioEntry.slug == slug,
            PortfolioEntry.published.is_(True),
        )
    )
    if not entry:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="This case study isn't public.")
    return {
        "handle": user.handle,
        "display_name": user.display_name,
        "project": public_project_out(entry.project),
    }
