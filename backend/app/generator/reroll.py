"""Component-level reroll: replace one slot, keep the rest, repair what breaks."""

from __future__ import annotations

import random
from typing import Any

from app.generator.engine import (
    Catalog,
    GenerationError,
    Term,
    deliverables_for,
    difficulty_score,
    make_client_name,
    make_personality,
    make_problem,
    pick_audience,
    pick_client,
    pick_constraints,
    pick_location,
    pick_mood,
    pick_project,
    pick_visual_language,
    render_audience,
    _constraint_conflicts,
    _weighted_pick,
)

KIND_FOR_SLOT = {
    "client": "client_type",
    "location": "location",
    "project": "project",
    "audience": "audience_template",
    "mood": "mood",
    "visual_language": "visual_language",
    "energy": "energy",
    "era": "era",
}


def _term(cat: Catalog, kind: str, slug: str) -> Term:
    term = cat.get(kind, slug)
    if term is None:
        raise GenerationError(f"unknown term {kind}:{slug}")
    return term


def reroll(cat: Catalog, state: dict[str, Any], slot: str, seed: str | None = None) -> dict[str, Any]:
    """Return a patch describing what changed. `state` is the brief payload shape
    produced by `engine.spin`."""
    rng = random.Random(seed or f"{state['seed']}:{slot}:{rng_salt(state)}")
    comps = state["components"]
    industry = _term(cat, "industry", comps["industry"]["slug"])
    client = _term(cat, "client_type", comps["client"]["slug"])
    project = _term(cat, "project", comps["project"]["slug"])
    location = _term(cat, "location", comps["location"]["slug"])
    mood = _term(cat, "mood", comps["mood"]["slug"])
    visual_language = _term(cat, "visual_language", comps["visual_language"]["slug"])
    size = state["size"]
    patch: dict[str, Any] = {"components": {}, "constraints": None, "deliverables": None}

    if slot == "client":
        new = pick_client(cat, rng, industry, loose=False, exclude={client.slug})
        name = make_client_name(new, rng, cat)
        patch["components"]["client"] = new.as_component(detail=name)
        patch["client_name"] = name
        patch["client_personality"] = make_personality(new, mood, location, rng)
        if project.slug not in new.payload.get("projects", []):
            new_project = pick_project(cat, rng, industry, new, size, loose=False)
            patch["components"]["project"] = new_project.as_component()
            patch["deliverables"] = deliverables_for(new_project, size, rng)
            project = new_project
        patch["problem"] = make_problem(rng, name, project, location, state["audience"])

    elif slot == "project":
        new = pick_project(cat, rng, industry, client, size, loose=False, exclude={project.slug})
        patch["components"]["project"] = new.as_component()
        patch["deliverables"] = deliverables_for(new, size, rng)
        patch["problem"] = make_problem(rng, state["client_name"], new, location, state["audience"])
        project = new

    elif slot == "location":
        new = pick_location(cat, rng, industry, exclude={location.slug})
        patch["components"]["location"] = new.as_component(detail=new.payload.get("texture"))
        audience_term = _term(cat, "audience_template", comps["audience"]["slug"])
        audience_text = render_audience(audience_term, industry, new, rng)
        patch["audience"] = audience_text
        patch["components"]["audience"] = audience_term.as_component(detail=audience_text)
        patch["problem"] = make_problem(rng, state["client_name"], project, new, audience_text)
        location = new

    elif slot == "audience":
        current = comps["audience"]["slug"]
        new = pick_audience(cat, rng, industry, location, exclude={current})
        audience_text = render_audience(new, industry, location, rng)
        patch["components"]["audience"] = new.as_component(detail=audience_text)
        patch["audience"] = audience_text

    elif slot == "mood":
        new = pick_mood(cat, rng, client, project, exclude={mood.slug})
        patch["components"]["mood"] = new.as_component()
        patch["client_personality"] = make_personality(client, new, location, rng)
        if new.slug not in visual_language.payload.get("moods", []):
            new_vl = pick_visual_language(cat, rng, new, project, industry)
            patch["components"]["visual_language"] = new_vl.as_component()
            visual_language = new_vl

    elif slot == "visual_language":
        new = pick_visual_language(cat, rng, mood, project, industry, exclude={visual_language.slug})
        patch["components"]["visual_language"] = new.as_component()
        visual_language = new

    elif slot == "constraint":
        current = [
            _term(cat, "constraint", c["slug"]) for c in state["constraints"]
        ]
        if not current:
            raise GenerationError("nothing to reroll")
        drop_index = rng.randrange(len(current))
        kept = [c for i, c in enumerate(current) if i != drop_index]
        replacement_pool = [
            t for t in cat.kind("constraint")
            if t.slug != current[drop_index].slug
            and not _constraint_conflicts(t, kept, visual_language, project)
        ]
        if not replacement_pool:
            raise GenerationError("no compatible constraint available")
        replacement = _weighted_pick(rng, replacement_pool, lambda t: 1.0)
        new_list = kept[:drop_index] + [replacement] + kept[drop_index:]
        patch["constraints"] = [
            {"slug": c.slug, "label": c.label, "text": c.payload.get("text", c.label), "tier": int(c.payload.get("tier", 1))}
            for c in new_list
        ]

    elif slot == "deliverables":
        items = project.payload.get("deliverables", [])[:]
        current = state["deliverables"]
        count = len(current)
        rng.shuffle(items)
        patch["deliverables"] = items[:count]

    else:
        raise GenerationError(f"slot '{slot}' cannot be rerolled")

    # Repair: any constraint made incoherent by the new direction is replaced.
    if patch["constraints"] is None:
        current = [_term(cat, "constraint", c["slug"]) for c in state["constraints"]]
        kept: list[Term] = []
        for c in current:
            if _constraint_conflicts(c, kept, visual_language, project):
                continue
            kept.append(c)
        if len(kept) != len(current):
            kept = pick_constraints(
                cat, rng, len(current) - len(kept), visual_language, project, already=kept
            )
            patch["constraints"] = [
                {"slug": c.slug, "label": c.label, "text": c.payload.get("text", c.label), "tier": int(c.payload.get("tier", 1))}
                for c in kept
            ]

    constraint_count = len(patch["constraints"] or state["constraints"])
    patch["difficulty"] = difficulty_score(size, constraint_count, state.get("harder_steps", 0))
    return patch


def rng_salt(state: dict[str, Any]) -> str:
    return str(state.get("reroll_salt", 0))
