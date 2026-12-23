# Creative Roulette — API

FastAPI + PostgreSQL. The brief engine lives in `app/generator`, and it is pure:
give it a catalog and a seed, get a coherent brief back.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # set DATABASE_URL and JWT_SECRET
python -m app.db.init_db      # creates tables, seeds the taxonomy
uvicorn app.main:app --reload
```

Interactive docs: http://localhost:8000/api/docs

## Layout

```
app/
  core/        settings, password hashing, JWT
  db/          engine, session, create-and-seed script
  models/      SQLAlchemy entities
  schemas/     request validation
  generator/   data.py (seed catalog), engine.py (spin), reroll.py
  services/    catalog loader, storage, stats, AI client
  api/routes/  auth, taxonomy, briefs, challenges, projects, stats, portfolio, ai
```

## Adding to the catalog

Every generator ingredient is a row in `taxonomy_terms` (`kind`, `slug`, `label`,
`payload`). A new city is one insert:

```sql
insert into taxonomy_terms (id, kind, slug, label, payload, weight, active, created_at, updated_at)
values (gen_random_uuid(), 'location', 'dakar', 'Dakar',
        '{"industries":["music","fashion","art"],"texture":"Atlantic light, Wolof signage"}',
        10, true, now(), now());
```

No deploy, no code change. `app/generator/data.py` is the seed that `init_db`
upserts; terms added directly in the database are left alone.

## The clock

Timing is server-authoritative. `ends_at` is set when the brief is accepted, and
any read of the session expires it if the time has passed — a client that stops
polling cannot buy extra minutes. Two pauses per challenge. Submission has a
five-minute upload grace; past that the project is recorded as `expired`.
