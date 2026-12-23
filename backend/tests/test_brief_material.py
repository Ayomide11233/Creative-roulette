"""Fresher briefs: freshness weighting, AI-generated brief material, and its isolation.

    python -m unittest discover -s tests -v

No AI and no Postgres needed: the AI is a fake provider, and the API tests run on
in-memory SQLite with the real seeded catalog.
"""

from __future__ import annotations

import random
import unittest
from importlib.util import find_spec


def _real(module: str) -> bool:
    """True only for an installed package (tests/_env.py may have registered a stand-in)."""
    try:
        return find_spec(module) is not None
    except ValueError:  # a stand-in module has no __spec__
        return False

from unittest import mock

HAVE_STACK = all(_real(m) for m in ("fastapi", "pydantic_settings", "sqlalchemy", "httpx", "jwt",
                                                     "slugify"))

from tests import _env  # noqa: E402

_env.install()

SECRET = "sk-test-SECRET-1234567890abcdef"


def seed_terms():
    from app.db.init_db import SEED_MAP
    from app.generator.engine import Term

    return [Term(kind=k, slug=i["slug"], label=i["label"], payload=i.get("payload", {}), weight=i.get("weight", 10))
            for k, items in SEED_MAP.items() for i in items]


class FakeProvider:
    """Answers each kind's prompt with canned items; records what it was asked."""

    def __init__(self, items_by_kind=None, error=None):
        self.items_by_kind = items_by_kind or {}
        self.error = error
        self.calls = []
        self.key = None

    def chat_json(self, *, model, system, user, images_b64=None, schema=None, num_predict=600, temperature=None):
        kind = next((k for k in GOOD if f"NEW {SPEC_BRIEF[k][:25]}" in user), None)
        self.calls.append({"kind": kind, "temperature": temperature, "model": model, "prompt": user})
        if self.error:
            raise self.error
        return {"items": self.items_by_kind.get(kind, GOOD.get(kind, []))}, "{}"


GOOD = {
    "location": [{"label": "Valparaíso", "texture": "a hill city of stairs and paint", "industries": ["art", "music", "nope"]}],
    "name_word": [{"label": "kalinda"}, {"label": "Two Words"}, {"label": "ODEON"}],
    "constraint": [{"label": "One shadow", "text": "Exactly one hard cast shadow in every piece.", "tier": 3,
                    "conflicts": ["no-gradients", "made-up"], "blocks_medium": "", "requires_medium": "photography"}],
    "mood": [{"label": "Feral", "mediums": ["texture", "illustration"]}],
    "client_type": [{"label": "Night-market food collective", "industries": ["food", "culture"], "scale": "small",
                     "tone": ["warm", "feral"], "projects": ["brand-identity"], "names": ["{word} NIGHT MARKET", "{bad}"],
                     "values": ["feeding people late", "cash only"], "needs": ["a second location"]}],
    "project": [{"label": "Festival wayfinding", "industries": ["culture"], "mediums": ["typography"],
                 "sizes": ["standard"], "deliverables": [{"label": "Map", "detail": "x"}, {"label": "Signs", "detail": "y"},
                                                          {"label": "Wristband", "detail": "z"}]}],
    "visual_language": [{"label": "Risograph collage", "medium": "texture", "moods": ["raw"]}],
    "audience_template": [{"label": "night owls", "template": "{age} people who only go out after midnight in {location}",
                           "industries": ["music"]}],
    "era": [{"label": "1920s Bauhaus"}],
    "energy": [{"label": "Calm → urgent"}],
}


def _spec_briefs():
    from app.services.material.rules import SPECS

    return {k: s.brief for k, s in SPECS.items()}


SPEC_BRIEF = _spec_briefs() if HAVE_STACK else {}


