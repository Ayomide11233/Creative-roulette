# Creative Roulette

**The machine creates the problem. The human creates the solution.**

A creative-practice tool for design students and working designers. You press
SPIN, the machine hands you a coherent brief you didn't choose — client, city,
audience, mood, visual language, deliverables, constraints — and starts a strict
clock. You make the work in whatever tool you already use, submit it, reflect on
it, and keep a private archive that slowly tells you the truth about your own
habits.

No AI does the creative work. AI plays the client and refuses to design.

> ### 🚀 New here? Start with the [step-by-step installation guide (PDF, with pictures)](docs/INSTALL.pdf)
> Written for people who have never used a terminal, with separate steps for
> **Mac** and **Windows**. No coding knowledge needed.

---

## What you can do with it

- **Spin a brief.** One press builds a complete, believable brief: who the client
  is, where they are, who it's for, the mood, the visual language, what to deliver,
  and the rules you can't break.
- **Make it yours, then make it harder.** Reroll up to three parts you don't like,
  or press **MAKE IT HARDER** to stack on extra constraints.
- **Beat the clock.** Accepting a brief starts a strict timer. Pause twice, finish
  early, or run out of time; either way it's recorded honestly.
- **Interview the client.** Ask questions and the fictional client answers about
  their business, never about your design.
- **Submit and reflect.** Upload images or a PDF, rate your own work, and note
  what you learned.
- **Get a creative-director review.** An AI looks at your files, checks them
  against the brief's constraints and deliverables, and scores you **out of 5**
  with strengths, things to improve and what to try next.
- **Watch yourself grow.** A private archive and statistics page show your habits,
  your strongest and weakest skills, and suggests a practice round.
- **Share if you want.** Publish finished work to a public portfolio page.
- **Never run out of briefs.** Spins avoid what you saw recently, and your AI can
  invent new cities, clients, names and constraints just for you.
- **Choose your AI.** Run it free on your own computer with Ollama, or connect
  OpenAI, Anthropic (Claude) or Google Gemini with your own key. Or skip AI
  entirely; everything else still works.

---

## What's in the box

```
backend/     FastAPI + SQLAlchemy + PostgreSQL. The brief engine and AI layer live here.
Frontend/    Next.js 16 (App Router) + Tailwind + Framer Motion.
docs/        Guides, including the beginner installation guide.
db/          Data-model notes.
docker-compose.yml   Postgres + API for local work.
```

## Run it locally (quick version for developers)

Never used a terminal? Follow **[docs/INSTALL.pdf](docs/INSTALL.pdf)** instead.

Needs Python **3.12**, Node.js **20.9+** and Docker (or your own Postgres).

**1. Database and API**

```bash
docker compose up -d db                  # or bring your own Postgres
cd backend
python3.12 -m venv .venv
source .venv/bin/activate                # Windows: .venv\Scripts\activate
python -m venv .venv && source .venv/Scripts/activate   #Windows activate
pip install -r requirements.txt
cp .env.example .env                     # set DATABASE_URL and JWT_SECRET
python -m app.db.init_db                 # tables + seeded catalog (safe to re-run)
python -m uvicorn app.main:app --reload  # http://localhost:8000, docs at /api/docs
```

**2. Frontend**

```bash
cd Frontend
cp .env.example .env.local     # NEXT_PUBLIC_API_BASE=http://localhost:8000/api
npm install
npm run dev                    # http://localhost:3000
```

Create an account, spin, and the loop is live.

**3. Choose your AI (optional)**

Open **Settings** in the header. Nothing here is required: without it, the app
uses the server's `.env` Ollama, and without that, the client answers from the
brief's rules (always labelled "rule-based").

- **Local AI** – install [Ollama](https://ollama.com/download), run
  `ollama pull llama3.2` (chat) and `ollama pull gemma3:4b` (reviews; must be a
  vision model), then enter your Ollama address and press *Test connection*.
  `localhost` means the machine running the backend; from Docker use
  `http://host.docker.internal:11434`.
- **Cloud AI** – pick OpenAI, Anthropic, Google Gemini, or any OpenAI-compatible
  service (OpenRouter, Groq, Mistral, DeepSeek, LM Studio…), paste your API key
  and press *Connect*. The key is checked with the provider and kept **in the
  API server's memory for this session only** (at most `AI_SESSION_KEY_MINUTES`,
  never past your sign-in). Signing out, disconnecting, switching provider or
  restarting the API forgets it. It is never written to the database, logs or
  the browser, and never sent back to the browser.

**Fresh briefs.** Spins steer away from the cities, clients, names and constraints
you saw in your last 15 briefs. In **Settings → Your brief material** your AI can
also invent new ingredients (cities, client types, client names, constraints,
projects, moods…). Every item is checked against the engine's rules before it's
saved, it's private to you, and it joins your spins, rerolls and MAKE IT HARDER.
You can switch on automatic top-ups for when you've seen most of your pool, and
remove anything you don't like. Run `python -m app.db.init_db` once after
updating to create the new tables.

Which AI is used, per request: your saved settings → the server's `.env` →
the rule-based fallback. Reviews remember the AI they were requested with, so the
background worker always uses the requesting user's choice.

After pulling this version, run `python -m app.db.init_db` once to create the new
`user_ai_settings` table (it only adds the table; existing data is untouched).

