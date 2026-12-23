"""Lets the review tests run on a bare Python install.

If pydantic-settings, httpx or fastapi aren't installed, minimal stand-ins are
registered so the pure review logic can be tested. With the real packages
installed (pip install -r requirements.txt) this does nothing.
"""

import sys
import types


def install() -> None:
    try:
        import pydantic_settings  # noqa: F401
    except ImportError:
        cfg = types.ModuleType("app.core.config")

        class _Settings:
            storage_backend = "local"
            upload_dir = "./var/uploads"
            max_upload_mb = 25
            public_base_url = "http://localhost:8000"
            ollama_base_url = "http://localhost:11434"
            ollama_api_key = None
            ollama_vision_model = "gemma3:4b"
            review_image_max_edge = 896
            review_max_images = 4
            review_pdf_max_pages = 6
            review_pdf_dpi = 110
            review_jpeg_quality = 85
            review_max_pixels = 60_000_000
            review_min_edge = 200
            review_num_ctx = 8192
            review_timeout_seconds = 300.0
            review_keep_alive = "10m"
            review_temperature = 0.0
            review_seed = 7
            review_disable_thinking = False
            review_retries = 1
            review_worker_enabled = True
            review_max_runs_per_project = 3
            review_max_per_user_per_day = 10
            ai_enabled = True

        cfg.settings = _Settings()
        sys.modules["app.core.config"] = cfg

    try:
        import httpx  # noqa: F401
    except ImportError:
        h = types.ModuleType("httpx")

        class HTTPError(Exception):
            pass

        class HTTPStatusError(HTTPError):
            pass

        class TimeoutException(HTTPError):
            pass

        h.HTTPError, h.HTTPStatusError, h.TimeoutException = HTTPError, HTTPStatusError, TimeoutException
        sys.modules["httpx"] = h

    try:
        import fastapi  # noqa: F401
    except ImportError:
        f = types.ModuleType("fastapi")

        class HTTPException(Exception):
            def __init__(self, status_code, detail=None):
                self.status_code, self.detail = status_code, detail

        f.HTTPException = HTTPException
        f.UploadFile = type("UploadFile", (), {})
        f.status = types.SimpleNamespace(
            HTTP_415_UNSUPPORTED_MEDIA_TYPE=415, HTTP_413_REQUEST_ENTITY_TOO_LARGE=413, HTTP_400_BAD_REQUEST=400
        )
        sys.modules["fastapi"] = f
