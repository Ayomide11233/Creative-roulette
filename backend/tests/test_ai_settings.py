"""Per-user AI settings: providers, key handling, URL safety, resolution, isolation.

    python -m unittest discover -s tests -v

No Ollama, no network and no paid key needed: every provider call is mocked at
the httpx boundary, and the API tests use an in-memory SQLite database.
"""

from __future__ import annotations

import json
import logging
import unittest
import uuid
from unittest import mock

from importlib.util import find_spec


def _real(module: str) -> bool:
    """True only for an installed package (tests/_env.py may have registered a stand-in)."""
    try:
        return find_spec(module) is not None
    except ValueError:  # a stand-in module has no __spec__
        return False


# Checked before _env.install(), which registers stand-ins for missing packages.
# These tests need the real stack: pip install -r requirements.txt
HAVE_STACK = all(_real(m) for m in ("fastapi", "pydantic_settings", "sqlalchemy", "httpx", "jwt"))

from tests import _env  # noqa: E402

_env.install()

if HAVE_STACK:
    import httpx

SECRET = "sk-test-SECRET-1234567890abcdef"
SECRET_B = "sk-test-OTHER-0987654321fedcba"


def resp(status=200, payload=None, url="https://example.test/x", text=None):
    req = httpx.Request("GET", url)
    if text is not None:
        return httpx.Response(status, text=text, request=req)
    return httpx.Response(status, json=payload if payload is not None else {}, request=req)


@unittest.skipUnless(HAVE_STACK, "needs fastapi, httpx and sqlalchemy")
class KeyStoreTests(unittest.TestCase):
    def setUp(self):
        from app.services.llm.keystore import SessionKeyStore

        self.now = [1000.0]
        self.store = SessionKeyStore(clock=lambda: self.now[0])

    def test_put_get_and_expiry(self):
        self.store.put("u1", "openai", SECRET, ttl_seconds=60)
        self.assertEqual(self.store.key_for("u1", "openai", None), SECRET)
        self.now[0] += 61
        self.assertIsNone(self.store.get("u1"))
        self.assertIsNone(self.store.key_for("u1", "openai", None))

    def test_key_is_bound_to_provider_and_address(self):
        self.store.put("u1", "openai_compatible", SECRET, 60, base_url="https://a.example/v1")
        self.assertIsNone(self.store.key_for("u1", "openai_compatible", "https://evil.example/v1"))
        self.assertIsNone(self.store.key_for("u1", "openai", None))
        self.assertEqual(self.store.key_for("u1", "openai_compatible", "https://a.example/v1"), SECRET)

    def test_users_are_isolated_and_clear_works(self):
        self.store.put("u1", "openai", SECRET, 60)
        self.store.put("u2", "anthropic", SECRET_B, 60)
        self.assertEqual(self.store.key_for("u2", "anthropic", None), SECRET_B)
        self.assertIsNone(self.store.key_for("u2", "openai", None))
        self.assertTrue(self.store.clear("u1"))
        self.assertIsNone(self.store.get("u1"))

    def test_key_never_in_repr_or_public_view(self):
        conn = self.store.put("u1", "openai", SECRET, 60)
        self.assertNotIn(SECRET, repr(conn))
        self.assertNotIn(SECRET, json.dumps(conn.public()))


@unittest.skipUnless(HAVE_STACK, "needs fastapi, httpx and sqlalchemy")
class UrlSafetyTests(unittest.TestCase):
    def test_normalize(self):
        from app.services.llm.urls import normalize_base_url

        self.assertEqual(normalize_base_url(" http://LOCALHOST:11434/ "), "http://localhost:11434")
        self.assertEqual(normalize_base_url("localhost:11434"), "http://localhost:11434")
        self.assertEqual(normalize_base_url("https://openrouter.ai/api/v1/"), "https://openrouter.ai/api/v1")

    def test_rejects_unsafe_shapes(self):
        from app.services.llm.errors import AIError
        from app.services.llm.urls import normalize_base_url

        for bad in ("ftp://host", "http://user:pass@host:11434", "http://host/?x=1", "http://host/#a",
                    "http://169.254.169.254", "http://[fe80::1]:80", "", "http://host:99999", "http://a b"):
            with self.assertRaises(AIError, msg=bad):
                normalize_base_url(bad)

    def test_destination_policy(self):
        from app.services.llm.errors import AIError
        from app.services.llm.urls import check_destination

        def fake_resolve(ip):
            return lambda *a, **k: [(2, 1, 6, "", (ip, 80))]

        with mock.patch("socket.getaddrinfo", fake_resolve("127.0.0.1")):
            check_destination("http://localhost:11434", allow_private=True)  # self-hosted: fine
            with self.assertRaises(AIError) as cm:
                check_destination("http://localhost:11434", allow_private=False)
            self.assertEqual(cm.exception.kind, "unsafe_url")
        with mock.patch("socket.getaddrinfo", fake_resolve("169.254.169.254")):  # a DNS name pointing at metadata
            with self.assertRaises(AIError):
                check_destination("http://metadata.example", allow_private=True)
        with mock.patch("socket.getaddrinfo", fake_resolve("93.184.216.34")):
            check_destination("https://example.com", allow_private=False)


