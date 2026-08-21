from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, UUID4


class DocumentBase(BaseModel):
    name: str
    file_path: str
    file_type: str
    file_size: int
    metadata_json: str = "{}"


class DocumentResponse(DocumentBase):
    id: UUID4
    project_id: UUID4
    doc_created_at: Optional[datetime] = None
    doc_modified_at: Optional[datetime] = None
    ingested_at: datetime

    class Config:
        from_attributes = True


class DocumentChunkResponse(BaseModel):
    id: UUID4
    document_id: UUID4
    chunk_index: int
    content: str
    topic: Optional[str] = None
    token_count: int
    created_at: datetime

    class Config:
        from_attributes = True


class MemorySearchRequest(BaseModel):
    query: str
    limit: int = 5
    project_id: Optional[UUID4] = None
    source_id: Optional[UUID4] = None
    file_type: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class SearchResultItem(BaseModel):
    chunk_id: UUID4
    document_id: UUID4
    document_name: str
    file_path: str
    file_type: str
    content: str
    score: float  # Hybrid score
    topic: Optional[str] = None
    created_at: datetime


class MemorySearchResponse(BaseModel):
    query: str
    results: List[SearchResultItem]
