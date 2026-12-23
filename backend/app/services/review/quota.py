"""Who may start a review, and how often.

Failed and not-assessable runs never count: a user shouldn't lose an attempt to
a model outage or a blank upload.
"""

from __future__ import annotations

from app.core.config import settings

COUNTED_STATUSES = ("queued", "running", "complete")


class ReviewLimitError(Exception):
    """The message is safe to show the user."""


def evaluate_quota(*, runs_for_project: int, runs_today: int) -> None:
    """Pure rule check; raises ReviewLimitError when a limit is hit."""
    if runs_for_project >= settings.review_max_runs_per_project:
        raise ReviewLimitError(
            f"This project has used its {settings.review_max_runs_per_project} reviews. "
            "Make a new project to get a fresh critique."
        )
    if runs_today >= settings.review_max_per_user_per_day:
        raise ReviewLimitError("You've reached today's review limit. Come back tomorrow.")