@unittest.skipUnless(HAVE_STACK, "needs fastapi, httpx and sqlalchemy")
class CatalogTests(unittest.TestCase):
    def test_vision_rules(self):
        from app.services.llm import catalog

        self.assertTrue(catalog.openai_vision("gpt-4o-mini"))
        self.assertTrue(catalog.openai_vision("gpt-5-mini"))
        self.assertFalse(catalog.openai_vision("gpt-3.5-turbo"))
        self.assertFalse(catalog.openai_vision("o3-mini"))
        self.assertIsNone(catalog.openai_vision("mistral-large"))
        self.assertTrue(catalog.gemini_vision("gemini-2.5-flash"))
        self.assertFalse(catalog.gemini_vision("gemini-1.0-pro"))
        self.assertTrue(catalog.anthropic_vision("claude-x", {"image_input": {"supported": True}}))
        self.assertFalse(catalog.anthropic_vision("claude-x", {"image_input": {"supported": False}}))
        self.assertFalse(catalog.openai_is_chat_model("text-embedding-3-small"))
        self.assertFalse(catalog.openai_is_chat_model("gpt-4o-audio-preview"))

    def test_model_names(self):
        from app.services.llm import catalog

        for ok in ("llama3.2", "gemma3:4b", "openai/gpt-4o", "qwen2.5vl:7b", "claude-opus-5-5"):
            self.assertTrue(catalog.valid_model_name(ok), ok)
        for bad in ("", "../etc", "a b", "x?y", "-flag"):
            self.assertFalse(catalog.valid_model_name(bad), bad)

    def test_strict_schema(self):
        from app.services.llm.providers import strict_schema
        from app.services.review import schemas

        s = strict_schema(schemas.judge_schema(["creativity"]))
        self.assertFalse(s["additionalProperties"])
        self.assertNotIn("minItems", s["properties"]["criteria"])
        self.assertFalse(s["properties"]["criteria"]["items"]["additionalProperties"])