@unittest.skipUnless(HAVE_STACK, "needs the backend requirements")
class RulesTests(unittest.TestCase):
    def setUp(self):
        from app.services.material.rules import Vocab

        self.vocab = Vocab.from_terms(seed_terms())

    def accept(self, kind, items):
        from app.services.material.rules import SPECS, accept_items

        return accept_items(SPECS[kind], items, self.vocab)

    def test_unknown_tags_dropped_known_kept(self):
        ok, bad = self.accept("location", GOOD["location"])
        self.assertEqual(len(ok), 1)
        self.assertEqual(ok[0].payload["industries"], ["art", "music"])
        self.assertTrue(ok[0].slug.startswith("u-valparaiso-"))

    def test_location_needs_a_known_industry(self):
        ok, bad = self.accept("location", [{"label": "Atlantis", "texture": "underwater and damp", "industries": ["mermaids"]}])
        self.assertEqual(ok, [])
        self.assertIn("industries", bad[0])

    def test_existing_labels_and_batch_duplicates_rejected(self):
        ok, bad = self.accept("location", [
            {"label": "lagos", "texture": "already in the catalog", "industries": ["music"]},
            {"label": "Porto", "texture": "steep and tiled", "industries": ["food"]},
            {"label": "PORTO", "texture": "steep and tiled", "industries": ["food"]},
        ])
        self.assertEqual([a.label for a in ok], ["Porto"])
        self.assertEqual(len(bad), 2)

    def test_name_words(self):
        ok, bad = self.accept("name_word", GOOD["name_word"])
        self.assertEqual([a.label for a in ok], ["KALINDA"])  # "Two Words" invalid, ODEON exists
        self.assertEqual(len(bad), 2)

    def test_constraint_tags_cleaned(self):
        ok, _ = self.accept("constraint", GOOD["constraint"])
        p = ok[0].payload
        self.assertEqual((p["tier"], p["conflicts"], p.get("requires_medium")), (3, ["no-gradients"], "photography"))
        self.assertNotIn("blocks_medium", p)

    def test_client_type_patterns_must_use_known_placeholders(self):
        self.vocab.moods.append("feral")
        ok, _ = self.accept("client_type", GOOD["client_type"])
        self.assertEqual(ok[0].payload["names"], ["{word} NIGHT MARKET"])
        self.assertEqual(ok[0].payload["tone"], ["warm", "feral"])
        ok, bad = self.accept("client_type", [dict(GOOD["client_type"][0], label="Other", names=["{oops}"])])
        self.assertEqual(ok, [])

    def test_project_needs_enough_deliverables_for_its_sizes(self):
        ok, _ = self.accept("project", GOOD["project"])
        self.assertEqual(len(ok), 1)
        deep = dict(GOOD["project"][0], label="Deep thing", sizes=["deep"])
        ok, bad = self.accept("project", [deep])
        self.assertEqual(ok, [])
        self.assertIn("5 deliverables", bad[0])

    def test_audience_template_placeholders(self):
        ok, _ = self.accept("audience_template", GOOD["audience_template"])
        self.assertEqual(len(ok), 1)
        for bad_t in ("people somewhere without a city name at all", "{age} fans of {band} in {location}",
                      "{location} people with a {broken placeholder"):
            ok, bad = self.accept("audience_template", [{"label": "x2", "template": bad_t, "industries": ["music"]}])
            self.assertEqual(ok, [], bad_t)

    def test_real_local_model_mistakes_are_rejected(self):
        # What llama3.2 actually returned on a first live run: briefs posing as constraints,
        # and company names posing as client types.
        ok, _ = self.accept("constraint", [
            {"label": "Quick: Saffron-infused scent branding", "tier": 1,
             "text": "Use only warm colours and one typeface throughout."},
            {"label": "Saffron scent", "tier": 1,
             "text": "Design a logo and label for a fictional perfume brand that captures saffron."},
        ])
        self.assertEqual(ok, [])
        ok, _ = self.accept("client_type", [dict(GOOD["client_type"][0], label="STUDIO ZYMURGY", tone=["warm"]),
                                            dict(GOOD["client_type"][0], label="U-KALEIDOSCOPE", tone=["warm"])])
        self.assertEqual(ok, [])
        ok, _ = self.accept("client_type", [dict(GOOD["client_type"][0], label="family-run bakery", tone=["warm"])])
        self.assertEqual(ok[0].label, "Family-run bakery")

    def test_garbage_is_rejected_not_crashing(self):
        for junk in (None, "text", [1, 2], [{"nope": True}], [{"label": 5}]):
            ok, _ = self.accept("constraint", junk)
            self.assertEqual(ok, [])


