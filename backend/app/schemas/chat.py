from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, UUID4


class MessageBase(BaseModel):
    role: str  # "user", "assistant"
    content: str


class MessageCreate(MessageBase):
    pass


class SourceCitation(BaseModel):
    name: str
    path_or_url: str
    chunk_index: Optional[int] = None
    snippet: Optional[str] = None


class MessageResponse(MessageBase):
    id: UUID4
    conversation_id: UUID4
    sources: List[SourceCitation] = []
    created_at: datetime


class ConversationBase(BaseModel):
    title: str


class ConversationResponse(ConversationBase):
    id: UUID4
    user_id: UUID4
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ChatRequest(BaseModel):
    message: str
    conversation_id: Optional[UUID4] = None


class ChatResponse(BaseModel):
    conversation_id: UUID4
    answer: str
    sources: List[SourceCitation]
    title: str
