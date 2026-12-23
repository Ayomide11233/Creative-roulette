from collections import defaultdict

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import DbSession, OptionalUser
from app.generator.data import SIZES
from app.generator.engine import MODE_RULES, REROLLABLE_SLOTS
from app.models import TaxonomyTerm, UserCatalogTerm

router = APIRouter(prefix="/taxonomy", tags=["taxonomy"])

# Kinds the CUSTOM mode is allowed to pin.
SELECTABLE = ["industry", "client_type", "project", "location", "mood", "visual_language", "era"]


@router.get("")
def taxonomy(db: DbSession, user: OptionalUser):
    """The catalog. Signed in, it includes your own generated material (private to you)."""
    rows = list(db.scalars(
        select(TaxonomyTerm).where(TaxonomyTerm.active.is_(True)).order_by(TaxonomyTerm.label)
    ).all())
    if user is not None:
        rows += db.scalars(
            select(UserCatalogTerm).where(UserCatalogTerm.user_id == user.id, UserCatalogTerm.active.is_(True))
        ).all()
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in sorted(rows, key=lambda r: r.label.lower()):
        grouped[row.kind].append({"slug": row.slug, "label": row.label})
    return {
        "kinds": {k: v for k, v in grouped.items() if k in SELECTABLE},
        "counts": {k: len(v) for k, v in grouped.items()},
        "sizes": [
            {"slug": k, "label": v["label"], "range": v["range"], "minutes": v["minutes"]}
            for k, v in SIZES.items()
        ],
        "modes": list(MODE_RULES.keys()),
        "rerollable_slots": REROLLABLE_SLOTS,
    }