@unittest.skipUnless(HAVE_STACK, "needs the backend requirements")
class GenerateTests(unittest.TestCase):
    def test_generates_in_dependency_order_with_creative_temperature(self):
        from app.services.material.generate import generate_material

        fake = FakeProvider()
        report = generate_material(fake, "llama3.2", seed_terms(), ["client_type", "mood", "location"])
        self.assertEqual([c["kind"] for c in fake.calls], ["mood", "location", "client_type"])
        self.assertTrue(all(c["temperature"] == 0.9 and c["model"] == "llama3.2" for c in fake.calls))
        # The client type may use the mood invented earlier in the same run.
        ct = next(a for a in report.accepted if a.kind == "client_type")
        new_mood = next(a for a in report.accepted if a.kind == "mood")
        self.assertIn(new_mood.slug, fake.calls[-1]["prompt"])
        self.assertEqual(report.added, {"mood": 1, "location": 1, "client_type": 1})
        self.assertIn("Lagos".lower(), fake.calls[1]["prompt"].lower())  # existing cities listed to avoid repeats
        self.assertTrue(ct.payload["projects"])

    def test_nothing_fitting_is_reported(self):
        from app.services.material.generate import generate_material

        fake = FakeProvider({"location": [{"label": "Nowhere"}]})
        report = generate_material(fake, "m", seed_terms(), ["location"])
        self.assertEqual(report.accepted, [])
        self.assertIn("didn't fit", report.notes[0])

    def test_bad_json_is_retried_once(self):
        from app.services.llm.errors import AIError
        from app.services.material.generate import generate_material

        fake = FakeProvider()
        calls = {"n": 0}
        real = fake.chat_json

        def flaky(**kw):
            calls["n"] += 1
            if calls["n"] == 1:
                raise AIError("The review model didn't return valid JSON (x).", "bad_output")
            return real(**kw)

        fake.chat_json = flaky
        report = generate_material(fake, "m", seed_terms(), ["era"])
        self.assertEqual(report.added, {"era": 1})
        self.assertEqual(calls["n"], 2)

    def test_settings_problems_stop_the_run(self):
        from app.services.llm.errors import AIError
        from app.services.material.generate import generate_material

        fake = FakeProvider(error=AIError("We couldn't reach your local AI.", "unreachable"))
        with self.assertRaises(AIError):
            generate_material(fake, "m", seed_terms(), ["era", "energy"])


