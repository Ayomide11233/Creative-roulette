import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import ai, ai_settings, auth, material, briefs, challenges, evaluations, portfolio, projects, stats, taxonomy
from app.core.config import settings

log = logging.getLogger("cbr.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Start the review worker (long-running servers only) and recover interrupted reviews."""
    worker = None
    if settings.review_worker_enabled:
        from app.db.session import SessionLocal
        from app.services.review.runner import recover_on_startup
        from app.services.review.worker import worker

        try:
            with SessionLocal() as db:
                queued = recover_on_startup(db)
        except Exception:  # e.g. tables not created yet; the API should still start
            log.exception("Could not recover interrupted reviews (has init_db been run?)")
            queued = []
        worker.start()
        for evaluation_id in queued:
            worker.enqueue(evaluation_id)
    yield
    if worker is not None:
        worker.stop()

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="The machine creates the problem. The human creates the solution.",
    docs_url="/docs",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Lets the hosted frontend (e.g. on Vercel) reach this API on localhost: Chrome asks first, and
    # only origins in CORS_ORIGINS get a yes.
    allow_private_network=True,
)

api = FastAPI(title=settings.app_name, docs_url="/docs")
for router in (auth, taxonomy, briefs, challenges, projects, evaluations, stats, portfolio, ai, ai_settings, material):
    api.include_router(router.router)

@api.exception_handler(RequestValidationError)
async def validation_error(_request, exc: RequestValidationError):
    """FastAPI's default 422 echoes each bad field's input back. Drop it, so a pasted API key
    (or anything else sensitive) is never reflected in an error response."""
    errors = [{k: v for k, v in err.items() if k not in ("input", "ctx", "url")} for err in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


app.mount("/api", api)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


if settings.storage_backend == "local":
    upload_root = Path(settings.upload_dir)
    upload_root.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=str(upload_root)), name="uploads")
