"""Phase 3 tests: worker queue, quota rules, review status, serializer.

    python -m unittest discover -s tests -v

Endpoints themselves need FastAPI and a database; they are exercised by hand
(see the README). Everything with logic in it is covered here.
"""

import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

from tests import _env

_env.install()

from app.core.config import settings  # noqa: E402
from app.services import ollama  # noqa: E402
from app.services.ollama import OllamaError  # noqa: E402
from app.services.review import quota, status as review_status_mod  # noqa: E402
from app.services.review.worker import ReviewWorker, is_orphaned  # noqa: E402
from app.api.evaluation_serializers import evaluation_out  # noqa: E402


def wait_for(cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


class WorkerTests(unittest.TestCase):
    def test_runs_jobs_one_at_a_time_in_order(self):
        order, active, overlap = [], [0], []
        gate = threading.Event()

        def runner(eid, progress):
            active[0] += 1
            if active[0] > 1:
                overlap.append(eid)
            progress(f"working on {eid}")
            order.append(eid)
            if eid == "a":
                gate.wait(2)
            active[0] -= 1

        w = ReviewWorker(runner=runner, failure_marker=lambda *a: None)
        w.start()
        for eid in ("a", "b", "c"):
            w.enqueue(eid)
        self.assertTrue(wait_for(lambda: w.position("a") == 0))
        self.assertEqual(w.position("b"), 1)
        self.assertEqual(w.position("c"), 2)
        self.assertEqual(w.progress("a"), "working on a")
        self.assertTrue(w.tracked("c"))
        gate.set()
        self.assertTrue(wait_for(lambda: order == ["a", "b", "c"]))
        self.assertEqual(overlap, [])
        self.assertTrue(wait_for(lambda: not w.tracked("c")))
        self.assertIsNone(w.position("a"))
        self.assertIsNone(w.progress("a"))
        w.stop()

    def test_duplicate_enqueue_is_ignored(self):
        calls = []
        gate = threading.Event()
        w = ReviewWorker(runner=lambda eid, p: (calls.append(eid), gate.wait(2)), failure_marker=lambda *a: None)
        w.start()
        w.enqueue("x")
        self.assertTrue(wait_for(lambda: w.position("x") == 0))
        w.enqueue("x")  # already running
        gate.set()
        self.assertTrue(wait_for(lambda: not w.tracked("x")))
        self.assertEqual(calls, ["x"])
        w.stop()

    def test_crash_marks_failed_and_worker_survives(self):
        failed, done = [], []

        def runner(eid, progress):
            if eid == "bad":
                raise RuntimeError("boom")
            done.append(eid)

        w = ReviewWorker(runner=runner, failure_marker=lambda eid, msg: failed.append((eid, msg)))
        w.start()
        w.enqueue("bad")
        w.enqueue("good")
        self.assertTrue(wait_for(lambda: done == ["good"]))
        self.assertEqual(failed[0][0], "bad")
        self.assertIn("RuntimeError", failed[0][1])
        self.assertTrue(w.running())
        w.stop()

    def test_failure_marker_error_does_not_kill_worker(self):
        done = []

        def marker(eid, msg):
            raise RuntimeError("db down")

        def runner(eid, progress):
            if eid == "bad":
                raise ValueError("x")
            done.append(eid)

        w = ReviewWorker(runner=runner, failure_marker=marker)
        w.start()
        w.enqueue("bad")
        w.enqueue("ok")
        self.assertTrue(wait_for(lambda: done == ["ok"]))
        w.stop()

    def test_start_is_idempotent_and_running_flag(self):
        w = ReviewWorker(runner=lambda e, p: None, failure_marker=lambda *a: None)
        self.assertFalse(w.running())
        w.start()
        t = w._thread
        w.start()
        self.assertIs(w._thread, t)
        self.assertTrue(w.running())
        w.stop()
        self.assertTrue(wait_for(lambda: not w.running()))


class OrphanTests(unittest.TestCase):
    now = datetime(2026, 11, 14, 12, 0, tzinfo=timezone.utc)

    def test_orphan_rules(self):
        old = self.now - timedelta(minutes=10)
        fresh = self.now - timedelta(seconds=30)
        self.assertTrue(is_orphaned("running", old, tracked=False, now=self.now))
        self.assertTrue(is_orphaned("queued", old, tracked=False, now=self.now))
        self.assertFalse(is_orphaned("running", old, tracked=True, now=self.now))
        self.assertFalse(is_orphaned("running", fresh, tracked=False, now=self.now))
        self.assertFalse(is_orphaned("complete", old, tracked=False, now=self.now))
        self.assertFalse(is_orphaned("failed", old, tracked=False, now=self.now))


class QuotaTests(unittest.TestCase):
    def test_limits(self):
        with mock.patch.object(settings, "review_max_runs_per_project", 3, create=True), \
             mock.patch.object(settings, "review_max_per_user_per_day", 10, create=True):
            quota.evaluate_quota(runs_for_project=2, runs_today=9)
            with self.assertRaises(quota.ReviewLimitError) as cm:
                quota.evaluate_quota(runs_for_project=3, runs_today=0)
            self.assertIn("3 reviews", str(cm.exception))
            with self.assertRaises(quota.ReviewLimitError) as cm:
                quota.evaluate_quota(runs_for_project=0, runs_today=10)
            self.assertIn("today", str(cm.exception))

    def test_failed_runs_are_not_counted(self):
        self.assertNotIn("failed", quota.COUNTED_STATUSES)
        self.assertNotIn("not_assessable", quota.COUNTED_STATUSES)
        self.assertIn("complete", quota.COUNTED_STATUSES)
        self.assertIn("queued", quota.COUNTED_STATUSES)


class StatusTests(unittest.TestCase):
    def setUp(self):
        self.w = ReviewWorker(runner=lambda e, p: None, failure_marker=lambda *a: None)
        self.patches = [
            mock.patch.object(review_status_mod, "worker", self.w),
            mock.patch.object(settings, "ai_enabled", True, create=True),
            mock.patch.object(settings, "review_worker_enabled", True, create=True),
            mock.patch.object(settings, "ollama_vision_model", "gemma3:4b", create=True),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        self.w.stop()
        for p in self.patches:
            p.stop()

    def test_each_reason(self):
        with mock.patch.object(settings, "ai_enabled", False, create=True):
            r = review_status_mod.review_status()
            self.assertFalse(r["available"])
            self.assertIn("AI_ENABLED", r["reason"])
            self.assertIn("max_runs_per_project", r)

        r = review_status_mod.review_status()  # worker not started
        self.assertFalse(r["available"])
        self.assertIn("long-running", r["reason"])

        self.w.start()
        with mock.patch.object(ollama, "installed_models", side_effect=OllamaError("Can't reach Ollama")):
            self.assertIn("Can't reach", review_status_mod.review_status()["reason"])
        with mock.patch.object(ollama, "installed_models", return_value=["llama3.2:latest"]):
            self.assertIn("ollama pull gemma3:4b", review_status_mod.review_status()["reason"])
        with mock.patch.object(ollama, "installed_models", return_value=["gemma3:4b", "llama3.2:latest"]):
            r = review_status_mod.review_status()
            self.assertTrue(r["available"])
            self.assertIsNone(r["reason"])

    def test_model_name_matching(self):
        self.assertTrue(ollama.model_available("llama3.2", ["llama3.2:latest"]))
        self.assertTrue(ollama.model_available("gemma3:4b", ["gemma3:4b"]))
        self.assertFalse(ollama.model_available("gemma3:4b", ["gemma3:12b"]))
        self.assertTrue(ollama.model_available("gemma3", ["gemma3:4b"]))


class SerializerTests(unittest.TestCase):
    def make(self, **over):
        base = dict(
            id="e1", project_id="p1", status="complete", attempt=1, is_current=True, model="gemma3:4b",
            rubric_version="1.0", overall_score=68, band="competent", confidence="medium",
            error=None, created_at=datetime(2026, 11, 14, tzinfo=timezone.utc), completed_at=None,
            raw_output={"seconds": 91.2, "adjustments": [{"criterion": "brief_interpretation"}], "model_output": {"x": "secret"}},
            verdict="Confident start.", strengths=["a"], improvements=["b"], suggestions=["c"],
            scores=[SimpleNamespace(criterion="creativity", applicable=True, score=70, weight=0.3,
                                    confidence="medium", evidence="e", comment="c"),
                    SimpleNamespace(criterion="typography", applicable=False, score=None, weight=0.0,
                                    confidence=None, evidence=None, comment=None)],
            observations=[{"label": "a.png", "kind": "poster", "summary": "s", "visible_text": "T",
                           "typefaces": "one", "colours": "red", "layout": "hidden"}],
            constraint_checks=[], deliverable_checks=[], media_notes=["note"],
        )
        base.update(over)
        return SimpleNamespace(**base)

    def test_detail_shape_and_no_raw_output_leak(self):
        out = evaluation_out(self.make())
        # Band and rating out of 5 are derived from the score (68 -> Strong, 3.4).
        self.assertEqual(out["band_label"], "Strong")
        self.assertEqual(out["rating"], 3.4)
        self.assertEqual(out["criteria"][0]["rating"], 3.5)
        self.assertEqual(out["seconds"], 91.2)
        self.assertEqual(out["criteria"][0]["label"], "Creativity")
        self.assertFalse(out["criteria"][1]["applicable"])
        self.assertNotIn("model_output", str(out))
        self.assertNotIn("layout", out["observations"][0])
        self.assertEqual(out["adjustments"][0]["criterion"], "brief_interpretation")

    def test_summary_omits_detail(self):
        out = evaluation_out(self.make(), detail=False)
        self.assertNotIn("criteria", out)
        self.assertNotIn("verdict", out)
        self.assertEqual(out["overall_score"], 68)

    def test_running_carries_progress_and_position(self):
        ev = self.make(status="running", overall_score=None, band=None, raw_output={})
        out = evaluation_out(ev, detail=False, progress="Looking at a.png (1/2)", queue_position=0)
        self.assertEqual(out["progress"], "Looking at a.png (1/2)")
        self.assertEqual(out["queue_position"], 0)
        self.assertIsNone(out["band_label"])


if __name__ == "__main__":
    unittest.main()