@unittest.skipUnless(HAVE_STACK, "needs the backend requirements")
class FreshnessAndEngineTests(unittest.TestCase):
    def test_recently_seen_terms_become_rare(self):
        from app.generator.engine import Catalog, pick_location
        from app.services.catalog import freshen

        terms = [t for t in seed_terms() if t.kind in ("location", "industry")]
        usage = {("location", "lagos"): 0, ("location", "paris"): 5}
        cat = Catalog(freshen(terms, usage))
        music = cat.get("industry", "music")
        picks = [pick_location(cat, random.Random(i), music).slug for i in range(3000)]
        base = Catalog(terms)
        base_picks = [pick_location(base, random.Random(i), music).slug for i in range(3000)]
        self.assertLess(picks.count("lagos"), base_picks.count("lagos") * 0.2)
        self.assertLess(picks.count("paris"), base_picks.count("paris") * 0.6)

    def test_client_names_use_catalog_words_and_survive_bad_patterns(self):
        from app.generator.engine import Catalog, Term, make_client_name

        cat = Catalog([Term("name_word", "zz", "ZEPHYRA")])
        client = Term("client_type", "c", "C", {"names": ["{word} RECORDS"]})
        self.assertEqual(make_client_name(client, random.Random(1), cat), "Zephyra Records")
        broken = Term("client_type", "c", "C", {"names": ["{nope} X"]})
        self.assertEqual(make_client_name(broken, random.Random(1), cat), "Zephyra")

    def test_retired_terms_can_still_be_looked_up_but_never_picked(self):
        from app.generator.engine import Catalog, Term, pick_location

        live, gone = Term("location", "a", "A"), Term("location", "u-gone", "Gone")
        cat = Catalog([live, Term("industry", "music", "Music")], retired=[gone])
        self.assertEqual(cat.get("location", "u-gone"), gone)
        music = cat.get("industry", "music")
        self.assertEqual({pick_location(cat, random.Random(i), music).slug for i in range(200)}, {"a"})

    def test_generated_material_appears_in_spins_and_rerolls(self):
        from app.generator.engine import Catalog, Term, spin
        from app.generator.reroll import reroll

        mine = Term("location", "u-valparaiso-abcd", "Valparaíso",
                    {"industries": ["fashion", "music", "food", "art", "film", "technology", "architecture", "beauty",
                                    "culture", "sport", "publishing"], "texture": "stairs"}, weight=400)
        cat = Catalog(seed_terms() + [mine])
        brief = spin(cat, seed="s1")
        self.assertEqual(brief["components"]["location"]["slug"], mine.slug)
        # A brief that uses it can be rerolled even after the user deleted it.
        retired_cat = Catalog(seed_terms(), retired=[mine])
        state = dict(brief, harder_steps=0)
        patch = reroll(retired_cat, state, "mood")
        self.assertIn("mood", patch["components"])


# --- API on SQLite -----------------------------------------------------------------


def make_db():
    from sqlalchemy import create_engine
    from sqlalchemy.dialects.postgresql import JSONB
    from sqlalchemy.ext.compiler import compiles
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    @compiles(JSONB, "sqlite")
    def _jsonb_sqlite(type_, compiler, **kw):  # noqa: ANN001
        return "JSON"

    from app.db.init_db import seed_taxonomy
    from app.models import (Brief, BriefComponent, BriefConstraint, BriefMaterialSettings, ChallengeSession,
                            Deliverable, TaxonomyTerm, User, UserAISettings, UserCatalogTerm)

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (User, TaxonomyTerm, UserAISettings, UserCatalogTerm, BriefMaterialSettings, Brief,
                  BriefComponent, BriefConstraint, Deliverable, ChallengeSession):
        model.__table__.create(engine)
    Session = sessionmaker(bind=engine, autoflush=False, future=True, expire_on_commit=False)
    with Session() as db:
        seed_taxonomy(db)
    return engine, Session


