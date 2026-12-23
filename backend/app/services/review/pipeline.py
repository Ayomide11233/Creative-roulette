"""Run one review: observe each image, check the brief's lists, judge, then score in code.

Pure orchestration over a vision model (the server's Ollama by default, or the
user's chosen provider via ReviewModel): no database in here. `run_pipeline`
returns a PipelineResult that the runner persists. Failures never produce
invented scores; they produce a status and a message.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from app.core.config import settings
from app.services import ollama
from app.services.llm.errors import AIError
from app.services.ollama import OllamaError
from app.services.review import prompts, schemas
from app.services.review.context import ReviewContext
from app.services.review.media import PreparedMedia
from app.services.review.scoring import ScoreResult, compute_scores
from app.services.review.schemas import Judgement, ReviewSchemaError

log = logging.getLogger("cbr.review")

Progress = Callable[[str], None]


@dataclass
class ReviewModel:
    """The vision model a review runs on. `chat_json` has ollama.chat_json's keyword signature."""

    name: str
    chat_json: Callable[..., tuple[dict[str, Any], str]]
    require: Callable[[], None]
    label: str = ""


def server_review_model() -> ReviewModel:
    """The server's .env Ollama. Functions are looked up at call time so tests can patch them."""
    name = settings.ollama_vision_model
    return ReviewModel(
        name=name,
        chat_json=lambda **kw: ollama.chat_json(**kw),
        require=lambda: ollama.require_model(name),
        label=name,
    )


@dataclass
class PipelineResult:
    status: str                                   # complete | failed | not_assessable
    error: str | None = None
    observations: list[dict[str, Any]] = field(default_factory=list)
    constraint_checks: list[dict[str, Any]] = field(default_factory=list)
    deliverable_checks: list[dict[str, Any]] = field(default_factory=list)
    judgement: Judgement | None = None
    score: ScoreResult | None = None
    media_notes: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)
    seconds: float = 0.0
    error_kind: str | None = None                 # AIError.kind, so the UI can point at Settings


def _call_validated(
    *, label: str, system: str, user: str, images: list[str] | None, schema: dict[str, Any],
    validate: Callable[[Any], Any], num_predict: int, raw_log: dict[str, Any], model: ReviewModel,
) -> Any:
    """Call the model, validate, and retry with the validator's complaint as a hint."""
    attempts = 1 + max(0, settings.review_retries)
    hint = ""
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            data, raw = model.chat_json(
                model=model.name, system=system,
                user=user + (f"\n\nYour previous answer was rejected: {hint} Fix this and answer again." if hint else ""),
                images_b64=images, schema=schema, num_predict=num_predict,
            )
            raw_log.setdefault(label, []).append(raw[:4000])
            return validate(data)
        except ReviewSchemaError as exc:
            hint = str(exc)
            last_error = exc
            log.warning("%s attempt %d rejected: %s", label, attempt, exc)
        except AIError as exc:
            # Bad JSON is worth a retry; transport/model errors are not.
            if "valid JSON" in str(exc) and attempt < attempts:
                hint = "It must be a single valid JSON object that matches the schema."
                last_error = exc
                log.warning("%s attempt %d not JSON", label, attempt)
                continue
            raise
    raise OllamaError(f"The review model kept returning unusable output for '{label}' ({last_error}).")


def run_pipeline(
    ctx: ReviewContext, media: PreparedMedia, progress: Progress | None = None, model: ReviewModel | None = None,
) -> PipelineResult:
    started = time.monotonic()
    model = model or server_review_model()
    say = progress or (lambda _msg: None)
    result = PipelineResult(status="failed", media_notes=list(media.warnings))

    if not media.assessable:
        result.status = "not_assessable"
        result.error = media.reason
        return result

    try:
        model.require()
        images = media.images
        total = len(images)

        # 1. Observe, one image per call.
        for i, img in enumerate(images, 1):
            say(f"Looking at {img.label} ({i}/{total})")
            try:
                obs = _call_validated(
                    label=f"observe_{i}", system=prompts.OBSERVE_SYSTEM,
                    user=prompts.observe_user(img.label, i, total, img.text),
                    images=[img.b64], schema=schemas.observe_schema(),
                    validate=schemas.validate_observation, num_predict=450, raw_log=result.raw, model=model,
                )
            except AIError as exc:
                if "valid JSON" in str(exc) or "unusable output" in str(exc):
                    obs = {f: "unclear" for f in schemas.OBSERVE_FIELDS}
                    obs["summary"] = "The reviewer could not read this image reliably."
                else:
                    raise
            obs["label"] = img.label
            result.observations.append(obs)

        if all(o["summary"].startswith("The reviewer could not read") for o in result.observations):
            raise OllamaError("The review model couldn't read any of the images. Try a different vision model.")

        # 2. Check constraints and deliverables against what was seen.
        constraint_texts = [c["text"] for c in ctx.constraints]
        say("Checking constraints and deliverables")
        if constraint_texts or ctx.deliverables:
            cons, dels = _call_validated(
                label="checks", system=prompts.CHECKS_SYSTEM,
                user=prompts.checks_user(ctx, result.observations),
                images=[im.b64 for im in images], schema=schemas.checks_schema(),
                validate=lambda d: schemas.validate_checks(d, constraint_texts, ctx.deliverables),
                num_predict=700, raw_log=result.raw, model=model,
            )
        else:
            cons, dels = [], []
        result.constraint_checks, result.deliverable_checks = cons, dels

        # 3. Judge against the rubric, seeing the images itself.
        applicable = ctx.applicable
        say("Writing the review")
        judgement = _call_validated(
            label="judge", system=prompts.JUDGE_SYSTEM,
            user=prompts.judge_user(ctx, result.observations, cons, dels, applicable),
            images=[im.b64 for im in images], schema=schemas.judge_schema(applicable),
            validate=lambda d: schemas.validate_judgement(d, applicable),
            num_predict=1100, raw_log=result.raw, model=model,
        )
        result.judgement = judgement

        # 4. Scores, caps and overall in code.
        text_seen = any(
            o.get("visible_text", "").strip().lower() not in ("", "none", "unclear") for o in result.observations
        ) or any(im.text for im in images)
        result.score = compute_scores(
            judgement, applicable, ctx.project_slug, cons, dels, typography_text_seen=text_seen
        )
        result.status = "complete"

    except AIError as exc:
        result.status = "failed"
        result.error = str(exc)
        result.error_kind = exc.kind
    except Exception as exc:  # never leave a review stuck in 'running'
        log.exception("Review pipeline crashed")
        result.status = "failed"
        result.error = f"The review failed unexpectedly ({exc.__class__.__name__})."

    result.seconds = round(time.monotonic() - started, 1)
    return result