@unittest.skipUnless(HAVE_STACK, "needs fastapi, httpx and sqlalchemy")
class CloudProviderTests(unittest.TestCase):
    def test_openai_lists_chat_models_with_vision_and_key_only_in_header(self):
        from app.services.llm.providers import OpenAIProvider

        seen = {}

        def fake(method, url, headers=None, json=None, timeout=None, follow_redirects=None):
            seen.update(url=url, headers=headers, follow=follow_redirects)
            return resp(200, {"data": [{"id": "gpt-4o"}, {"id": "gpt-3.5-turbo"}, {"id": "text-embedding-3-small"}]})

        with mock.patch("httpx.request", fake):
            models = OpenAIProvider(SECRET).list_models()
        self.assertEqual({m.name: m.vision for m in models}, {"gpt-4o": True, "gpt-3.5-turbo": False})
        self.assertNotIn(SECRET, seen["url"])
        self.assertEqual(seen["headers"]["authorization"], f"Bearer {SECRET}")
        self.assertFalse(seen["follow"])

    def test_bad_key_maps_to_auth_failed_and_never_leaks(self):
        from app.services.llm.errors import AIError
        from app.services.llm.providers import AnthropicProvider, GeminiProvider, OpenAIProvider

        body = {"error": {"message": f"Incorrect API key provided: {SECRET}"}}
        for prov in (OpenAIProvider(SECRET), AnthropicProvider(SECRET), GeminiProvider(SECRET)):
            with self.subTest(prov.id), mock.patch("httpx.request", return_value=resp(401, body)), \
                    self.assertLogs("cbr.llm", level="WARNING") as logs:
                with self.assertRaises(AIError) as cm:
                    prov.list_models()
            self.assertEqual(cm.exception.kind, "auth_failed")
            self.assertNotIn(SECRET, str(cm.exception))
            self.assertNotIn(SECRET, "\n".join(logs.output))

    def test_provider_error_text_is_scrubbed(self):
        from app.services.llm.errors import AIError
        from app.services.llm.providers import OpenAIProvider

        body = {"error": {"message": f"weird thing about {SECRET}"}}
        with mock.patch("httpx.request", return_value=resp(400, body)), self.assertLogs("cbr.llm", "WARNING"):
            with self.assertRaises(AIError) as cm:
                OpenAIProvider(SECRET).chat_text(model="gpt-4o", system="s", messages=[{"role": "user", "content": "q"}])
        self.assertNotIn(SECRET, str(cm.exception))
        self.assertIn("[redacted]", str(cm.exception))

    def test_anthropic_json_with_images(self):
        from app.services.llm.providers import AnthropicProvider

        sent = {}

        def fake(method, url, headers=None, json=None, timeout=None, follow_redirects=None):
            sent.update(url=url, headers=headers, body=json)
            return resp(200, {"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"summary": "ok"}'}]})

        with mock.patch("httpx.request", fake):
            data, raw = AnthropicProvider(SECRET).chat_json(
                model="claude-opus-5-5", system="sys", user="look", images_b64=["AAAA"],
                schema={"type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"]},
            )
        self.assertEqual(data, {"summary": "ok"})
        self.assertEqual(sent["headers"]["x-api-key"], SECRET)
        self.assertEqual(sent["headers"]["anthropic-version"], "2026-10-21")
        self.assertNotIn("temperature", sent["body"])
        self.assertEqual(sent["body"]["output_config"]["format"]["type"], "json_schema")
        self.assertEqual(sent["body"]["messages"][0]["content"][0]["type"], "image")

    def test_anthropic_refusal(self):
        from app.services.llm.errors import AIError
        from app.services.llm.providers import AnthropicProvider

        with mock.patch("httpx.request", return_value=resp(200, {"stop_reason": "refusal", "content": []})):
            with self.assertRaises(AIError) as cm:
                AnthropicProvider(SECRET).chat_text(model="claude-opus-5-5", system="s",
                                                    messages=[{"role": "user", "content": "q"}])
        self.assertEqual(cm.exception.kind, "refused")

    def test_gemini_key_in_header_not_url(self):
        from app.services.llm.providers import GeminiProvider

        sent = {}

        def fake(method, url, headers=None, json=None, timeout=None, follow_redirects=None):
            sent.update(url=url, headers=headers)
            return resp(200, {"candidates": [{"content": {"parts": [{"text": "Hello there."}]}}]})

        with mock.patch("httpx.request", fake):
            text = GeminiProvider(SECRET).chat_text(model="gemini-2.5-flash", system="s",
                                                    messages=[{"role": "user", "content": "q"}])
        self.assertEqual(text, "Hello there.")
        self.assertNotIn(SECRET, sent["url"])
        self.assertEqual(sent["headers"]["x-goog-api-key"], SECRET)

    def test_unknown_model_maps_to_model_missing(self):
        from app.services.llm.errors import AIError
        from app.services.llm.providers import OpenAIProvider

        with mock.patch("httpx.request", return_value=resp(404, {"error": {"message": "no"}})), \
                self.assertLogs("cbr.llm", "WARNING"):
            with self.assertRaises(AIError) as cm:
                OpenAIProvider(SECRET).chat_text(model="gpt-nope", system="s", messages=[])
        self.assertEqual(cm.exception.kind, "model_missing")


def _fake_ollama(installed, caps=None, down=False):
    """Patch httpx.get/post for an Ollama server with `installed` models and per-model capabilities."""
    caps = caps or {}

    def get(url, headers=None, timeout=None, follow_redirects=None):
        if down:
            raise httpx.ConnectError("refused")
        return resp(200, {"models": [{"name": n} for n in installed]}, url=url)

    def post(url, headers=None, json=None, timeout=None, follow_redirects=None):
        if down:
            raise httpx.ConnectError("refused")
        if url.endswith("/api/show"):
            name = json["model"]
            if name not in caps:
                return resp(404, {"error": "not found"}, url=url)
            return resp(200, {"capabilities": caps[name]}, url=url)
        return resp(200, {"message": {"content": "A client answer."}}, url=url)

    local = mock.patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 11434))])
    return [mock.patch("httpx.get", get), mock.patch("httpx.post", post), local]


