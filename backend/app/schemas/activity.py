from datetime import datetime
from typing import Optional, List, Any, Dict
from pydantic import BaseModel, UUID4

class ActivityEventBase(BaseModel):
    event_type: str
    timestamp: datetime
    file_path: Optional[str] = None
    file_name: Optional[str] = None
    application: Optional[str] = None
    process_name: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None

class ActivityEventCreate(ActivityEventBase):
    pass

class ActivityEventResponse(ActivityEventBase):
    id: UUID4
    session_id: UUID4
    project_id: Optional[UUID4] = None

    class Config:
        from_attributes = True


class WorkSummaryBase(BaseModel):
    summary_text: str
    main_activities: Optional[List[str]] = None
    files_worked_on: Optional[List[str]] = None
    apps_used: Optional[List[str]] = None

class WorkSummaryResponse(WorkSummaryBase):
    id: UUID4
    session_id: UUID4
    created_at: datetime

    class Config:
        from_attributes = True


class SessionBase(BaseModel):
    project_id: UUID4

class SessionCreate(SessionBase):
    pass

class SessionResponse(BaseModel):
    id: UUID4
    project_id: UUID4
    user_id: UUID4
    started_at: datetime
    ended_at: Optional[datetime] = None
    duration: int
    status: str  # "ACTIVE", "PAUSED", "COMPLETED", "CANCELLED"
    pause_duration: int
    event_count: int
    files_count: int
    applications_count: int
    
    # Optional nested details
    summary: Optional[WorkSummaryResponse] = None

    class Config:
        from_attributes = True


class SessionDetailResponse(SessionResponse):
    events: List[ActivityEventResponse] = []

    class Config:
        from_attributes = True


class WorkflowReconstructionResponse(BaseModel):
    workflow_summary: str
    observed_facts: List[str]
    inferred_intent: List[str]
    time_range_start: datetime
    time_range_end: datetime
