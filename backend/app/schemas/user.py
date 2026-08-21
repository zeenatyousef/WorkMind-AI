from datetime import datetime
from typing import Optional, List, Dict
from pydantic import BaseModel, EmailStr, UUID4, Field


class UserBase(BaseModel):
    email: EmailStr


class UserCreate(UserBase):
    password: str = Field(..., min_length=6, description="Password must be at least 6 characters")


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    password: Optional[str] = None


class UserResponse(UserBase):
    id: UUID4
    created_at: datetime

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    user_id: Optional[str] = None


class UserSettingsUpdate(BaseModel):
    tracking_enabled: Optional[bool] = None
    is_paused: Optional[bool] = None
    excluded_paths: Optional[List[str]] = None
    excluded_applications: Optional[List[str]] = None
    llm_provider: Optional[str] = None
    embedding_provider: Optional[str] = None
    api_keys: Optional[Dict[str, str]] = None


class UserSettingsResponse(BaseModel):
    tracking_enabled: bool
    is_paused: bool
    excluded_paths: List[str]
    excluded_applications: List[str]
    llm_provider: str
    embedding_provider: str
    
    # We never return actual passwords/keys in plaintext
    api_keys_configured: List[str]
    updated_at: datetime

    class Config:
        from_attributes = True
