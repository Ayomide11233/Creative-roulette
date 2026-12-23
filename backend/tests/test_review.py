"""Tests for the creative review logic. Run from backend/:

    python -m unittest discover -s tests -v

No database, no Ollama and no GPU needed: the model is faked.
"""

import unittest

from tests import _env

_env.install()

from app.services import ollama  # noqa: E402
from app.services.ollama import OllamaError  # noqa: E402
from app.services.review import pipeline, rubric, schemas  # noqa: E402
from app.services.review.context import ReviewContext  # noqa: E402
from app.services.review.mapping import result_to_fields  # noqa: E402
from app.services.review.media import PreparedImage, PreparedMedia  # noqa: E402
from app.services.review.schemas import ReviewSchemaError  # noqa: E402
from app.services.review.scoring import compute_scores  # noqa: E402


def make_ctx(**over):
    d = dict(
        client_name="Lumen Quarterly", client_type="Magazine", location="Berlin",
        project_label="Editorial spread", project_slug="editorial", problem="Outgrown identity.",
        audience="Practitioners", mood="Raw", visual_language="Oversized typography",
        energy="Quiet", era="1990s", size_label="standard",
        constraints=[{"slug": "no-gradients", "text": "No gradients."}, {"slug": "two-typefaces", "text": "Max two typefaces."}],
        deliverables=["Opening spread", "Cover"], project_mediums=["typography", "photography"],
        visual_language_medium="typography", concept="One huge headline.",
    )
    d.update(over)
    return ReviewContext.from_dict(d)


def make_media(n=2):
    return PreparedMedia(images=[PreparedImage(f"w{i}.png", None, 800, 600, b"fakejpeg") for i in range(n)])


def judge_payload(applicable, score=68, evidence="A large headline crosses the page edge; two weights of one sans."):
    return {
        "criteria": [
            {"criterion": s, "evidence": evidence, "band": rubric.band_for(score), "score": score,
             "confidence": "medium", "comment": "Reasonable."} for s in applicable
        ],
        "strengths": ["Bold headline"], "improvements": ["Weak hierarchy below the fold"],
        "suggestions": ["Test the headline at half the size"], "verdict": "A confident start with unresolved hierarchy.",
        "confidence": "medium",
    }


class FakeModel:
    """Answers each pipeline stage by recognising its system prompt."""

    def __init__(self, ctx, judge=None, checks=None, fail_observe=False, judge_failures=0):
        self.ctx, self.judge, self.checks = ctx, judge, checks
        self.fail_observe, self.judge_failures = fail_observe, judge_failures
        self.calls, self.users = [], []

    def __call__(self, *, model, system, user, images_b64=None, schema=None, num_predict=600):
        self.users.append(user)
        if system.startswith("You describe"):
            self.calls.append("observe")
            if self.fail_observe:
                raise OllamaError("The review model didn't return valid JSON (x).")
            return ({"kind": "poster", "summary": "A poster with a huge headline.", "layout": "centred",
                     "colours": "black, red", "visible_text": "LUMEN", "typefaces": "one sans", "details": "flat"}, "{}")
        if system.startswith("You check"):
            self.calls.append("checks")
            data = self.checks or {
                "constraints": [{"id": 1, "status": "met", "evidence": "flat"}, {"id": 2, "status": "met", "evidence": "one sans"}],
                "deliverables": [{"id": 1, "status": "present", "evidence": "image 1"}, {"id": 2, "status": "present", "evidence": "image 2"}],
            }
            return data, "{}"
        self.calls.append("judge")
        if self.judge_failures > 0:
            self.judge_failures -= 1
            bad = judge_payload(self.ctx.applicable)
            bad["criteria"] = bad["criteria"][:-1]  # missing one criterion
            return bad, "{}"
        return (self.judge or judge_payload(self.ctx.applicable)), "{}"


