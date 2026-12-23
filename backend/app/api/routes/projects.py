from datetime import timedelta

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from slugify import slugify
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession
from app.api.routes.challenges import get_session
from app.api.serializers import project_out
from app.db.base import utcnow
from app.models import Brief, PortfolioEntry, Project, Reflection, Submission
from app.schemas import ProjectUpdateIn
from app.services.storage import save_upload

router = APIRouter(prefix="/projects", tags=["projects"])

# Uploading takes time; the clock is strict but not cruel.
SUBMIT_GRACE = timedelta(minutes=5)


def _unique_slug(db, user_id, title: str) -> str:
    base = slugify(title)[:120] or "untitled"
    slug = base
    n = 2
    while db.scalar(select(Project).where(Project.user_id == user_id, Project.slug == slug)):
        slug = f"{base}-{n}"
        n += 1
    return slug


@router.post("", status_code=status.HTTP_201_CREATED)
def submit(
    db: DbSession,
    user: CurrentUser,
    session_id: str = Form(...),
    title: str = Form(...),
    description: str = Form(""),
    concept: str = Form(""),
    inspiration: str = Form(""),
    difficult: str = Form(""),
    would_change: str = Form(""),
    constraint_that_helped: str = Form(""),
    satisfaction: int | None = Form(None),
    files: list[UploadFile] = File(default=[]),
):
    session = get_session(db, user, session_id)
    if session.project:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="This challenge has already been submitted.")
    if session.status == "abandoned":
        raise HTTPException(status.HTTP_409_CONFLICT, detail="You abandoned this challenge.")

    now = utcnow()
    hard_stop = (session.ended_at or session.ends_at) + SUBMIT_GRACE
    if session.status == "expired" and now > hard_stop:
        status_value = "expired"
    elif session.status == "expired" and session.end_reason == "time_expired":
        status_value = "expired"
    else:
        status_value = "completed"

    if not files:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Attach the work: JPG, PNG or PDF.")

    minutes = int(((session.ended_at or now) - session.started_at).total_seconds() // 60)
    minutes = max(0, minutes - session.paused_seconds // 60)

    project = Project(
        user_id=user.id,
        brief_id=session.brief_id,
        session_id=session.id,
        title=title.strip()[:180],
        slug=_unique_slug(db, user.id, title),
        description=description.strip() or None,
        concept=concept.strip() or None,
        inspiration=inspiration.strip() or None,
        status=status_value,
        minutes_spent=minutes,
    )
    db.add(project)
    db.flush()

    for i, upload in enumerate(files[:10]):
        stored = save_upload(upload, str(user.id))
        db.add(Submission(project_id=project.id, position=i, **stored))

    db.add(
        Reflection(
            project_id=project.id,
            difficult=difficult.strip() or None,
            would_change=would_change.strip() or None,
            constraint_that_helped=constraint_that_helped.strip() or None,
            satisfaction=satisfaction,
        )
    )
    session.status = "submitted"
    session.ended_at = session.ended_at or now
    session.end_reason = session.end_reason or "submitted"
    db.flush()
    db.refresh(project)
    return project_out(project)


@router.post("/abandon", status_code=status.HTTP_201_CREATED)
def abandon(db: DbSession, user: CurrentUser, session_id: str = Form(...), reason: str = Form("")):
    session = get_session(db, user, session_id)
    if session.project:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="This challenge is already submitted.")
    now = utcnow()
    session.status = "abandoned"
    session.ended_at = now
    session.end_reason = "abandoned"
    brief = session.brief
    project_label = next((c.label for c in brief.components if c.slot == "project"), "Challenge")
    project = Project(
        user_id=user.id,
        brief_id=brief.id,
        session_id=session.id,
        title=f"Abandoned {project_label.lower()}",
        slug=_unique_slug(db, user.id, f"abandoned-{project_label}"),
        description=reason.strip() or None,
        status="abandoned",
        minutes_spent=max(0, int((now - session.started_at).total_seconds() // 60)),
    )
    db.add(project)
    db.flush()
    db.refresh(project)
    return project_out(project)


@router.get("")
def archive(
    db: DbSession,
    user: CurrentUser,
    status_filter: str | None = None,
    project_type: str | None = None,
    industry: str | None = None,
    location: str | None = None,
    difficulty: int | None = None,
    public_only: bool = False,
):
    query = (
        select(Project)
        .where(Project.user_id == user.id)
        .options(
            selectinload(Project.brief).selectinload(Brief.components),
            selectinload(Project.brief).selectinload(Brief.constraints),
            selectinload(Project.brief).selectinload(Brief.deliverables),
            selectinload(Project.submissions),
            selectinload(Project.reflection),
            selectinload(Project.portfolio_entry),
        )
        .order_by(Project.created_at.desc())
    )
    if status_filter:
        query = query.where(Project.status == status_filter)
    projects = db.scalars(query).all()

    def matches(project: Project) -> bool:
        comps = {c.slot: c.term_slug for c in project.brief.components}
        if project_type and comps.get("project") != project_type:
            return False
        if industry and comps.get("industry") != industry:
            return False
        if location and comps.get("location") != location:
            return False
        if difficulty and project.brief.difficulty != difficulty:
            return False
        if public_only and not (project.portfolio_entry and project.portfolio_entry.published):
            return False
        return True

    return [project_out(p) for p in projects if matches(p)]


@router.get("/{project_id}")
def read(project_id: str, db: DbSession, user: CurrentUser):
    project = db.get(Project, project_id)
    if not project or str(project.user_id) != str(user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return project_out(project)


@router.patch("/{project_id}")
def update(project_id: str, payload: ProjectUpdateIn, db: DbSession, user: CurrentUser):
    project = db.get(Project, project_id)
    if not project or str(project.user_id) != str(user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Project not found.")
    for field in ("title", "description", "concept", "inspiration"):
        value = getattr(payload, field)
        if value is not None:
            setattr(project, field, value)

    if payload.publish is not None:
        if payload.publish and project.status != "completed":
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail="Only completed challenges can go public.",
            )
        entry = project.portfolio_entry
        if entry is None:
            entry = PortfolioEntry(
                project_id=project.id, user_id=user.id, slug=project.slug, published=payload.publish
            )
            db.add(entry)
        entry.published = payload.publish
        entry.published_at = utcnow() if payload.publish else None
        if payload.headline is not None:
            entry.headline = payload.headline
    elif payload.headline is not None and project.portfolio_entry:
        project.portfolio_entry.headline = payload.headline

    db.flush()
    db.refresh(project)
    return project_out(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(project_id: str, db: DbSession, user: CurrentUser):
    project = db.get(Project, project_id)
    if not project or str(project.user_id) != str(user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Project not found.")
    db.delete(project)
    return None
