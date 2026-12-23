"""Create tables and seed the taxonomy.

Idempotent: run it on every deploy. Terms are upserted by (kind, slug), so
editing `app/generator/data.py` updates the catalog without dropping user data.
Terms added directly in the database are left alone.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.generator import data
from app.models import TaxonomyTerm

SEED_MAP = {
    "industry": data.INDUSTRIES,
    "client_type": data.CLIENT_TYPES,
    "location": data.LOCATIONS,
    "project": data.PROJECTS,
    "mood": data.MOODS,
    "visual_language": data.VISUAL_LANGUAGES,
    "energy": data.ENERGIES,
    "era": data.ERAS,
    "constraint": data.CONSTRAINTS,
    "audience_template": data.AUDIENCE_TEMPLATES,
    "problem_template": data.PROBLEM_TEMPLATES,
    # Brand words used in client names ("ATELIER {word}"). Kept in the catalog so the
    # freshness weighting and users' own generated names can work on them.
    "name_word": [{"slug": w.lower(), "label": w} for w in data.NAME_WORDS],
}


def seed_taxonomy(db: Session) -> int:
    touched = 0
    for kind, items in SEED_MAP.items():
        for item in items:
            slug = item["slug"]
            payload = item.get("payload", {})
            existing = db.scalar(
                select(TaxonomyTerm).where(TaxonomyTerm.kind == kind, TaxonomyTerm.slug == slug)
            )
            if existing:
                existing.label = item["label"]
                existing.payload = payload
            else:
                db.add(
                    TaxonomyTerm(
                        kind=kind,
                        slug=slug,
                        label=item["label"],
                        payload=payload,
                        weight=item.get("weight", 10),
                    )
                )
            touched += 1
    db.commit()
    return touched


def init() -> None:
    import app.models  # noqa: F401  - register every table, including newer ones

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        count = seed_taxonomy(db)
    print(f"Database ready. {count} taxonomy terms seeded.")


if __name__ == "__main__":
    init()
