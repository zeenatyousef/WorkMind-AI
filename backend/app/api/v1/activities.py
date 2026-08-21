from typing import Any, List, Optional
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.models.user import User, UserSettings
from app.models.activity import Session, ActivityEvent
from app.schemas.activity import ActivityEventCreate, ActivityEventResponse, WorkflowReconstructionResponse
from app.api.deps import get_current_user
from app.core.security import get_gemini_api_key
import google.generativeai as genai
import json
import asyncio

router = APIRouter()

@router.post("/", response_model=Optional[ActivityEventResponse], status_code=status.HTTP_201_CREATED)
async def log_activity_event(
    event_in: ActivityEventCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Log an activity event (sent by the daemon watcher) under the active session."""
    # 1. Fetch active session
    active_query = select(Session).where(
        Session.user_id == current_user.id,
        Session.status == "ACTIVE"
    )
    active_result = await db.execute(active_query)
    session = active_result.scalars().first()
    
    if not session:
        # If no active tracking session, discard the log gracefully (since user paused or stopped tracking)
        return None

    now = datetime.now(timezone.utc)

    # 2. File modification debouncing (Section 9)
    if event_in.event_type == "FILE_MODIFIED" and event_in.file_path:
        recent_debounce = select(ActivityEvent).where(
            ActivityEvent.session_id == session.id,
            ActivityEvent.event_type == "FILE_MODIFIED",
            ActivityEvent.file_path == event_in.file_path,
            ActivityEvent.timestamp >= now - timedelta(seconds=2)
        ).limit(1)
        debounce_result = await db.execute(recent_debounce)
        if debounce_result.scalars().first():
            # Discard duplicate file write triggers within 2 seconds
            return None

    # 3. Check for uniqueness of file/app to update session metrics counters
    # Increment file counter if new file path in this session
    if event_in.file_path:
        file_check = select(ActivityEvent).where(
            ActivityEvent.session_id == session.id,
            ActivityEvent.file_path == event_in.file_path
        ).limit(1)
        file_check_res = await db.execute(file_check)
        if not file_check_res.scalars().first():
            session.files_count += 1

    # Increment app counter if new process focused in this session
    if event_in.process_name:
        app_check = select(ActivityEvent).where(
            ActivityEvent.session_id == session.id,
            ActivityEvent.process_name == event_in.process_name
        ).limit(1)
        app_check_res = await db.execute(app_check)
        if not app_check_res.scalars().first():
            session.applications_count += 1

    # 4. Create and save event
    new_event = ActivityEvent(
        session_id=session.id,
        project_id=session.project_id,
        event_type=event_in.event_type,
        timestamp=event_in.timestamp or now,
        file_path=event_in.file_path,
        file_name=event_in.file_name,
        application=event_in.application,
        process_name=event_in.process_name,
        metadata_json=event_in.metadata_json
    )
    
    session.event_count += 1
    db.add(new_event)
    await db.commit()
    await db.refresh(new_event)
    return new_event


@router.get("/timeline", response_model=List[ActivityEventResponse])
async def get_timeline(
    start_time: Optional[datetime] = Query(None),
    end_time: Optional[datetime] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Retrieve chronological activity log timeline events."""
    query = (
        select(ActivityEvent)
        .join(Session, ActivityEvent.session_id == Session.id)
        .where(Session.user_id == current_user.id)
    )
    
    if start_time:
        query = query.where(ActivityEvent.timestamp >= start_time)
    if end_time:
        query = query.where(ActivityEvent.timestamp <= end_time)
        
    query = query.order_by(desc(ActivityEvent.timestamp)).limit(100)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/reconstruct", response_model=WorkflowReconstructionResponse)
async def reconstruct_context(
    hours: int = Query(24, description="Hours of history to reconstruct"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Analyze recent activities using AI to reconstruct the likely workflow."""
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(hours=hours)
    
    # Fetch events in the time range
    query = (
        select(ActivityEvent)
        .join(Session, ActivityEvent.session_id == Session.id)
        .where(
            Session.user_id == current_user.id,
            ActivityEvent.timestamp >= start_time,
            ActivityEvent.timestamp <= end_time
        )
        .order_by(ActivityEvent.timestamp.asc())
    )
    result = await db.execute(query)
    events = result.scalars().all()
    
    if not events:
        return WorkflowReconstructionResponse(
            workflow_summary="No activity recorded in this time range.",
            observed_facts=[],
            inferred_intent=[],
            time_range_start=start_time,
            time_range_end=end_time
        )
        
    # Compile text representation of observed facts
    observed_facts = []
    log_text = ""
    for ev in events:
        time_str = ev.timestamp.strftime("%H:%M")
        desc_str = ""
        if ev.event_type == "APP_SWITCHED":
            desc_str = f"Focused application: {ev.application or ev.process_name}"
        elif "FILE_" in ev.event_type:
            desc_str = f"{ev.event_type.replace('FILE_', '')} file: {ev.file_name or ev.file_path}"
        else:
            desc_str = f"Action: {ev.event_type}"
            
        fact_str = f"{time_str} — {desc_str}"
        observed_facts.append(fact_str)
        log_text += f"{fact_str}\n"

    # Call Gemini for smart reconstruction inferences
    user_settings_res = await db.execute(
        select(UserSettings).where(UserSettings.user_id == current_user.id)
    )
    user_settings = user_settings_res.scalars().first()
    api_keys_encrypted = user_settings.api_keys_encrypted if user_settings else "{}"
    gemini_key = get_gemini_api_key(api_keys_encrypted)
    
    if not gemini_key:
        inferred_intent = [
            "You were working across active focus windows.",
            "[TEST MODE - Gemini API Key Not Configured] Configure a Gemini key in settings to enable workflow inferences."
        ]
        summary = f"You were active across {len(events)} tracking events."
    else:
        try:
            loop = asyncio.get_event_loop()
            summary, inferred_intent = await loop.run_in_executor(
                None,
                lambda: cls_run_reconstruction_ai(gemini_key, log_text)
            )
        except Exception as e:
            summary = "Error compiling AI workflow context analysis."
            inferred_intent = [f"Failed to compile AI inference: {str(e)}"]

    return WorkflowReconstructionResponse(
        workflow_summary=summary,
        observed_facts=observed_facts[:50],  # Limit output list size
        inferred_intent=inferred_intent,
        time_range_start=start_time,
        time_range_end=end_time
    )

def cls_run_reconstruction_ai(api_key: str, log_text: str) -> tuple[str, list[str]]:
    """Query Gemini to compile user intent and summary from activity logs."""
    genai.configure(api_key=api_key)
    
    system_instruction = (
        "You are an expert context analyzer for a personal computer assistant.\n"
        "Your task is to review a user's chronological computer activity log, summarize their workflow, "
        "and infer their likely goals or thoughts during that time.\n\n"
        "CRITICAL RULE:\n"
        "You must output a JSON object with exactly two keys:\n"
        "1. \"summary\": A short, cohesive 1-2 sentence paragraph summarizing what the user was doing.\n"
        "2. \"inferred_intent\": A list of 2-4 strings representing logical inferences about what the user "
        "was trying to accomplish or issues they were working on (e.g. 'You were troubleshooting an API crash').\n\n"
        "Do not present inferences as facts. Use phrasing like 'You were likely trying to...' or 'This suggests you were...'.\n"
        "Return ONLY the raw JSON block without markdown formatting wrapper."
    )
    
    model = genai.GenerativeModel(
        model_name="gemini-1.5-flash",
        system_instruction=system_instruction
    )
    
    prompt = f"Analyze the following user computer activities:\n\n{log_text}"
    response = model.generate_content(prompt)
    
    try:
        text_out = response.text.strip()
        if text_out.startswith("```json"):
            text_out = text_out[7:]
        if text_out.endswith("```"):
            text_out = text_out[:-3]
        text_out = text_out.strip()
        
        parsed = json.loads(text_out)
        return parsed.get("summary", ""), parsed.get("inferred_intent", [])
    except Exception:
        return response.text, ["Failed to structure AI inference payload."]
