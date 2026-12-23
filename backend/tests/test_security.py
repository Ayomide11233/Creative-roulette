"""Security protections that matter once the code is public.

    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import tempfile
import unittest
from importlib.util import find_spec
from types import SimpleNamespace
from unittest import mock


def _real(module: str) -> bool:
    try:
        return find_spec(module) is not None
    except ValueError:
        return False


HAVE_STACK = all(_real(m) for m in ("fastapi", "pydantic_settings", "sqlalchemy", "httpx", "jwt"))

from tests import _env  # noqa: E402

_env.install()


@unittest.skipUnless(HAVE_STACK, "needs the backend requirements")
class SecretTests(unittest.TestCase):
    def test_placeholder_secret_is_replaced_and_reused(self):
        from app.core.config import PLACEHOLDER_SECRETS, ensure_jwt_secret

        with tempfile.TemporaryDirectory() as tmp:
            for placeholder in ("", "dev-only-secret-change-me", "change-me-to-a-long-random-string"):
                s = SimpleNamespace(jwt_secret=placeholder, secrets_dir=tmp)
                ensure_jwt_secret(s)
                self.assertNotIn(s.jwt_secret, PLACEHOLDER_SECRETS)
                self.assertGreaterEqual(len(s.jwt_secret), 32)
            first = s.jwt_secret
            again = SimpleNamespace(jwt_secret="", secrets_dir=tmp)
            ensure_jwt_secret(again)
            self.assertEqual(again.jwt_secret, first)  # same secret after a restart: nobody is signed out

    def test_a_chosen_secret_is_kept(self):
        from app.core.config import ensure_jwt_secret

        mine = "x" * 40
        s = SimpleNamespace(jwt_secret=mine, secrets_dir="/nonexistent")
        ensure_jwt_secret(s)
        self.assertEqual(s.jwt_secret, mine)

    def test_forged_tokens_are_rejected(self):
        import jwt

        from app.core.security import create_access_token, decode_token

        self.assertEqual(decode_token(create_access_token("u1")), "u1")
        for key, alg in (("dev-only-secret-change-me", "HS256"), ("change-me-to-a-long-random-string", "HS256"),
                         (None, "none")):
            forged = jwt.encode({"sub": "u1", "exp": 9_999_999_999}, key, algorithm=alg)
            self.assertIsNone(decode_token(forged), alg)
        self.assertIsNone(decode_token("not-a-token"))


@unittest.skipUnless(HAVE_STACK, "needs the backend requirements")
class PublicPortfolioTests(unittest.TestCase):
    def test_private_reflection_fields_are_not_published(self):
        from app.api import serializers

        full = {"title": "T", "reflection": {"difficult": "d", "would_change": "w", "satisfaction": 2,
                                             "constraint_that_helped": "c"}}
        with mock.patch.object(serializers, "project_out", return_value=full):
            out = serializers.public_project_out(object())
        self.assertEqual(out["reflection"], {"difficult": "d", "would_change": "w"})

    def test_portfolio_routes_use_the_public_view(self):
        import inspect

        from app.api.routes import portfolio

        src = inspect.getsource(portfolio)
        self.assertIn("public_project_out", src)
        self.assertNotIn("project_out(e.project)", src.replace("public_project_out(e.project)", ""))


@unittest.skipUnless(HAVE_STACK, "needs the backend requirements")
class LoginLimitTests(unittest.TestCase):
    def test_password_guessing_is_slowed_down(self):
        from fastapi.testclient import TestClient
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import StaticPool

        from app.api.routes import auth
        from app.core.security import hash_password
        from app.db.session import get_db
        from app.main import api, app
        from app.models import User
        from app.services.llm.ratelimit import SlidingWindowLimiter

        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        User.__table__.create(engine)
        Session = sessionmaker(bind=engine, future=True)
        with Session() as db:
            db.add(User(email="alice@example.com", handle="alice", display_name="A", password_hash=hash_password("right-pass")))
            db.commit()

        def get_test_db():
            with Session() as db:
                yield db
                db.commit()

        api.dependency_overrides[get_db] = get_test_db
        try:
            with mock.patch.object(auth, "login_by_ip", SlidingWindowLimiter(100, 300)), \
                    mock.patch.object(auth, "login_by_email", SlidingWindowLimiter(5, 300)):
                client = TestClient(app)
                codes = [client.post("/api/auth/login", json={"email": "alice@example.com", "password": f"guess{i}"}).status_code
                         for i in range(7)]
                self.assertEqual(codes[:5], [401] * 5)
                self.assertEqual(codes[5:], [429, 429])
                # Even the right password waits out the window, so guessing can't be confirmed early.
                r = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "right-pass"})
                self.assertEqual(r.status_code, 429)
        finally:
            api.dependency_overrides.pop(get_db, None)


if __name__ == "__main__":
    unittest.main()
