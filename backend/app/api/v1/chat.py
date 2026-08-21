from typing import Any, List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
import json

from app.core.database import get_db
from app.models.user import User
from app.models.conversation import Conversation, ConversationMessage
from app.schemas.chat import ChatRequest, ChatResponse, ConversationResponse, MessageResponse, SourceCitation
from app.services.rag import RAGService
from app.api.deps import get_current_user

router = APIRouter()

@router.post("/", response_model=ChatResponse)
async def chat_interaction(
    chat_in: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Send a new message to the AI Assistant and receive a grounded RAG response."""
    try:
        conversation_id, answer, sources, title = await RAGService.chat(
            db=db,
            user_id=current_user.id,
            message_content=chat_in.message,
            conversation_id=chat_in.conversation_id
        )
        
        citations = [
            SourceCitation(
                name=s["name"],
                path_or_url=s["path_or_url"],
                snippet=s["snippet"]
            )
            for s in sources
        ]
        
        return ChatResponse(
            conversation_id=conversation_id,
            answer=answer,
            sources=citations,
            title=title
        )
    except ValueError as ve:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(ve)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Chat session failed: {str(e)}"
        )


@router.get("/conversations", response_model=List[ConversationResponse])
async def list_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """List all previous conversation sessions for the current user."""
    result = await db.execute(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
    )
    conversations = result.scalars().all()
    return conversations


@router.get("/conversations/{id}/messages", response_model=List[MessageResponse])
async def get_conversation_messages(
    id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Retrieve full history message details for a specific conversation session."""
    # Check ownership
    result = await db.execute(
        select(Conversation)
        .where(Conversation.id == id, Conversation.user_id == current_user.id)
    )
    convo = result.scalars().first()
    if not convo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation session not found."
        )
        
    messages_res = await db.execute(
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == convo.id)
        .order_by(ConversationMessage.created_at.asc())
    )
    messages = messages_res.scalars().all()
    
    response_messages = []
    for msg in messages:
        # Load sources from JSON string
        sources_list = json.loads(msg.sources_json) if msg.sources_json else []
        citations = [
            SourceCitation(
                name=s["name"],
                path_or_url=s["path_or_url"],
                snippet=s.get("snippet", "")
            )
            for s in sources_list
        ]
        
        response_messages.append(
            MessageResponse(
                id=msg.id,
                conversation_id=msg.conversation_id,
                role=msg.role,
                content=msg.content,
                sources=citations,
                created_at=msg.created_at
            )
        )
        
    return response_messages
