from typing import Any, List
import json
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.security import encrypt_api_keys, decrypt_api_keys
from app.models.user import User, UserSettings
from app.schemas.user import UserSettingsResponse, UserSettingsUpdate
from app.api.deps import get_current_user

router = APIRouter()

@router.get("/", response_model=UserSettingsResponse)
async def get_settings(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Retrieve the settings and configurations for the active user."""
    result = await db.execute(
        select(UserSettings).where(UserSettings.user_id == current_user.id)
    )
    settings = result.scalars().first()
    if not settings:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Settings not found for this user."
        )
    
    # Parse JSON-encoded paths and applications
    excluded_paths = json.loads(settings.excluded_paths)
    excluded_applications = json.loads(settings.excluded_applications)
    
    # Decrypt and get list of keys configured, but do not return actual secrets
    decrypted_keys = decrypt_api_keys(settings.api_keys_encrypted)
    api_keys_configured = list(decrypted_keys.keys())

    return UserSettingsResponse(
        tracking_enabled=settings.tracking_enabled,
        is_paused=settings.is_paused,
        excluded_paths=excluded_paths,
        excluded_applications=excluded_applications,
        llm_provider=settings.llm_provider,
        embedding_provider=settings.embedding_provider,
        api_keys_configured=api_keys_configured,
        updated_at=settings.updated_at
    )


@router.patch("/", response_model=UserSettingsResponse)
async def update_settings(
    settings_in: UserSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Update settings parameters. Sensitive API keys are securely encrypted."""
    result = await db.execute(
        select(UserSettings).where(UserSettings.user_id == current_user.id)
    )
    settings = result.scalars().first()
    if not settings:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Settings not found for this user."
        )
    
    # Update simple fields
    if settings_in.tracking_enabled is not None:
        settings.tracking_enabled = settings_in.tracking_enabled
        
    if settings_in.is_paused is not None:
        settings.is_paused = settings_in.is_paused
        
    if settings_in.llm_provider is not None:
        settings.llm_provider = settings_in.llm_provider
        
    if settings_in.embedding_provider is not None:
        settings.embedding_provider = settings_in.embedding_provider
        
    # Serialize JSON arrays
    if settings_in.excluded_paths is not None:
        settings.excluded_paths = json.dumps(settings_in.excluded_paths)
        
    if settings_in.excluded_applications is not None:
        settings.excluded_applications = json.dumps(settings_in.excluded_applications)
        
    # Encrypt and update API keys if provided
    if settings_in.api_keys is not None:
        current_keys = decrypt_api_keys(settings.api_keys_encrypted)
        for key, value in settings_in.api_keys.items():
            if value == "":
                # Remove key if sent as empty string
                current_keys.pop(key, None)
            else:
                current_keys[key] = value
        settings.api_keys_encrypted = encrypt_api_keys(current_keys)
        
    await db.commit()
    await db.refresh(settings)
    
    # Reload for response
    excluded_paths = json.loads(settings.excluded_paths)
    excluded_applications = json.loads(settings.excluded_applications)
    decrypted_keys = decrypt_api_keys(settings.api_keys_encrypted)
    api_keys_configured = list(decrypted_keys.keys())
    
    return UserSettingsResponse(
        tracking_enabled=settings.tracking_enabled,
        is_paused=settings.is_paused,
        excluded_paths=excluded_paths,
        excluded_applications=excluded_applications,
        llm_provider=settings.llm_provider,
        embedding_provider=settings.embedding_provider,
        api_keys_configured=api_keys_configured,
        updated_at=settings.updated_at
    )
