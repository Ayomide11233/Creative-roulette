"""Phase 5 tests: review trends and practice suggestions (pure logic, no database)."""

import unittest
from datetime import datetime, timedelta, timezone

from tests import _env

_env.install()

from app.generator import data  # noqa: E402
from app.services.review import practice, rubric, trends  # noqa: E402

T0 = datetime(2026, 11, 1, tzinfo=timezone.utc)


def row(i, overall, crit):
    """crit: {slug: score} or {slug: (score, confidence)}"""
    return {
        "project_id": f"p{i}", "title": f"Project {i}", "completed_at": T0 + timedelta(days=i), "overall": overall,
        "criteria": {
            k: ({"score": v[0], "confidence": v[1]} if isinstance(v, tuple) else {"score": v, "confidence": "medium"})
            for k, v in crit.items()
        },
    }


def full(**over):
    base = {s.slug: 60 for s in rubric.CRITERIA}
    base.update(over)
    return base


class TrendTests(unittest.TestCase):
    def test_empty(self):
        s = trends.compute_review_stats([])
        self.assertEqual(s["reviewed"], 0)
        self.assertIsNone(s["weakest"])
        self.assertEqual(s["criteria"], [])

    def test_one_review_gives_no_weakest(self):
        s = trends.compute_review_stats([row(1, 60, full(typography=30))])
        self.assertEqual(s["reviewed"], 1)
        self.assertEqual(s["average_overall"], 60.0)
        self.assertIsNone(s["weakest"])

    def test_weakest_and_strongest(self):
        rows = [row(i, 60, full(typography=40, visual_execution=75)) for i in (1, 2, 3)]
        s = trends.compute_review_stats(rows)
        self.assertEqual(s["weakest"]["criterion"], "typography")
        self.assertEqual(s["strongest"]["criterion"], "visual_execution")
        self.assertTrue(any("lowest reliable score is Typography" in n for n in s["notes"]))

    def test_low_confidence_criterion_is_never_weakest(self):
        rows = [row(i, 60, full(typography=(20, "low"), composition=45)) for i in (1, 2, 3)]
        s = trends.compute_review_stats(rows)
        self.assertEqual(s["weakest"]["criterion"], "composition")
        typo = next(c for c in s["criteria"] if c["criterion"] == "typography")
        self.assertTrue(typo["low_confidence"])
        self.assertIsNone(typo["reliable_average"])
        self.assertTrue(any("unsure" in n for n in s["notes"]))

    def test_even_scores_name_no_weakest(self):
        rows = [row(i, 60, full()) for i in (1, 2, 3)]
        s = trends.compute_review_stats(rows)
        self.assertIsNone(s["weakest"])
        self.assertTrue(any("even" in n for n in s["notes"]))

    def test_change_needs_four_reviews_and_points_the_right_way(self):
        flat = trends.compute_review_stats([row(i, 60, full(creativity=50)) for i in (1, 2, 3)])
        self.assertIsNone(next(c for c in flat["criteria"] if c["criterion"] == "creativity")["change"])
        rows = [row(i, 60, full(creativity=v)) for i, v in zip((1, 2, 3, 4, 5), (40, 40, 40, 60, 60))]
        s = trends.compute_review_stats(rows)
        self.assertEqual(next(c for c in s["criteria"] if c["criterion"] == "creativity")["change"], 20.0)

    def test_orders_by_date_not_input_order(self):
        rows = [row(3, 80, full()), row(1, 40, full()), row(2, 60, full())]
        s = trends.compute_review_stats(rows)
        self.assertEqual([t["overall"] for t in s["trend"]], [40, 60, 80])
        self.assertEqual(s["best"]["overall"], 80)

    def test_overall_direction_note(self):
        up = trends.compute_review_stats([row(i, v, full()) for i, v in zip(range(1, 5), (40, 45, 60, 65))])
        self.assertTrue(any("up about" in n for n in up["notes"]))
        down = trends.compute_review_stats([row(i, v, full()) for i, v in zip(range(1, 5), (70, 68, 50, 45))])
        self.assertTrue(any("down about" in n for n in down["notes"]))

    def test_non_applicable_criteria_are_skipped(self):
        s = trends.compute_review_stats([row(1, 60, {"creativity": 60, "composition": 55})])
        self.assertEqual([c["criterion"] for c in s["criteria"]], ["creativity", "composition"])

    def test_trend_is_capped(self):
        rows = [row(i, 50 + (i % 5), full()) for i in range(1, 40)]
        self.assertEqual(len(trends.compute_review_stats(rows)["trend"]), trends.TREND_LIMIT)


class PracticeTests(unittest.TestCase):
    def test_every_criterion_has_a_plan(self):
        for crit in rubric.CRITERIA:
            self.assertIsNotNone(practice.suggestion_for(crit.slug), crit.slug)

    def test_unknown_criterion(self):
        self.assertIsNone(practice.suggestion_for("vibes"))

    def test_pinned_slugs_exist_in_the_catalog(self):
        kinds = {
            "project": {p["slug"] for p in data.PROJECTS},
            "visual_language": {v["slug"] for v in data.VISUAL_LANGUAGES},
            "mood": {m["slug"] for m in data.MOODS},
            "industry": {i["slug"] for i in data.INDUSTRIES},
            "location": {l["slug"] for l in data.LOCATIONS},
            "era": {e["slug"] for e in data.ERAS},
        }
        for crit, plan in practice.PRACTICE.items():
            for slot, slug in plan["locked"].items():
                self.assertIn(slot, kinds, f"{crit}: unknown slot {slot}")
                self.assertIn(slug, kinds[slot], f"{crit}: {slot}={slug} isn't in the catalog")

    def test_modes_are_valid(self):
        valid = {"roulette", "custom", "quick_fire", "no_mercy", "blind", "yazo"}
        for plan in practice.PRACTICE.values():
            self.assertIn(plan["mode"], valid)
            self.assertIn(plan["size"], data.SIZES)

    def test_suggestion_is_a_copy(self):
        a = practice.suggestion_for("typography")
        a["locked"]["project"] = "hacked"
        self.assertNotEqual(practice.suggestion_for("typography")["locked"]["project"], "hacked")


if __name__ == "__main__":
    unittest.main()
