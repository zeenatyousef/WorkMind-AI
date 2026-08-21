from typing import Any, List
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.models.user import User, UserSettings
from app.models.project import Project
from app.models.document import Document
from app.schemas.document import DocumentResponse
from app.services.ingestion import IngestionService
from app.api.deps import get_current_user

router = APIRouter()

@router.get("/", response_model=List[DocumentResponse])
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """List all ingested documents for the authenticated user (via their projects)."""
    result = await db.execute(
        select(Document)
        .join(Project, Document.project_id == Project.id)
        .where(Project.user_id == current_user.id)
    )
    documents = result.scalars().all()
    return documents


@router.post("/ingest", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def ingest_file(
    project_id: str = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Upload a document and trigger the modular ingestion pipeline."""
    # Read file content
    try:
        content = await file.read()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to read uploaded file: {str(e)}"
        )
        
    # Get user settings for API key
    result = await db.execute(
        select(UserSettings).where(UserSettings.user_id == current_user.id)
    )
    user_settings = result.scalars().first()
    api_keys_encrypted = user_settings.api_keys_encrypted if user_settings else "{}"
    llm_provider = user_settings.llm_provider if user_settings else "gemini"

    try:
        doc = await IngestionService.ingest_document(
            db=db,
            project_id=project_id,
            file_name=file.filename,
            file_path=f"local://uploads/{file.filename}",
            content=content,
            api_keys_encrypted=api_keys_encrypted,
            llm_provider=llm_provider
        )
        return doc
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Document ingestion failed: {str(e)}"
        )


@router.delete("/{id}")
async def delete_document(
    id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Response:
    """Delete a document and purge all associated chunks and embeddings."""
    result = await db.execute(
        select(Document)
        .join(Project, Document.project_id == Project.id)
        .where(Document.id == id, Project.user_id == current_user.id)
    )
    doc = result.scalars().first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found."
        )
        
    await db.delete(doc)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