class _Patches:
    def __init__(self, patches):
        self.patches = patches

    def __enter__(self):
        for p in self.patches:
            p.start()

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()


@unittest.skipUnless(HAVE_STACK, "needs fastapi, httpx and sqlalchemy")
class LocalOllamaTests(unittest.TestCase):
    URL = "http://localhost:11434"

    def test_connection_succeeds_and_reports_vision(self):
        from app.api.routes.ai_settings import run_test

        installed = ["llama3.2:latest", "gemma3:4b"]
        caps = {"llama3.2:latest": ["completion"], "gemma3:4b": ["completion", "vision"]}
        with _Patches(_fake_ollama(installed, caps)):
            r = run_test("ollama", self.URL, "llama3.2", "gemma3:4b", None)
        self.assertTrue(r["ok"], r)
        self.assertEqual({m["name"]: m["vision"] for m in r["models"]}, {"llama3.2:latest": False, "gemma3:4b": True})
        self.assertTrue(r["text_model"]["found"])
        self.assertTrue(r["vision_model"]["vision"])

    def test_missing_models_reported_individually_with_install_command(self):
        from app.api.routes.ai_settings import run_test

        with _Patches(_fake_ollama(["llama3.2:latest"], {"llama3.2:latest": ["completion"]})):
            r = run_test("ollama", self.URL, "qwen3", "gemma3:4b", None)
        self.assertFalse(r["ok"])
        self.assertFalse(r["text_model"]["found"])
        self.assertEqual(r["text_model"]["install_command"], "ollama pull qwen3")
        self.assertEqual(r["vision_model"]["install_command"], "ollama pull gemma3:4b")
        self.assertIn("vision model isn't installed", r["vision_model"]["message"])

    def test_installed_is_not_assumed_to_be_vision(self):
        from app.api.routes.ai_settings import run_test

        with _Patches(_fake_ollama(["llama3.2:latest"], {"llama3.2:latest": ["completion"]})):
            r = run_test("ollama", self.URL, "llama3.2", "llama3.2", None)
        self.assertFalse(r["ok"])
        self.assertFalse(r["vision_model"]["vision"])
        self.assertIn("can't look at images", r["vision_model"]["message"])

    def test_unreachable_fails_gracefully(self):
        from app.api.routes.ai_settings import run_test

        with _Patches(_fake_ollama([], down=True)):
            r = run_test("ollama", self.URL, "llama3.2", "gemma3:4b", None)
        self.assertFalse(r["reachable"])
        self.assertEqual(r["error"]["kind"], "unreachable")
        self.assertIn("Check that Ollama is running", r["error"]["message"])

    def test_server_api_key_is_not_sent_to_a_user_address(self):
        from app.core.config import settings
        from app.services import ollama

        seen = {}

        def get(url, headers=None, timeout=None, follow_redirects=None):
            seen["headers"] = headers
            return resp(200, {"models": []}, url=url)

        with mock.patch.object(settings, "ollama_api_key", "server-secret-key", create=True), \
                mock.patch("httpx.get", get), \
                mock.patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 11434))]):
            ollama.installed_models("http://localhost:11434")
        self.assertNotIn("authorization", seen["headers"])


