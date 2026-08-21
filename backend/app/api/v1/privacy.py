from fastapi import APIRouter, Depends, status, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import delete

from app.core.database import get_db
from app.models.user import User
from app.models.project import Project
from app.models.conversation import Conversation
from app.api.deps import get_current_user

router = APIRouter()

@router.post("/purge", status_code=status.HTTP_204_NO_CONTENT)
async def purge_user_data(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Response:
    """Permanently delete all projects, sessions, activities, document RAG indexes and chat logs for the user."""
    # Delete projects (cascades to files, sessions, activity events, summaries, documents, chunks, embeddings)
    await db.execute(
        delete(Project).where(Project.user_id == current_user.id)
    )
    
    # Delete conversations (cascades to messages, retrieval logs)
    await db.execute(
        delete(Conversation).where(Conversation.user_id == current_user.id)
    )
    
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