@unittest.skipUnless(HAVE_STACK, "needs the backend requirements")
class MaterialApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient

        from app.db.session import get_db
        from app.main import api, app

        cls.engine, cls.Session = make_db()

        def get_test_db():
            db = cls.Session()
            try:
                yield db
                db.commit()
            except Exception:
                db.rollback()
                raise
            finally:
                db.close()

        api.dependency_overrides[get_db] = get_test_db
        cls.api, cls.get_db = api, get_db
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        cls.api.dependency_overrides.pop(cls.get_db, None)

    def setUp(self):
        from app.api.routes import material as material_route
        from app.core.security import create_access_token
        from app.models import Brief, BriefMaterialSettings, User, UserAISettings, UserCatalogTerm
        from app.services.llm.ratelimit import SlidingWindowLimiter
        from app.services.material import jobs as jobs_mod

        with self.Session() as db:
            for m in (UserCatalogTerm, BriefMaterialSettings, UserAISettings, Brief, User):
                db.query(m).delete()
            a = User(email="a@x.test", handle="alice", display_name="A", password_hash="x")
            b = User(email="b@x.test", handle="bob", display_name="B", password_hash="x")
            db.add_all([a, b])
            db.commit()
            self.alice, self.bob = a.id, b.id
        self.ha = {"Authorization": f"Bearer {create_access_token(str(self.alice))}"}
        self.hb = {"Authorization": f"Bearer {create_access_token(str(self.bob))}"}
        self.fake = FakeProvider()
        self.runner = jobs_mod.MaterialJobs(submit=lambda fn: fn(), session_factory=self.Session)
        self.patches = [
            mock.patch.object(jobs_mod, "jobs", self.runner),
            mock.patch.object(jobs_mod, "make_provider", lambda cfg: self.fake),
            mock.patch.object(material_route, "generate_limiter", SlidingWindowLimiter(4, 600)),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_requires_sign_in(self):
        self.assertEqual(self.client.get("/api/settings/material").status_code, 401)

    def test_view_counts_builtin_material(self):
        r = self.client.get("/api/settings/material", headers=self.ha).json()
        kinds = {k["id"]: k for k in r["kinds"]}
        self.assertEqual(kinds["location"]["builtin"], 14)
        self.assertEqual(kinds["name_word"]["builtin"], 27)
        self.assertEqual(r["status"]["state"], "idle")
        self.assertTrue(r["ai"]["available"])  # server default AI, no user settings
        self.assertFalse(r["auto_generate"])

    def test_generate_adds_private_material_used_by_spins(self):
        r = self.client.post("/api/settings/material/generate", headers=self.ha,
                             json={"kinds": ["location", "name_word", "constraint"]})
        self.assertEqual(r.status_code, 202, r.text)
        r = self.client.get("/api/settings/material", headers=self.ha).json()
        self.assertEqual(r["status"]["state"], "done", r["status"])
        self.assertEqual(r["status"]["added"], {"location": 1, "name_word": 1, "constraint": 1})
        labels = {t["label"] for t in r["terms"]}
        self.assertEqual(labels, {"Valparaíso", "KALINDA", "One shadow"})

        # Bob sees none of it: not in his material, not in his catalog.
        rb = self.client.get("/api/settings/material", headers=self.hb).json()
        self.assertEqual(rb["terms"], [])
        tb = self.client.get("/api/taxonomy", headers=self.hb).json()
        self.assertNotIn("Valparaíso", [x["label"] for x in tb["kinds"]["location"]])
        ta = self.client.get("/api/taxonomy", headers=self.ha).json()
        self.assertIn("Valparaíso", [x["label"] for x in ta["kinds"]["location"]])

        # Alice's spins draw from it (picking itself is covered by the engine tests); Bob's don't.
        from app.services.catalog import load_catalog_for_user

        with self.Session() as db:
            self.assertIn("Valparaíso", [t.label for t in load_catalog_for_user(db, self.alice).kind("location")])
            self.assertNotIn("Valparaíso", [t.label for t in load_catalog_for_user(db, self.bob).kind("location")])
        self.assertEqual(self.client.post("/api/briefs/spin", headers=self.ha, json={"size": "standard"}).status_code, 201)

    def test_users_cannot_delete_each_others_material(self):
        self.client.post("/api/settings/material/generate", headers=self.ha, json={"kinds": ["era"]})
        term = self.client.get("/api/settings/material", headers=self.ha).json()["terms"][0]
        self.assertEqual(self.client.delete(f"/api/settings/material/terms/{term['id']}", headers=self.hb).status_code, 404)
        self.assertEqual(self.client.delete("/api/settings/material/terms/not-a-uuid", headers=self.ha).status_code, 404)
        r = self.client.delete(f"/api/settings/material/terms/{term['id']}", headers=self.ha).json()
        self.assertEqual(r["terms"], [])

    def test_delete_all_and_rerolls_still_work(self):
        self.client.post("/api/settings/material/generate", headers=self.ha, json={"kinds": ["mood"]})
        self.client.delete("/api/settings/material/terms", headers=self.ha)
        self.assertEqual(self.client.get("/api/settings/material", headers=self.ha).json()["terms"], [])

    def test_generation_failure_is_reported_honestly(self):
        from app.services.llm.errors import AIError

        self.fake.error = AIError("We couldn't reach your local AI at http://localhost:11434.", "unreachable")
        self.client.post("/api/settings/material/generate", headers=self.ha, json={"kinds": ["era"]})
        st = self.client.get("/api/settings/material", headers=self.ha).json()["status"]
        self.assertEqual(st["state"], "failed")
        self.assertIn("couldn't reach", st["message"])

    def test_generate_needs_a_working_ai_and_valid_kinds(self):
        r = self.client.post("/api/settings/material/generate", headers=self.ha, json={"kinds": ["spaceships"]})
        self.assertEqual(r.status_code, 422)
        self.client.put("/api/settings/ai", headers=self.ha, json={"provider": "openai", "text_model": "gpt-4o",
                                                                   "vision_model": "gpt-4o"})
        r = self.client.post("/api/settings/material/generate", headers=self.ha, json={"kinds": ["era"]})
        self.assertEqual(r.status_code, 409)
        self.assertIn("connect again", r.json()["detail"])
        self.assertNotIn(SECRET, r.text)

    def test_rate_limited(self):
        codes = [self.client.post("/api/settings/material/generate", headers=self.ha,
                                  json={"kinds": ["era"]}).status_code for _ in range(6)]
        self.assertIn(429, codes)

    def test_auto_top_up_only_when_switched_on_and_running_low(self):
        from app.services.material import jobs as jobs_mod

        started = []
        with mock.patch.object(self.runner, "start", lambda *a, **k: started.append(a[2]) or True):
            for _ in range(10):
                self.client.post("/api/briefs/spin", headers=self.ha, json={"size": "standard"})
            self.assertEqual(started, [])  # switched off by default

            self.client.put("/api/settings/material", headers=self.ha, json={"auto_generate": True})
            with mock.patch.object(jobs_mod, "AUTO_COVERAGE", 0.0):
                self.client.post("/api/briefs/spin", headers=self.ha, json={"size": "standard"})
            self.assertEqual(len(started), 1)
            self.assertEqual(set(started[0]), set(jobs_mod.AUTO_KINDS))

        # Cooldown: a run that just finished blocks another top-up.
        with self.Session() as db:
            prefs = jobs_mod.prefs_row(db, self.alice)
            prefs.finished_at = jobs_mod.utcnow()
            db.commit()
            with mock.patch.object(jobs_mod, "AUTO_COVERAGE", 0.0):
                self.assertFalse(jobs_mod.maybe_auto_generate(db, self.alice, job_runner=self.runner))

    def test_your_last_brief_is_weighted_down_in_your_catalog_only(self):
        from app.services.catalog import load_catalog_for_user

        brief = self.client.post("/api/briefs/spin", headers=self.ha, json={"size": "standard"}).json()
        city = brief["components"]["location"]["slug"]
        constraint = brief["constraints"][0]["slug"]
        name_parts = {p.upper() for p in brief["client_name"].split()}
        with self.Session() as db:
            mine = load_catalog_for_user(db, self.alice)
            bobs = load_catalog_for_user(db, self.bob)
        self.assertLess(mine.get("location", city).weight, 1.0)            # 10 x 0.08
        self.assertEqual(bobs.get("location", city).weight, 10)            # Bob's catalog is unaffected
        self.assertLess(mine.get("constraint", constraint).weight, 1.0)
        # Whatever brand word the name used (some patterns use only a surname) is weighted down too.
        words = {t.label: t.weight for t in mine.kind("name_word")}
        for used in name_parts & set(words):
            self.assertLess(words[used], 1.0, used)
        if not name_parts & set(words):
            self.assertTrue(all(w >= 1.0 for w in words.values()))


if __name__ == "__main__":
    unittest.main()
