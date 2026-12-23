"""Vercel Python serverless entrypoint.

Vercel runs Python as request-scoped serverless functions, not a long-running
server, so the app is wrapped with Mangum and every request opens its own
database connection. Use a pooled connection string (Neon/Supabase pooler) and an
object-store upload backend when deploying this way. For a conventional
long-running deployment (Fly.io, Render, Railway, Docker) run
`uvicorn app.main:app` instead and ignore this file.
"""

from mangum import Mangum

from app.main import app

handler = Mangum(app, lifespan="off")