@unittest.skipUnless(HAVE_STACK, "needs fastapi, httpx and sqlalchemy")
class ResolutionTests(unittest.TestCase):
    def setUp(self):
        from app.services.llm.keystore import SessionKeyStore

        self.store = SessionKeyStore()

    def test_no_settings_means_server_env(self):
        from app.core.config import settings
        from app.services.llm.resolve import from_snapshot, server_config

        cfg = server_config()
        self.assertEqual((cfg.source, cfg.provider, cfg.vision_model), ("server", "ollama", settings.ollama_vision_model))
        self.assertEqual(from_snapshot("u", None).source, "server")
        self.assertEqual(from_snapshot("u", {"source": "server"}).source, "server")

    def test_cloud_without_connection_has_problem(self):
        from app.services.llm.resolve import config_from_values

        cfg = config_from_values("u1", "user", "openai", None, "gpt-4o", "gpt-4o", self.store)
        self.assertIsNotNone(cfg.problem)
        self.assertEqual(cfg.problem.kind, "not_connected")
        self.store.put("u1", "openai", SECRET, 60)
        cfg = config_from_values("u1", "user", "openai", None, "gpt-4o", "gpt-4o", self.store)
        self.assertIsNone(cfg.problem)
        self.assertNotIn(SECRET, repr(cfg))

    def test_snapshot_never_contains_the_key(self):
        from app.services.llm.resolve import config_from_values

        self.store.put("u1", "anthropic", SECRET, 60)
        cfg = config_from_values("u1", "user", "anthropic", None, "claude-opus-5-5", "claude-opus-5-5", self.store)
        self.assertNotIn(SECRET, json.dumps(cfg.snapshot()))

    def test_worker_rebuilds_each_reviews_own_user_config(self):
        """Two users, two keys, reviews queued in any order: each review uses its own user's key."""
        from app.services.llm.resolve import config_from_values, from_snapshot
        from app.services.review.models import review_model_for

        self.store.put("alice", "openai", SECRET, 60)
        self.store.put("bob", "anthropic", SECRET_B, 60)
        snap_a = config_from_values("alice", "user", "openai", None, "gpt-4o", "gpt-4o", self.store).snapshot()
        snap_b = config_from_values("bob", "user", "anthropic", None, "claude-opus-5-5", "claude-opus-5-5",
                                    self.store).snapshot()
        with mock.patch("app.services.llm.resolve.default_keystore", self.store):
            ma = review_model_for(from_snapshot("alice", snap_a))
            mb = review_model_for(from_snapshot("bob", snap_b))
        self.assertEqual(ma.chat_json.__self__.key, SECRET)
        self.assertEqual(mb.chat_json.__self__.key, SECRET_B)
        self.assertEqual(ma.name, "gpt-4o")
        self.assertEqual(mb.name, "claude-opus-5-5")

    def test_expired_session_fails_review_with_reconnect_message(self):
        from app.services.llm.errors import AIError
        from app.services.llm.resolve import from_snapshot
        from app.services.review.models import review_model_for

        snap = {"source": "user", "provider": "gemini", "base_url": None,
                "text_model": "gemini-2.5-flash", "vision_model": "gemini-2.5-flash"}
        with mock.patch("app.services.llm.resolve.default_keystore", self.store):
            with self.assertRaises(AIError) as cm:
                review_model_for(from_snapshot("carol", snap))
        self.assertEqual(cm.exception.kind, "not_connected")
        self.assertIn("connect again", str(cm.exception))

    def test_known_non_vision_cloud_model_is_refused_for_reviews(self):
        from app.services.llm.errors import AIError
        from app.services.llm.resolve import config_from_values
        from app.services.review.models import review_model_for

        self.store.put("u1", "openai", SECRET, 60)
        cfg = config_from_values("u1", "user", "openai", None, "gpt-3.5-turbo", "gpt-3.5-turbo", self.store)
        with self.assertRaises(AIError) as cm:
            review_model_for(cfg).require()
        self.assertEqual(cm.exception.kind, "not_vision")


@unittest.skipUnless(HAVE_STACK, "needs fastapi, httpx and sqlalchemy")
class ClientQATests(unittest.TestCase):
    BRIEF = {"seed": "s1", "client_name": "Lumen", "problem": "Outgrown identity.", "audience": "Practitioners",
             "constraints": [], "deliverables": ["Poster"]}

    def test_user_cloud_config_is_used(self):
        from app.services.ai import ask_client_detailed
        from app.services.llm.resolve import AIConfig

        cfg = AIConfig(source="user", provider="openai", base_url=None, text_model="gpt-4o",
                       vision_model="gpt-4o", api_key=SECRET)
        sent = {}

        def fake(method, url, headers=None, json=None, timeout=None, follow_redirects=None):
            sent.update(url=url, model=json["model"])
            return resp(200, {"choices": [{"message": {"content": "We sell to tired editors."}}]})

        with mock.patch("httpx.request", fake):
            answer, engine, notice = ask_client_detailed("Who is it for?", self.BRIEF, [], cfg)
        self.assertEqual((answer, engine, notice), ("We sell to tired editors.", "openai", None))
        self.assertEqual(sent["model"], "gpt-4o")

    def test_not_connected_falls_back_to_rules_and_says_why(self):
        from app.services.ai import ask_client_detailed
        from app.services.llm.resolve import config_from_values
        from app.services.llm.keystore import SessionKeyStore

        cfg = config_from_values("u1", "user", "anthropic", None, "claude-opus-5-5", "claude-opus-5-5",
                                 SessionKeyStore())
        answer, engine, notice = ask_client_detailed("Who is it for?", self.BRIEF, [], cfg)
        self.assertEqual(engine, "rules")
        self.assertTrue(answer)
        self.assertEqual(notice["kind"], "not_connected")
        self.assertTrue(notice["fix_in_settings"])

    def test_user_local_ollama_is_used(self):
        from app.services.ai import ask_client_detailed
        from app.services.llm.resolve import AIConfig

        cfg = AIConfig(source="user", provider="ollama", base_url="http://localhost:11434",
                       text_model="llama3.2", vision_model="gemma3:4b")
        with _Patches(_fake_ollama(["llama3.2:latest"])):
            answer, engine, notice = ask_client_detailed("Who is it for?", self.BRIEF, [], cfg)
        self.assertEqual((answer, engine), ("A client answer.", "ollama"))

    def test_server_env_path_still_works(self):
        from app.core.config import settings
        from app.services.ai import ask_client

        with mock.patch.object(settings, "ai_enabled", False, create=True):
            answer, engine = ask_client("Who is it for?", self.BRIEF, [])
        self.assertEqual(engine, "rules")
        self.assertTrue(answer)
        with mock.patch("httpx.post", return_value=resp(200, {"message": {"content": "Server answer."}})):
            answer, engine = ask_client("Who is it for?", self.BRIEF, [])
        self.assertEqual((answer, engine), ("Server answer.", "ollama"))


