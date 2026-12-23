"""Creative statistics: habits, not scores."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Brief, BriefComponent, ChallengeSession, Project


def _component_counter(projects: list[Project], slot: str) -> Counter:
    counter: Counter = Counter()
    for project in projects:
        for component in project.brief.components:
            if component.slot == slot:
                counter[component.label] += 1
    return counter


def streak_days(dates: set[date]) -> tuple[int, int]:
    if not dates:
        return 0, 0
    ordered = sorted(dates)
    longest = current = 1
    for prev, nxt in zip(ordered, ordered[1:]):
        if (nxt - prev).days == 1:
            current += 1
            longest = max(longest, current)
        else:
            current = 1
    today = date.today()
    running = 0
    cursor = today if today in dates else today - timedelta(days=1)
    while cursor in dates:
        running += 1
        cursor -= timedelta(days=1)
    return running, longest


def observations(projects: list[Project], type_counts: Counter, mood_counts: Counter, vl_counts: Counter) -> list[str]:
    notes: list[str] = []
    if not projects:
        return ["Nothing here yet. Spin once and the numbers start."]

    typo = sum(v for k, v in vl_counts.items() if "typograph" in k.lower())
    photo = sum(v for k, v in vl_counts.items() if "photograph" in k.lower() or "documentary" in k.lower())
    if typo >= 3 and photo * 2 < typo:
        notes.append(f"{typo} typography-led projects against {photo} photography-led ones. Your reroll finger has a bias.")
    if photo >= 3 and typo * 2 < photo:
        notes.append(f"You keep landing on imagery — {photo} photo-led briefs, {typo} typographic. Try a type-only constraint.")
    if type_counts:
        top, n = type_counts.most_common(1)[0]
        if n >= 3 and n / len(projects) > 0.4:
            notes.append(f"{top} is {round(100 * n / len(projects))}% of your archive. The machine is not the one repeating itself.")
    if mood_counts:
        least = mood_counts.most_common()[-1]
        notes.append(f"Your rarest register is {least[0].lower()} — {least[1]} project{'s' if least[1] != 1 else ''}.")
    abandoned = sum(1 for p in projects if p.status != "completed")
    if abandoned and abandoned / len(projects) > 0.3:
        notes.append("You abandon roughly one brief in three. Try Quick fire for a week — finishing is a separate skill.")
    return notes[:4]


def overview(db: Session, user_id) -> dict:
    projects = db.scalars(
        select(Project)
        .where(Project.user_id == user_id)
        .options(selectinload(Project.brief).selectinload(Brief.components))
        .order_by(Project.created_at.desc())
    ).all()
    sessions = db.scalars(select(ChallengeSession).where(ChallengeSession.user_id == user_id)).all()

    completed = [p for p in projects if p.status == "completed"]
    type_counts = _component_counter(completed, "project")
    industry_counts = _component_counter(completed, "industry")
    mood_counts = _component_counter(completed, "mood")
    vl_counts = _component_counter(completed, "visual_language")
    location_counts = _component_counter(completed, "location")

    minutes = [p.minutes_spent for p in completed if p.minutes_spent]
    started = len(sessions)
    running, longest = streak_days({p.created_at.date() for p in completed})

    return {
        "projects_completed": len(completed),
        "challenges_started": started,
        "completion_rate": round(len(completed) / started, 2) if started else 0.0,
        "average_minutes": round(sum(minutes) / len(minutes)) if minutes else 0,
        "current_streak": running,
        "longest_streak": longest,
        "by_project_type": [{"label": k, "count": v} for k, v in type_counts.most_common()],
        "by_industry": [{"label": k, "count": v} for k, v in industry_counts.most_common()],
        "by_mood": [{"label": k, "count": v} for k, v in mood_counts.most_common()],
        "by_visual_language": [{"label": k, "count": v} for k, v in vl_counts.most_common()],
        "by_location": [{"label": k, "count": v} for k, v in location_counts.most_common()],
        "observations": observations(completed, type_counts, mood_counts, vl_counts),
    }
