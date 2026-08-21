import uuid
from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, Text, JSON
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base

class Session(Base):
    __tablename__ = "sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    
    started_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    ended_at = Column(DateTime(timezone=True), nullable=True)
    duration = Column(Integer, default=0, nullable=False)  # in seconds
    status = Column(String(50), default="ACTIVE", nullable=False)  # "ACTIVE", "PAUSED", "COMPLETED", "CANCELLED"
    pause_duration = Column(Integer, default=0, nullable=False)  # in seconds
    
    event_count = Column(Integer, default=0, nullable=False)
    files_count = Column(Integer, default=0, nullable=False)
    applications_count = Column(Integer, default=0, nullable=False)

    # Relationships
    project = relationship("Project", back_populates="sessions")
    user = relationship("User", back_populates="sessions")
    events = relationship("ActivityEvent", back_populates="session", cascade="all, delete-orphan")
    summary = relationship("WorkSummary", back_populates="session", uselist=False, cascade="all, delete-orphan")


class ActivityEvent(Base):
    __tablename__ = "activity_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    session_id = Column(UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    
    event_type = Column(String(100), nullable=False)  # e.g., "FILE_MODIFIED", "APP_SWITCHED"
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    file_path = Column(Text, nullable=True)
    file_name = Column(String(255), nullable=True)
    application = Column(String(255), nullable=True)
    process_name = Column(String(255), nullable=True)
    
    # We use JSONB on PostgreSQL and fallback to standard JSON/Text on other engines
    metadata_json = Column(JSONB, nullable=True)

    # Relationships
    session = relationship("Session", back_populates="events")


class WorkSummary(Base):
    __tablename__ = "work_summaries"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    session_id = Column(UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False)
    
    summary_text = Column(Text, nullable=False)
    main_activities = Column(JSONB, nullable=True)  # JSON array of activities
    files_worked_on = Column(JSONB, nullable=True)  # JSON array of file paths
    apps_used = Column(JSONB, nullable=True)        # JSON array of application names
    
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    session = relationship("Session", back_populates="summary")
