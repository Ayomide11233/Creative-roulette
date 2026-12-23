# Calibration set

Scores are only trustworthy if they don't drift when a prompt or model changes.
Keep 5-8 reference works here (your own, or ones you know well) with the range
you'd expect a fair creative director to give:

| file | brief | fair range |
|------|-------|------------|
| weak_poster.png | scripts/sample_brief.json | 35-55 |
| solid_poster.png | scripts/sample_brief.json | 60-75 |
| strong_poster.png | scripts/sample_brief.json | 75-88 |

After changing a prompt, the rubric, or `OLLAMA_VISION_MODEL`, run each one:

    python -m scripts.review_run --files tests/calibration/weak_poster.png --brief scripts/sample_brief.json

If the weak one scores in the 70s, or everything clusters within a few points,
the change made things worse. Bump `RUBRIC_VERSION` / `PROMPT_VERSION` in
`app/services/review/rubric.py` when you intentionally change scoring.
