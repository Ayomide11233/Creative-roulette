"""Load the catalog the engine spins from.

For a signed-in user that is: the shared seeded catalog (taxonomy_terms), plus the
material they generated with their own AI (user_catalog_terms, private to them),
with everything they saw in their recent briefs made rarer, so the same city,
client name or constraint doesn't keep coming back.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.generator.data import NAME_WORDS
from app.generator.engine import Catalog, Term
from app.models import Brief, TaxonomyTerm, UserCatalogTerm

RECENT_BRIEFS = 15        # how far back freshness looks
COVERAGE_BRIEFS = 30      # how far back "have I seen most of this?" looks

# Brief slots -> catalog kinds.
SLOT_KIND = {
    "industry": "industry",
    "client": "client_type",
    "location": "location",
    "project": "project",
    "audience": "audience_template",
    "mood": "mood",
    "visual_language": "visual_language",
    "energy": "energy",
    "era": "era",
}

TermLoader = Callable[[Session], tuple[list[Term], list[Term]]]


def _term(row) -> Term:
    return Term(kind=row.kind, slug=row.slug, label=row.label, payload=row.payload or {}, weight=row.weight)


def load_catalog(db: Session) -> Catalog:
    """The shared catalog only (signed-out uses and old callers)."""
    active, retired = global_terms(db)
    return Catalog(_with_builtin_names(active), retired)


def global_terms(db: Session) -> tuple[list[Term], list[Term]]:
    rows = db.scalars(select(TaxonomyTerm)).all()
    return [_term(r) for r in rows if r.active], [_term(r) for r in rows if not r.active]


def user_terms(db: Session, user_id) -> tuple[list[Term], list[Term]]:
    rows = db.scalars(select(UserCatalogTerm).where(UserCatalogTerm.user_id == user_id)).all()
    return [_term(r) for r in rows if r.active], [_term(r) for r in rows if not r.active]


def _with_builtin_names(terms: list[Term]) -> list[Term]:
    """Databases seeded before name words moved into the catalog still get them."""
    if any(t.kind == "name_word" for t in terms):
        return terms
    return terms + [Term(kind="name_word", slug=w.lower(), label=w) for w in NAME_WORDS]


def _key(term: Term) -> tuple[str, str]:
    # Name words are matched by the word itself, since that is what shows up in client names.
    return (term.kind, term.label.lower() if term.kind == "name_word" else term.slug)


def recent_usage(db: Session, user_id, limit: int = RECENT_BRIEFS) -> dict[tuple[str, str], int]:
    """(kind, slug-or-word) -> how many briefs ago it was last seen (0 = the latest brief)."""
    briefs = db.scalars(
        select(Brief).where(Brief.user_id == user_id).order_by(Brief.created_at.desc()).limit(limit)
    ).all()
    seen: dict[tuple[str, str], int] = {}
    for rank, brief in enumerate(briefs):
        for comp in brief.components:
            kind = SLOT_KIND.get(comp.slot)
            if kind:
                seen.setdefault((kind, comp.term_slug), rank)
        for con in brief.constraints:
            seen.setdefault(("constraint", con.term_slug), rank)
        for word in re.findall(r"[^\W\d_]+", brief.client_name or ""):
            seen.setdefault(("name_word", word.lower()), rank)
    return seen


def freshness_multiplier(rank: int | None) -> float:
    """Seen in the last 3 briefs: very unlikely. Last 8: unlikely. Last 15: a bit less likely."""
    if rank is None:
        return 1.0
    if rank < 3:
        return 0.08
    if rank < 8:
        return 0.3
    return 0.6


def freshen(terms: list[Term], usage: dict[tuple[str, str], int]) -> list[Term]:
    return [
        replace(t, weight=t.weight * freshness_multiplier(usage.get(_key(t)))) if _key(t) in usage else t
        for t in terms
    ]


def load_catalog_for_user(db: Session, user_id, global_loader: TermLoader | None = None) -> Catalog:
    """Shared catalog + this user's own material, weighted away from what they saw recently."""
    g_active, g_retired = (global_loader or global_terms)(db)
    u_active, u_retired = user_terms(db, user_id)
    active = _with_builtin_names(g_active) + u_active
    return Catalog(freshen(active, recent_usage(db, user_id)), g_retired + u_retired)


def pool_coverage(db: Session, user_id, active: list[Term], kinds: list[str]) -> dict[str, float]:
    """For each kind, the share of the user's active pool they've met in their last COVERAGE_BRIEFS briefs."""
    usage = recent_usage(db, user_id, limit=COVERAGE_BRIEFS)
    out: dict[str, float] = {}
    for kind in kinds:
        pool = [t for t in active if t.kind == kind]
        if pool:
            out[kind] = sum(1 for t in pool if _key(t) in usage) / len(pool)
    return out
