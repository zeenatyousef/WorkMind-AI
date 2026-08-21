from typing import Any, List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.models.user import User, UserSettings
from app.models.project import Project
from app.models.activity import Session, ActivityEvent, WorkSummary
from app.schemas.activity import (
    SessionCreate, SessionResponse, SessionDetailResponse, 
    ActivityEventResponse, WorkSummaryResponse
)
from app.api.deps import get_current_user
from app.services.summarizer import SessionSummarizer

router = APIRouter()

@router.post("/start", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def start_session(
    session_in: SessionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Start a new tracking session for a specific project."""
    # 1. Verify project exists and belongs to the user
    project_result = await db.execute(
        select(Project).where(
            Project.id == session_in.project_id,
            Project.user_id == current_user.id
        )
    )
    project = project_result.scalars().first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found or access denied."
        )

    # 2. Terminate any existing active or paused sessions
    active_query = select(Session).where(
        Session.user_id == current_user.id,
        Session.status.in_(["ACTIVE", "PAUSED"])
    )
    active_result = await db.execute(active_query)
    open_sessions = active_result.scalars().all()
    now = datetime.now(timezone.utc)
    for s in open_sessions:
        s.status = "COMPLETED"
        s.ended_at = now
        s.duration = int((now - s.started_at).total_seconds()) - s.pause_duration
        if s.duration < 0:
            s.duration = 0

    # 3. Create the new session
    new_session = Session(
        project_id=project.id,
        user_id=current_user.id,
        started_at=now,
        status="ACTIVE"
    )
    db.add(new_session)
    await db.flush()  # get session ID
    
    # 4. Log SESSION_STARTED event
    start_event = ActivityEvent(
        session_id=new_session.id,
        project_id=project.id,
        event_type="SESSION_STARTED",
        timestamp=now,
        metadata_json={"message": "Session started manually by user"}
    )
    db.add(start_event)
    await db.commit()
    
    res = await db.execute(
        select(Session).where(Session.id == new_session.id).options(selectinload(Session.summary))
    )
    return res.scalars().first()


@router.post("/{id}/pause", response_model=SessionResponse)
async def pause_session(
    id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Pause an active session."""
    result = await db.execute(
        select(Session).where(
            Session.id == id,
            Session.user_id == current_user.id
        )
    )
    session = result.scalars().first()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found."
        )
    if session.status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot pause a session in status: {session.status}."
        )

    now = datetime.now(timezone.utc)
    session.status = "PAUSED"
    
    # Log SESSION_PAUSED event
    pause_event = ActivityEvent(
        session_id=session.id,
        project_id=session.project_id,
        event_type="SESSION_PAUSED",
        timestamp=now,
        metadata_json={"message": "Session paused"}
    )
    db.add(pause_event)
    await db.commit()
    
    res = await db.execute(
        select(Session).where(Session.id == session.id).options(selectinload(Session.summary))
    )
    return res.scalars().first()


@router.post("/{id}/resume", response_model=SessionResponse)
async def resume_session(
    id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Resume a paused session."""
    result = await db.execute(
        select(Session).where(
            Session.id == id,
            Session.user_id == current_user.id
        )
    )
    session = result.scalars().first()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found."
        )
    if session.status != "PAUSED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot resume a session in status: {session.status}."
        )

    # Calculate pause duration (find the last SESSION_PAUSED event timestamp)
    last_pause_query = (
        select(ActivityEvent)
        .where(
            ActivityEvent.session_id == session.id,
            ActivityEvent.event_type == "SESSION_PAUSED"
        )
        .order_by(desc(ActivityEvent.timestamp))
        .limit(1)
    )
    last_pause_result = await db.execute(last_pause_query)
    last_pause = last_pause_result.scalars().first()
    
    now = datetime.now(timezone.utc)
    if last_pause:
        pause_sec = int((now - last_pause.timestamp).total_seconds())
        session.pause_duration += max(0, pause_sec)

    session.status = "ACTIVE"
    
    # Log SESSION_RESUMED event
    resume_event = ActivityEvent(
        session_id=session.id,
        project_id=session.project_id,
        event_type="SESSION_RESUMED",
        timestamp=now,
        metadata_json={"message": "Session resumed"}
    )
    db.add(resume_event)
    await db.commit()
    
    res = await db.execute(
        select(Session).where(Session.id == session.id).options(selectinload(Session.summary))
    )
    return res.scalars().first()


@router.post("/{id}/end", response_model=SessionResponse)
async def end_session(
    id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """End a tracking session, triggers summary and metrics analysis."""
    result = await db.execute(
        select(Session).where(
            Session.id == id,
            Session.user_id == current_user.id
        )
    )
    session = result.scalars().first()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found."
        )
    if session.status not in ["ACTIVE", "PAUSED"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Session is already {session.status}."
        )

    now = datetime.now(timezone.utc)
    
    # Calculate duration
    total_sec = int((now - session.started_at).total_seconds())
    session.duration = max(0, total_sec - session.pause_duration)
    session.status = "COMPLETED"
    session.ended_at = now

    # Log SESSION_ENDED event
    end_event = ActivityEvent(
        session_id=session.id,
        project_id=session.project_id,
        event_type="SESSION_ENDED",
        timestamp=now,
        metadata_json={"message": "Session completed"}
    )
    db.add(end_event)
    
    # 4. Fetch UserSettings to get encrypted API key
    settings_res = await db.execute(
        select(UserSettings).where(UserSettings.user_id == current_user.id)
    )
    user_settings = settings_res.scalars().first()
    api_keys_encrypted = user_settings.api_keys_encrypted if user_settings else "{}"

    # 5. Generate AI Session Summary
    await SessionSummarizer.summarize_session(db, session.id, api_keys_encrypted)
    
    await db.commit()
    
    res = await db.execute(
        select(Session).where(Session.id == session.id).options(selectinload(Session.summary))
    )
    return res.scalars().first()


@router.get("/", response_model=List[SessionResponse])
async def list_sessions(
    project_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Retrieve all work sessions logged by the user."""
    query = select(Session).where(Session.user_id == current_user.id).options(selectinload(Session.summary))
    if project_id:
        query = query.where(Session.project_id == project_id)
    
    query = query.order_by(desc(Session.started_at))
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/{id}", response_model=SessionDetailResponse)
async def get_session(
    id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Retrieve details for a single work session, including chronological events."""
    result = await db.execute(
        select(Session)
        .where(Session.id == id, Session.user_id == current_user.id)
        .options(
            selectinload(Session.events),
            selectinload(Session.summary)
        )
    )
    session = result.scalars().first()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found."
        )
    return session
