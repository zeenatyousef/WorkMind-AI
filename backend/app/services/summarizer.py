import json
import logging
import asyncio
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.activity import Session, ActivityEvent, WorkSummary
from app.core.security import get_gemini_api_key
import google.generativeai as genai

logger = logging.getLogger("session_summarizer")

class SessionSummarizer:
    @classmethod
    async def summarize_session(
        cls,
        db: AsyncSession,
        session_id: str,
        api_keys_encrypted: str
    ) -> WorkSummary:
        """Fetch all events of a session and run Gemini to summarize accomplishments."""
        # 1. Fetch the session and its events
        session_query = select(Session).where(Session.id == session_id)
        session_result = await db.execute(session_query)
        session = session_result.scalars().first()
        if not session:
            raise ValueError(f"Session {session_id} not found.")

        event_query = (
            select(ActivityEvent)
            .where(ActivityEvent.session_id == session_id)
            .order_by(ActivityEvent.timestamp.asc())
        )
        event_result = await db.execute(event_query)
        events = event_result.scalars().all()

        # 2. Resolve Gemini API key (.env first, per-user override second)
        gemini_key = get_gemini_api_key(api_keys_encrypted)

        # 3. If no key, fallback to a structured statistic summary
        if not gemini_key:
            stat_summary = (
                f"Work session completed on project. Total duration: {session.duration // 60} minutes. "
                f"Logged {session.event_count} activity actions, focusing across {session.applications_count} active apps "
                f"and modifying {session.files_count} files context. "
                "(Configure a Gemini API Key in Exclusions & Privacy settings to enable detailed AI work accomplishments summaries.)"
            )
            summary = WorkSummary(
                session_id=session.id,
                summary_text=stat_summary,
                main_activities=[],
                files_worked_on=list(set([e.file_name for e in events if e.file_name])),
                apps_used=list(set([e.application or e.process_name for e in events if e.application or e.process_name]))
            )
            db.add(summary)
            await db.flush()
            return summary

        # 4. Compile log text
        log_lines = []
        unique_files = set()
        unique_apps = set()
        
        for e in events:
            time_str = e.timestamp.strftime("%H:%M:%S") if e.timestamp else ""
            if e.event_type == "APP_SWITCHED":
                log_lines.append(f"[{time_str}] Switched to Application: {e.application or e.process_name}")
                if e.application or e.process_name:
                    unique_apps.add(e.application or e.process_name)
            elif "FILE_" in e.event_type:
                action = e.event_type.replace("FILE_", "").lower()
                log_lines.append(f"[{time_str}] File {action}: {e.file_name} (path: {e.file_path})")
                if e.file_name:
                    unique_files.add(e.file_name)
            else:
                log_lines.append(f"[{time_str}] Action: {e.event_type} - {e.metadata_json or ''}")
                
        log_text = "\n".join(log_lines)
        
        # 5. Call Gemini
        try:
            loop = asyncio.get_event_loop()
            summary_text = await loop.run_in_executor(
                None,
                lambda: cls_run_gemini_summary(gemini_key, log_text, session.duration // 60)
            )
        except Exception as e:
            logger.error(f"Gemini session summarization error: {e}")
            summary_text = f"Work session ended. Total duration: {session.duration // 60} mins. Logs were successfully stored but AI summarization encountered an error."

        # 6. Save summary
        summary = WorkSummary(
            session_id=session.id,
            summary_text=summary_text,
            main_activities=[],
            files_worked_on=list(unique_files),
            apps_used=list(unique_apps)
        )
        db.add(summary)
        await db.flush()
        return summary

def cls_run_gemini_summary(api_key: str, log_text: str, duration_mins: int) -> str:
    """Synchronous Gemini call execution wrapper."""
    genai.configure(api_key=api_key)
    
    system_instruction = (
        "You are an expert work memory logger assistant.\n"
        "Your task is to review a chronological log of file modifications and application focus switches recorded during a work session.\n"
        "Compile a professional, cohesive 2-4 sentence summary of what the user accomplished during this session, followed by a bulleted list of main tasks.\n"
        "Do not include code snippets or technical details of the API unless explicitly mentioned."
    )
    
    model = genai.GenerativeModel(
        model_name="gemini-1.5-flash",
        system_instruction=system_instruction
    )
    
    prompt = (
        f"The user worked for {duration_mins} minutes.\n"
        f"Chronological activity log:\n\n{log_text}\n\n"
        "Summarize their work accomplishments:"
    )
    
    response = model.generate_content(prompt)
    return response.text.strip()
