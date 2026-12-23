"""Run a creative review from the command line.

    # 1. No database: review loose files against a brief described in JSON
    python -m scripts.review_run --files work1.png deck.pdf --brief scripts/sample_brief.json

    # 2. A real project in the database
    python -m scripts.review_run --project <project-uuid>

Needs Ollama running with OLLAMA_VISION_MODEL pulled. Takes a few minutes on a laptop GPU.
"""

import argparse
import json
import mimetypes
import sys
from pathlib import Path

from app.services.review.context import ReviewContext
from app.services.review.media import prepare_files
from app.services.review.pipeline import PipelineResult, run_pipeline
from app.services.review.rubric import BAND_LABELS, CRITERIA_BY_SLUG
from scripts._common import collect_files, ensure_config


def _print(result: PipelineResult) -> None:
    print()
    if result.status != "complete":
        print(f"STATUS: {result.status}\n{result.error}")
        return
    s, j = result.score, result.judgement
    print(f"OVERALL  {s.overall}/100  ·  {BAND_LABELS[s.band]}  ·  confidence {s.confidence}  ({result.seconds}s)\n")
    for c in s.criteria:
        print(f"  {CRITERIA_BY_SLUG[c.criterion].label:<22} {c.score:>3}  (weight {c.weight:.2f}, {c.confidence})")
        print(f"      {c.comment}")
    if s.adjustments:
        print("\nAdjusted by rules:")
        for a in s.adjustments:
            print(f"  - {a['criterion']}: {a['from']} -> {a['to']} ({a['reason']})")
    for title, items in (("Did well", j.strengths), ("Improve", j.improvements), ("Try next", j.suggestions)):
        print(f"\n{title}:")
        for item in items:
            print(f"  - {item}")
    print(f"\nVerdict: {j.verdict}")
    print("\nConstraint checks:", *[f"\n  [{c['status']}] {c['item']}" for c in result.constraint_checks])
    print("Deliverable checks:", *[f"\n  [{d['status']}] {d['item']}" for d in result.deliverable_checks])
    for note in result.media_notes:
        print("note:", note)


def run_files(files: list[str], brief_path: str, save: str | None) -> int:
    ctx = ReviewContext.from_dict(json.loads(Path(brief_path).read_text()))
    loaded = []
    for p in collect_files(files):
        loaded.append((p.name, mimetypes.guess_type(p.name)[0] or "application/octet-stream", p.read_bytes()))
    result = run_pipeline(ctx, prepare_files(loaded), progress=lambda m: print(" ·", m, flush=True))
    _print(result)
    if save:
        Path(save).write_text(json.dumps(
            {"status": result.status, "observations": result.observations, "raw": result.raw}, indent=2))
    return 0 if result.status == "complete" else 1


def run_project(project_id: str) -> int:
    from app.db.session import SessionLocal
    from app.models import Project
    from app.services.review.runner import create_evaluation, run_evaluation

    with SessionLocal() as db:
        project = db.get(Project, project_id)
        if project is None:
            print("No such project.")
            return 1
        evaluation = create_evaluation(db, project, project.user_id)
        db.commit()
        run_evaluation(db, evaluation.id, progress=lambda m: print(" ·", m, flush=True))
        db.refresh(evaluation)
        print(f"\nEvaluation {evaluation.id}: {evaluation.status}")
        if evaluation.status == "complete":
            print(f"{evaluation.overall_score}/100 · {evaluation.band} · confidence {evaluation.confidence}")
            for s in evaluation.scores:
                if s.applicable:
                    print(f"  {s.criterion:<22} {s.score:>3}")
            print("\n" + (evaluation.verdict or ""))
        else:
            print(evaluation.error)
        return 0 if evaluation.status == "complete" else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--files", nargs="+")
    ap.add_argument("--brief")
    ap.add_argument("--project")
    ap.add_argument("--save", help="write observations and raw model output to this JSON file")
    args = ap.parse_args()
    ensure_config()
    if args.project:
        return run_project(args.project)
    if args.files and args.brief:
        return run_files(args.files, args.brief, args.save)
    ap.error("use --project <id>, or --files ... together with --brief brief.json")
    return 2


if __name__ == "__main__":
    sys.exit(main())