@unittest.skipUnless(HAVE_STACK, "needs fastapi, httpx and sqlalchemy")
class PipelineProviderTests(unittest.TestCase):
    def test_review_uses_the_given_model_not_the_server_one(self):
        from app.services import ollama
        from app.services.review import pipeline
        from app.services.review.pipeline import ReviewModel
        from tests.test_review import FakeModel, make_ctx, make_media

        ctx = make_ctx()
        fake = FakeModel(ctx)
        names = []

        def via_user(**kw):
            names.append(kw["model"])
            return fake(**kw)

        def server_must_not_be_called(**kw):
            raise AssertionError("server Ollama was used")

        with mock.patch.object(ollama, "chat_json", server_must_not_be_called):
            r = pipeline.run_pipeline(ctx, make_media(), model=ReviewModel("my-vision", via_user, lambda: None))
        self.assertEqual(r.status, "complete", r.error)
        self.assertEqual(set(names), {"my-vision"})

    def test_settings_problem_is_recorded_on_failure(self):
        from app.services.llm.errors import AIError
        from app.services.review import pipeline
        from app.services.review.mapping import result_to_fields
        from app.services.review.pipeline import ReviewModel
        from tests.test_review import make_ctx, make_media

        def missing():
            raise AIError("Your vision model isn't installed yet.", "model_missing")

        r = pipeline.run_pipeline(make_ctx(), make_media(), model=ReviewModel("x", lambda **k: None, missing))
        self.assertEqual((r.status, r.error_kind), ("failed", "model_missing"))
        fields, _ = result_to_fields(r, make_ctx().applicable)
        self.assertEqual(fields["raw_output"]["error_kind"], "model_missing")


# --- API ---------------------------------------------------------------------------


