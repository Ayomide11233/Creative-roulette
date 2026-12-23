# Data model

Tables are created by `python -m app.db.init_db` (SQLAlchemy metadata). The shape:

```
users ──┬─< briefs ──┬─< brief_components   (one rerollable slot each)
        │            ├─< brief_constraints  (tier, added_by_harder)
        │            ├─< deliverables       (ordered)
        │            └─< challenge_sessions ──< projects ──┬─< submissions
        ├─< projects                                       ├─1 reflections
        ├─< portfolio_entries                              └─1 portfolio_entries
        ├─< ai_interactions
        └─< evaluations ──< evaluation_scores   (AI creative review, one row per criterion)

taxonomy_terms            (kind, slug, label, payload jsonb) — the generator catalog
```

Why it's split this way:

- **brief_components** rather than one JSON blob, because a reroll replaces a
  single slot and the archive filters by slot (`project`, `industry`, `location`).
- **brief_constraints** carries `tier` and `added_by_harder`, which is what makes
  MAKE IT HARDER progressive and visible instead of a reshuffle.
- **challenge_sessions** is separate from briefs: a brief exists before anyone
  accepts it, and the session owns the clock (`started_at`, `ends_at`,
  `paused_seconds`, `end_reason`).
- **evaluations / evaluation_scores** hold the AI creative review. `evaluations`
  carries the versions (`rubric_version`, `prompt_version`, `model`) so scores are
  only compared like for like, plus what the reviewer saw and how the brief's
  constraint and deliverable checklists came out. Scores live one row per criterion
  so trends are a plain query. Re-runs add rows; `is_current` marks the one shown.
  Both cascade from `projects` in the database, so no change to the Project model.
- **user_ai_settings** is one optional row per user: their chosen AI provider,
  Ollama/compatible address, text model and vision model. No row means "use the
  server's .env AI". It never holds API keys: cloud keys are session-only and
  live in the API process's memory (`services/llm/keystore.py`). Cascades from
  `users`; `user_id` is unique, so concurrent saves update one row.
- **taxonomy_terms** keeps the catalog out of the code, so new cities, client
  types and constraints are inserts.

Migrations: Alembic is in `requirements.txt` for when the schema starts moving.
Until the first production deploy, `init_db` creating tables is enough.