class RubricTests(unittest.TestCase):
    def test_typography_only_when_typographic(self):
        self.assertIn("typography", rubric.applicable_criteria(["typography"], None, []))
        self.assertIn("typography", rubric.applicable_criteria([], "typography", []))
        self.assertIn("typography", rubric.applicable_criteria([], None, ["one-typeface"]))
        self.assertNotIn("typography", rubric.applicable_criteria(["photography"], "photography", ["no-gradients"]))

    def test_weights_normalise_and_adjust(self):
        applicable = rubric.applicable_criteria(["typography"], None, [])
        w = rubric.weights_for("editorial", applicable)
        self.assertAlmostEqual(sum(w.values()), 1.0, places=6)
        self.assertGreater(w["typography"], rubric.weights_for(None, applicable)["typography"])
        w2 = rubric.weights_for(None, [s for s in applicable if s != "typography"])
        self.assertAlmostEqual(sum(w2.values()), 1.0, places=6)

    def test_bands(self):
        self.assertEqual(rubric.band_for(0), "not_yet")
        self.assertEqual(rubric.band_for(19), "not_yet")
        self.assertEqual(rubric.band_for(39), "developing")
        self.assertEqual(rubric.band_for(52), "competent")
        self.assertEqual(rubric.band_for(79), "strong")
        self.assertEqual(rubric.band_for(80), "exceptional")
        self.assertEqual([rubric.rating_for(x) for x in (0, 20, 52, 55, 100)], [0.0, 1.0, 2.6, 2.8, 5.0])


class SchemaTests(unittest.TestCase):
    A = rubric.applicable_criteria(["typography"], None, [])

    def test_valid(self):
        j = schemas.validate_judgement(judge_payload(self.A), self.A)
        self.assertEqual(set(j.criteria), set(self.A))

    def test_score_outside_band_is_clamped(self):
        p = judge_payload(self.A)
        p["criteria"][0].update(band="competent", score=95)
        j = schemas.validate_judgement(p, self.A)
        self.assertEqual(j.criteria[self.A[0]].score, 59)
        self.assertIsNotNone(j.criteria[self.A[0]].repaired)

    def test_missing_criterion_rejected_with_hint(self):
        p = judge_payload(self.A)
        p["criteria"].pop()
        with self.assertRaises(ReviewSchemaError) as cm:
            schemas.validate_judgement(p, self.A)
        self.assertIn(self.A[-1], str(cm.exception))

    def test_unknown_and_duplicate_criteria_ignored(self):
        p = judge_payload(self.A)
        p["criteria"].append({"criterion": "vibes", "evidence": "x", "band": "strong", "score": 99, "confidence": "high", "comment": "x"})
        p["criteria"].append(dict(p["criteria"][0], score=10, band="not_yet"))
        j = schemas.validate_judgement(p, self.A)
        self.assertEqual(j.criteria[self.A[0]].score, 68)
        self.assertNotIn("vibes", j.criteria)

    def test_bad_score_type_and_empty_lists(self):
        p = judge_payload(self.A)
        p["criteria"][0]["score"] = "great"
        with self.assertRaises(ReviewSchemaError):
            schemas.validate_judgement(p, self.A)
        p = judge_payload(self.A)
        p["strengths"] = []
        with self.assertRaises(ReviewSchemaError):
            schemas.validate_judgement(p, self.A)

    def test_checks_fill_missing_as_unclear(self):
        cons, dels = schemas.validate_checks(
            {"constraints": [{"id": 1, "status": "violated", "evidence": "gradient"}], "deliverables": []},
            ["a", "b"], ["x"])
        self.assertEqual([c["status"] for c in cons], ["violated", "unclear"])
        self.assertEqual(dels[0]["status"], "unclear")

    def test_json_schema_shape(self):
        s = schemas.judge_schema(self.A)
        self.assertEqual(s["properties"]["criteria"]["items"]["properties"]["criterion"]["enum"], self.A)


