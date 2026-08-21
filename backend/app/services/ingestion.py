import hashlib
import io
import fitz  # PyMuPDF
from docx import Document as DocxDocument
import pandas as pd
from typing import List, Dict, Any, Tuple, Optional
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.document import Document, DocumentChunk, Embedding
from app.services.embeddings import EmbeddingService
from app.core.security import get_gemini_api_key

class IngestionService:
    @staticmethod
    def calculate_hash(content: bytes) -> str:
        """Calculate SHA-256 hash of file content for deduplication."""
        return hashlib.sha256(content).hexdigest()

    @classmethod
    def extract_text(cls, content: bytes, file_name: str) -> str:
        """Extract plain text from files based on their extension."""
        ext = file_name.split('.')[-1].lower() if '.' in file_name else ''
        
        if ext == 'pdf':
            doc = fitz.open(stream=content, filetype="pdf")
            text = ""
            for page in doc:
                text += page.get_text()
            return text
            
        elif ext in ['doc', 'docx']:
            doc = DocxDocument(io.BytesIO(content))
            return "\n".join([p.text for p in doc.paragraphs])
            
        elif ext in ['csv']:
            df = pd.read_csv(io.BytesIO(content))
            return df.to_string()
            
        elif ext in ['xls', 'xlsx']:
            df = pd.read_excel(io.BytesIO(content))
            return df.to_string()
            
        elif ext in ['txt', 'md', 'py', 'js', 'ts', 'tsx', 'html', 'css', 'go', 'rs', 'sh', 'json', 'yaml', 'yml', 'ini']:
            return content.decode('utf-8', errors='ignore')
            
        else:
            # Fallback text decoding for unknown types
            try:
                return content.decode('utf-8')
            except Exception:
                raise ValueError(f"Unsupported file type: .{ext}")

    @staticmethod
    def split_text_into_chunks(text: str, chunk_size: int = 1000, chunk_overlap: int = 200) -> List[Tuple[str, int]]:
        """Split text into overlapping chunks and count estimated words/tokens."""
        if not text or not text.strip():
            return []
            
        chunks = []
        text_len = len(text)
        start = 0
        
        while start < text_len:
            end = min(start + chunk_size, text_len)
            # Try to align chunk ending with a paragraph/sentence boundary if close
            if end < text_len:
                # Look for paragraph boundaries or sentence endings in the last 150 chars
                lookback = text[end-150:end]
                boundary = max(lookback.rfind('\n\n'), lookback.rfind('\n'), lookback.rfind('. '))
                if boundary != -1:
                    end = end - 150 + boundary + (1 if lookback[boundary] == '\n' else 2)
                    
            chunk_content = text[start:end].strip()
            if chunk_content:
                # Estimate token count (average word length + punctuation ~ 4 characters per token)
                token_count = max(1, len(chunk_content) // 4)
                chunks.append((chunk_content, token_count))
                
            start = end - chunk_overlap if end < text_len else text_len
            if start >= text_len or end - start <= chunk_overlap:
                break
                
        return chunks

    @classmethod
    async def ingest_document(
        cls,
        db: AsyncSession,
        project_id: str,
        file_name: str,
        file_path: str,
        content: bytes,
        api_keys_encrypted: str,
        llm_provider: str = "gemini",
        file_size: Optional[int] = None
    ) -> Document:
        """Ingest a document, split it into semantic chunks, compute embeddings, and save to DB."""
        content_hash = cls.calculate_hash(content)
        size = file_size if file_size is not None else len(content)

        # 1. Check if document already exists by content hash (deduplication)
        result = await db.execute(
            select(Document).where(Document.content_hash == content_hash)
        )
        existing_doc = result.scalars().first()
        if existing_doc:
            return existing_doc

        # 2. Extract text and split into chunks
        extracted_text = cls.extract_text(content, file_name)
        chunks = cls.split_text_into_chunks(extracted_text)

        # 3. Create Document Header
        doc = Document(
            project_id=project_id,
            name=file_name,
            file_path=file_path,
            file_type=file_name.split('.')[-1].lower() if '.' in file_name else 'unknown',
            file_size=size,
            content_hash=content_hash,
            metadata_json="{}",
            doc_created_at=datetime.utcnow(),
            doc_modified_at=datetime.utcnow()
        )
        db.add(doc)
        await db.flush()  # Flush to get doc.id

        # 4. Resolve API Key (.env first, per-user override second)
        gemini_key = get_gemini_api_key(api_keys_encrypted)

        # 5. Process each chunk
        for index, (chunk_text, token_count) in enumerate(chunks):
            # Create text chunk record
            db_chunk = DocumentChunk(
                document_id=doc.id,
                chunk_index=index,
                content=chunk_text,
                topic=None,  # Grouping agent can update topic classification later
                token_count=token_count
            )
            db.add(db_chunk)
            await db.flush()  # Get db_chunk.id

            # Compute and save vector embedding
            embedding_vector = await EmbeddingService.get_embedding(
                text=chunk_text,
                api_key=gemini_key
            )
            
            db_embedding = Embedding(
                chunk_id=db_chunk.id,
                embedding_vector=embedding_vector,
                model_name="models/text-embedding-004"
            )
            db.add(db_embedding)

        await db.commit()
        await db.refresh(doc)
        return doc
