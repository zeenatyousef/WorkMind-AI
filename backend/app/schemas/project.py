from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, UUID4

class FileMetadataBase(BaseModel):
    path: str
    name: str
    extension: Optional[str] = None
    size: int = 0
    status: str = "active"

class FileMetadataCreate(FileMetadataBase):
    project_id: UUID4

class FileMetadataResponse(FileMetadataBase):
    id: UUID4
    project_id: UUID4
    first_seen_at: datetime
    last_seen_at: datetime
    last_modified_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ProjectBase(BaseModel):
    name: str
    description: Optional[str] = None
    root_path: Optional[str] = None


class ProjectCreate(ProjectBase):
    pass


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    root_path: Optional[str] = None


class ProjectResponse(ProjectBase):
    id: UUID4
    user_id: UUID4
    created_at: datetime
    updated_at: datetime
    files: List[FileMetadataResponse] = []

    class Config:
        from_attributes = True