Tests: `cd backend && python -m unittest discover -s tests` and
`cd Frontend && npm test`.

## The engine

`backend/app/generator/` is the heart, and it's pure: give it a catalog and a
seed, get a brief back. Nothing in it touches HTTP or the database.

Slots are chosen in dependency order — industry, then a client type that works in
that industry, then a project that client would actually commission at that
challenge size, then a location, audience, mood, visual language, energy and era —
each scored against compatibility tags carried in the taxonomy payloads. Locations
outside an industry's obvious circuit keep a low but non-zero weight, so a Debrecen
album cover is rare rather than impossible. **Unexpected, not meaningless.**

Constraints are filtered against the direction they'd contradict: *no photography*
never lands on a brief built on documentary imagery, *photography only* never lands
on a typographic system, and conflicting pairs never co-exist. Rerolling a
component re-runs only that slot and repairs whatever it broke — rerolling the
client can pull a new project with it, and any constraint that stops making sense
is replaced rather than left dangling.

**MAKE IT HARDER** adds; it never replaces. Each press reaches one tier deeper into
the constraint pool, keeps everything already on the card, and shows up as a red
escalation stripe on the brief.

Rerolls are capped at three, escalations at four, and both are locked the moment
the challenge starts.

## The clock

Timing is server-authoritative. `ends_at` is fixed when the brief is accepted, and
any read of the session expires it if the deadline has passed — closing the tab,
sleeping the laptop or editing the device clock buys nothing. Two pauses per
challenge. Finish early stops the clock and opens submission. Uploads get a
five-minute grace after the deadline; past that the project is recorded as
`expired` and can't be published to a portfolio, but it still counts as practice
and still carries its reflection.

## Adding to the catalog

Every generator ingredient is a row in `taxonomy_terms`. A new city is one insert
(see `backend/README.md`) — no deploy, no code change. `app/generator/data.py` is
the seed that `init_db` upserts; rows added directly in the database are left
alone.

## Deploying

The frontend and backend deploy separately, on purpose.

**Frontend → Vercel.** Import `Frontend/` as the project root. Set
`NEXT_PUBLIC_API_BASE` to your API's public URL. Everything public in the browser
is public — no secret ever goes in a `NEXT_PUBLIC_*` variable.

**Backend → pick one:**

- *A long-running server (recommended).* Fly.io, Render, Railway or any Docker
  host: `backend/Dockerfile` runs `init_db` then Uvicorn. Local disk works for
  uploads if the host gives you a volume.
- *Vercel Python functions.* `backend/api/index.py` wraps the app with Mangum for
  Vercel's request-scoped runtime. Two things change: use a **pooled** connection
  string (Neon or Supabase pooler — a serverless function per request will exhaust
  direct Postgres connections), and switch uploads to an object store, because the
  function filesystem is ephemeral. `services/storage.py` is one function wide for
  exactly this swap.

Set `CORS_ORIGINS` to your deployed frontend origin. Leave `JWT_SECRET` unset to
have a random one generated on first start (kept in `SECRETS_DIR`, which must
survive restarts), or set your own long random value.

## Security

Built to be self-hosted. What it does for you:

- **Sign-in:** passwords are stored only as bcrypt hashes. Sign-in tokens are
  signed with a secret that is generated randomly if you don't set one; the
  placeholder values published in this repository are never accepted. Login and
  sign-up attempts are rate-limited.
- **Your data stays yours:** every private endpoint checks the signed-in user owns
  what it asks for. Public portfolio pages show only projects you publish, and
  only the parts the page displays.
- **AI keys:** cloud API keys are session-only, held in the API process's memory,
  never written to the database, logs or the browser, and never returned by the API.
  User-supplied AI addresses are checked before every request (cloud metadata
  addresses are always blocked).
- **Uploads:** JPG, PNG and PDF only, size-limited, saved under random names.
- **Docker:** the database and API listen on `127.0.0.1` only.

Before exposing it to the internet:

- Serve it over **HTTPS** and set `CORS_ORIGINS` to your real frontend address.
- Set `ALLOW_PRIVATE_AI_ADDRESSES=false` on a shared server, so users can't point
  the AI settings at your private network.
- Uploaded files are served at unguessable but **public** URLs: anyone given a link
  can open that file.
- Sign-in tokens live in the browser's `localStorage`; keep third-party scripts off
  the frontend.
- Change the default database password (`cbr`/`cbr`) in `docker-compose.yml` and
  `DATABASE_URL`.

Found a security problem? Please open a GitHub issue without exploit details, or
contact the maintainer privately through GitHub, rather than posting it publicly.

## License

[MIT](LICENSE).

## What was deliberately left out

Social feeds, likes, followers, messaging, leaderboards, badge systems, an AI
image generator. Each was measured against the only question that matters here —
*does this help someone practise creativity?* — and none of them passed.

Streaks exist, stay secondary, and cost nothing when broken.

## Next, in order

1. Alembic migrations once the schema starts moving in production.
2. Object-store uploads + MP4/GIF submissions.
3. Optional encrypted saving of cloud AI keys (today they last one session).
4. The inspiration library (references that provoke, never templates to copy).
5. YAZO mode — a private catalog scoped to one creative world.

Done since the first version: AI critique of finished work (scored out of 5,
using the brief's own constraints as the rubric) and per-user AI settings.
