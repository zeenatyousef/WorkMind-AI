import os
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    PROJECT_NAME: str = "AI Second Brain"
    API_V1_STR: str = "/api/v1"
    
    # Database
    # We use postgresql+asyncpg for SQLAlchemy async operations
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/ai_second_brain"
    # Synchronous DB URL for Alembic migrations which run synchronously
    SYNC_DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/ai_second_brain"
    
    # Security
    SECRET_KEY: str = "super_secret_second_brain_cryptographic_key_replace_in_production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    
    # AI Providers
    GEMINI_API_KEY: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None
    
    # Default Providers
    LLM_PROVIDER: str = "gemini"  # "gemini" or "openai" or "local"
    EMBEDDING_PROVIDER: str = "gemini"  # "gemini" or "openai" or "local"
    
    # Encryption key for storing external credentials in database
    # Must be a 32-byte url-safe base64 key for Fernet encryption
    ENCRYPTION_KEY: str = "f-uW7PEXJ2724N_1h5Gg1K96uWqXl2j1S9sF_6jP_k0="

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()