class ScoringTests(unittest.TestCase):
    A = rubric.applicable_criteria(["typography"], None, [])

    def j(self, score=70, evidence="Concrete evidence of a specific visible thing."):
        return schemas.validate_judgement(judge_payload(self.A, score, evidence), self.A)

    def test_overall_is_weighted_mean(self):
        r = compute_scores(self.j(70), self.A, "editorial", [], [])
        self.assertEqual(r.overall, 70)
        self.assertEqual(r.band, "strong")
        self.assertAlmostEqual(sum(c.weight for c in r.criteria), 1.0, places=2)

    def test_violated_constraint_caps_brief_interpretation(self):
        cons = [{"status": "violated"}, {"status": "met"}]
        r = compute_scores(self.j(80), self.A, None, cons, [])
        bi = next(c for c in r.criteria if c.criterion == "brief_interpretation")
        self.assertEqual(bi.score, 55)
        r2 = compute_scores(self.j(80), self.A, None, [{"status": "violated"}, {"status": "violated"}], [])
        self.assertEqual(next(c for c in r2.criteria if c.criterion == "brief_interpretation").score, 45)
        self.assertTrue(r.adjustments)

    def test_missing_deliverables_reduce_brief_interpretation(self):
        dels = [{"status": "present"}, {"status": "missing"}]
        r = compute_scores(self.j(70), self.A, None, [], dels)
        bi = next(c for c in r.criteria if c.criterion == "brief_interpretation")
        self.assertEqual(bi.score, round(70 * (0.6 + 0.4 * 0.5)))

    def test_unclear_checks_do_not_penalise(self):
        r = compute_scores(self.j(70), self.A, None, [{"status": "unclear"}], [{"status": "unclear"}])
        self.assertEqual(r.overall, 70)
        self.assertFalse(r.adjustments)

    def test_high_score_without_evidence_capped(self):
        r = compute_scores(self.j(90, evidence="nice"), self.A, None, [], [])
        self.assertTrue(all(c.score <= 80 for c in r.criteria))

    def test_typography_low_confidence_without_readable_text(self):
        r = compute_scores(self.j(70), self.A, None, [], [], typography_text_seen=False)
        self.assertEqual(next(c for c in r.criteria if c.criterion == "typography").confidence, "low")

    def test_overall_confidence(self):
        j = self.j(70)
        for c in j.criteria.values():
            c.confidence = "high"
        j.confidence = "high"
        self.assertEqual(compute_scores(j, self.A, None, [], []).confidence, "high")
        for c in j.criteria.values():
            c.confidence = "low"
        self.assertEqual(compute_scores(j, self.A, None, [], []).confidence, "low")


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self._orig = (ollama.chat_json, ollama.require_model)
        ollama.require_model = lambda name: None

    def tearDown(self):
        ollama.chat_json, ollama.require_model = self._orig

    def run_with(self, fake, media=None, ctx=None):
        ollama.chat_json = fake
        return pipeline.run_pipeline(ctx or make_ctx(), media or make_media())

    def test_happy_path(self):
        ctx = make_ctx()
        fake = FakeModel(ctx)
        r = self.run_with(fake, ctx=ctx)
        self.assertEqual(r.status, "complete", r.error)
        self.assertEqual(fake.calls, ["observe", "observe", "checks", "judge"])
        self.assertEqual(r.score.overall, 68)
        self.assertEqual(len(r.observations), 2)
        self.assertEqual(r.observations[0]["label"], "w0.png")

    def test_retry_after_invalid_judgement_includes_hint(self):
        ctx = make_ctx()
        fake = FakeModel(ctx, judge_failures=1)
        r = self.run_with(fake, ctx=ctx)
        self.assertEqual(r.status, "complete", r.error)
        self.assertEqual(fake.calls.count("judge"), 2)
        self.assertIn("previous answer was rejected", fake.users[-1])
        self.assertIn("Missing criteria", fake.users[-1])

    def test_gives_up_after_retries_without_inventing_scores(self):
        ctx = make_ctx()
        r = self.run_with(FakeModel(ctx, judge_failures=5), ctx=ctx)
        self.assertEqual(r.status, "failed")
        self.assertIsNone(r.score)
        self.assertIn("unusable output", r.error)

    def test_violated_constraint_flows_into_score(self):
        ctx = make_ctx()
        checks = {"constraints": [{"id": 1, "status": "violated", "evidence": "gradient in cover"}, {"id": 2, "status": "met", "evidence": ""}],
                  "deliverables": [{"id": 1, "status": "present", "evidence": ""}, {"id": 2, "status": "present", "evidence": ""}]}
        r = self.run_with(FakeModel(ctx, checks=checks), ctx=ctx)
        bi = next(c for c in r.score.criteria if c.criterion == "brief_interpretation")
        self.assertEqual(bi.score, 55)
        self.assertLess(r.score.overall, 68)

    def test_unreadable_images_fail_cleanly(self):
        ctx = make_ctx()
        r = self.run_with(FakeModel(ctx, fail_observe=True), ctx=ctx)
        self.assertEqual(r.status, "failed")
        self.assertIn("couldn't read any of the images", r.error)

    def test_not_assessable(self):
        media = PreparedMedia(problems=["a.png looks blank."])
        r = self.run_with(FakeModel(make_ctx()), media=media)
        self.assertEqual(r.status, "not_assessable")
        self.assertIn("blank", r.error)

    def test_model_not_installed(self):
        def missing(name):
            raise OllamaError(f"The review model '{name}' isn't installed. Run: ollama pull {name}")
        ollama.require_model = missing
        r = self.run_with(FakeModel(make_ctx()))
        self.assertEqual(r.status, "failed")
        self.assertIn("ollama pull", r.error)

    def test_transport_error_fails_without_retry_storm(self):
        calls = []

        def boom(**kw):
            calls.append(1)
            raise OllamaError("Can't reach Ollama at http://localhost:11434.")
        r = self.run_with(boom)
        self.assertEqual(r.status, "failed")
        self.assertEqual(len(calls), 1)

    def test_no_typography_criterion_for_photo_brief(self):
        ctx = make_ctx(project_mediums=["photography"], visual_language_medium="photography",
                       constraints=[{"slug": "no-gradients", "text": "No gradients."}])
        self.assertNotIn("typography", ctx.applicable)
        r = self.run_with(FakeModel(ctx), ctx=ctx)
        self.assertEqual(r.status, "complete", r.error)
        self.assertNotIn("typography", [c.criterion for c in r.score.criteria])

    def test_mapping_to_database_fields(self):
        ctx = make_ctx()
        r = self.run_with(FakeModel(ctx), ctx=ctx)
        fields, rows = result_to_fields(r, ctx.applicable)
        self.assertEqual(fields["status"], "complete")
        self.assertEqual(fields["overall_score"], 68)
        self.assertEqual(len(rows), len(rubric.CRITERIA))
        self.assertTrue(all(row["applicable"] for row in rows))
        self.assertEqual(sum(row["weight"] for row in rows if row["applicable"]) > 0.99, True)

    def test_mapping_not_applicable_row_and_failure(self):
        ctx = make_ctx(project_mediums=["photography"], visual_language_medium="photography", constraints=[])
        r = self.run_with(FakeModel(ctx), ctx=ctx)
        _, rows = result_to_fields(r, ctx.applicable)
        typo = next(x for x in rows if x["criterion"] == "typography")
        self.assertFalse(typo["applicable"])
        self.assertIsNone(typo["score"])
        failed = pipeline.PipelineResult(status="failed", error="x")
        fields, rows = result_to_fields(failed, ctx.applicable)
        self.assertEqual(rows, [])
        self.assertEqual(fields["status"], "failed")


if __name__ == "__main__":
    unittest.main()
