"""Run material generation in the background, and decide when to top up automatically.

A generation can take a minute or more on a local model, so it runs on a small
background thread, one at a time per user. The resolved AI config (including a
session-only key, which lives in memory anyway) is handed to the thread directly,
so the job always uses the AI of the user who asked, never a global one.
"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Brief, BriefMaterialSettings, UserCatalogTerm
from app.services.catalog import global_terms, pool_coverage, user_terms, _with_builtin_names
from app.services.llm.errors import AIError
from app.services.llm.resolve import AIConfig, make_provider, resolve_for_user
from app.services.material.generate import generate_material
from app.services.material.rules import AUTO_KINDS, SPECS

log = logging.getLogger("cbr.material")

MAX_USER_TERMS = 600          # per user, active ones; keeps the pool (and prompts) bounded
AUTO_COVERAGE = 0.6           # top up a kind once 60% of it showed up in the last 30 briefs
AUTO_MIN_BRIEFS = 8           # ...and only after some real use
AUTO_COOLDOWN = timedelta(hours=6)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def prefs_row(db: Session, user_id, create: bool = False) -> BriefMaterialSettings | None:
    row = db.scalar(select(BriefMaterialSettings).where(BriefMaterialSettings.user_id == user_id))
    if row is None and create:
        row = BriefMaterialSettings(user_id=user_id, auto_generate=False, status="idle", added={})
        db.add(row)
        db.flush()
    return row


def run_generation(user_id, cfg: AIConfig, kinds: list[str], trigger: str,
                   session_factory: Callable[[], Session], global_loader=None) -> None:
    """The job body. Owns its own database session; never raises."""
    with session_factory() as db:
        prefs = prefs_row(db, user_id, create=True)
        prefs.status, prefs.trigger, prefs.message, prefs.added = "running", trigger, None, {}
        prefs.started_at, prefs.finished_at = utcnow(), None
        db.commit()
        try:
            g_active, g_retired = (global_loader or global_terms)(db)
            u_active, u_retired = user_terms(db, user_id)
            room = MAX_USER_TERMS - len(u_active)
            if room <= 0:
                raise AIError(f"You've reached {MAX_USER_TERMS} generated items. Delete some in Settings first.",
                              "provider_error")
            provider = make_provider(cfg)
            report = generate_material(provider, cfg.text_model,
                                       _with_builtin_names(g_active) + g_retired + u_active + u_retired, kinds)
            source = f"ai:{cfg.provider}/{cfg.text_model}"[:64]
            added: dict[str, int] = {}
            for item in report.accepted[:room]:
                db.add(UserCatalogTerm(user_id=user_id, kind=item.kind, slug=item.slug, label=item.label,
                                       payload=item.payload, weight=12, active=True, source=source))
                added[item.kind] = added.get(item.kind, 0) + 1
            prefs.added = added
            total = sum(added.values())
            if total:
                prefs.status = "done"
                prefs.message = f"Added {total} new item{'s' if total != 1 else ''} to your brief material." + (
                    " " + " ".join(report.notes) if report.notes else "")
            else:
                prefs.status = "failed"
                prefs.message = " ".join(report.notes) or "The AI didn't suggest anything new that fits. Try again."
        except AIError as exc:
            prefs.status, prefs.message = "failed", str(exc)
        except Exception as exc:  # the thread must never die silently
            log.exception("Material generation crashed for %s", user_id)
            prefs.status, prefs.message = "failed", f"Generation failed unexpectedly ({exc.__class__.__name__})."
        prefs.finished_at = utcnow()
        db.commit()


class MaterialJobs:
    """One generation at a time per user; a small shared pool so a local GPU isn't swamped."""

    def __init__(self, submit: Callable[[Callable[[], None]], object] | None = None,
                 session_factory: Callable[[], Session] | None = None):
        self._session_factory = session_factory
        self._executor = None if submit else ThreadPoolExecutor(max_workers=1, thread_name_prefix="material")
        self._submit = submit or self._executor.submit
        self._running: set[str] = set()
        self._lock = threading.Lock()

    def running(self, user_id) -> bool:
        with self._lock:
            return str(user_id) in self._running

    def start(self, user_id, cfg: AIConfig, kinds: list[str], trigger: str,
              session_factory: Callable[[], Session] | None = None, global_loader=None) -> bool:
        uid = str(user_id)
        with self._lock:
            if uid in self._running:
                return False
            self._running.add(uid)

        def job() -> None:
            try:
                from app.db.session import SessionLocal

                run_generation(user_id, cfg, kinds, trigger,
                               session_factory or self._session_factory or SessionLocal, global_loader)
            finally:
                with self._lock:
                    self._running.discard(uid)

        self._submit(job)
        return True


jobs = MaterialJobs()


def kinds_running_low(db: Session, user_id, global_loader=None) -> list[str]:
    g_active, _ = (global_loader or global_terms)(db)
    u_active, _ = user_terms(db, user_id)
    coverage = pool_coverage(db, user_id, _with_builtin_names(g_active) + u_active, AUTO_KINDS)
    return [k for k, share in coverage.items() if share >= AUTO_COVERAGE]


def maybe_auto_generate(db: Session, user_id, job_runner: MaterialJobs | None = None, global_loader=None,
                        session_factory=None) -> bool:
    """Called after a spin. Starts a top-up only if the user switched it on, has an AI ready,
    has used the app a while, hasn't topped up recently, and has seen most of some kind."""
    runner = job_runner or jobs
    prefs = prefs_row(db, user_id)
    if prefs is None or not prefs.auto_generate or not settings.ai_enabled or runner.running(user_id):
        return False
    if prefs.status == "running" or (prefs.finished_at and _aware(prefs.finished_at) > utcnow() - AUTO_COOLDOWN):
        return False
    briefs = db.scalar(select(func.count()).select_from(Brief).where(Brief.user_id == user_id)) or 0
    if briefs < AUTO_MIN_BRIEFS:
        return False
    low = kinds_running_low(db, user_id, global_loader)
    if not low:
        return False
    cfg = resolve_for_user(db, user_id)
    if cfg.problem is not None:  # e.g. cloud key not connected this session: wait for the next spin
        return False
    return runner.start(user_id, cfg, low, "auto", session_factory=session_factory, global_loader=global_loader)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def kind_titles() -> dict[str, str]:
    return {k: s.title for k, s in SPECS.items()}
