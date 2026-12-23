"""A single-thread review queue that lives inside the API process.

One review at a time on purpose: a local GPU can't run two vision reviews
concurrently, and the queue makes waiting visible ("2nd in line") instead of
timing out. Run exactly one API process. On serverless hosts (Vercel functions,
Mangum with lifespan off) the worker never starts, and the API says so rather than
accepting jobs that would never run.
"""

from __future__ import annotations

import logging
import queue
import threading
from datetime import datetime, timezone
from typing import Callable

log = logging.getLogger("cbr.review.worker")

ProgressCallback = Callable[[str], None]
Runner = Callable[[str, ProgressCallback], None]
FailureMarker = Callable[[str, str], None]

ORPHAN_GRACE_SECONDS = 120


def is_orphaned(status: str, reference_time: datetime, tracked: bool, now: datetime | None = None,
                grace_seconds: int = ORPHAN_GRACE_SECONDS) -> bool:
    """A queued/running review nothing in this process is working on, and old enough
    that it isn't just between hand-offs. Such rows are left over from a crash."""
    if status not in ("queued", "running") or tracked:
        return False
    now = now or datetime.now(timezone.utc)
    return (now - reference_time).total_seconds() > grace_seconds


def _default_runner(evaluation_id: str, progress: ProgressCallback) -> None:
    from app.db.session import SessionLocal
    from app.services.review.runner import run_evaluation

    with SessionLocal() as db:
        run_evaluation(db, evaluation_id, progress=progress)


def _default_failure_marker(evaluation_id: str, message: str) -> None:
    from app.db.session import SessionLocal
    from app.models import Evaluation

    with SessionLocal() as db:
        ev = db.get(Evaluation, evaluation_id)
        if ev is not None and ev.status in ("queued", "running"):
            ev.status = "failed"
            ev.error = message
            ev.completed_at = datetime.now(timezone.utc)
            db.commit()


class ReviewWorker:
    def __init__(self, runner: Runner | None = None, failure_marker: FailureMarker | None = None):
        self._runner = runner or _default_runner
        self._mark_failed = failure_marker or _default_failure_marker
        self._queue: "queue.Queue[str | None]" = queue.Queue()
        self._lock = threading.Lock()
        self._pending: list[str] = []
        self._current: str | None = None
        self._progress: dict[str, str] = {}
        self._thread: threading.Thread | None = None

    # --- lifecycle -------------------------------------------------------

    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._loop, name="review-worker", daemon=True)
            self._thread.start()
        log.info("Review worker started")

    def stop(self, timeout: float = 2.0) -> None:
        thread = self._thread
        if not thread:
            return
        self._queue.put(None)
        thread.join(timeout)

    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    # --- queue -----------------------------------------------------------

    def enqueue(self, evaluation_id) -> None:
        eid = str(evaluation_id)
        with self._lock:
            if eid == self._current or eid in self._pending:
                return
            self._pending.append(eid)
        self._queue.put(eid)

    def tracked(self, evaluation_id) -> bool:
        eid = str(evaluation_id)
        with self._lock:
            return eid == self._current or eid in self._pending

    def position(self, evaluation_id) -> int | None:
        """0 = being worked on now, 1 = next, and so on. None = not in this process."""
        eid = str(evaluation_id)
        with self._lock:
            if eid == self._current:
                return 0
            if eid in self._pending:
                return self._pending.index(eid) + 1
        return None

    def progress(self, evaluation_id) -> str | None:
        with self._lock:
            return self._progress.get(str(evaluation_id))

    # --- internals -------------------------------------------------------

    def _set_progress(self, eid: str, message: str) -> None:
        with self._lock:
            self._progress[eid] = message

    def _loop(self) -> None:
        while True:
            eid = self._queue.get()
            if eid is None:
                return
            with self._lock:
                if eid in self._pending:
                    self._pending.remove(eid)
                self._current = eid
            try:
                self._runner(eid, lambda m, _eid=eid: self._set_progress(_eid, m))
            except Exception as exc:  # the worker must outlive any single bad review
                log.exception("Review %s crashed", eid)
                try:
                    self._mark_failed(eid, f"The review failed unexpectedly ({exc.__class__.__name__}).")
                except Exception:
                    log.exception("Could not mark review %s as failed", eid)
            finally:
                with self._lock:
                    self._current = None
                    self._progress.pop(eid, None)


worker = ReviewWorker()
