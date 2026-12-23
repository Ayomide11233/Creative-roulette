from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser, DbSession
from app.services import stats as stats_service
from app.services.review.practice import suggestion_for
from app.services.review.queries import load_review_rows
from app.services.review.trends import compute_review_stats

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/overview")
def overview(db: DbSession, user: CurrentUser):
    return stats_service.overview(db, user.id)


@router.get("/reviews")
def review_stats(db: DbSession, user: CurrentUser):
    """Trends across the user's AI reviews, plus a suggested practice round for their weakest area."""
    stats = compute_review_stats(load_review_rows(db, user.id))
    weakest = stats["weakest"]
    stats["practice"] = suggestion_for(weakest["criterion"], weakest["reliable_average"]) if weakest else None
    return stats


@router.get("/practice")
def practice(db: DbSession, user: CurrentUser, criterion: str | None = None):
    """A Custom-spin setup for one criterion (defaults to the user's weakest)."""
    if criterion is None:
        weakest = compute_review_stats(load_review_rows(db, user.id))["weakest"]
        if weakest is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No clear weakest area yet. Get a few more reviews.")
        criterion = weakest["criterion"]
        average = weakest["reliable_average"]
    else:
        average = None
    suggestion = suggestion_for(criterion, average)
    if suggestion is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Unknown criterion.")
    return suggestion
