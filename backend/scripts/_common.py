"""Shared helpers for the review command-line scripts."""

import sys
from pathlib import Path

REVIEWABLE_SUFFIXES = {".png", ".jpg", ".jpeg", ".pdf"}
REQUIRED_SETTINGS = [
    "ollama_base_url", "ollama_vision_model", "review_image_max_edge", "review_max_images",
    "review_pdf_max_pages", "review_pdf_dpi", "review_jpeg_quality", "review_max_pixels",
    "review_min_edge", "review_num_ctx", "review_timeout_seconds", "review_keep_alive",
    "review_temperature", "review_seed", "review_disable_thinking", "review_retries",
    "review_worker_enabled", "review_max_runs_per_project", "review_max_per_user_per_day",
]


def ensure_config() -> None:
    """Fail with a clear message if app/core/config.py doesn't have the review settings yet."""
    from app.core.config import settings

    missing = [name for name in REQUIRED_SETTINGS if not hasattr(settings, name)]
    if missing:
        print(
            "backend/app/core/config.py is out of date. It is missing: "
            + ", ".join(missing)
            + "\nCopy the 'Creative review' settings block from the new config.py into your Settings class.",
            file=sys.stderr,
        )
        raise SystemExit(2)


def collect_files(args: list[str]) -> list[Path]:
    """Expand arguments into reviewable files. Folders are searched one level deep.

    Reports every problem at once instead of crashing on the first one.
    """
    files: list[Path] = []
    problems: list[str] = []
    for raw in args:
        path = Path(raw)
        if not path.exists():
            problems.append(f"Not found: {raw}  (looked in {Path.cwd()})")
        elif path.is_dir():
            found = sorted(p for p in path.iterdir() if p.is_file() and p.suffix.lower() in REVIEWABLE_SUFFIXES)
            if not found:
                problems.append(f"No PNG, JPG or PDF files inside folder: {raw}")
            files.extend(found)
        elif path.suffix.lower() not in REVIEWABLE_SUFFIXES:
            problems.append(f"Not a PNG, JPG or PDF: {raw}")
        else:
            files.append(path)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        raise SystemExit(2)
    return files
