import logging
import os
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Creative Roulette API"
    database_url: str = "postgresql+psycopg://cbr:cbr@localhost:5432/cbr"

    # Leave unset (or a placeholder) and a random secret is generated once and kept in
    # SECRETS_DIR, so a fresh install is never running with a publicly known secret.
    jwt_secret: str = ""
    secrets_dir: str = "./var/secrets"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 14

    cors_origins: str = "http://localhost:3000"

    storage_backend: str = "local"
    upload_dir: str = "./var/uploads"
    public_base_url: str = "http://localhost:8000"
    max_upload_mb: int = 25

    ai_enabled: bool = True
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    ollama_api_key: str | None = None
    ollama_timeout_seconds: float = 60.0

    # Creative review (vision model; reads and scores the submitted work)
    ollama_vision_model: str = "gemma3:4b"
    review_image_max_edge: int = 896
    review_max_images: int = 4
    review_pdf_max_pages: int = 6
    review_pdf_dpi: int = 110
    review_jpeg_quality: int = 85
    review_max_pixels: int = 60_000_000
    review_min_edge: int = 200
    review_num_ctx: int = 8192
    review_timeout_seconds: float = 300.0
    review_keep_alive: str = "10m"
    review_temperature: float = 0.0
    review_seed: int = 7
    review_disable_thinking: bool = False  # set true for thinking models (e.g. Qwen 3.5)
    review_retries: int = 1                # extra attempts when a model returns invalid JSON

    # Review jobs (Phase 3)
    review_worker_enabled: bool = True     # needs a long-running API server; off on serverless
    review_max_runs_per_project: int = 3   # first review plus two re-runs (failed runs don't count)
    review_max_per_user_per_day: int = 10

    # Per-user AI settings (Settings page). Operational limits stay here, in the server env.
    # Self-hosted default: users may point at localhost / LAN Ollama. Set false on a shared
    # public server so users can't make it call into its own private network (SSRF).
    allow_private_ai_addresses: bool = True
    ai_session_key_minutes: int = 480       # session-only cloud keys live in memory this long at most
    ai_connection_tests_per_minute: int = 10
    cloud_ai_timeout_seconds: float = 60.0  # client Q&A and connection tests against cloud providers
    cloud_max_output_tokens: int = 16000    # includes reasoning tokens on thinking models

    # Product rules (tunable without touching logic)
    default_rerolls: int = 3
    max_harder_steps: int = 4

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


PLACEHOLDER_SECRETS ={"", "dev-only-secret-change-me", "change-me-to-a-long-random-string", "changeme", "secret"}


def ensure_jwt_secret(s: Settings) -> None:
    """Replace an empty or well-known JWT secret with a random one, generated once and reused.

    Anyone who knows the secret can sign in as any user, and the placeholders above are
    published in this repository, so they are never used to sign tokens.
    """
    if s.jwt_secret.strip() not in PLACEHOLDER_SECRETS:
        if len(s.jwt_secret) < 32:
            logging.getLogger("cbr.config").warning(
                "JWT_SECRET is shorter than 32 characters. Use a long random value, or remove it "
                "and one will be generated for you."
            )
        return
    path = Path(s.secrets_dir) / "jwt_secret"
    try:
        existing = path.read_text(encoding="utf-8").strip()
    except OSError:
        existing = ""
    if len(existing) >= 32:
        s.jwt_secret = existing
        return
    value = secrets.token_urlsafe(48)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    s.jwt_secret = value
    logging.getLogger("cbr.config").warning("Generated a random JWT secret in %s", path)


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    ensure_jwt_secret(s)
    return s


settings = get_settings()
