import google.generativeai as genai
import logging
import json
import asyncio
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from datetime import datetime

from app.models.user import User, UserSettings
from app.models.project import Project
from app.models.conversation import Conversation, ConversationMessage, RetrievalLog
from app.models.activity import Session, ActivityEvent
from app.services.search import SearchService
from app.core.security import decrypt_api_keys, get_gemini_api_key

logger = logging.getLogger("ai_second_brain.rag")

class RAGService:
    @staticmethod
    def _generate_mock_response(query: str, contexts: List[Dict[str, Any]]) -> str:
        """Fallback mock generator for offline/test environments when no Gemini key is set."""
        if not contexts:
            return "I couldn't find enough information in your stored memory to answer that."
            
        summary_points = []
        for idx, ctx in enumerate(contexts):
            snippet = ctx["content"]
            if len(snippet) > 120:
                snippet = snippet[:120] + "..."
            summary_points.append(f"- From [{ctx['document_name']}]: \"{snippet}\"")
            
        summary_str = "\n".join(summary_points)
        
        return (
            f"[TEST MODE - Gemini API Key Not Configured]\n\n"
            f"Here is a summary of the retrieved context related to your query '{query}':\n\n"
            f"{summary_str}\n\n"
            f"Please verify these documents for full details."
        )

    @classmethod
    async def chat(
        cls,
        db: AsyncSession,
        user_id: str,
        message_content: str,
        conversation_id: Optional[str] = None,
        project_id: Optional[str] = None
    ) -> Tuple[str, List[Dict[str, Any]], str, str]:
        """Process chat message, perform structured or semantic RAG using Gemini, and return response."""
        # 1. Retrieve User Settings
        result = await db.execute(
            select(UserSettings).where(UserSettings.user_id == user_id)
        )
        user_settings = result.scalars().first()
        api_keys_encrypted = user_settings.api_keys_encrypted if user_settings else "{}"
        gemini_key = get_gemini_api_key(api_keys_encrypted)
        
        # 2. Retrieve or create Conversation Session
        if conversation_id:
            convo_res = await db.execute(
                select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id)
            )
            convo = convo_res.scalars().first()
            if not convo:
                raise ValueError("Conversation not found.")
        else:
            convo = Conversation(
                user_id=user_id,
                title=message_content[:30] + "..." if len(message_content) > 30 else message_content
            )
            db.add(convo)
            await db.flush()  # get convo.id
            conversation_id = str(convo.id)

        # 3. Query Router classification: Session History vs. Semantic RAG
        # NOTE: Expanded keyword set covers the vast majority of structured-lookup phrasing
        # (including common typos like "workd"/"filess" via substring match), so the extra
        # Gemini classification round-trip below is now only hit for genuinely ambiguous
        # queries instead of on almost every request. This is what was causing the slow
        # "double LLM call" latency before.
        is_structured = False
        keywords = [
            "session", "today", "yesterday", "worked on", "work", "duration", "logs",
            "timeline", "focused", "events", "apps", "file", "files", "history",
            "last", "recent", "which", "what did i", "how long", "activity"
        ]
        if any(kw in message_content.lower() for kw in keywords):
            is_structured = True

        if gemini_key and not is_structured:
            try:
                loop = asyncio.get_event_loop()
                classification = await loop.run_in_executor(
                    None,
                    lambda: cls_classify_query_ai(gemini_key, message_content)
                )
                if classification == "STRUCTURED_SESSIONS":
                    is_structured = True
            except Exception:
                pass

        # 4. Context Retrieval
        contexts = []
        if is_structured:
            # Query recent sessions
            sess_res = await db.execute(
                select(Session)
                .where(Session.user_id == user_id)
                .order_by(Session.started_at.desc())
                .limit(5)
            )
            sessions = sess_res.scalars().all()
            
            # Query recent activity events
            ev_res = await db.execute(
                select(ActivityEvent)
                .join(Session, ActivityEvent.session_id == Session.id)
                .where(Session.user_id == user_id)
                .order_by(ActivityEvent.timestamp.desc())
                .limit(20)
            )
            events = ev_res.scalars().all()

            # Batch-fetch all needed projects in ONE query instead of one query per
            # session (this was an N+1 query bug — 5 sessions meant 5 extra DB round
            # trips before any AI call even started).
            project_ids = {s.project_id for s in sessions if s.project_id}
            projects_by_id = {}
            if project_ids:
                proj_res = await db.execute(select(Project).where(Project.id.in_(project_ids)))
                projects_by_id = {p.id: p for p in proj_res.scalars().all()}

            # Format sessions as context
            for s in sessions:
                proj = projects_by_id.get(s.project_id)
                proj_name = proj.name if proj else "Unknown Project"
                
                content = (
                    f"Session ID {s.id} for project '{proj_name}' (root_path: {proj.root_path if proj else 'None'}). "
                    f"Started: {s.started_at.isoformat()}. Ended: {s.ended_at.isoformat() if s.ended_at else 'Active'}. "
                    f"Status: {s.status}. Total Duration: {s.duration // 60} mins. Paused: {s.pause_duration // 60} mins. "
                    f"Stats: {s.event_count} activity actions, {s.files_count} files modified, {s.applications_count} apps focused."
                )
                contexts.append({
                    "chunk_id": s.id,
                    "document_name": f"Session Log - {proj_name}",
                    "file_path": f"session://{s.id}",
                    "content": content
                })
                
            # Format timeline events as context
            for ev in events:
                content = (
                    f"Event: {ev.event_type} at {ev.timestamp.isoformat()}. "
                    f"Application focus: {ev.application or ev.process_name or 'None'}. "
                    f"File path: {ev.file_path or 'None'}."
                )
                contexts.append({
                    "chunk_id": ev.id,
                    "document_name": f"Timeline Event - {ev.event_type}",
                    "file_path": f"event://{ev.id}",
                    "content": content
                })
        else:
            # Fallback to Semantic hybrid search across documents/files chunks
            contexts = await SearchService.hybrid_search(
                db=db,
                user_id=user_id,
                query=message_content,
                api_keys_encrypted=api_keys_encrypted,
                limit=5,
                project_id=project_id
            )

        # 5. Save User Message to Database
        user_msg = ConversationMessage(
            conversation_id=convo.id,
            role="user",
            content=message_content,
            sources_json="[]"
        )
        db.add(user_msg)
        
        # Save retrieval log
        retrieved_ids = [str(ctx["chunk_id"]) for ctx in contexts]
        retrieval_log = RetrievalLog(
            conversation_id=convo.id,
            query=message_content,
            retrieved_chunk_ids_json=json.dumps(retrieved_ids)
        )
        db.add(retrieval_log)
        await db.flush()

        # 6. Fetch past conversation messages
        history_res = await db.execute(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == convo.id)
            .order_by(ConversationMessage.created_at.asc())
            .limit(10)
        )
        history_msgs = history_res.scalars().all()

        # 7. Compile Citations List
        sources = []
        for ctx in contexts:
            sources.append({
                "name": ctx["document_name"],
                "path_or_url": ctx["file_path"],
                "snippet": ctx["content"][:200] + "..." if len(ctx["content"]) > 200 else ctx["content"]
            })

        if not gemini_key:
            answer = cls._generate_mock_response(message_content, contexts)
        else:
            try:
                loop = asyncio.get_event_loop()
                answer = await loop.run_in_executor(
                    None,
                    lambda: cls._call_gemini_rag_api(gemini_key, message_content, contexts, history_msgs)
                )
            except Exception as e:
                logger.error(f"Gemini RAG API call failed: {e}")
                answer = cls._friendly_error_message(e)

        # 8. Save Assistant Response to Database
        assistant_msg = ConversationMessage(
            conversation_id=convo.id,
            role="assistant",
            content=answer,
            sources_json=json.dumps(sources)
        )
        db.add(assistant_msg)
        
        convo.updated_at = datetime.utcnow()
        await db.commit()
        
        return str(convo.id), answer, sources, convo.title

    @staticmethod
    def _friendly_error_message(e: Exception) -> str:
        """Map a raw Gemini SDK exception to a short, user-facing message.

        Never surfaces the raw Google error text (status codes, quota_id,
        internal metric names, doc links) to the end user — that's logged
        via logger.error above instead.
        """
        msg = str(e).lower()

        if "429" in msg or "quota" in msg or "resource_exhausted" in msg:
            return (
                "I'm temporarily unable to reach the AI model because the configured "
                "Gemini API key has hit its daily free-tier request limit. "
                "This resets automatically after 24 hours, or you can add a billing-enabled "
                "key in Settings \u2192 Exclusions & Privacy to remove the limit."
            )
        if "401" in msg or "403" in msg or "api key not valid" in msg or "permission" in msg:
            return (
                "I couldn't authenticate with the AI model \u2014 the configured Gemini API key "
                "looks invalid or expired. Please check the key in Settings \u2192 Exclusions & Privacy "
                "(or backend/.env) and try again."
            )
        if "timeout" in msg or "deadline" in msg:
            return (
                "The AI model took too long to respond. Please try again in a moment."
            )
        if "unavailable" in msg or "503" in msg or "connection" in msg:
            return (
                "The AI service is temporarily unavailable. Please try again shortly."
            )
        return (
            "I ran into an unexpected issue generating a response. Please try again, "
            "and if this keeps happening, check the server logs for details."
        )

    @staticmethod
    def _call_gemini_rag_api(
        api_key: str, 
        query: str, 
        contexts: List[Dict[str, Any]], 
        history: List[ConversationMessage]
    ) -> str:
        """Construct grounding system instructions and call Gemini."""
        genai.configure(api_key=api_key)
        
        context_str = ""
        for i, ctx in enumerate(contexts):
            context_str += f"--- Source Reference: {ctx['document_name']} ({ctx['file_path']}) ---\n"
            context_str += f"{ctx['content']}\n\n"
            
        system_instruction = (
            "You are a Personal Work Memory AI Assistant. Your job is to answer the user's queries about what they worked on, "
            "what files they modified, how long they tracked, or content stored in their repository.\n\n"
            "CRITICAL RULES:\n"
            "1. Ground all your answers strictly in the retrieved context sources (session logs, timeline events, or file chunks) provided below.\n"
            "2. Distinguish clearly between observed facts (e.g. 'You were active on VS Code for 45 minutes') and inferences (e.g. 'This suggests you were fixing bugs'). Use words like 'likely' or 'suggests' when making inferences. Never state inferences as facts.\n"
            "3. If the retrieved context contains no relevant evidence to answer the query, respond with: "
            "'I couldn't find enough information in your stored memory to answer that.'\n"
            "4. If the retrieved context DOES contain relevant session/event data but that data shows a zero "
            "or empty value for what was asked (e.g. a session with 0 files modified, or no FILE_ events in "
            "the timeline), do NOT say you couldn't find information. Instead state plainly that no matching "
            "activity was recorded, e.g. 'No files were modified during your last recorded session.' Never "
            "combine the 'couldn't find information' line with data pulled from the context in the same answer "
            "— pick one.\n"
            "5. Reference the source names (e.g. [Session Log - Smart Farmer] or [Timeline Event]) when answering.\n\n"
            f"Here is the retrieved database context:\n\n{context_str}"
        )
        
        model = genai.GenerativeModel(
            model_name="gemini-flash-latest",
            system_instruction=system_instruction
        )
        
        contents = []
        for msg in history:
            if msg.role == "user" and msg.content == query:
                continue
            role = "user" if msg.role == "user" else "model"
            contents.append({
                "role": role,
                "parts": [msg.content]
            })
            
        contents.append({
            "role": "user",
            "parts": [query]
        })
        
        response = model.generate_content(contents)
        return response.text

def cls_classify_query_ai(api_key: str, query: str) -> str:
    """Classifies user queries as structured session lookups or semantic content search."""
    genai.configure(api_key=api_key)
    
    system_instruction = (
        "You are a router classifier.\n"
        "Review the user query and classify it into exactly one of two classes:\n"
        "1. 'STRUCTURED_SESSIONS': if the user asks about times, sessions, directories, files edited, apps focused, or event logs history.\n"
        "2. 'SEMANTIC_RAG': if the user asks questions about content, logic explanations, how code works, or general knowledge.\n\n"
        "Return ONLY the class name (either 'STRUCTURED_SESSIONS' or 'SEMANTIC_RAG'). Do not include markdown code block wraps."
    )
    
    model = genai.GenerativeModel(
        model_name="gemini-flash-latest",
        system_instruction=system_instruction
    )
    
    response = model.generate_content(query)
    return response.text.strip()