@unittest.skipUnless(HAVE_STACK, "needs fastapi, httpx and sqlalchemy")
class SettingsApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import StaticPool

        from app.db.session import get_db
        from app.main import api, app
        from app.models import User, UserAISettings

        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        User.__table__.create(cls.engine)
        UserAISettings.__table__.create(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine, autoflush=False, future=True)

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
        cls.api = api
        cls.get_db = get_db
        cls.client = TestClient(app)  # not a context manager: the review worker doesn't start

    @classmethod
    def tearDownClass(cls):
        cls.api.dependency_overrides.pop(cls.get_db, None)

    def setUp(self):
        from app.api.routes import ai_settings
        from app.core.security import create_access_token
        from app.models import User, UserAISettings
        from app.services.llm.keystore import SessionKeyStore
        from app.services.llm.ratelimit import SlidingWindowLimiter

        with self.Session() as db:
            db.query(UserAISettings).delete()
            db.query(User).delete()
            self.alice = User(email="a@x.test", handle="alice", display_name="A", password_hash="x")
            self.bob = User(email="b@x.test", handle="bob", display_name="B", password_hash="x")
            db.add_all([self.alice, self.bob])
            db.commit()
            self.alice_id, self.bob_id = self.alice.id, self.bob.id
        self.ha = {"Authorization": f"Bearer {create_access_token(str(self.alice_id))}"}
        self.hb = {"Authorization": f"Bearer {create_access_token(str(self.bob_id))}"}

        self.store = SessionKeyStore()
        self.patches = [
            mock.patch("app.services.llm.keystore.keystore", self.store),
            mock.patch.object(ai_settings, "keystore", self.store),
            mock.patch("app.services.llm.resolve.default_keystore", self.store),
            mock.patch.object(ai_settings, "limiter", SlidingWindowLimiter(10, 60)),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    LOCAL = {"provider": "ollama", "base_url": "http://localhost:11434/", "text_model": "llama3.2",
             "vision_model": "gemma3:4b"}

    def test_requires_sign_in(self):
        self.assertEqual(self.client.get("/api/settings/ai").status_code, 401)
        self.assertEqual(self.client.put("/api/settings/ai", json=self.LOCAL).status_code, 401)

    def test_get_save_reset(self):
        r = self.client.get("/api/settings/ai", headers=self.ha).json()
        self.assertEqual(r["mode"], "default")
        self.assertIsNone(r["settings"])
        self.assertEqual({p["id"] for p in r["providers"]},
                         {"ollama", "openai", "anthropic", "gemini", "openai_compatible"})

        r = self.client.put("/api/settings/ai", json=self.LOCAL, headers=self.ha)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["settings"]["base_url"], "http://localhost:11434")

        r = self.client.get("/api/settings/ai", headers=self.ha).json()
        self.assertEqual((r["mode"], r["settings"]["vision_model"]), ("custom", "gemma3:4b"))

        changed = dict(self.LOCAL, vision_model="qwen2.5vl:7b")
        self.client.put("/api/settings/ai", json=changed, headers=self.ha)
        self.assertEqual(self.client.get("/api/settings/ai", headers=self.ha).json()["settings"]["vision_model"],
                         "qwen2.5vl:7b")

        r = self.client.delete("/api/settings/ai", headers=self.ha).json()
        self.assertEqual(r["mode"], "default")

    def test_users_cannot_see_each_others_settings(self):
        self.client.put("/api/settings/ai", json=self.LOCAL, headers=self.ha)
        self.assertEqual(self.client.get("/api/settings/ai", headers=self.hb).json()["mode"], "default")
        self.client.delete("/api/settings/ai", headers=self.hb)  # Bob's reset leaves Alice alone
        self.assertEqual(self.client.get("/api/settings/ai", headers=self.ha).json()["mode"], "custom")

    def test_invalid_input(self):
        for bad in (dict(self.LOCAL, base_url="http://u:p@localhost:11434"),
                    dict(self.LOCAL, base_url="file:///etc/passwd"),
                    dict(self.LOCAL, base_url="http://169.254.169.254"),
                    dict(self.LOCAL, vision_model="bad model"),
                    dict(self.LOCAL, text_model=""),
                    dict(self.LOCAL, provider="skynet")):
            r = self.client.put("/api/settings/ai", json=bad, headers=self.ha)
            self.assertEqual(r.status_code, 422, (bad, r.text))
            self.assertIsInstance(r.json()["detail"], (str, list))

    def test_validation_errors_never_echo_the_key(self):
        r = self.client.post("/api/settings/ai/connection", headers=self.ha,
                             json={"provider": "not-a-provider", "api_key": SECRET, "text_model": "a",
                                   "vision_model": "b"})
        self.assertEqual(r.status_code, 422)
        self.assertNotIn(SECRET, r.text)
        r = self.client.post("/api/settings/ai/connection", headers=self.ha,
                             json={"provider": "openai", "api_key": SECRET + " with spaces",
                                   "text_model": "gpt-4o", "vision_model": "gpt-4o"})
        self.assertEqual(r.status_code, 422)
        self.assertNotIn(SECRET, r.text)

    def _models_ok(self):
        return mock.patch("httpx.request", return_value=resp(200, {"data": [{"id": "gpt-4o"}, {"id": "gpt-4o-mini"}]}))

    def test_connect_cloud_key_is_validated_kept_in_memory_and_never_returned(self):
        body = {"provider": "openai", "api_key": SECRET, "text_model": "gpt-4o-mini", "vision_model": "gpt-4o"}
        logger = logging.getLogger()
        with self._models_ok(), self.assertLogs(logger, level="DEBUG") as logs:
            logger.debug("start")
            r = self.client.post("/api/settings/ai/connection", json=body, headers=self.ha)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertNotIn(SECRET, r.text)
        self.assertNotIn(SECRET, "\n".join(logs.output))
        self.assertEqual(r.json()["connection"]["provider"], "openai")
        self.assertTrue(r.json()["test"]["ok"])
        self.assertEqual(self.store.key_for(self.alice_id, "openai", None), SECRET)

        # Not in the database either.
        from sqlalchemy import text as sql
        with self.engine.connect() as conn:
            dump = json.dumps([list(map(str, row)) for row in conn.execute(sql("select * from user_ai_settings"))])
        self.assertNotIn(SECRET, dump)

        # Reading settings shows a connection, never the key.
        r = self.client.get("/api/settings/ai", headers=self.ha)
        self.assertIsNotNone(r.json()["connection"])
        self.assertNotIn(SECRET, r.text)
        # Bob sees nothing of Alice's connection.
        self.assertIsNone(self.client.get("/api/settings/ai", headers=self.hb).json()["connection"])

        # Disconnect removes it.
        self.client.delete("/api/settings/ai/connection", headers=self.ha)
        self.assertIsNone(self.store.get(self.alice_id))

    def test_connect_with_bad_key_is_refused_and_nothing_is_stored(self):
        body = {"provider": "anthropic", "api_key": SECRET, "text_model": "claude-opus-5-5",
                "vision_model": "claude-opus-5-5"}
        err = {"error": {"type": "authentication_error", "message": f"invalid x-api-key {SECRET}"}}
        with mock.patch("httpx.request", return_value=resp(401, err)), self.assertLogs("cbr.llm", "WARNING"):
            r = self.client.post("/api/settings/ai/connection", json=body, headers=self.ha)
        self.assertEqual(r.status_code, 400)
        self.assertIn("didn't accept your API key", r.json()["detail"])
        self.assertNotIn(SECRET, r.text)
        self.assertIsNone(self.store.get(self.alice_id))

    def test_session_key_never_outlives_sign_in_token(self):
        from datetime import datetime, timedelta, timezone

        body = {"provider": "openai", "api_key": SECRET, "text_model": "gpt-4o-mini", "vision_model": "gpt-4o"}
        soon = datetime.now(timezone.utc) + timedelta(minutes=5)
        with self._models_ok(), mock.patch("app.api.routes.ai_settings.token_expiry", return_value=soon):
            r = self.client.post("/api/settings/ai/connection", json=body, headers=self.ha)
        expires = datetime.fromisoformat(r.json()["connection"]["expires_at"])
        self.assertLessEqual(expires, soon + timedelta(seconds=2))

    def test_switching_provider_drops_the_old_connection(self):
        body = {"provider": "openai", "api_key": SECRET, "text_model": "gpt-4o-mini", "vision_model": "gpt-4o"}
        with self._models_ok():
            self.client.post("/api/settings/ai/connection", json=body, headers=self.ha)
        self.client.put("/api/settings/ai", json=self.LOCAL, headers=self.ha)
        self.assertIsNone(self.store.get(self.alice_id))

    def test_logout_clears_the_key(self):
        self.store.put(self.alice_id, "openai", SECRET, 600)
        self.assertEqual(self.client.post("/api/auth/logout", headers=self.ha).status_code, 204)
        self.assertIsNone(self.store.get(self.alice_id))

    def test_test_endpoint_cloud_without_key_and_rate_limit(self):
        body = {"provider": "gemini", "text_model": "gemini-2.5-flash", "vision_model": "gemini-2.5-flash"}
        r = self.client.post("/api/settings/ai/test", json=body, headers=self.ha).json()
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["kind"], "not_connected")
        codes = [self.client.post("/api/settings/ai/test", json=body, headers=self.ha).status_code for _ in range(12)]
        self.assertIn(429, codes)

    def test_status_endpoints_follow_the_signed_in_user(self):
        self.client.put("/api/settings/ai", json={"provider": "anthropic", "text_model": "claude-opus-5-5",
                                                  "vision_model": "claude-opus-5-5"}, headers=self.ha)
        r = self.client.get("/api/ai/status", headers=self.ha).json()
        self.assertEqual((r["engine"], r["source"]), ("rules", "user"))
        self.assertTrue(r["fix_in_settings"])
        self.assertIn("connect again", r["reason"])
        self.store.put(self.alice_id, "anthropic", SECRET, 600)
        r = self.client.get("/api/ai/status", headers=self.ha)
        self.assertEqual(r.json()["engine"], "anthropic")
        self.assertNotIn(SECRET, r.text)
        # Bob has no settings: server default.
        self.assertEqual(self.client.get("/api/ai/status", headers=self.hb).json()["source"], "server")


if __name__ == "__main__":
    unittest.main()
